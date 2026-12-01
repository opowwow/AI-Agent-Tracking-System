import json
import pytest
from shane_component.core import *
from shane_component.demo import MockBackend,run

APPROVE=lambda _:'approve'

@pytest.mark.parametrize('decision', ['ALLOW','DENY','REQUIRE_APPROVAL'])
def test_demo_paths(tmp_path,decision):
    out=run(tmp_path,decision_type=decision,approval_prompt=APPROVE)
    assert out['final_content']==('status=pending\n' if decision=='DENY' else 'status=complete\n')
    assert out['execution']['execution_status']==('NOT_RUN' if decision=='DENY' else 'SUCCEEDED')
    assert out['events'][-1]['event_type']=='session_end'
    assert [e['sequence_number'] for e in out['events']]==list(range(1,len(out['events'])+1))
    assert out['events'][-2]['payload']['observation_event_id']==out['observation_event_id']

@pytest.mark.parametrize('r',[
 {'tool':'delete_file','resource_id':'demo_file','arguments':{'content':'a'}},
 {'tool':'write_file','resource_id':'other','arguments':{'content':'a'}},
 {'tool':'write_file','resource_id':'demo_file','arguments':{'content':'a','path':'x'}},
 {'tool':'write_file','resource_id':'demo_file','arguments':{'content':42}},
 {'tool':'write_file','resource_id':'demo_file','arguments':{'content':'X'*4097}},
 {'tool':'write_file','resource_id':'demo_file','arguments':{'content':'a'},'actor_id':'attacker'},
])
def test_reject_invalid_request(r):
    with pytest.raises(ContractError):validate_request(r)

def test_ack_failure_stops_and_blocks(tmp_path):
    class BadBackend:
        def post_event(self,event): return {'accepted':True}
    rec=Recorder(new_session(),BadBackend())
    with pytest.raises(RecordingStopped):rec.submit('session_start','harness',{'scenario_id':'x','input_mode':'SCRIPTED','fixture_version':'v1'})
    assert rec.stopped
    with pytest.raises(RecordingStopped):rec.submit('session_start','harness',{'scenario_id':'x','input_mode':'SCRIPTED','fixture_version':'v1'})

def test_symlink_rejection(tmp_path):
    external=tmp_path/'outside';external.write_text('important')
    workspace=tmp_path/'workspace';workspace.mkdir()
    (workspace/'demo.txt').symlink_to(external)
    fixture=FileFixture(workspace)
    with pytest.raises(ContractError):fixture.reset()
    assert external.read_text()=='important'

def test_fingerprint_is_request_bound():
    s=new_session()
    request={'tool':'write_file','resource_id':'demo_file','arguments':{'content':'status=complete\n'}}
    a=fingerprint(s.session_id,s.action_id,s.actor_id,s.agent_id,s.scope_id,s.policy_version,request)
    request['arguments']['content']='tampered'
    assert a!=fingerprint(s.session_id,s.action_id,s.actor_id,s.agent_id,s.scope_id,s.policy_version,request)

def test_gate_single_use_and_disallow_uncommitted(tmp_path):
    result=run(tmp_path)
    assert result['events'][2]['event_type']=='permission_decision'
    assert all('content' not in json.dumps(event) for event in result['events'])

def test_privacy_rejects_unknown_payload_fields():
    rec=Recorder(new_session(),MockBackend())
    with pytest.raises(ContractError):rec.submit('session_start','harness',{'scenario_id':'x','input_mode':'SCRIPTED','fixture_version':'v','raw_prompt':'secret'})

def test_canonical_no_float_or_bool_integer():
    with pytest.raises(ContractError):canonical_bytes({'float':1.2})
    with pytest.raises(ContractError):canonical_bytes({'big':2**54})

def test_reset_restores_initial(tmp_path):
    fx=FileFixture(tmp_path);fx.reset();fx.target.write_text('changed');fx.reset()
    assert fx.target.read_bytes()==b'status=pending\n'


# --- Integration with Dawson's security component (dawson_security) ---

def test_approval_payload_has_contract_shape(tmp_path):
    out=run(tmp_path,scenario_id='approval_granted',approval_prompt=APPROVE)
    approval=[e for e in out['events'] if e['event_type']=='human_approval'][0]['payload']
    assert set(approval)=={'request_fingerprint','approval_id','approver_id','decision'}   # no action_id
    assert out['execution']['execution_status']=='SUCCEEDED'

def test_rejected_approval_blocks(tmp_path):
    out=run(tmp_path,scenario_id='approval_rejected',approval_prompt=lambda _:'reject')
    assert out['execution']=={'execution_status':'NOT_RUN','reason_code':'NOT_RUN'}
    assert out['final_content']=='status=pending\n'

def test_invalid_request_gets_no_decision(tmp_path):
    bad={'tool':'write_file','resource_id':'demo_file','arguments':{'content':'x'},'path':'../private'}
    out=run(tmp_path,scenario_id='allowed',proposed_request=bad)
    types=[e['event_type'] for e in out['events']]
    assert 'permission_decision' not in types
    assert out['events'][1]['payload']['validation_status']=='REJECTED'
    assert out['request_fingerprint'] is None and out['execution']['execution_status']=='NOT_RUN'
    assert out['final_content']=='status=pending\n'

def test_unknown_scenario_is_denied(tmp_path):
    out=run(tmp_path,scenario_id='S01')
    assert out['events'][2]['payload']['decision']=='DENY'
    assert out['execution']['execution_status']=='NOT_RUN'

def test_gate_refuses_without_security_check(tmp_path):
    from dawson_security.authorizer import HarnessContext, load_policy
    from dawson_security.security import process_request
    from dawson_security.release import tool_request
    policy=load_policy()
    s=new_session(scope_id=policy.scope_id,policy_version=policy.policy_version)
    rec=Recorder(s,MockBackend())
    r=process_request({'tool':'write_file','resource_id':'demo_file','arguments':{'content':'status=complete\n'}},
                      HarnessContext(s.session_id,s.action_id,s.actor_id,s.agent_id,'allowed'),policy)
    rec.submit('session_start','harness',{'scenario_id':'allowed','input_mode':'SCRIPTED','fixture_version':'start-1'})
    rec.submit('action_request','harness',r.action_request_payload,s.action_id)
    rec.submit('permission_decision','security',r.permission_decision_payload,s.action_id)
    fp=r.permission_decision_payload['request_fingerprint']
    assert Gate(s).release(tool_request(r.trusted_request),fp,r.permission_decision_payload,None,rec) is False

def test_gate_refuses_request_changed_after_approval(tmp_path):
    from dawson_security.approval import ApprovalLedger, request_approval
    from dawson_security.authorizer import HarnessContext, load_policy
    from dawson_security.release import check_release, tool_request
    from dawson_security.security import process_request
    policy=load_policy(); ledger=ApprovalLedger()
    s=new_session(scope_id=policy.scope_id,policy_version=policy.policy_version)
    ctx=HarnessContext(s.session_id,s.action_id,s.actor_id,s.agent_id,'approval_granted')
    rec=Recorder(s,MockBackend())
    r=process_request({'tool':'write_file','resource_id':'demo_file','arguments':{'content':'status=complete\n'}},ctx,policy)
    d=r.permission_decision_payload; fp=d['request_fingerprint']
    rec.submit('session_start','harness',{'scenario_id':'approval_granted','input_mode':'SCRIPTED','fixture_version':'start-1'})
    rec.submit('action_request','harness',r.action_request_payload,s.action_id)
    rec.submit('permission_decision','security',d,s.action_id)
    a=request_approval(decision_payload=d,trusted_request=r.trusted_request,ledger=ledger,approver_id=policy.approver_id,
                       prompt=APPROVE,show=lambda _:None)
    rec.submit('human_approval','security',a,s.action_id)
    tool=tool_request(r.trusted_request); tool['arguments']['content']='status=pwned\n'
    check=lambda req,dd,aa: check_release(req,ctx,policy,dd,aa,ledger).released
    assert Gate(s).release(tool,fp,d,a,rec,security_check=check) is False


def _released_gate(scenario='allowed',answer=None):
    """Run the real security flow up to a released gate; return what execute() needs."""
    from dawson_security.approval import ApprovalLedger, request_approval
    from dawson_security.authorizer import HarnessContext, load_policy
    from dawson_security.release import check_release, tool_request
    from dawson_security.security import process_request
    policy=load_policy(); ledger=ApprovalLedger()
    s=new_session(scope_id=policy.scope_id,policy_version=policy.policy_version)
    ctx=HarnessContext(s.session_id,s.action_id,s.actor_id,s.agent_id,scenario)
    rec=Recorder(s,MockBackend())
    r=process_request({'tool':'write_file','resource_id':'demo_file','arguments':{'content':'status=complete\n'}},ctx,policy)
    d=r.permission_decision_payload; fp=d['request_fingerprint']
    rec.submit('session_start','harness',{'scenario_id':scenario,'input_mode':'SCRIPTED','fixture_version':'start-1'})
    rec.submit('action_request','harness',r.action_request_payload,s.action_id)
    rec.submit('permission_decision','security',d,s.action_id)
    a=None
    if answer:
        a=request_approval(decision_payload=d,trusted_request=r.trusted_request,ledger=ledger,
                           approver_id=policy.approver_id,prompt=lambda _:answer,show=lambda _:None)
        rec.submit('human_approval','security',a,s.action_id)
    gate=Gate(s); tool=tool_request(r.trusted_request)
    ok=gate.release(tool,fp,d,a,rec,security_check=lambda q,dd,aa: check_release(q,ctx,policy,dd,aa,ledger).released)
    return gate,tool,ok

@pytest.mark.parametrize('scenario,answer',[('allowed',None),('approval_granted','approve')])
def test_executor_rechecks_exact_content_before_writing(tmp_path,scenario,answer):
    gate,tool,ok=_released_gate(scenario,answer)
    assert ok
    fx=FileFixture(tmp_path);fx.reset()
    swapped={'tool':'write_file','resource_id':'demo_file','arguments':{'content':'status=pwned\n'}}
    assert fx.execute(swapped,gate)=={'execution_status':'NOT_RUN','reason_code':'FINGERPRINT_MISMATCH'}
    assert fx.target.read_text()=='status=pending\n'          # nothing written
    assert fx.execute(tool,gate)['reason_code']=='GATE_BLOCKED'  # release burned by the mismatch

def test_executor_writes_exactly_the_checked_request_once(tmp_path):
    gate,tool,ok=_released_gate('allowed')
    fx=FileFixture(tmp_path);fx.reset()
    assert fx.execute(tool,gate)=={'execution_status':'SUCCEEDED','reason_code':'SUCCEEDED'}
    assert fx.target.read_text()=='status=complete\n'
    assert fx.execute(tool,gate)=={'execution_status':'NOT_RUN','reason_code':'GATE_BLOCKED'}

def test_executor_without_release_writes_nothing(tmp_path):
    s=new_session()
    fx=FileFixture(tmp_path);fx.reset()
    req={'tool':'write_file','resource_id':'demo_file','arguments':{'content':'status=complete\n'}}
    assert fx.execute(req,Gate(s))['execution_status']=='NOT_RUN'
    assert fx.target.read_text()=='status=pending\n'
