"""Runnable local demo; replace MockBackend with HttpBackend for integration.

Security decisions and approvals come from Dawson's dawson_security package
(validator, policy, approval prompt, pre-execution release check). The folder
that contains the dawson_security package must be on the Python path, e.g.
PYTHONPATH=path/to/dawson_security.
"""
import argparse
import hashlib
import json
from pathlib import Path
from .core import *

from dawson_security.approval import ApprovalLedger, request_approval
from dawson_security.authorizer import HarnessContext, load_policy
from dawson_security.release import check_release, tool_request
from dawson_security.security import process_request

# Old --mode values map onto scenario IDs the security policy knows.
MODE_TO_SCENARIO = {'ALLOW': 'allowed', 'DENY': 'denied', 'REQUIRE_APPROVAL': 'approval_granted'}

class MockBackend:
    """Deterministic ACK shape for local testing ONLY; not SQLite persistence."""
    def __init__(self): self.submissions=[];self.previous_hash='0'*64
    def post_event(self,envelope):
        chain={'canonicalization_version':'py-json-v1','previous_hash':self.previous_hash,'submission':envelope}
        digest=hashlib.sha256(canonical_bytes(chain)).hexdigest()
        self.previous_hash=digest
        self.submissions.append(envelope)
        return {'accepted':True,'committed':True,'event_id':envelope['event_id'],
                'session_id':envelope['session_id'],'sequence_number':envelope['sequence_number'],
                'canonicalization_version':'py-json-v1','event_hash':digest,
                'received_at_utc':'2026-10-13T00:00:00.000Z'}

def run(workspace:Path,backend=None,decision_type='ALLOW',mode='SCRIPTED',scenario_id=None,
        proposed_request=None,approval_prompt=None):
    """approval_prompt: None asks the operator in the terminal; tests pass a function."""
    policy=load_policy()
    ledger=ApprovalLedger()
    fixture=FileFixture(workspace)
    fixture.reset()
    session=new_session(scope_id=policy.scope_id,policy_version=policy.policy_version,
                        actor_id='student_demo',agent_id='scripted_demo')
    scenario=scenario_id or MODE_TO_SCENARIO[decision_type]
    context=HarnessContext(session.session_id,session.action_id,session.actor_id,session.agent_id,scenario)
    recorder=Recorder(session,backend or MockBackend())
    gate=Gate(session)
    if proposed_request is None:
        proposed_request={'tool':'write_file','resource_id':'demo_file','arguments':{'content':fixture.expected_content}}

    recorder.submit('session_start','harness',{'scenario_id':scenario,'input_mode':mode,'fixture_version':'start-1'})
    security=process_request(proposed_request,context,policy)
    recorder.submit('action_request','harness' if mode=='SCRIPTED' else 'adapter',
                    security.action_request_payload,session.action_id)

    fp=None
    released=False
    tool=None
    if security.permission_decision_payload is not None:          # REJECTED requests get no decision
        decision=security.permission_decision_payload
        fp=decision['request_fingerprint']
        recorder.submit('permission_decision','security',decision,session.action_id)
        approval=None
        if decision['decision']=='REQUIRE_APPROVAL':
            kwargs={} if approval_prompt is None else {'prompt':approval_prompt,'show':lambda _:None}
            approval=request_approval(decision_payload=decision,trusted_request=security.trusted_request,
                                      ledger=ledger,approver_id=policy.approver_id,**kwargs)
            recorder.submit('human_approval','security',approval,session.action_id)   # contract shape, no action_id
        tool=tool_request(security.trusted_request)                   # the 3-field request the executor runs
        released=gate.release(tool,fp,decision,approval,recorder,
                              security_check=lambda req,d,a: check_release(req,context,policy,d,a,ledger).released)
    if released:
        result=fixture.execute(tool,gate)          # rechecks the fingerprint against the exact content it writes
        source='executor' if result['execution_status']!='NOT_RUN' else 'harness'   # contract: NOT_RUN is harness
    else:
        result={'execution_status':'NOT_RUN','reason_code':'NOT_RUN'}
        source='harness'
    recorder.submit('execution_result',source,{'request_fingerprint':fp,**result},session.action_id)

    # INTEGRATION: Mustafa must independently read target and supply observation/verification facts.
    # The local stand-in below is only for illustrating plumbing and is NOT an independent verifier.
    actual=fixture.target.read_text(encoding='utf-8')
    expected=fixture.expected_content if result['execution_status']=='SUCCEEDED' else fixture.initial_content
    matched=actual==expected
    code='EXPECTED_MATCH' if matched else 'EXPECTED_MISMATCH'
    observation={'method':'independent_file_read','scope_id':session.scope_id,'resource_id':'demo_file',
                 'observation_status':'AVAILABLE','expected_match':matched,'reason_code':code}
    verification={'verdict':'VERIFIED' if matched else 'FAILED','reason_code':code}
    obs,ver=recorder.observation_and_verification(observation,verification)
    recorder.submit('session_end','harness',{'run_status':'COMPLETE','reason_code':'ALL_EVIDENCE_RECORDED','last_action_id':session.action_id})
    return {'session_id':session.session_id,'action_id':session.action_id,'scenario_id':scenario,'request_fingerprint':fp,
            'expected_state_for_verifier':expected,'execution':result,'observation_event_id':obs['event_id'],
            'verification_event_id':ver['event_id'],'final_content':actual,'events':recorder.events}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workspace',default='runtime')
    parser.add_argument('--mode',choices=['ALLOW','DENY','REQUIRE_APPROVAL'],default='ALLOW',
                        help='shorthand for --scenario allowed / denied / approval_granted')
    parser.add_argument('--scenario',default=None,help='scenario_id from the security policy (overrides --mode)')
    parser.add_argument('--backend',default='mock',help='mock or http://127.0.0.1:8000')
    parser.add_argument('--reset-only',action='store_true')
    args=parser.parse_args()
    workspace=Path(args.workspace)
    if args.reset_only:
        FileFixture(workspace).reset();print('Reset:',workspace/'demo.txt');return
    backend=MockBackend() if args.backend=='mock' else HttpBackend(args.backend)
    result=run(workspace,backend,args.mode,scenario_id=args.scenario)
    print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
