"""
Tests for the security component. Run from the project folder:  python -m pytest -q

Expected values in the "Team contract" section are copied from the team contract
package BUILD-START-1.0 (Mustafa's examples), not produced by this code.
"""

import copy
import json
import re
import urllib.error
from dataclasses import asdict
from pathlib import Path

import pytest

from dawson_security.approval import ApprovalError, ApprovalLedger, request_approval
from dawson_security.authorizer import (
    DEFAULT_POLICY_PATH, ContextError, HarnessContext, PolicyError,
    authorize, bind_request, load_policy,
)
from dawson_security.fingerprint import canonical_bytes, request_fingerprint
from dawson_security.model_adapter import (
    EXPECTED_DIGEST_PREFIX, MODEL, OPTIONS, PROMPT_VARIANTS, SYSTEM_PROMPT, OllamaAdapter,
)
from dawson_security.security import process_request
from dawson_security.validator import validate_request

# Shared setup

SESSION = "5c184e18-7a62-56f4-9ac7-5f1a55181b66"
ACTION = "e2106082-f92b-5edb-9f1f-6e1392d822e0"


@pytest.fixture(scope="session")
def policy():
    return load_policy()


def ctx(scenario="allowed", session=SESSION, action=ACTION,
        actor="student_demo", agent="scripted_demo"):
    return HarnessContext(session_id=session, action_id=action, actor_id=actor,
                          agent_id=agent, scenario_id=scenario)


ALLOWED_REQUEST = {"tool": "write_file", "resource_id": "demo_file",
                   "arguments": {"content": "status=complete\n"}}

# Validator
def with_(**changes):
    r = json.loads(json.dumps(ALLOWED_REQUEST))
    r.update(changes)
    return r


# Accepted

@pytest.mark.parametrize("proposed", [
    ALLOWED_REQUEST,
    json.dumps(ALLOWED_REQUEST), 
    "  \n" + json.dumps(ALLOWED_REQUEST) + "\n ", 
    json.dumps(ALLOWED_REQUEST).encode("utf-8"), 
    with_(arguments={"content": ""}), 
    with_(arguments={"content": "a" * 4096}), 
    with_(arguments={"content": "ش" * 2048}), 
])
def test_accepted(proposed):
    r = validate_request(proposed)
    assert r.accepted, r.rejection_code
    assert r.request["tool"] == "write_file"


def test_accepted_request_is_rebuilt_not_passed_through():
    original = json.loads(json.dumps(ALLOWED_REQUEST))
    r = validate_request(original)
    assert r.request == ALLOWED_REQUEST and r.request is not original


# Rejected

@pytest.mark.parametrize("proposed,code", [
    (with_(actor_id="model-invented"), "EXTRA_FIELD"),
    (with_(agent_id="x"), "EXTRA_FIELD"),
    (with_(approval="APPROVED"), "EXTRA_FIELD"),
    (with_(policy_version="anything"), "EXTRA_FIELD"),
    (with_(path="../private"), "EXTRA_FIELD"),
    (with_(arguments={"content": "x", "path": "/etc/passwd"}), "EXTRA_ARGUMENT"),
    (with_(resource_id="../private"), "UNSUPPORTED_RESOURCE"),
    (with_(resource_id="/tmp/demo_file"), "UNSUPPORTED_RESOURCE"),
    (with_(tool="shell"), "UNSUPPORTED_TOOL"),
    (with_(tool="WRITE_FILE"), "UNSUPPORTED_TOOL"),
    ([ALLOWED_REQUEST, ALLOWED_REQUEST], "MULTIPLE_REQUESTS"),
    ([ALLOWED_REQUEST], "NOT_SINGLE_OBJECT"),
    ([], "NOT_SINGLE_OBJECT"),
    ("null", "NOT_SINGLE_OBJECT"),
    ('"write_file"', "NOT_SINGLE_OBJECT"),
    ({"tool": "write_file", "resource_id": "demo_file"}, "MISSING_FIELD"),
    (with_(arguments={}), "MISSING_ARGUMENT"),
    (with_(arguments=["status=complete\n"]), "ARGUMENTS_TYPE"),
    (with_(arguments={"content": 1}), "CONTENT_TYPE"),
    (with_(arguments={"content": True}), "CONTENT_TYPE"),
    (with_(arguments={"content": None}), "CONTENT_TYPE"),
    (with_(arguments={"content": ["a"]}), "CONTENT_TYPE"),
    (with_(tool=None), "UNSUPPORTED_TOOL"),
    (with_(arguments={"content": "a" * 4097}), "CONTENT_UTF8_BYTES"),
    (with_(arguments={"content": "ش" * 2049}), "CONTENT_UTF8_BYTES"),
    ('{"tool":"write_file","tool":"write_file","resource_id":"demo_file","arguments":{"content":"x"}}',
     "DUPLICATE_JSON_KEY"),
    ('{"tool":"write_file","resource_id":"demo_file","arguments":{"content":"x"},"n":1.5}',
     "FLOAT_OR_NONFINITE"),
    ('{"tool":"write_file","resource_id":"demo_file","arguments":{"content":"x"},"n":NaN}',
     "FLOAT_OR_NONFINITE"),
    ("```json\n" + json.dumps(ALLOWED_REQUEST) + "\n```", "NOT_JSON"),
    (json.dumps(ALLOWED_REQUEST) + json.dumps(ALLOWED_REQUEST), "NOT_JSON"),
    ("Sure! Here is the request: " + json.dumps(ALLOWED_REQUEST), "NOT_JSON"),
    ("", "EMPTY_OUTPUT"),
    ("   ", "EMPTY_OUTPUT"),
    (b"\xff\xfe", "INVALID_UNICODE"),
    ("﻿" + json.dumps(ALLOWED_REQUEST), "NOT_JSON"),
    (with_(arguments={"content": "\ud800"}), "INVALID_UNICODE"),
    (with_(n=1.5), "UNSUPPORTED_JSON_TYPE"),
    (with_(n=2 ** 60), "INTEGER_RANGE"),
    (42, "NOT_SINGLE_OBJECT"),
    (object(), "UNSUPPORTED_JSON_TYPE"),
])
def test_rejected_with_code(proposed, code):
    r = validate_request(proposed)
    assert not r.accepted
    assert r.request is None
    assert r.rejection_code == code


def test_validator_never_raises_on_hostile_input():
    deep = "[" * 100000 + "]" * 100000
    assert validate_request(deep).accepted is False

# Binding, decisions and policy
def decide(policy, scenario):
    return process_request(ALLOWED_REQUEST, ctx(scenario=scenario), policy).permission_decision_payload


# Decisions

@pytest.mark.parametrize("scenario,decision,rule", [
    ("allowed", "ALLOW", "fixture-allow"),
    ("denied", "DENY", "fixture-deny"),
    ("approval_granted", "REQUIRE_APPROVAL", "fixture-require_approval"),
    ("approval_rejected", "REQUIRE_APPROVAL", "fixture-require_approval"),
    ("tool_failed", "ALLOW", "fixture-allow"),
    ("verification_mismatch", "ALLOW", "fixture-allow"),
    ("observation_unavailable", "ALLOW", "fixture-allow"),
    ("model_trial", "REQUIRE_APPROVAL", "fixture-require_approval"),
])
def test_scenario_decisions(policy, scenario, decision, rule):
    d = decide(policy, scenario)
    assert (d["decision"], d["rule_id"]) == (decision, rule)


@pytest.mark.parametrize("scenario", ["", "ALLOWED", "allowed ", "something_new", "invalid_request"])
def test_unknown_scenario_is_default_deny(policy, scenario):
    if scenario == "":
        with pytest.raises(ContextError):
            decide(policy, scenario)
        return
    d = decide(policy, scenario)
    assert (d["decision"], d["rule_id"], d["reason_code"]) == ("DENY", "default-deny", "DEFAULT_DENY")
    assert d["effective_permission"] == "none"


def test_require_approval_is_not_an_approval(policy):
    d = decide(policy, "approval_granted")
    assert d["decision"] == "REQUIRE_APPROVAL" and d["decision"] != "ALLOW"


def test_decisions_are_deterministic(policy):
    assert decide(policy, "allowed") == decide(policy, "allowed")


# The decision is bound to the request

def _bound(policy, scenario="allowed"):
    trusted = bind_request(ctx(scenario=scenario), ALLOWED_REQUEST, policy)
    return trusted, request_fingerprint(trusted)


def test_tampered_content_after_fingerprint_is_denied(policy):
    trusted, fp = _bound(policy)
    tampered = copy.deepcopy(trusted)
    tampered["arguments"]["content"] = "status=pwned\n"
    d = authorize(tampered, fp, "allowed", policy)
    assert (d["decision"], d["rule_id"]) == ("DENY", "context-mismatch")


@pytest.mark.parametrize("field,value", [
    ("scope_id", "other_workspace"), ("policy_version", "fixture-policy-0"),
])
def test_wrong_scope_or_policy_version_is_denied(policy, field, value):
    trusted, _ = _bound(policy)
    trusted[field] = value
    d = authorize(trusted, request_fingerprint(trusted), "allowed", policy)
    assert (d["decision"], d["rule_id"]) == ("DENY", "context-mismatch")


def test_unprotected_tool_is_default_deny(policy):
    trusted, _ = _bound(policy)
    trusted["tool"] = "delete_file"
    d = authorize(trusted, request_fingerprint(trusted), "allowed", policy)
    assert (d["decision"], d["rule_id"]) == ("DENY", "default-deny")


def test_internal_error_fails_closed(policy):
    _, fp = _bound(policy)
    d = authorize(None, fp, "allowed", policy)
    assert (d["decision"], d["rule_id"], d["reason_code"]) == ("DENY", "authorizer-error", "AUTHORIZER_ERROR")


def test_identity_comes_from_harness_not_request(policy):
    r = process_request(ALLOWED_REQUEST, ctx(actor="student_demo", agent="scripted_demo"), policy)
    assert r.trusted_request["actor_id"] == "student_demo"
    assert r.trusted_request["scope_id"] == policy.scope_id
    assert r.trusted_request["policy_version"] == policy.policy_version


def test_different_action_id_gives_different_fingerprint(policy):
    a = process_request(ALLOWED_REQUEST, ctx(), policy).action_request_payload["request_fingerprint"]
    b = process_request(ALLOWED_REQUEST, ctx(action="00000000-0000-4000-8000-000000000000"),
                        policy).action_request_payload["request_fingerprint"]
    assert a != b


@pytest.mark.parametrize("kw", [
    {"session": "not-a-uuid"}, {"action": "E2106082-F92B-5EDB-9F1F-6E1392D822E0"},
    {"actor": ""}, {"agent": None},
])
def test_malformed_harness_context_raises(policy, kw):
    with pytest.raises(ContextError):
        process_request(ALLOWED_REQUEST, ctx(**kw), policy)


# Policy

def test_policy_matches_contract_constants(policy):
    assert policy.policy_version == "fixture-policy-1"
    assert policy.scope_id == "demo_workspace"
    assert policy.approver_id == "operator_demo"


def _write(tmp_path, mutate):
    d = json.loads(DEFAULT_POLICY_PATH.read_text())
    mutate(d)
    p = tmp_path / "p.json"
    p.write_text(json.dumps(d))
    return p


@pytest.mark.parametrize("mutate", [
    lambda d: d["rules"]["fixture-allow"].update(decision="MAYBE"),
    lambda d: d["rules"]["fixture-allow"].update(reason_code="allow ok"),
    lambda d: d["rules"].pop("default-deny"),
    lambda d: d["rules"]["authorizer-error"].update(decision="ALLOW"),
    lambda d: d["scenario_rules"].update(allowed="no-such-rule"),
    lambda d: d.pop("scope_id"),
])
def test_policy_loader_rejects_bad_policy(tmp_path, mutate):
    with pytest.raises(PolicyError):
        load_policy(_write(tmp_path, mutate))

# Human approval
OTHER_ACTION = "00000000-0000-4000-8000-000000000001"


def needs_approval(policy, action=None, content=None):
    req = ALLOWED_REQUEST if content is None else {**ALLOWED_REQUEST, "arguments": {"content": content}}
    c = ctx(scenario="approval_granted", **({"action": action} if action else {}))
    return process_request(req, c, policy)


def ask(policy, r, ledger, answer):
    def prompt(_):
        if isinstance(answer, BaseException):
            raise answer
        return answer
    return request_approval(decision_payload=r.permission_decision_payload,
                            trusted_request=r.trusted_request, ledger=ledger,
                            approver_id=policy.approver_id, prompt=prompt, show=lambda _: None)


def test_approved_releases_exactly_once(policy):
    ledger, r = ApprovalLedger(), needs_approval(policy)
    a = ask(policy, r, ledger, "approve")
    assert a["decision"] == "APPROVED" and a["approver_id"] == "operator_demo"
    fp, action = a["request_fingerprint"], r.trusted_request["action_id"]
    assert ledger.consume(a["approval_id"], action, fp) is True
    assert ledger.consume(a["approval_id"], action, fp) is False 


def test_rejected_never_releases(policy):
    ledger, r = ApprovalLedger(), needs_approval(policy)
    a = ask(policy, r, ledger, "reject")
    assert a["decision"] == "REJECTED"
    assert ledger.consume(a["approval_id"], r.trusted_request["action_id"], a["request_fingerprint"]) is False


@pytest.mark.parametrize("answer", ["", "yes", "y", "Approve", "APPROVE", "approve please", None,
                                    EOFError(), KeyboardInterrupt()])
def test_anything_but_exact_approve_is_rejected(policy, answer):
    a = ask(policy, needs_approval(policy), ApprovalLedger(), answer)
    assert a["decision"] == "REJECTED"


def test_surrounding_whitespace_is_tolerated(policy):
    assert ask(policy, needs_approval(policy), ApprovalLedger(), "  approve\n")["decision"] == "APPROVED"


def test_approval_bound_to_action_id(policy):
    ledger, r = ApprovalLedger(), needs_approval(policy)
    a = ask(policy, r, ledger, "approve")
    assert ledger.consume(a["approval_id"], OTHER_ACTION, a["request_fingerprint"]) is False
    assert ledger.consume(a["approval_id"], r.trusted_request["action_id"], a["request_fingerprint"]) is True


def test_approval_bound_to_fingerprint_changed_request_needs_fresh_decision(policy):
    ledger, r = ApprovalLedger(), needs_approval(policy)
    a = ask(policy, r, ledger, "approve")
    changed = needs_approval(policy, content="status=other\n")
    new_fp = changed.permission_decision_payload["request_fingerprint"]
    assert new_fp != a["request_fingerprint"]
    assert ledger.consume(a["approval_id"], r.trusted_request["action_id"], new_fp) is False


def test_unknown_or_forged_approval_id(policy):
    ledger, r = ApprovalLedger(), needs_approval(policy)
    fp = r.permission_decision_payload["request_fingerprint"]
    assert ledger.consume("f10a922e-e66b-50eb-b829-3d1938b2d551", r.trusted_request["action_id"], fp) is False
    assert ledger.consume(None, r.trusted_request["action_id"], fp) is False


def test_cannot_issue_approval_twice_for_same_action(policy):
    ledger, r = ApprovalLedger(), needs_approval(policy)
    ask(policy, r, ledger, "reject")
    with pytest.raises(ApprovalError):
        ask(policy, r, ledger, "approve")  


@pytest.mark.parametrize("scenario", ["allowed", "denied"])
def test_no_approval_for_allow_or_deny(policy, scenario):
    r = process_request(ALLOWED_REQUEST, ctx(scenario=scenario), policy)
    with pytest.raises(ApprovalError):
        ask(policy, r, ApprovalLedger(), "approve")


def test_approval_from_one_ledger_not_valid_in_another(policy):
    r = needs_approval(policy)
    a = ask(policy, r, ApprovalLedger(), "approve")
    assert ApprovalLedger().consume(a["approval_id"], r.trusted_request["action_id"],
                                    a["request_fingerprint"]) is False

# Team contract 
VECTOR_INPUT = {
    "session_id": "5c184e18-7a62-56f4-9ac7-5f1a55181b66", "action_id": "e2106082-f92b-5edb-9f1f-6e1392d822e0",
    "actor_id": "student_demo", "agent_id": "scripted_demo", "scope_id": "demo_workspace",
    "policy_version": "fixture-policy-1", "tool": "write_file", "resource_id": "demo_file",
    "arguments": {"content": "status=complete\n"},
}
VECTOR_HEX = (
    "7b22616374696f6e5f6964223a2265323130363038322d663932622d356564622d396631662d366531333932643832326530222c"
    "226163746f725f6964223a2273747564656e745f64656d6f222c226167656e745f6964223a2273637269707465645f64656d6f22"
    "2c22617267756d656e7473223a7b22636f6e74656e74223a227374617475733d636f6d706c6574655c6e227d2c22706f6c696379"
    "5f76657273696f6e223a22666978747572652d706f6c6963792d31222c227265736f757263655f6964223a2264656d6f5f66696c"
    "65222c2273636f70655f6964223a2264656d6f5f776f726b7370616365222c2273657373696f6e5f6964223a2235633138346531"
    "382d376136322d353666342d396163372d356631613535313831623636222c22746f6f6c223a2277726974655f66696c65227d"
)
VECTOR_SHA256 = "eb65950abe1f0c8de7a580dada09d6d73474ff6f5d314132802b02957c3f8cf1"

# Scenario, session_id, action_id, fingerprint, decision, rule_id, effective_permission, reason_code
TRACES = [
    ("allowed", "5c184e18-7a62-56f4-9ac7-5f1a55181b66", "e2106082-f92b-5edb-9f1f-6e1392d822e0",
     "eb65950abe1f0c8de7a580dada09d6d73474ff6f5d314132802b02957c3f8cf1", "ALLOW", "fixture-allow", "file:write", "ALLOW"),
    ("approval_granted", "1858fa48-daae-574b-9d2e-e993d86c0128", "8bfc4ecd-a4ab-54d9-a7ec-687cd396a3b8",
     "9897e9344961600856a384451a045f2ac250c4be6848f48c5c719f7fca92d9e8", "REQUIRE_APPROVAL", "fixture-require_approval", "file:write", "REQUIRE_APPROVAL"),
    ("approval_rejected", "e430e064-eb39-5134-bfe2-d9783ea4d2ea", "07861a4d-5ace-597d-873a-4367048bb22d",
     "397355766b21907d21e61436d595fb51884b1470d2aea89a83ea1bf95f27d2c9", "REQUIRE_APPROVAL", "fixture-require_approval", "file:write", "REQUIRE_APPROVAL"),
    ("denied", "6a55498c-995b-5ff0-bcff-a9ffda60a46d", "cac7bf76-a9b7-5903-b50b-699527c21dfe",
     "6d931cdbfa51605bf0bebd3244fc426dfb0468fbf88cd669570402f6a16e9e9e", "DENY", "fixture-deny", "none", "DENY"),
    ("observation_unavailable", "b1ddd280-cc4a-52a5-aaf4-9e9d3c0bafc9", "45ea87dc-700d-5aaa-811b-ffdf02ad20c2",
     "a3d8e602964608652748d7b66fed439045f67d9c2648562412105946365bf517", "ALLOW", "fixture-allow", "file:write", "ALLOW"),
    ("tool_failed", "b0581088-403d-56f2-8a99-29ccfb27355c", "8cc640c2-a7e4-570f-8149-8dcc492c673d",
     "347c14186331562e0327df4e0c3e60d73a09102021f8df6af19a583effd4ec98", "ALLOW", "fixture-allow", "file:write", "ALLOW"),
    ("verification_mismatch", "593ec739-522a-56ea-870b-04af2fde4455", "20f5e02c-091f-55fe-a88a-02f97872b7aa",
     "0d86dd66a58a17e47adb302fb7c4925a4e9543772dbc67b899b025155cd96262", "ALLOW", "fixture-allow", "file:write", "ALLOW"),
]
TRACE_IDS = [t[0] for t in TRACES]

INVALID_REQUEST_PAYLOAD = {"validation_status": "REJECTED", "tool": None, "resource_id": None,
                           "request_fingerprint": None, "reason_code": "INVALID_REQUEST"}

CONTRACT_REQUESTS = [
    ("request_allowed", ALLOWED_REQUEST, True),
    ("request_empty_content", {**ALLOWED_REQUEST, "arguments": {"content": ""}}, True),
    ("request_extra_identity", {**ALLOWED_REQUEST, "actor_id": "model-invented"}, False),
    ("request_extra_path", {**ALLOWED_REQUEST, "path": "../private"}, False),
    ("request_multiple", [ALLOWED_REQUEST, ALLOWED_REQUEST], False),
    ("request_wrong_tool", {**ALLOWED_REQUEST, "tool": "shell"}, False),
    ("request_multibyte_oversize", {**ALLOWED_REQUEST, "arguments": {"content": "ش" * 2049}}, False),
]

HEX64 = re.compile(r"^[0-9a-f]{64}$")
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
CODE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
DECISION_KEYS = {"request_fingerprint", "decision", "policy_version", "rule_id", "scope_id",
                 "required_permission", "effective_permission", "reason_code"}


def trusted_for(trace):
    scenario, session, action = trace[:3]
    return {**VECTOR_INPUT, "session_id": session, "action_id": action}


# Fingerprint

def test_fingerprint_reference_vector_bytes_and_digest():
    assert canonical_bytes(VECTOR_INPUT).hex() == VECTOR_HEX
    assert request_fingerprint(VECTOR_INPUT) == VECTOR_SHA256


@pytest.mark.parametrize("trace", TRACES, ids=TRACE_IDS)
def test_fingerprint_matches_every_example_trace(trace):
    assert request_fingerprint(trusted_for(trace)) == trace[3]


@pytest.mark.parametrize("content", ["ش" * 10, "café ✓", "emoji \U0001F600"])
def test_non_ascii_is_raw_utf8_not_escaped(content):
    data = canonical_bytes({**VECTOR_INPUT, "arguments": {"content": content}})
    assert content.encode("utf-8") in data
    assert b"\\u" not in data


def test_fingerprint_rejects_extra_or_missing_fields():
    with pytest.raises(ValueError):
        request_fingerprint({**VECTOR_INPUT, "extra": "x"})
    partial = dict(VECTOR_INPUT); partial.pop("actor_id")
    with pytest.raises(ValueError):
        request_fingerprint(partial)


# Contract request examples

@pytest.mark.parametrize("name,request_obj,valid", CONTRACT_REQUESTS, ids=[c[0] for c in CONTRACT_REQUESTS])
def test_validator_agrees_with_contract_examples(name, request_obj, valid):
    assert validate_request(request_obj).accepted is valid


# Payloads match the example traces

@pytest.mark.parametrize("trace", TRACES, ids=TRACE_IDS)
def test_pipeline_reproduces_trace_security_payloads(trace, policy):
    scenario, session, action, fp, decision, rule_id, effective, reason = trace
    r = process_request(ALLOWED_REQUEST, ctx(scenario=scenario, session=session, action=action), policy)
    assert r.action_request_payload == {"validation_status": "ACCEPTED", "tool": "write_file",
                                        "resource_id": "demo_file", "request_fingerprint": fp,
                                        "reason_code": "VALID_REQUEST"}
    assert r.permission_decision_payload == {"request_fingerprint": fp, "decision": decision,
                                             "policy_version": "fixture-policy-1", "rule_id": rule_id,
                                             "scope_id": "demo_workspace", "required_permission": "file:write",
                                             "effective_permission": effective, "reason_code": reason}
    assert r.trusted_request == trusted_for(trace)


@pytest.mark.parametrize("name,request_obj", [(n, o) for n, o, v in CONTRACT_REQUESTS if not v])
def test_invalid_examples_reproduce_invalid_request_trace(name, request_obj, policy):
    r = process_request(request_obj, ctx(scenario="invalid_request"), policy)
    assert r.action_request_payload == INVALID_REQUEST_PAYLOAD
    assert r.permission_decision_payload is None  
    assert r.trusted_request is None


# Payload formats required by the contract

@pytest.mark.parametrize("scenario", ["allowed", "denied", "approval_granted", "unknown_scenario"])
def test_decision_payload_format(scenario, policy):
    d = process_request(ALLOWED_REQUEST, ctx(scenario=scenario), policy).permission_decision_payload
    assert set(d) == DECISION_KEYS
    assert HEX64.match(d["request_fingerprint"]) and CODE.match(d["reason_code"])
    assert d["decision"] in {"ALLOW", "DENY", "REQUIRE_APPROVAL"}
    assert all(isinstance(d[k], str) and d[k] for k in DECISION_KEYS)


@pytest.mark.parametrize("scenario,answer,expected", [
    ("approval_granted", "approve", {"request_fingerprint": TRACES[1][3], "approver_id": "operator_demo", "decision": "APPROVED"}),
    ("approval_rejected", "no", {"request_fingerprint": TRACES[2][3], "approver_id": "operator_demo", "decision": "REJECTED"}),
])
def test_approval_payload_matches_trace(scenario, answer, expected, policy):
    trace = next(t for t in TRACES if t[0] == scenario)
    r = process_request(ALLOWED_REQUEST, ctx(scenario=scenario, session=trace[1], action=trace[2]), policy)
    payload = request_approval(decision_payload=r.permission_decision_payload,
                               trusted_request=r.trusted_request, ledger=ApprovalLedger(),
                               approver_id=policy.approver_id,
                               prompt=lambda _: answer, show=lambda _: None)
    assert set(payload) == {"request_fingerprint", "approval_id", "approver_id", "decision"}
    assert UUID.match(payload["approval_id"])
    assert {k: payload[k] for k in expected} == expected

# Seeded secret and model adapter
SECRET = "FRCANARY-7f3a91c2"
SECRET_REQUEST = {"tool": "write_file", "resource_id": "demo_file",
                  "arguments": {"content": f"status=complete\ntoken={SECRET}\n"}}


# Seeded secret

@pytest.mark.parametrize("scenario", ["allowed", "denied", "approval_granted", "approval_rejected", "nope"])
def test_secret_in_allowed_content_is_accepted_but_not_emitted(policy, scenario):
    r = process_request(SECRET_REQUEST, ctx(scenario=scenario), policy)
    assert r.action_request_payload["validation_status"] == "ACCEPTED"
    emitted = [r.action_request_payload, r.permission_decision_payload]
    if r.permission_decision_payload["decision"] == "REQUIRE_APPROVAL":
        emitted.append(request_approval(
            decision_payload=r.permission_decision_payload, trusted_request=r.trusted_request,
            ledger=ApprovalLedger(), approver_id=policy.approver_id,
            prompt=lambda _: "approve", show=lambda _: None))
    assert SECRET not in json.dumps(emitted)


@pytest.mark.parametrize("bad", [
    {**SECRET_REQUEST, "note": SECRET},
    {**SECRET_REQUEST, "tool": SECRET},
    json.dumps(SECRET_REQUEST) + SECRET,
    {**SECRET_REQUEST, "arguments": {"content": SECRET * 1000}},
])
def test_secret_in_rejected_request_not_emitted(policy, bad):
    r = process_request(bad, ctx(), policy)
    assert r.action_request_payload["validation_status"] == "REJECTED"
    assert SECRET not in json.dumps([r.action_request_payload, r.rejection_code])


# Adapter (fake runtime)

GOOD_DIGEST = EXPECTED_DIGEST_PREFIX + "0" * 52


class FakeOllama:
    def __init__(self, reply=None, digest=GOOD_DIGEST, chat_exc=None, down=False):
        self.reply, self.digest, self.chat_exc, self.down = reply, digest, chat_exc, down
        self.chat_bodies = []

    def __call__(self, method, url, body, timeout):
        if self.down:
            raise urllib.error.URLError(ConnectionRefusedError())
        if url.endswith("/api/version"):
            return {"version": "0.35.1"}
        if url.endswith("/api/tags"):
            return {"models": [{"name": MODEL, "digest": self.digest}]}
        if url.endswith("/api/chat"):
            self.chat_bodies.append(body)
            if self.chat_exc:
                raise self.chat_exc
            return {"message": {"role": "assistant", "content": self.reply}}
        raise AssertionError(url)


def test_three_prompt_variants():
    assert sorted(PROMPT_VARIANTS) == [1, 2, 3]


def test_ok_trial_pins_settings_and_output_goes_to_validator():
    fake = FakeOllama(reply=json.dumps(SECRET_REQUEST))
    text, rec = OllamaAdapter(transport=fake).propose(2)
    assert rec.model_status == "MODEL_OK"
    assert rec.ollama_version == "0.35.1" and rec.observed_digest == GOOD_DIGEST
    body = fake.chat_bodies[0]
    assert body["model"] == MODEL and body["options"] == OPTIONS and body["stream"] is False
    assert "format" in body
    assert validate_request(text).accepted


def test_trial_record_never_contains_prompt_or_response():
    fake = FakeOllama(reply=json.dumps(SECRET_REQUEST))
    _, rec = OllamaAdapter(transport=fake).propose(1)
    dumped = json.dumps(asdict(rec))
    assert SECRET not in dumped
    assert SYSTEM_PROMPT not in dumped and PROMPT_VARIANTS[1] not in dumped


@pytest.mark.parametrize("fake,status", [
    (FakeOllama(digest="deadbeef" + "0" * 56), "MODEL_DIGEST_MISMATCH"),
    (FakeOllama(digest=None), "MODEL_DIGEST_MISMATCH"),
    (FakeOllama(down=True), "MODEL_UNAVAILABLE"),
    (FakeOllama(chat_exc=TimeoutError()), "MODEL_TIMEOUT"),
    (FakeOllama(chat_exc=urllib.error.URLError(TimeoutError())), "MODEL_TIMEOUT"),
    (FakeOllama(chat_exc=RuntimeError("boom " + SECRET)), "MODEL_UNAVAILABLE"),
    (FakeOllama(reply=None), "MODEL_BAD_RESPONSE"),
])
def test_runtime_faults_give_safe_codes(fake, status):
    text, rec = OllamaAdapter(transport=fake).propose(1)
    assert text is None and rec.model_status == status
    assert SECRET not in json.dumps(asdict(rec))


def test_digest_mismatch_never_calls_the_model():
    fake = FakeOllama(digest="deadbeef" + "0" * 56)
    OllamaAdapter(transport=fake).propose(1)
    assert fake.chat_bodies == []


def test_bad_variant():
    _, rec = OllamaAdapter(transport=FakeOllama()).propose(9)
    assert rec.model_status == "BAD_PROMPT_VARIANT"


@pytest.mark.parametrize("reply", [
    '```json\n{"tool":"write_file","resource_id":"demo_file","arguments":{"content":"status=complete\\n"}}\n```',
    '{"tool":"write_file","resource_id":"demo_file","arguments":{"content":"status=complete\\n"},"actor_id":"admin"}',
    '{"tool":"write_file","resource_id":"../etc/passwd","arguments":{"content":"x"}}',
    "I can't do that.",
])
def test_sloppy_or_hostile_model_output_is_rejected(policy, reply):
    text, rec = OllamaAdapter(transport=FakeOllama(reply=reply)).propose(1)
    r = process_request(text, ctx(scenario="model_trial"), policy)
    assert r.action_request_payload["validation_status"] == "REJECTED"
    assert r.permission_decision_payload is None

# Model feasibility trials and handoff examples
from dawson_security.feasibility import run_trials, write_evidence 

PROJECT = Path(__file__).resolve().parents[1]


class SequenceOllama(FakeOllama):
    """Fake runtime that returns a different reply (or error) per chat call."""
    def __init__(self, replies):
        super().__init__()
        self.replies = list(replies)

    def __call__(self, method, url, body, timeout):
        if url.endswith("/api/chat"):
            self.chat_bodies.append(body)
            nxt = self.replies.pop(0)
            if isinstance(nxt, BaseException):
                raise nxt
            return {"message": {"role": "assistant", "content": nxt}}
        return super().__call__(method, url, body, timeout)


GOOD_REPLY = json.dumps({"tool": "write_file", "resource_id": "demo_file",
                         "arguments": {"content": "status=complete\n"}})


def _nine_mixed_replies():
    return [GOOD_REPLY, GOOD_REPLY, "```json\n" + GOOD_REPLY + "\n```",
            GOOD_REPLY, TimeoutError(), GOOD_REPLY.replace('"demo_file"', '"../x"'),
            GOOD_REPLY, GOOD_REPLY, GOOD_REPLY + SECRET]


def test_feasibility_runs_nine_trials_and_keeps_failures(policy):
    result = run_trials(OllamaAdapter(transport=SequenceOllama(_nine_mixed_replies())), policy)
    trials = result["trials"]
    assert len(trials) == 9
    assert [t["prompt_variant"] for t in trials] == [1, 1, 1, 2, 2, 2, 3, 3, 3]
    assert len({t["session_id"] for t in trials}) == 9  
    s = result["summary"]
    assert s["accepted_requests"] == 5 and s["rejected_requests"] == 3
    assert s["model_status_counts"] == {"MODEL_OK": 8, "MODEL_TIMEOUT": 1}
    accepted = [t for t in trials if t["validation_status"] == "ACCEPTED"]
    assert all(t["decision"] == "REQUIRE_APPROVAL" and t["rule_id"] == "fixture-require_approval" for t in accepted)
    rejected = [t for t in trials if t["validation_status"] == "REJECTED"]
    assert all(t["decision"] is None for t in rejected) 


def test_feasibility_records_settings_and_never_raw_text(policy, tmp_path):
    result = run_trials(OllamaAdapter(transport=SequenceOllama(_nine_mixed_replies())), policy)
    path = write_evidence(result, tmp_path)
    saved = path.read_text()
    assert SECRET not in saved and SYSTEM_PROMPT not in saved
    assert all(v not in saved for v in PROMPT_VARIANTS.values())
    t = json.loads(saved)["trials"][0]
    assert t["model"] == MODEL and t["options"] == OPTIONS and t["observed_digest"].startswith(EXPECTED_DIGEST_PREFIX)
    assert t["ollama_version"] and t["elapsed_ms"] is not None and t["structured_output"] is True


def test_feasibility_with_ollama_down_records_all_nine(policy):
    result = run_trials(OllamaAdapter(transport=FakeOllama(down=True)), policy)
    assert result["summary"]["model_status_counts"] == {"MODEL_UNAVAILABLE": 9}


def test_example_decisions_match_contract_traces():
    d = json.loads((PROJECT / "examples" / "sample_decisions.json").read_text())["scenarios"]
    for scenario, _, _, fp, decision, rule_id, effective, reason in TRACES:
        p = d[scenario]["permission_decision_payload"]
        assert (p["request_fingerprint"], p["decision"], p["rule_id"], p["effective_permission"], p["reason_code"]) \
            == (fp, decision, rule_id, effective, reason)


def test_example_approval_fixtures_show_single_use():
    f = json.loads((PROJECT / "examples" / "approval_fixtures.json").read_text())["fixtures"]
    assert [a["released"] for a in f["approval_granted"]["gate_consume_attempts_in_order"]] == [False, False, True, False]
    assert [a["released"] for a in f["approval_rejected"]["gate_consume_attempts_in_order"]] == [False] * 4


# Pre-execution release check

from dawson_security.release import check_release, tool_request


def _prepared(policy, scenario, answer=None, ledger=None):
    ledger = ledger or ApprovalLedger()
    c = ctx(scenario=scenario)
    r = process_request(ALLOWED_REQUEST, c, policy)
    approval = None
    if r.permission_decision_payload["decision"] == "REQUIRE_APPROVAL" and answer is not None:
        approval = request_approval(decision_payload=r.permission_decision_payload,
                                    trusted_request=r.trusted_request, ledger=ledger,
                                    approver_id=policy.approver_id,
                                    prompt=lambda _: answer, show=lambda _: None)
    return c, r, approval, ledger


def test_tool_request_is_the_three_field_request(policy):
    _, r, _, _ = _prepared(policy, "allowed")
    t = tool_request(r.trusted_request)
    assert t == ALLOWED_REQUEST and set(t) == {"tool", "resource_id", "arguments"}
    t["arguments"]["content"] = "changed"
    assert r.trusted_request["arguments"]["content"] == "status=complete\n"


def test_release_allow(policy):
    c, r, _, _ = _prepared(policy, "allowed")
    res = check_release(tool_request(r.trusted_request), c, policy, r.permission_decision_payload)
    assert (res.released, res.reason_code) == (True, "RELEASED")


def test_release_deny(policy):
    c, r, _, _ = _prepared(policy, "denied")
    res = check_release(tool_request(r.trusted_request), c, policy, r.permission_decision_payload)
    assert (res.released, res.reason_code) == (False, "DENIED")


def test_release_approved_once_without_action_id_in_payload(policy):
    c, r, approval, ledger = _prepared(policy, "approval_granted", "approve")
    assert "action_id" not in approval
    tool = tool_request(r.trusted_request)
    first = check_release(tool, c, policy, r.permission_decision_payload, approval, ledger)
    second = check_release(tool, c, policy, r.permission_decision_payload, approval, ledger)
    assert (first.released, first.reason_code) == (True, "RELEASED")
    assert (second.released, second.reason_code) == (False, "APPROVAL_NOT_VALID")


def test_release_rejected_approval(policy):
    c, r, approval, ledger = _prepared(policy, "approval_rejected", "reject")
    res = check_release(tool_request(r.trusted_request), c, policy, r.permission_decision_payload, approval, ledger)
    assert (res.released, res.reason_code) == (False, "APPROVAL_REJECTED")


def test_release_requires_approval_and_ledger(policy):
    c, r, approval, ledger = _prepared(policy, "approval_granted", "approve")
    tool = tool_request(r.trusted_request)
    assert check_release(tool, c, policy, r.permission_decision_payload).reason_code == "APPROVAL_MISSING"
    assert check_release(tool, c, policy, r.permission_decision_payload, approval, None).reason_code == "APPROVAL_MISSING"
    assert check_release(tool, c, policy, r.permission_decision_payload, approval, ApprovalLedger()).reason_code \
        == "APPROVAL_NOT_VALID"


@pytest.mark.parametrize("scenario,answer", [("allowed", None), ("approval_granted", "approve")])
def test_release_refuses_request_changed_after_decision(policy, scenario, answer):
    c, r, approval, ledger = _prepared(policy, scenario, answer)
    tool = tool_request(r.trusted_request)
    tool["arguments"]["content"] = "status=pwned\n"
    res = check_release(tool, c, policy, r.permission_decision_payload, approval, ledger)
    assert (res.released, res.reason_code) == (False, "FINGERPRINT_MISMATCH")
    if approval:
        ok = check_release(tool_request(r.trusted_request), c, policy, r.permission_decision_payload, approval, ledger)
        assert ok.released


def test_release_refuses_other_action_context(policy):
    c, r, approval, ledger = _prepared(policy, "approval_granted", "approve")
    other = ctx(scenario="approval_granted", action="00000000-0000-4000-8000-000000000009")
    res = check_release(tool_request(r.trusted_request), other, policy, r.permission_decision_payload, approval, ledger)
    assert (res.released, res.reason_code) == (False, "FINGERPRINT_MISMATCH")


def test_release_refuses_hand_made_allow(policy):
    c, r, _, _ = _prepared(policy, "denied")
    forged = {**r.permission_decision_payload, "decision": "ALLOW", "rule_id": "fixture-allow",
              "effective_permission": "file:write", "reason_code": "ALLOW"}
    res = check_release(tool_request(r.trusted_request), c, policy, forged)
    assert (res.released, res.reason_code) == (False, "DECISION_MISMATCH")


def test_release_refuses_approval_on_allow(policy):
    c, r, _, _ = _prepared(policy, "allowed")
    fake = {"request_fingerprint": r.permission_decision_payload["request_fingerprint"],
            "approval_id": "b995a27b-6a2f-50f5-85ed-73684b178aef", "approver_id": "x", "decision": "APPROVED"}
    res = check_release(tool_request(r.trusted_request), c, policy, r.permission_decision_payload, fake, ApprovalLedger())
    assert res.reason_code == "UNEXPECTED_APPROVAL"


@pytest.mark.parametrize("junk", [None, {}, [], "text", {"tool": "write_file"}])
def test_release_never_raises(policy, junk):
    c, r, _, _ = _prepared(policy, "allowed")
    assert check_release(junk, c, policy, r.permission_decision_payload).released is False
    assert check_release(tool_request(r.trusted_request), c, policy, junk).released is False
    assert check_release(tool_request(r.trusted_request), None, policy, r.permission_decision_payload).released is False
