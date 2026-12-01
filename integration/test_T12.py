r"""T12: exercise post-execution evidence failures using the patched runner.

Copy to integration/test_T12.py. Run from the Capstone_Integration root:
    .\.venv\Scripts\python.exe integration\test_T12.py

Four cases use an isolated real FastAPI app, SQLite database, and synthetic
file. Does not require Ollama or a running HTTP server. The patched
full_integration.run_case must include the post-execution try/except block.
"""

import json
import sys
import tempfile
import traceback
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "integration")]

from fastapi.testclient import TestClient

import database
import full_integration
from flight_verifier import VerificationInput, observe
from shane_component.core import RecordingStopped


class BackendAdapter:
    def __init__(self, client, fault=None):
        self.client = client
        self.fault = fault
        self.fault_triggered = False

    def post_event(self, submission):
        if submission["event_type"] == "observation" and self.fault:
            assert not self.fault_triggered, "Uncertain event was resubmitted"
            self.fault_triggered = True
            if self.fault == "connection_unavailable":
                raise ConnectionError("INJECTED_UNAVAILABLE")

        response = self.client.post("/events", json=submission)
        assert response.status_code == 201, response.json()

        if submission["event_type"] == "observation" and self.fault == "ack_lost":
            # The event committed, but the recorder cannot confirm its ACK.
            raise TimeoutError("INJECTED_ACK_LOST")
        return response.json()


def one_case(mode):
    old_database = database.DATABASE_PATH
    with tempfile.TemporaryDirectory(prefix=f"capstone_T12_{mode}_") as folder:
        temp = Path(folder)
        workspace = temp / "fixture"
        database.DATABASE_PATH = temp / "events.db"
        try:
            from main import app

            database.create_database()
            with TestClient(app) as client:
                backend = BackendAdapter(
                    client,
                    fault=mode if mode in ("ack_lost", "connection_unavailable") else None,
                )
                verifier_fault = (
                    patch.object(full_integration, "observe",
                                 side_effect=RuntimeError("INJECTED_VERIFIER_ERROR"))
                    if mode == "verifier_error" else nullcontext()
                )
                expected_error = {
                    "normal_path": None,
                    "verifier_error": RuntimeError,
                    "ack_lost": RecordingStopped,
                    "connection_unavailable": RecordingStopped,
                }[mode]

                try:
                    with verifier_fault:
                        result = full_integration.run_case(
                            backend, "allowed", None, None, workspace,
                        )
                except Exception as exc:
                    if expected_error is None or not isinstance(exc, expected_error):
                        raise
                else:
                    if expected_error is not None:
                        raise AssertionError("Post-execution fault did not occur")

                response = client.get("/sessions")
                assert response.status_code == 200
                sessions = response.json()["items"]
                assert len(sessions) == 1
                session = sessions[0]
                session_id = session["session_id"]

                response = client.get(f"/sessions/{session_id}/events")
                assert response.status_code == 200
                events = [row["submission"] for row in response.json()["items"]]
                response = client.get(f"/sessions/{session_id}/integrity")
                assert response.status_code == 200
                integrity = response.json()
                assert integrity["status"] == "VALID"
                assert integrity["checked_event_count"] == len(events)
                assert [e["sequence_number"] for e in events] == list(
                    range(1, len(events) + 1)
                )

                execution = [e for e in events if e["event_type"] == "execution_result"]
                assert len(execution) == 1
                assert execution[0]["payload"]["execution_status"] == "SUCCEEDED"

                # This read is independent of the application event chain.
                # Its safe result remains in the test report even if the
                # attempted in-app observation could not be stored.
                trusted = VerificationInput(
                    fixture_version="start-1",
                    session_id=session_id,
                    action_id=execution[0]["action_id"],
                    scope_id="demo_workspace",
                    resource_id="demo_file",
                    expected_condition="SUCCESSFUL_FINAL_STATE",
                )
                independent = observe(trusted, workspace, target_name="demo.txt")
                assert independent.expected_match is True
                independent_evidence = {
                    "observation_status": independent.observation_payload()["observation_status"],
                    "expected_match": independent.expected_match,
                    "reason_code": independent.reason_code,
                }

                if mode == "normal_path":
                    assert result["verdict"] == "VERIFIED"
                    assert not backend.fault_triggered
                    assert session["run_status"] == "COMPLETE"
                    assert session["closure_present"] is True
                    assert events[-1]["event_type"] == "session_end"
                    assert events[-1]["payload"]["run_status"] == "COMPLETE"
                    assert any(e["event_type"] == "observation" for e in events)
                    assert any(e["event_type"] == "verification" for e in events)
                elif mode == "verifier_error":
                    assert not backend.fault_triggered
                    assert session["run_status"] == "INCOMPLETE"
                    assert session["closure_present"] is True
                    assert events[-1]["event_type"] == "session_end"
                    assert events[-1]["payload"]["run_status"] == "INCOMPLETE"
                    assert events[-1]["payload"]["reason_code"] == "POST_EXECUTION_EVIDENCE_MISSING"
                    assert not any(e["event_type"] in ("observation", "verification")
                                   for e in events)
                else:
                    assert backend.fault_triggered
                    assert session["run_status"] is None
                    assert session["closure_present"] is False
                    assert events[-1]["event_type"] != "session_end"
                    assert not any(e["event_type"] == "verification" for e in events)
                    has_observation = any(e["event_type"] == "observation" for e in events)
                    assert has_observation is (mode == "ack_lost")

                return {
                    "status": "PASS",
                    "session_id": session_id,
                    "stored_events": [e["event_type"] for e in events],
                    "run_status": session["run_status"],
                    "closure_present": session["closure_present"],
                    "integrity": integrity["status"],
                    "independent_read_back": independent_evidence,
                }
        finally:
            database.DATABASE_PATH = old_database


def main():
    outcomes = {}
    for mode in ("normal_path", "verifier_error", "ack_lost", "connection_unavailable"):
        try:
            outcomes[mode] = one_case(mode)
        except Exception as exc:
            frame = traceback.extract_tb(exc.__traceback__)[-1]
            outcomes[mode] = {
                "status": "FAIL",
                "exception_type": type(exc).__name__,
                "failure_location": f"{frame.name}:{frame.lineno}",
                # No exception text: it could contain a local path or payload.
            }
        suffix = ""
        if outcomes[mode]["status"] != "PASS":
            suffix = (" " + outcomes[mode]["exception_type"] + " at "
                      + outcomes[mode]["failure_location"])
        print(f"{mode}: {outcomes[mode]['status']}{suffix}")

    overall = "PASS" if all(x["status"] == "PASS" for x in outcomes.values()) else "FAIL"
    report = {
        "test_id": "T12",
        "overall": overall,
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "synthetic post-execution faults; isolated FastAPI, SQLite and file",
        "results": outcomes,
        "note": "VALID chain shows stored-event integrity, not evidence completeness",
    }
    evidence_path = ROOT / "evidence" / "T12_results.json"
    evidence_path.parent.mkdir(exist_ok=True)
    evidence_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Evidence:", evidence_path)
    print("FINAL RESULT:", overall)
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
