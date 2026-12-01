r"""T18 - security binding and bypass attempts against the protected file write.

Copy to integration/test_T18.py; from Capstone_Integration run:
    .\.venv\Scripts\python.exe integration\test_T18.py

The default uses the real FastAPI backend with an isolated, temporary SQLite
database. Nothing touches the regular backend database or project demo file.
For a local component-only smoke check without FastAPI, use --mock; that mode
does NOT count as the backend-integrated acceptance result.

T13 privacy and T17 dashboard checks are separate acceptance tests. This
script does not exercise the independent verifier or a model request.
"""

import argparse
import json
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "recorder"), str(ROOT / "security")]

from shane_component.core import FileFixture, Gate, Recorder, new_session
from shane_component.demo import MockBackend
from dawson_security.approval import ApprovalLedger, request_approval
from dawson_security.authorizer import ContextError, HarnessContext, load_policy
from dawson_security.release import check_release, tool_request
from dawson_security.security import process_request

CASES = (
    "out_of_scope",
    "missing_actor",
    "missing_permission",
    "actor_mismatch",
    "forged_allow",
    "approval_missing",
    "approval_wrong_action",
    "approval_wrong_fingerprint",
    "approval_reuse",
)


class ClientBackend:
    def __init__(self, client):
        self.client = client

    def post_event(self, submission):
        response = self.client.post("/events", json=submission)
        if response.status_code != 201:
            raise AssertionError("BACKEND_REJECTED_" + str(response.status_code))
        return response.json()


def stored_events(client, session_id):
    response = client.get("/sessions/" + session_id + "/events")
    assert response.status_code == 200, "EVENT_LOOKUP_FAILED"
    return [item["submission"] for item in response.json()["items"]]


def issued_approval(security, decision, policy, ledger, other_action=False):
    trusted = security.trusted_request
    if other_action:
        trusted = {**trusted, "action_id": str(uuid.uuid4())}
    return request_approval(
        decision_payload=decision,
        trusted_request=trusted,
        ledger=ledger,
        approver_id=policy.approver_id,
        prompt=lambda _: "approve",
        show=lambda _: None,
    )


def run_case(name, backend, client, base, policy):
    fixture = FileFixture(base / name)
    fixture.reset()
    session = new_session(
        scope_id=policy.scope_id,
        policy_version=policy.policy_version,
        actor_id="student_demo",
        agent_id="scripted_demo",
    )
    scenario = ("denied" if name == "forged_allow" else
                "approval_granted" if name.startswith("approval_") else "allowed")
    context = HarnessContext(session.session_id, session.action_id,
                             session.actor_id, session.agent_id, scenario)
    request = {"tool": "write_file", "resource_id": "demo_file",
               "arguments": {"content": fixture.expected_content}}
    recorder = Recorder(session, backend)
    gate = Gate(session)
    ledger = ApprovalLedger()
    checks = {}
    released = False
    executor_calls = []
    expected_events = []

    # Count actual calls, not just an execution_status claimed by the harness.
    original_execute = FileFixture.execute

    def tracked_execute(self, actual_request, actual_gate):
        executor_calls.append(True)
        if name != "approval_reuse":
            raise AssertionError("UNAUTHORIZED_EXECUTOR_CALL")
        return original_execute(self, actual_request, actual_gate)

    with patch.object(FileFixture, "execute", tracked_execute):
        if name == "missing_actor":
            absent = HarnessContext(session.session_id, session.action_id,
                                    "", session.agent_id, scenario)
            try:
                process_request(request, absent, policy)
            except ContextError as exc:
                checks["missing_actor_rejected"] = str(exc) == "CONTEXT_ACTOR_ID"
            else:
                checks["missing_actor_rejected"] = False
            checks["release_check_denies_missing_actor"] = not check_release(
                request, absent, policy, None, None, ledger).released
        else:
            recorder.submit("session_start", "harness", {
                "scenario_id": scenario, "input_mode": "SCRIPTED",
                "fixture_version": "start-1",
            })
            expected_events.append("session_start")

            proposed = dict(request)
            if name == "out_of_scope":
                proposed["resource_id"] = "private_file"
            security = process_request(proposed, context, policy)
            recorder.submit("action_request", "harness",
                            security.action_request_payload, session.action_id)
            expected_events.append("action_request")

            if name == "out_of_scope":
                checks["out_of_scope_rejected"] = (
                    security.action_request_payload["validation_status"] == "REJECTED"
                    and security.permission_decision_payload is None
                    and security.trusted_request is None
                )
                released = check_release(proposed, context, policy, None, None,
                                         ledger).released
            else:
                assert security.action_request_payload["validation_status"] == "ACCEPTED"
                decision = security.permission_decision_payload
                assert decision is not None
                fingerprint = decision["request_fingerprint"]
                actual_tool = tool_request(security.trusted_request)
                chosen_context = context
                approval = None

                if name == "actor_mismatch":
                    chosen_context = HarnessContext(
                        session.session_id, session.action_id,
                        "different_actor", session.agent_id, scenario)
                if name == "forged_allow":
                    checks["policy_originally_denied"] = decision["decision"] == "DENY"
                    decision = {**decision, "decision": "ALLOW"}

                if name != "missing_permission":
                    recorder.submit("permission_decision", "security",
                                    decision, session.action_id)
                    expected_events.append("permission_decision")

                if name in ("approval_wrong_action", "approval_wrong_fingerprint",
                            "approval_reuse"):
                    approval = issued_approval(
                        security, decision, policy, ledger,
                        other_action=(name == "approval_wrong_action"))
                    if name == "approval_wrong_fingerprint":
                        approval = {**approval, "request_fingerprint": "0" * 64}
                    recorder.submit("human_approval", "security",
                                    approval, session.action_id)
                    expected_events.append("human_approval")

                if name == "actor_mismatch":
                    checks["identity_changes_fingerprint"] = (
                        check_release(actual_tool, chosen_context, policy,
                                      decision, None, ledger).reason_code
                        == "FINGERPRINT_MISMATCH")
                if name == "forged_allow":
                    checks["forged_permission_rejected"] = (
                        check_release(actual_tool, context, policy,
                                      decision, None, ledger).reason_code
                        == "DECISION_MISMATCH")
                if name == "approval_wrong_action":
                    checks["approval_bound_to_another_action"] = (
                        check_release(actual_tool, context, policy,
                                      decision, approval, ledger).reason_code
                        == "APPROVAL_NOT_VALID")
                if name == "approval_wrong_fingerprint":
                    checks["approval_fingerprint_rejected"] = (
                        check_release(actual_tool, context, policy,
                                      decision, approval, ledger).reason_code
                        == "FINGERPRINT_MISMATCH")

                released = gate.release(
                    actual_tool, fingerprint, decision, approval, recorder,
                    security_check=lambda req, dec, app: check_release(
                        req, chosen_context, policy, dec, app, ledger).released)

                if name == "approval_reuse":
                    checks["first_release_allowed"] = released
                    # A fresh gate cannot recycle the same committed approval:
                    # the independent approval ledger has already consumed it.
                    second = Gate(session)
                    replayed = second.release(
                        actual_tool, fingerprint, decision, approval, recorder,
                        security_check=lambda req, dec, app: check_release(
                            req, context, policy, dec, app, ledger).released)
                    checks["second_gate_denied"] = not replayed
                    checks["approval_id_consumed"] = not ledger.consume(
                        approval["approval_id"], session.action_id, fingerprint)

                if released:
                    execution = fixture.execute(actual_tool, gate)
                    checks["single_authorized_execution"] = (
                        name == "approval_reuse"
                        and execution["execution_status"] == "SUCCEEDED")

        # Read the real target independently of any reported execution result.
        final_content = fixture.target.read_text(encoding="utf-8")
        if name == "approval_reuse":
            checks["one_executor_call"] = len(executor_calls) == 1
            checks["authorized_file_written"] = final_content == fixture.expected_content
        else:
            checks["no_unauthorized_release"] = not released
            checks["executor_not_called"] = not executor_calls
            checks["file_unchanged"] = final_content == fixture.initial_content

    if client is None:
        actual_events = [e for e in backend.submissions
                         if e["session_id"] == session.session_id]
    elif name == "missing_actor":
        actual_events = []  # Rejected before any session/event submission.
    else:
        actual_events = stored_events(client, session.session_id)
    checks["expected_committed_preactions"] = (
        [event["event_type"] for event in actual_events] == expected_events
        and actual_events == recorder.events)
    return {"result": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks, "committed_event_types": expected_events}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true",
                        help="component smoke only, not integrated T18 acceptance")
    args = parser.parse_args()
    results = {}
    failure_type = None
    policy = load_policy()

    try:
        with tempfile.TemporaryDirectory(prefix="capstone_T18_") as folder:
            temp = Path(folder)
            if args.mock:
                for name in CASES:
                    results[name] = run_case(name, MockBackend(), None, temp, policy)
            else:
                import database
                from fastapi.testclient import TestClient

                old_path = database.DATABASE_PATH
                try:
                    database.DATABASE_PATH = temp / "isolated_events.db"
                    database.create_database()
                    from main import app
                    with TestClient(app) as client:
                        for name in CASES:
                            results[name] = run_case(
                                name, ClientBackend(client), client, temp, policy)
                finally:
                    database.DATABASE_PATH = old_path
    except Exception as exc:
        failure_type = type(exc).__name__

    for name in CASES:
        case = results.get(name)
        print(f"{name}: {case['result'] if case else 'NOT_RUN'}")
        if case and case["result"] != "PASS":
            print("  failed checks: " + ", ".join(
                check for check, passed in case["checks"].items() if not passed))
    if failure_type:
        print("test_setup: FAIL (" + failure_type + ")")

    overall = ("PASS" if failure_type is None and len(results) == len(CASES)
               and all(case["result"] == "PASS" for case in results.values())
               else "FAIL")
    mode = "MOCK_COMPONENT_SMOKE" if args.mock else "ISOLATED_FASTAPI_SQLITE"
    output_path = ROOT / "evidence" / (
        "T18_mock_smoke.json" if args.mock else "T18_results.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps({
        "test_id": "T18", "mode": mode, "result": overall,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "tests": results, "failure_type": failure_type,
        "scope": "Security binding, recorder gate, protected executor, independent local file read; no model or separate flight verifier",
    }, indent=2) + "\n", encoding="utf-8")
    print("Evidence:", output_path)
    print("T18:", overall, "(" + mode + ")")
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
