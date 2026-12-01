r"""Isolated acceptance checks for T07–T11; never uses the live backend database.

From Capstone_Integration on Windows:
    .\.venv\Scripts\python.exe integration\test_T07_T11.py

Requires the backend requirements (including FastAPI and httpx). Each case uses
a new SQLite database in a temporary directory and the actual FastAPI app via
TestClient. No HTTP server or Ollama instance is required.
"""

import json
import sqlite3
import sys
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "recorder")]

from fastapi.testclient import TestClient

import database
from shane_component.core import ContractError, Recorder, new_session


@contextmanager
def isolated_backend():
    # Import main only after redirecting its import-time database creation.
    with tempfile.TemporaryDirectory(prefix="T07_T11_") as folder:
        previous_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(folder) / "test.db"
        try:
            from main import app

            database.create_database()
            with TestClient(app) as client:
                yield client
        finally:
            database.DATABASE_PATH = previous_path


def event(event_type="session_start", sequence=1):
    return {
        "schema_version": "0.2",
        "session_id": str(uuid4()),
        "event_id": str(uuid4()),
        "sequence_number": sequence,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(
            timespec="milliseconds"
        ).replace("+00:00", "Z"),
        "source_component": "harness",
        "event_type": event_type,
        "action_id": None if event_type == "session_start" else str(uuid4()),
        "actor_id": "synthetic_operator",
        "agent_id": "scripted_demo",
        "payload": {
            "scenario_id": "allowed",
            "input_mode": "SCRIPTED",
            "fixture_version": "start-1",
        } if event_type == "session_start" else {
            "validation_status": "ACCEPTED",
            "tool": "write_file",
            "resource_id": "demo_file",
            "request_fingerprint": "a" * 64,
            "reason_code": "VALID_REQUEST",
        },
        "privacy": {"data_classification": "synthetic", "redacted_fields": []},
    }


def next_event(start, sequence):
    result = event("action_request", sequence)
    result["session_id"] = start["session_id"]
    return result


def snapshot():
    """Capture every persistent field of both tables, including chain heads."""
    with closing(database.get_connection()) as connection:
        return {
            "sessions": [tuple(row) for row in connection.execute(
                "SELECT * FROM sessions ORDER BY session_id"
            )],
            "events": [tuple(row) for row in connection.execute(
                "SELECT * FROM events ORDER BY session_id, sequence_number"
            )],
        }


def accepted(client, submission):
    response = client.post("/events", json=submission)
    assert response.status_code == 201, response.json()
    assert response.json()["committed"] is True
    return response


def integrity(client, session_id, count):
    response = client.get(f"/sessions/{session_id}/integrity")
    assert response.status_code == 200
    assert response.json()["status"] == "VALID", response.json()
    assert response.json()["checked_event_count"] == count


def t07():
    class UnexpectedPost:
        calls = 0

        def post_event(self, submission):
            self.calls += 1
            raise AssertionError("Invalid local event reached storage")

    backend = UnexpectedPost()
    session = new_session()
    recorder = Recorder(session, backend)
    try:
        recorder.submit("session_start", "harness", {
            "scenario_id": "allowed", "input_mode": "SCRIPTED",
            "fixture_version": "start-1", "raw_content": "synthetic-only"
        })
    except ContractError:
        pass
    else:
        raise AssertionError("Recorder accepted an undeclared payload field")
    assert backend.calls == 0 and recorder.sequence == 1

    with isolated_backend() as client:
        start = event()
        accepted(client, start)
        original = snapshot()
        invalid_cases = []
        for field, replacement in (
            ("actor_id", ""),
            ("schema_version", "0.3"),
            ("sequence_number", True),
        ):
            candidate = next_event(start, 2)
            candidate[field] = replacement
            invalid_cases.append(candidate)
        candidate = next_event(start, 2)
        candidate["payload"]["raw_content"] = "synthetic-only"
        invalid_cases.append(candidate)

        for candidate in invalid_cases:
            response = client.post("/events", json=candidate)
            assert response.status_code == 422, response.json()
            assert snapshot() == original, "Rejected input changed persistence"
        integrity(client, start["session_id"], 1)
        accepted(client, next_event(start, 2))
        integrity(client, start["session_id"], 2)
    return "Local recorder and API rejected malformed events; chain unchanged"


def t08():
    with isolated_backend() as client:
        start = event()
        accepted(client, start)
        original = snapshot()
        response = client.post("/events", json=start)
        assert response.status_code == 409, response.json()
        assert response.json()["error"]["code"] == "DUPLICATE_EVENT"
        assert snapshot() == original
        integrity(client, start["session_id"], 1)
        accepted(client, next_event(start, 2))
        integrity(client, start["session_id"], 2)
    return "Duplicate ID rejected without changing either table or chain head"


def t09():
    with isolated_backend() as client:
        start = event()
        accepted(client, start)
        original = snapshot()
        response = client.post("/events", json=next_event(start, 3))
        assert response.status_code == 409, response.json()
        assert response.json()["error"]["code"] == "WRONG_SEQUENCE"
        assert snapshot() == original
        accepted(client, next_event(start, 2))
        integrity(client, start["session_id"], 2)
        numbers = [item["submission"]["sequence_number"] for item in client.get(
            f"/sessions/{start['session_id']}/events"
        ).json()["items"]]
        assert numbers == [1, 2]
    return "Gap rejected; ordered events remain [1, 2]"


def t10():
    with isolated_backend() as client:
        start = event()
        accepted(client, start)
        accepted(client, next_event(start, 2))
        original = snapshot()
        response = client.post("/events", json=next_event(start, 1))
        assert response.status_code == 409, response.json()
        assert response.json()["error"]["code"] == "WRONG_SEQUENCE"
        assert snapshot() == original
        accepted(client, next_event(start, 3))
        integrity(client, start["session_id"], 3)
        numbers = [item["submission"]["sequence_number"] for item in client.get(
            f"/sessions/{start['session_id']}/events"
        ).json()["items"]]
        assert numbers == [1, 2, 3]
    return "Late out-of-order event rejected; stored order remains [1, 2, 3]"


def t11():
    with isolated_backend() as client:
        start = event()
        accepted(client, start)
        original = snapshot()
        candidate = next_event(start, 2)

        # Failure occurs AFTER INSERT INTO events but BEFORE updating the
        # session head. The app must roll back the complete transaction.
        with closing(database.get_connection()) as connection:
            connection.execute("""
                CREATE TRIGGER abort_session_update
                BEFORE UPDATE ON sessions
                WHEN NEW.sequence_number = 2
                BEGIN SELECT RAISE(ABORT, 'INJECTED_SESSION_UPDATE_FAILURE'); END
            """)

        response = client.post("/events", json=candidate)
        assert response.status_code != 201, response.json()
        assert snapshot() == original, "Transaction left partial event or chain update"
        integrity(client, start["session_id"], 1)

        with closing(database.get_connection()) as connection:
            connection.execute("DROP TRIGGER abort_session_update")

        accepted(client, candidate)
        integrity(client, start["session_id"], 2)
    return "Injected post-insert failure rolled back; same event then committed"


def main():
    results = {}
    for name, check in (("T07", t07), ("T08", t08), ("T09", t09),
                        ("T10", t10), ("T11", t11)):
        try:
            details = check()
            results[name] = {"status": "PASS", "check": details}
        except Exception as exc:
            results[name] = {
                "status": "FAIL", "exception_type": type(exc).__name__,
                "message": str(exc)[:300],
            }
        print(f"{name}: {results[name]['status']}")

    report = {
        "scope": "isolated FastAPI TestClient with temporary SQLite databases",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "results": results,
        "overall": "PASS" if all(item["status"] == "PASS" for item in results.values())
                   else "FAIL",
    }
    evidence = ROOT / "evidence" / "T07_T11_results.json"
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Evidence: {evidence}")
    print(f"FINAL RESULT: {report['overall']}")
    return 0 if report["overall"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
