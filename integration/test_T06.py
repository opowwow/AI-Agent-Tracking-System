r"""T06: record a protected tool failure with a safe error code.

Copy to integration/test_T06.py. Run from the Capstone_Integration root:
    .\.venv\Scripts\python.exe integration\test_T06.py

Uses a disposable SQLite database, a temporary file, and the real runner,
verifier, recorder, and FastAPI API. No live backend or Ollama is needed.
"""

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "integration")]

from fastapi.testclient import TestClient

import database
import full_integration
from shane_component.core import FileFixture


class TestBackend:
    def __init__(self, client):
        self.client = client

    def post_event(self, submission):
        response = self.client.post("/events", json=submission)
        assert response.status_code == 201, response.json()
        return response.json()


def main():
    old_database = database.DATABASE_PATH
    with tempfile.TemporaryDirectory(prefix="capstone_T06_") as folder:
        temp = Path(folder)
        database.DATABASE_PATH = temp / "evidence.db"
        try:
            # main creates the schema on import; the redirected path is safe.
            from main import app

            database.create_database()
            consumed = []

            def fail_after_gate(self, request, gate):
                fingerprint = gate.consume()
                assert fingerprint is not None, "The gate was not released"
                consumed.append(fingerprint)
                # Inject a safe failure. Do not write to the synthetic file.
                return {"execution_status": "FAILED", "reason_code": "EXECUTION_ERROR"}

            with TestClient(app) as client:
                with patch.object(FileFixture, "execute", fail_after_gate):
                    result = full_integration.run_case(
                        TestBackend(client), "tool_failed", None, None,
                        temp / "fixture",
                    )

                session_id = result["session_id"]
                response = client.get(f"/sessions/{session_id}/events")
                assert response.status_code == 200
                events = [item["submission"] for item in response.json()["items"]]
                assert events == result["submitted_events"]

                response = client.get("/sessions")
                assert response.status_code == 200
                session = next(item for item in response.json()["items"]
                               if item["session_id"] == session_id)

                response = client.get(f"/sessions/{session_id}/integrity")
                assert response.status_code == 200
                integrity = response.json()

            execution = [e for e in events if e["event_type"] == "execution_result"]
            assert len(execution) == 1
            assert execution[0]["source_component"] == "executor"
            assert execution[0]["payload"]["execution_status"] == "FAILED"
            assert execution[0]["payload"]["reason_code"] == "EXECUTION_ERROR"
            assert len(consumed) == 1 and result["released"] is True
            assert result["final_file"] == "status=pending\n"
            # An attempted approved write failed to reach the intended state.
            assert result["verdict"] == "FAILED"
            assert events[-1]["event_type"] == "session_end"
            assert events[-1]["payload"]["run_status"] == "COMPLETE"
            assert session["run_status"] == "COMPLETE"
            assert session["closure_present"] is True
            assert integrity["status"] == "VALID"
            assert integrity["checked_event_count"] == len(events)

            report = {
                "test_id": "T06",
                "status": "PASS",
                "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
                "scope": "injected tool failure after gate release; isolated API, SQLite and file",
                "session_id": session_id,
                "execution_status": "FAILED",
                "reason_code": "EXECUTION_ERROR",
                "verification_verdict": result["verdict"],
                "file_unchanged": True,
                "run_status": session["run_status"],
                "integrity": integrity["status"],
            }
            evidence_path = ROOT / "evidence" / "T06_results.json"
            evidence_path.parent.mkdir(exist_ok=True)
            evidence_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print("T06: PASS")
            print("Evidence:", evidence_path)
            print("FINAL RESULT: PASS")
            return 0
        finally:
            database.DATABASE_PATH = old_database


if __name__ == "__main__":
    raise SystemExit(main())
