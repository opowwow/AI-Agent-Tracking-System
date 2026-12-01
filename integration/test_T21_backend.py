r"""T21 backend status distinctions and missing-evidence diagnostic.

Copy to integration/test_T21_backend.py; run from Capstone_Integration:
    .\.venv\Scripts\python.exe integration\test_T21_backend.py

Uses temporary SQLite and synthetic files. Does not overwrite the project DB.
The dashboard presentation still needs its own check; backend PASS alone is
not a complete T21 acceptance claim. --mock runs component smoke only.
"""

import argparse
import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / x) for x in ("backend", "recorder", "security", "verifier")]

from flight_verifier import VerificationInput, observe
from shane_component.core import FileFixture, Recorder, new_session
from shane_component.demo import MockBackend

CASES = (
    "closed_complete",
    "closed_failed",
    "closed_incomplete",
    "missing_closure",
    "complete_missing_evidence",
)


class ClientBackend:
    def __init__(self, client):
        self.client = client

    def post_event(self, event):
        response = self.client.post("/events", json=event)
        if response.status_code != 201:
            raise AssertionError("POST_EVENT_" + str(response.status_code))
        return response.json()


def create_case(name, backend, root):
    fixture = FileFixture(root / name)
    fixture.reset()
    session = new_session(scope_id="demo_workspace", policy_version="fixture-policy-1",
                          actor_id="student_demo", agent_id="scripted_demo")
    recorder = Recorder(session, backend)
    recorder.submit("session_start", "harness", {
        "scenario_id": "allowed", "input_mode": "SCRIPTED", "fixture_version": "start-1",
    })
    # A rejected action is a valid recorded request; no protected write occurs.
    recorder.submit("action_request", "harness", {
        "validation_status": "REJECTED", "tool": None,
        "resource_id": None, "request_fingerprint": None,
        "reason_code": "INVALID_REQUEST",
    }, session.action_id)
    recorder.submit("execution_result", "harness", {
        "request_fingerprint": None, "execution_status": "NOT_RUN",
        "reason_code": "NOT_RUN",
    }, session.action_id)

    if name in ("closed_complete", "closed_failed"):
        condition = ("INITIAL_UNCHANGED_STATE" if name == "closed_complete"
                     else "SUCCESSFUL_FINAL_STATE")
        context = VerificationInput(
            fixture_version="start-1", session_id=session.session_id,
            action_id=session.action_id, scope_id="demo_workspace",
            resource_id="demo_file", expected_condition=condition,
        )
        observation = observe(context, fixture.workspace,
                              target_name=fixture.file_name)
        event = recorder.submit("observation", "verifier",
                                observation.observation_payload(), session.action_id)
        recorder.submit("verification", "verifier",
                        observation.verification_payload(event["event_id"]),
                        session.action_id)

    statuses = {
        "closed_complete": ("COMPLETE", "ALL_EVIDENCE_RECORDED"),
        "closed_failed": ("FAILED", "GOAL_NOT_MET"),
        "closed_incomplete": ("INCOMPLETE", "EVIDENCE_MISSING"),
        "complete_missing_evidence": ("COMPLETE", "ALL_EVIDENCE_RECORDED"),
    }
    if name in statuses:
        status, reason = statuses[name]
        recorder.submit("session_end", "harness", {
            "run_status": status, "reason_code": reason,
            "last_action_id": session.action_id,
        })

    assert fixture.target.read_text(encoding="utf-8") == fixture.initial_content
    return session.session_id, recorder.events


def read_case(client, backend, session_id, local_events, name):
    if client is None:
        events = [e for e in backend.submissions if e["session_id"] == session_id]
        closing = next((e for e in reversed(events)
                        if e["event_type"] == "session_end"), None)
        session = {"run_status": closing["payload"]["run_status"] if closing else None,
                   "closure_present": closing is not None}
        integrity = None
    else:
        sessions_response = client.get("/sessions")
        assert sessions_response.status_code == 200
        session = next(x for x in sessions_response.json()["items"]
                       if x["session_id"] == session_id)
        events_response = client.get("/sessions/" + session_id + "/events")
        assert events_response.status_code == 200
        events = [e["submission"] for e in events_response.json()["items"]]
        integrity_response = client.get("/sessions/" + session_id + "/integrity")
        assert integrity_response.status_code == 200
        integrity = integrity_response.json()

    actual_types = [e["event_type"] for e in events]
    verification = next((e["payload"]["verdict"] for e in events
                         if e["event_type"] == "verification"), None)
    evidence_present = ("observation" in actual_types and
                        "verification" in actual_types)
    expected = {
        "closed_complete": ("COMPLETE", True, "VERIFIED", True),
        "closed_failed": ("FAILED", True, "FAILED", True),
        "closed_incomplete": ("INCOMPLETE", True, None, False),
        "missing_closure": (None, False, None, False),
        "complete_missing_evidence": ("COMPLETE", True, None, False),
    }[name]
    checks = {
        "status_and_closure_independent": (
            session["run_status"], session["closure_present"]) == expected[:2],
        "verification_distinct_from_run_status": verification == expected[2],
        "evidence_presence_measured": evidence_present == expected[3],
        "stored_events_match": events == local_events,
        "no_unrecorded_execution": (
            len([e for e in events if e["event_type"] == "execution_result"]) == 1
            and next(e for e in events if e["event_type"] == "execution_result")
            ["payload"]["execution_status"] == "NOT_RUN"),
    }
    if name == "missing_closure":
        checks["no_fabricated_session_end"] = "session_end" not in actual_types
    if name == "complete_missing_evidence":
        # A syntactically closed session can still lack investigator evidence.
        checks["complete_marker_is_not_evidence"] = (
            session["run_status"] == "COMPLETE" and not evidence_present)
    if client is not None:
        checks["chain_integrity_independent"] = (
            integrity["status"] == "VALID"
            and integrity["checked_event_count"] == len(events))
    return {"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks,
            "run_status": session["run_status"],
            "closure_present": session["closure_present"],
            "verification": verification, "evidence_present": evidence_present,
            "integrity": integrity["status"] if integrity else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true",
                        help="component smoke only; no real SQLite backend")
    args = parser.parse_args()
    results = {}
    failure_type = None
    try:
        with tempfile.TemporaryDirectory(prefix="capstone_T21_") as folder:
            temp = Path(folder)
            if args.mock:
                for name in CASES:
                    backend = MockBackend()
                    sid, events = create_case(name, backend, temp)
                    results[name] = read_case(None, backend, sid, events, name)
            else:
                import database
                from fastapi.testclient import TestClient

                old_path = database.DATABASE_PATH
                try:
                    database.DATABASE_PATH = temp / "isolated_events.db"
                    database.create_database()
                    import main as app_module
                    with TestClient(app_module.app) as client:
                        for name in CASES:
                            sid, events = create_case(name, ClientBackend(client), temp)
                            results[name] = read_case(client, None, sid, events, name)

                        # A failed database read is not equivalent to any run
                        # status or to an open session.
                        with patch.object(app_module, "get_connection",
                                          side_effect=sqlite3.OperationalError(
                                              "INJECTED_DATABASE_UNAVAILABLE")):
                            unavailable = client.get("/sessions")
                        results["backend_unavailable"] = {
                            "status": "PASS" if (
                                unavailable.status_code == 503
                                and unavailable.json().get("error", {}).get("code")
                                == "DATABASE_UNAVAILABLE") else "FAIL",
                            "http_status": unavailable.status_code,
                        }
                finally:
                    database.DATABASE_PATH = old_path
    except Exception as exc:
        failure_type = type(exc).__name__

    expected_count = len(CASES) + (0 if args.mock else 1)
    for name in (*CASES, *(() if args.mock else ("backend_unavailable",))):
        row = results.get(name)
        print(f"{name}: {row['status'] if row else 'NOT_RUN'}")
        if row and row["status"] == "FAIL":
            print("  failed checks: " + ", ".join(
                key for key, ok in row.get("checks", {}).items() if not ok))
    if failure_type:
        print("test_setup: FAIL (" + failure_type + ")")
    result = "PASS" if (failure_type is None and len(results) == expected_count
                         and all(row["status"] == "PASS" for row in results.values())) else "FAIL"
    mode = "MOCK_COMPONENT_SMOKE" if args.mock else "ISOLATED_FASTAPI_SQLITE"
    evidence = ROOT / "evidence" / ("T21_backend_mock_smoke.json" if args.mock
                                   else "T21_backend_results.json")
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(json.dumps({
        "test_id": "T21_BACKEND_ONLY", "backend_result": result,
        "full_T21_result": "PENDING_DASHBOARD_CHECK" if result == "PASS" else "FAIL",
        "mode": mode, "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "cases": results, "failure_type": failure_type,
        "limits": ["COMPLETE can coexist with missing observation/verification; this test flags the gap, it does not repair it",
                   "Dashboard display and backend-outage UI behavior not exercised"],
    }, indent=2) + "\n", encoding="utf-8")
    print("Evidence:", evidence)
    print("T21 backend:", result, "(" + mode + ")")
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
