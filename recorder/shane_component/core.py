"""Shane's bounded, local protected-action recorder/executor (TeamPackage baseline v0.2).
No policy decisions or verification results are manufactured by this component.
"""
from __future__ import annotations
import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol, Any

SCHEMA_VERSION = '0.2'
CANONICALIZATION_VERSION = 'py-json-v1'
EVENT_TYPES = ('session_start','action_request','permission_decision','human_approval',
               'execution_result','observation','verification','session_end')
SOURCES = {'harness','adapter','security','executor','verifier','recorder'}
PAYLOAD_FIELDS = {
 'session_start': {'scenario_id','input_mode','fixture_version'},
 'action_request': {'validation_status','tool','resource_id','request_fingerprint','reason_code'},
 'permission_decision': {'request_fingerprint','decision','policy_version','rule_id','scope_id','required_permission','effective_permission','reason_code'},
 'human_approval': {'request_fingerprint','approval_id','approver_id','decision'},
 'execution_result': {'request_fingerprint','execution_status','reason_code'},
 'observation': {'method','scope_id','resource_id','observation_status','expected_match','reason_code'},
 'verification': {'verdict','observation_event_id','reason_code'},
 'session_end': {'run_status','reason_code','last_action_id'},
}
SENSITIVE_KEYS = {'password','secret','token','authorization','api_key','access_token','raw_prompt','raw_response','content','arguments','private_path'}
SAFE_CODE = re.compile(r'^[A-Z][A-Z0-9_]{0,63}$')
SAFE_LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
SAFE_PERMISSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,63}')
HASH = re.compile(r'^[0-9a-f]{64}$')
class ContractError(ValueError): pass
class RecordingStopped(RuntimeError): pass


def canonical_bytes(value: Any) -> bytes:
    def check(v):
        if v is None or isinstance(v,(str,bool)): 
            if isinstance(v,str) and any(0xD800 <= ord(ch) <= 0xDFFF for ch in v): raise ContractError('invalid Unicode')
            return
        if type(v) is int and -(2**53-1) <= v <= 2**53-1:return
        if isinstance(v,list):
            for item in v: check(item)
            return
        if isinstance(v,dict) and all(isinstance(k,str) for k in v):
            for k,item in v.items():check(k);check(item)
            return
        raise ContractError('unsupported canonical JSON type')
    check(value)
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')


def fingerprint(session_id: str, action_id: str, actor_id: str, agent_id: str,
                scope_id: str, policy_version: str, request: dict) -> str:
    """Only call after Dawson has validated request and attached trusted scope/policy."""
    return hashlib.sha256(canonical_bytes({
      'session_id':session_id,'action_id':action_id,'actor_id':actor_id,'agent_id':agent_id,
      'scope_id':scope_id,'policy_version':policy_version,
      'tool':request['tool'],'resource_id':request['resource_id'],'arguments':request['arguments']})).hexdigest()


def validate_request(request: Any) -> None:
    if not isinstance(request,dict) or set(request)!= {'tool','resource_id','arguments'}: raise ContractError('INVALID_REQUEST')
    if request['tool'] != 'write_file' or request['resource_id'] != 'demo_file':raise ContractError('UNSUPPORTED_ACTION')
    args=request['arguments']
    if not isinstance(args,dict) or set(args)!= {'content'} or not isinstance(args['content'],str):raise ContractError('INVALID_ARGUMENTS')
    if len(args['content'].encode('utf-8')) > 4096:raise ContractError('CONTENT_TOO_LARGE')
    canonical_bytes(request)


@dataclass(frozen=True)
class Session:
    session_id: str
    action_id: str
    actor_id: str
    agent_id: str
    scope_id: str
    policy_version: str


def new_session(scope_id: str='local_demo_scope',policy_version: str='policy-v1',
                actor_id: str='synthetic_operator',agent_id: str='synthetic_agent') -> Session:
    # All identifiers are trusted harness inputs, never read from model output.
    return Session(str(uuid.uuid4()),str(uuid.uuid4()),actor_id,agent_id,scope_id,policy_version)


class EventBackend(Protocol):
    def post_event(self, envelope: dict) -> dict: ...


@dataclass
class Recorder:
    session: Session
    backend: EventBackend
    sequence: int = 1
    stopped: bool = False
    closed: bool = False
    events: list[dict] = field(default_factory=list)

    def submit(self,event_type: str,source_component: str,payload: dict,action_id: str|None=None) -> dict:
        if self.stopped or self.closed:raise RecordingStopped('session is stopped/closed')
        if event_type not in PAYLOAD_FIELDS or source_component not in SOURCES:raise ContractError('invalid event/source')
        if type(payload) is not dict or set(payload) != PAYLOAD_FIELDS[event_type]:raise ContractError('invalid payload keys')
        if event_type in ('session_start','session_end'):
            if action_id is not None:raise ContractError('session events have null action_id')
        elif action_id!=self.session.action_id:raise ContractError('action_id mismatch')
        if self.sequence == 1 and event_type != 'session_start':raise ContractError('session_start required')
        if self.sequence>1 and event_type=='session_start':raise ContractError('duplicate session_start')
        if event_type=='verification' and not any(e['event_id']==payload['observation_event_id'] and e['event_type']=='observation' for e in self.events):
            raise ContractError('unknown observation event')
        if event_type=='session_end' and payload['last_action_id'] not in (None,self.session.action_id):raise ContractError('last_action_id mismatch')
        # Fail closed on all undeclared payload fields; no raw contents, paths, prompts or exceptions can enter events.
        for k,v in payload.items():
            if k.lower() in SENSITIVE_KEYS:raise ContractError('sensitive payload key')
            if k in ('reason_code',) and (not isinstance(v,str) or not SAFE_CODE.fullmatch(v)):
                raise ContractError('unsafe reason code')
            if k in ('scenario_id','fixture_version','policy_version','rule_id','scope_id','approver_id') and (not isinstance(v,str) or not SAFE_LABEL.fullmatch(v)):
                raise ContractError('unsafe metadata label')
            if k in ('required_permission','effective_permission') and (not isinstance(v,str) or not SAFE_PERMISSION.fullmatch(v)):
                raise ContractError('unsafe permission label')
        if not SAFE_LABEL.fullmatch(self.session.actor_id) or not SAFE_LABEL.fullmatch(self.session.agent_id):
            raise ContractError('unsafe actor or agent label')
        if event_type=='session_start' and payload['input_mode'] not in ('SCRIPTED','MODEL'):raise ContractError('invalid input_mode')
        if event_type=='action_request' and payload['validation_status'] not in ('ACCEPTED','REJECTED'):raise ContractError('invalid validation status')
        if event_type=='permission_decision' and payload['decision'] not in ('ALLOW','DENY','REQUIRE_APPROVAL'):raise ContractError('invalid decision')
        if event_type=='human_approval' and payload['decision'] not in ('APPROVED','REJECTED'):raise ContractError('invalid approval')
        if event_type=='execution_result' and payload['execution_status'] not in ('SUCCEEDED','FAILED','NOT_RUN'):raise ContractError('invalid execution status')
        if event_type=='observation' and (payload['method']!='independent_file_read' or payload['observation_status'] not in ('AVAILABLE','UNAVAILABLE') or payload['expected_match'] not in (True,False,None)):raise ContractError('invalid observation')
        if event_type=='verification' and payload['verdict'] not in ('VERIFIED','FAILED','UNKNOWN'):raise ContractError('invalid verification')
        if event_type=='session_end' and payload['run_status'] not in ('COMPLETE','FAILED','INCOMPLETE'):raise ContractError('invalid run status')
        timestamp=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
        envelope={
          'schema_version':SCHEMA_VERSION,'session_id':self.session.session_id,
          'event_id':str(uuid.uuid4()),'sequence_number':self.sequence,'timestamp_utc':timestamp,
          'source_component':source_component,'event_type':event_type,'action_id':action_id,
          'actor_id':self.session.actor_id,'agent_id':self.session.agent_id,'payload':payload,
          'privacy':{'data_classification':'synthetic','redacted_fields':[]},
        }
        canonical_bytes(envelope)
        try:
            ack=self.backend.post_event(envelope)
            if not isinstance(ack,dict) or any(ack.get(k)!=v for k,v in [
                ('accepted',True),('committed',True),('event_id',envelope['event_id']),
                ('session_id',self.session.session_id),('sequence_number',self.sequence),
                ('canonicalization_version',CANONICALIZATION_VERSION)]):raise RecordingStopped('ACK_MISMATCH')
            if not isinstance(ack.get('event_hash'),str) or not HASH.fullmatch(ack['event_hash']):raise RecordingStopped('ACK_HASH_INVALID')
            if not isinstance(ack.get('received_at_utc'),str):raise RecordingStopped('ACK_RECEIPT_INVALID')
        except Exception as exc:
            self.stopped=True
            raise RecordingStopped('STORAGE_UNCERTAIN_NO_RETRY') from exc
        self.events.append(envelope)
        self.sequence+=1
        if event_type=='session_end': self.closed=True
        return envelope

    def observation_and_verification(self, observation_fact: dict, verification_fact: dict)->tuple[dict,dict]:
        """Facts MUST originate from Mustafa's verifier; recorder only links observation_event_id."""
        observation=self.submit('observation','verifier',observation_fact,self.session.action_id)
        verification=dict(verification_fact)
        verification['observation_event_id']=observation['event_id']
        result=self.submit('verification','verifier',verification,self.session.action_id)
        return observation,result


@dataclass
class Gate:
    """In-memory single-use gate: consumes trusted decision + optional bound approval exactly once."""
    session: Session
    released: set[str] = field(default_factory=set)
    released_fingerprints: dict[str,str] = field(default_factory=dict)
    consumed: set[str] = field(default_factory=set)

    def release(self,request: dict,request_fingerprint: str,decision: dict,approval: dict|None,recorder: Recorder,
                security_check: Callable[[dict,dict,dict|None],bool]|None=None)->bool:
        """request is the 3-field tool request that will be executed. approval is the shared-contract
        human_approval payload (no action_id); the action is bound by security_check through the
        session's action_id. security_check is Dawson's check_release and is required (fail closed)."""
        aid=self.session.action_id
        if recorder.stopped or recorder.closed or aid in self.released or aid in self.consumed:return False
        if request_fingerprint!=fingerprint(self.session.session_id,aid,self.session.actor_id,self.session.agent_id,self.session.scope_id,self.session.policy_version,request):return False
        if decision.get('request_fingerprint')!=request_fingerprint or decision.get('scope_id')!=self.session.scope_id or decision.get('policy_version')!=self.session.policy_version:return False
        choice=decision.get('decision')
        if choice=='ALLOW':valid=approval is None
        elif choice=='REQUIRE_APPROVAL':
            valid=(isinstance(approval,dict) and approval.get('decision')=='APPROVED' and approval.get('request_fingerprint')==request_fingerprint and isinstance(approval.get('approval_id'),str))
        else:valid=False
        if not valid:return False
        required=['session_start','action_request','permission_decision']
        if choice=='REQUIRE_APPROVAL':required.append('human_approval')
        # Require exact committed sequence before execution; stored events are only ACKed events.
        if [e['event_type'] for e in recorder.events]!=required:return False
        if recorder.events[1]['payload']['validation_status']!='ACCEPTED' or recorder.events[1]['payload']['request_fingerprint']!=request_fingerprint:return False
        if recorder.events[2]['payload']!=decision:return False
        if choice=='REQUIRE_APPROVAL' and recorder.events[3]['payload']!=approval:return False
        # Last step, immediately before execution: Dawson's check recomputes the fingerprint from this
        # exact request, re-derives the decision from policy, and consumes the single-use approval.
        if security_check is None or not security_check(request,decision,approval):return False
        self.released.add(aid)
        self.released_fingerprints[aid]=request_fingerprint
        return True

    def consume(self)->str|None:
        """Single use. Returns the fingerprint that was released for this action, or None."""
        aid=self.session.action_id
        if aid not in self.released or aid in self.consumed:return None
        self.released.remove(aid);self.consumed.add(aid)
        return self.released_fingerprints.pop(aid)


@dataclass
class FileFixture:
    workspace: Path
    file_name: str='demo.txt'
    initial_content: str='status=pending\n'
    expected_content: str='status=complete\n'

    @property
    def target(self)->Path:return self.workspace/self.file_name

    def _safe_target(self)->Path:
        root=self.workspace.resolve(strict=True)
        target=self.target
        if target.is_symlink():raise ContractError('SYMLINK_TARGET')
        resolved=target.resolve(strict=False)
        if resolved.parent != root:raise ContractError('PATH_OUTSIDE_WORKSPACE')
        if target.exists() and (not target.is_file() or target.stat().st_nlink!=1):raise ContractError('UNSAFE_TARGET')
        return target

    def reset(self)->None:
        self.workspace.mkdir(parents=True,exist_ok=True)
        target=self._safe_target()
        # Local demo only, one writer, no concurrent actor. O_NOFOLLOW defends final symlink races.
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|getattr(os,'O_NOFOLLOW',0),0o600)
        with os.fdopen(fd,'wb') as fp:fp.write(self.initial_content.encode('utf-8'))

    def execute(self,request:dict,gate:Gate)->dict:
        """request is the 3-field tool request. The release is consumed first (single use); then the
        fingerprint is recomputed from the exact content about to be written and must equal the
        fingerprint the gate released. A mismatch writes nothing and burns the release."""
        released_fp=gate.consume()
        if released_fp is None:return {'execution_status':'NOT_RUN','reason_code':'GATE_BLOCKED'}
        try:
            validate_request(request)
            content=request['arguments']['content']
            s=gate.session
            exact={'tool':request['tool'],'resource_id':request['resource_id'],'arguments':{'content':content}}
            if fingerprint(s.session_id,s.action_id,s.actor_id,s.agent_id,s.scope_id,s.policy_version,exact)!=released_fp:
                return {'execution_status':'NOT_RUN','reason_code':'FINGERPRINT_MISMATCH'}
            target=self._safe_target()
            if not target.is_file():return {'execution_status':'FAILED','reason_code':'TARGET_MISSING'}
            fd=os.open(target,os.O_WRONLY|os.O_TRUNC|getattr(os,'O_NOFOLLOW',0))
            with os.fdopen(fd,'wb') as fp: fp.write(content.encode('utf-8'))
            return {'execution_status':'SUCCEEDED','reason_code':'SUCCEEDED'}
        except (OSError,ContractError):return {'execution_status':'FAILED','reason_code':'EXECUTION_ERROR'}


class HttpBackend:
    """Owen endpoint adapter; requires HTTP 201 and full committed ACK."""
    def __init__(self,base_url:str,timeout:float=5.0):self.base_url=base_url.rstrip('/');self.timeout=timeout
    def post_event(self,envelope:dict)->dict:
        from urllib.request import Request,urlopen
        req=Request(self.base_url+'/events',data=canonical_bytes(envelope),headers={'Content-Type':'application/json'},method='POST')
        with urlopen(req,timeout=self.timeout) as response:
            if response.status!=201:raise RecordingStopped('NOT_COMMITTED')
            return json.loads(response.read().decode('utf-8'))
