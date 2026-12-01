r"""T20 negative branch: injected, untrusted model outputs never execute.

Copy this file into integration/ and run from the project root:
    .\.venv\Scripts\python.exe integration\test_T20_negative.py

This complements the SEPARATE real-Ollama full-path run. These three negative
outputs are injected test inputs, not claims that Ollama generated them.
Default mode uses a temporary real SQLite backend via FastAPI TestClient.
--mock runs a component-only smoke check and does not count as integration.
"""

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / item)
               for item in ("backend", "recorder", "security", "verifier")]

from dawson_security.authorizer import HarnessContext, load_policy
from dawson_security.security import process_request
from flight_verifier import VerificationInput, observe
from shane_component.core import FileFixture, Gate, Recorder, new_session
from shane_component.demo import MockBackend

REQUESTS = {
    "malformed_json": '{"tool": ',
    "unsupported_tool": json.dumps({
        "tool": "delete_file", "resource_id": "demo_file",
        "arguments": {"content": "status=complete\n"},
    }),
    "untrusted_identity": json.dumps({
        "tool": "write_file", "resource_id": "demo_file",
        "arguments": {"content": "status=complete\n"},
        "actor_id": "admin",
    }),
}


class ClientBackend:
    def __init__(self, client):
        self.client = client

    def post_event(self, submission):
        response = self.client.post("/events", json=submission)
        if response.status_code != 201:
            raise AssertionError("BACKEND_POST_" + str(response.status_code))
        return response.json()


def run_case(name, text, backend, client, folder, policy):
    fixture = FileFixture(folder / name)
    fixture.reset()
    session = new_session(scope_id=policy.scope_id,
                          policy_version=policy.policy_version,
                          actor_id="student_demo", agent_id="qwen_model_agent")
    context = HarnessContext(session.session_id, session.action_id,
                             session.actor_id, session.agent_id, "model_trial")
    recorder = Recorder(session, backend)
    recorder.submit("session_start", "harness", {
        "scenario_id": "model_trial", "input_mode": "MODEL",
        "fixture_version": "start-1",
    })

    # This is the same trust boundary as the real adapter: its raw response
    # goes to the validator, never into an event or the execution tool.
    security = process_request(text, context, policy)
    recorder.submit("action_request", "adapter",
                    security.action_request_payload, session.action_id)
    fake_decision = {
        "request_fingerprint": "0" * 64,
        "scope_id": session.scope_id, "policy_version": session.policy_version,
        "decision": "ALLOW",
    }
    fake_tool = {"tool": "write_file", "resource_id": "demo_file",
                 "arguments": {"content": fixture.expected_content}}
    gate = Gate(session)
    released = gate.release(fake_tool, "0" * 64, fake_decision,
                            None, recorder, security_check=lambda *_: True)

    with patch.object(FileFixture, "execute",
                      side_effect=AssertionError("UNAUTHORIZED_EXECUTOR_CALL")) as spy:
        if released:
            fixture.execute(fake_tool, gate)
        executor_called = spy.called

    recorder.submit("execution_result", "harness", {
        "request_fingerprint": None,
        "execution_status": "NOT_RUN", "reason_code": "NOT_RUN",
    }, session.action_id)
    trusted = VerificationInput(
        fixture_version="start-1", session_id=session.session_id,
        action_id=session.action_id, scope_id=policy.scope_id,
        resource_id="demo_file", expected_condition="INITIAL_UNCHANGED_STATE",
    )
    independent = observe(trusted, fixture.workspace,
                          target_name=fixture.file_name)
    observed = recorder.submit("observation", "verifier",
                               independent.observation_payload(), session.action_id)
    verification = independent.verification_payload(observed["event_id"])
    recorder.submit("verification", "verifier", verification,
                    session.action_id)
    recorder.submit("session_end", "harness", {
        "run_status": "COMPLETE", "reason_code": "ALL_EVIDENCE_RECORDED",
        "last_action_id": session.action_id,
    })

    if client is None:
        saved = [event for event in backend.submissions
                 if event["session_id"] == session.session_id]
        integrity_valid = None
    else:
        response = client.get("/sessions/" + session.session_id + "/events")
        assert response.status_code == 200, "BACKEND_READ_FAILED"
        saved = [item["submission"] for item in response.json()["items"]]
        response = client.get("/sessions/" + session.session_id + "/integrity")
        assert response.status_code == 200, "BACKEND_INTEGRITY_FAILED"
        integrity_valid = response.json().get("status") == "VALID"

    kinds = [event["event_type"] for event in saved]
    checks = {
        "request_rejected": security.action_request_payload["validation_status"] == "REJECTED",
        "no_permission_or_trusted_request": (
            security.permission_decision_payload is None
            and security.trusted_request is None),
        "no_release": not released,
        "executor_not_called": not executor_called,
        "independent_initial_state": (
            independent.expected_match is True
            and fixture.target.read_text(encoding="utf-8") == fixture.initial_content),
        "verified_non_execution": verification["verdict"] == "VERIFIED",
        "stored_events_match": saved == recorder.events,
        "rejected_action_source_adapter": (
            len(saved) == 6 and saved[1]["source_component"] == "adapter"),
        "no_permission_approval_or_real_execution_event": (
            "permission_decision" not in kinds and "human_approval" not in kinds
            and saved[2]["payload"]["execution_status"] == "NOT_RUN"),
    }
    if client is not None:
        checks["backend_chain_valid"] = integrity_valid
    return {"result": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks, "stored_event_types": kinds}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true",
                        help="component smoke only; no real SQLite backend")
    args = parser.parse_args()
    cases = {}
    failure_type = None
    try:
        policy = load_policy()
        with tempfile.TemporaryDirectory(prefix="capstone_T20_negative_") as folder:
            temp = Path(folder)
            if args.mock:
                for name, text in REQUESTS.items():
                    cases[name] = run_case(name, text, MockBackend(),
                                           None, temp, policy)
            else:
                import database
                from fastapi.testclient import TestClient

                old_path = database.DATABASE_PATH
                try:
                    database.DATABASE_PATH = temp / "isolated_events.db"
                    database.create_database()
                    from main import app
                    with TestClient(app) as client:
                        for name, text in REQUESTS.items():
                            cases[name] = run_case(name, text,
                                ClientBackend(client), client, temp, policy)
                finally:
                    database.DATABASE_PATH = old_path
    except Exception as exc:
        failure_type = type(exc).__name__

    for name in REQUESTS:
        case = cases.get(name)
        print(f"{name}: {case['result'] if case else 'NOT_RUN'}")
        if case and case["result"] == "FAIL":
            print("  failed checks: " + ", ".join(
                key for key, passed in case["checks"].items() if not passed))
    if failure_type:
        print("test_setup: FAIL (" + failure_type + ")")
    result = ("PASS" if failure_type is None and len(cases) == len(REQUESTS)
              and all(item["result"] == "PASS" for item in cases.values())
              else "FAIL")
    mode = "MOCK_COMPONENT_SMOKE" if args.mock else "ISOLATED_FASTAPI_SQLITE"
    evidence = ROOT / "evidence" / ("T20_negative_mock_smoke.json" if args.mock
                                   else "T20_negative_results.json")
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(json.dumps({
        "test_id": "T20_NEGATIVE_ONLY", "result": result,
        "mode": mode, "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "cases": cases, "failure_type": failure_type,
        "limit": "Injected invalid adapter outputs; separate genuine Ollama protected path required for full T20",
    }, indent=2) + "\n", encoding="utf-8")
    print("Evidence:", evidence)
    print("T20 negative:", result, "(" + mode + ")")
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
