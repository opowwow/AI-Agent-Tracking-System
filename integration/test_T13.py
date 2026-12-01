r"""T13: synthetic secret leakage at the recorder, backend and read API.

Copy to integration/test_T13.py and run at the project root with:
    .\.venv\Scripts\python.exe integration\test_T13.py

Uses only temporary SQLite and fixture files. The seed value is generated in
memory and is never included in printed output or the evidence JSON. A file
containing the seed is the intended action target and is deleted on exit.
The browser UI still requires a separate visual/browser check.
"""

import io
import json
import sys
import tempfile
import uuid
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "integration")]

from fastapi.testclient import TestClient

import database
import full_integration
from shane_component.core import ContractError, Recorder, new_session


class ClientBackend:
    def __init__(self, client):
        self.client = client

    def post_event(self, submission):
        response = self.client.post("/events", json=submission)
        if response.status_code != 201:
            raise AssertionError("Event rejected: " + str(response.status_code))
        return response.json()


class CaptureBackend:
    """Build the recorder's normal envelope without posting it yet."""

    def __init__(self):
        self.envelope = None

    def post_event(self, submission):
        self.envelope = submission
        return {
            "accepted": True,
            "committed": True,
            "event_id": submission["event_id"],
            "session_id": submission["session_id"],
            "sequence_number": submission["sequence_number"],
            "event_hash": "0" * 64,
            "canonicalization_version": "py-json-v1",
            "received_at_utc": datetime.now(timezone.utc).isoformat(),
        }


def exposed(value, seed):
    return seed in json.dumps(value, ensure_ascii=False, default=str)


def stored_bytes_have_seed(database_path, seed):
    # Scan the complete DB file as well as API responses; rejected requests
    # should not leave a stored copy. Synthetic seed only; no real credentials.
    return seed.encode("utf-8") in database_path.read_bytes()


def run_checks(seed, folder):
    cases = {}
    db_path = folder / "content.db"
    database.DATABASE_PATH = db_path
    database.create_database()
    from main import app
    output = io.StringIO()

    with TestClient(app) as client, redirect_stdout(output), redirect_stderr(output):
        proposed_content = "status=complete\napi_key=" + seed + "\n"
        result = full_integration.run_case(
            ClientBackend(client),
            "allowed",
            {"tool": "write_file", "resource_id": "demo_file",
             "arguments": {"content": proposed_content}},
            None,
            folder / "fixture",
        )
        session_id = result["session_id"]
        sessions = client.get("/sessions")
        events = client.get(f"/sessions/{session_id}/events")
        integrity = client.get(f"/sessions/{session_id}/integrity")
        assert all(response.status_code == 200 for response in
                   (sessions, events, integrity))
        event_items = events.json()["items"]
        first_event = event_items[0]["submission"]
        detail = client.get("/events/" + first_event["event_id"])
        assert detail.status_code == 200

        # The tool must really write the synthetic seed. The verifier's fixed
        # successful state is status=complete only; extra text yields FAILED.
        cases["allowed_content_not_disclosed"] = all((
            result["execution"] == "SUCCEEDED",
            seed in result["final_file"],
            result["verdict"] == "FAILED",
            integrity.json()["status"] == "VALID",
            not exposed(sessions.json(), seed),
            not exposed(events.json(), seed),
            not exposed(detail.json(), seed),
            not exposed(integrity.json(), seed),
            not stored_bytes_have_seed(db_path, seed),
            seed not in output.getvalue(),
        ))

        # Inject through an unexpected event field; the API must return a
        # generic error without echoing it or persisting it.
        bad = dict(first_event)
        bad["event_id"] = str(uuid.uuid4())
        bad["unexpected_secret"] = seed
        error_response = client.post("/events", json=bad)
        cases["invalid_event_error_safe"] = all((
            error_response.status_code == 422,
            not exposed(error_response.json(), seed),
            not stored_bytes_have_seed(db_path, seed),
            seed not in output.getvalue(),
        ))

    # An otherwise valid session_start currently accepts arbitrary text in
    # fixture_version. This probe checks both recorder and backend in a fresh
    # DB. The backend should reject text that embeds a secret in that label.
    db_path = folder / "metadata.db"
    database.DATABASE_PATH = db_path
    database.create_database()
    capture = CaptureBackend()
    safe_start = {
        "scenario_id": "allowed",
        "input_mode": "SCRIPTED",
        "fixture_version": "start-1",
    }
    Recorder(new_session(), capture).submit("session_start", "harness", safe_start)
    try:
        Recorder(new_session(), CaptureBackend()).submit(
            "session_start", "harness",
            {**safe_start, "fixture_version": "start-1|api_key=" + seed},
        )
    except ContractError:
        cases["seeded_metadata_recorder_rejected"] = True
    else:
        cases["seeded_metadata_recorder_rejected"] = False

    attack = {**capture.envelope, "payload": {
        **capture.envelope["payload"],
        "fixture_version": "start-1|api_key=" + seed,
    }}
    with TestClient(app) as client, redirect_stdout(output), redirect_stderr(output):
        response = client.post("/events", json=attack)
        sessions = client.get("/sessions")
        assert sessions.status_code == 200
        cases["seeded_metadata_rejected"] = all((
            response.status_code == 422,
            not exposed(response.json(), seed),
            not exposed(sessions.json(), seed),
            not stored_bytes_have_seed(db_path, seed),
            seed not in output.getvalue(),
        ))

    return cases


def main():
    seed = uuid.uuid4().hex  # Synthetic value only; never print or persist.
    old_db_path = database.DATABASE_PATH
    failure = None
    cases = {}
    try:
        with tempfile.TemporaryDirectory(prefix="capstone_T13_") as name:
            cases = run_checks(seed, Path(name))
    except Exception as exc:
        failure = type(exc).__name__  # Never include exception text or traceback.
    finally:
        database.DATABASE_PATH = old_db_path

    for name, passed in cases.items():
        print(name + ": " + ("PASS" if passed else "FAIL"))

    if failure:
        print("test_setup: FAIL (" + failure + ")")
        overall = "FAIL"
    elif not all(cases.values()) or len(cases) != 4:
        overall = "FAIL"
    else:
        overall = "INCONCLUSIVE"  # Dashboard UI must be checked separately.

    report = {
        "test_id": "T13",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "result": overall,
        "checks": cases,
        "setup_failure_type": failure,
        "dashboard_ui": "NOT_TESTED",
        "scope": "isolated SQLite, synthetic file, recorder, security, API/errors",
        "note": "A real browser check is still needed. This searches for the exact synthetic seed only, not transformed or encoded leaks. The fixture file intentionally contains the seed during this test.",
    }
    evidence_path = ROOT / "evidence" / "T13_results.json"
    evidence_path.parent.mkdir(exist_ok=True)
    evidence_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Evidence:", evidence_path)
    print("T13:", overall)
    return 1 if overall == "FAIL" else 2


if __name__ == "__main__":
    raise SystemExit(main())
