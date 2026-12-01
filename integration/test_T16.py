r"""T16: bounded hash-chain tamper checks and explicit undetectable limits.

Copy to integration/test_T16.py. Run from Capstone_Integration root:
    .\.venv\Scripts\python.exe integration\test_T16.py

Each tamper case uses a disposable COPY of the isolated seeded SQLite DB.
The project's existing backend DB and other evidence are never modified.
"""

import json
import sqlite3
import sys
import tempfile
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "integration")]

from fastapi.testclient import TestClient

import database
import full_integration
from hashing import STARTING_HASH, calculate_hash, canonical_json, load_json


class ClientBackend:
    def __init__(self, client):
        self.client = client

    def post_event(self, submission):
        response = self.client.post("/events", json=submission)
        assert response.status_code == 201, response.status_code
        return response.json()


def clone_db(source, target):
    with closing(sqlite3.connect(source)) as existing, closing(sqlite3.connect(target)) as copy:
        existing.backup(copy)


def ordered_events(connection, session_id):
    return connection.execute(
        "SELECT * FROM events WHERE session_id = ? ORDER BY sequence_number",
        (session_id,),
    ).fetchall()


def mutate(connection, session_id, operation):
    rows = ordered_events(connection, session_id)
    assert len(rows) >= 6

    if operation == "content_modified":
        row = rows[1]  # A structurally valid action_request, stale hash.
        submission = load_json(row["submission"])
        submission["payload"]["reason_code"] = "ALTERED"
        connection.execute(
            "UPDATE events SET submission = ? WHERE event_id = ?",
            (canonical_json(submission), row["event_id"]),
        )

    elif operation == "middle_deleted":
        connection.execute(
            "DELETE FROM events WHERE event_id = ?", (rows[2]["event_id"],)
        )

    elif operation == "middle_inserted":
        # Make room for a real row at sequence 3, without rebuilding later
        # links. The inserted row itself has a matching hash.
        connection.execute(
            "UPDATE events SET sequence_number = sequence_number + 100 "
            "WHERE session_id = ? AND sequence_number >= 3", (session_id,),
        )
        connection.execute(
            "UPDATE events SET sequence_number = sequence_number - 99 "
            "WHERE session_id = ? AND sequence_number >= 103", (session_id,),
        )
        previous = rows[1]["event_hash"]
        submission = load_json(rows[1]["submission"])
        submission["event_id"] = str(uuid.uuid4())
        submission["sequence_number"] = 3
        connection.execute(
            """INSERT INTO events (
                 event_id, session_id, sequence_number, event_type, submission,
                 previous_hash, event_hash, canonicalization_version,
                 received_at_utc) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (submission["event_id"], session_id, 3,
             submission["event_type"], canonical_json(submission), previous,
             calculate_hash(submission, previous),
             rows[1]["canonicalization_version"], rows[1]["received_at_utc"]),
        )
        connection.execute(
            "UPDATE sessions SET sequence_number = sequence_number + 1 "
            "WHERE session_id = ?", (session_id,),
        )

    elif operation == "middle_reordered":
        # Swap two stored sequence positions. Keep each original submission.
        a, b = rows[2], rows[3]
        connection.execute(
            "UPDATE events SET sequence_number = -1 WHERE event_id = ?",
            (a["event_id"],),
        )
        connection.execute(
            "UPDATE events SET sequence_number = ? WHERE event_id = ?",
            (a["sequence_number"], b["event_id"]),
        )
        connection.execute(
            "UPDATE events SET sequence_number = ? WHERE event_id = ?",
            (b["sequence_number"], a["event_id"]),
        )

    elif operation == "tail_deleted_unadjusted":
        assert rows[-1]["event_type"] == "session_end"
        connection.execute(
            "DELETE FROM events WHERE event_id = ?", (rows[-1]["event_id"],)
        )

    elif operation == "tail_pruned_with_session_rewrite":
        # A privileged writer also edits session metadata coherently. VALID
        # means the remaining prefix is consistent; it cannot prove closure.
        assert rows[-1]["event_type"] == "session_end"
        connection.execute(
            "DELETE FROM events WHERE event_id = ?", (rows[-1]["event_id"],)
        )
        connection.execute(
            """UPDATE sessions SET sequence_number = ?, last_hash = ?,
               closed = 0, run_status = NULL WHERE session_id = ?""",
            (rows[-2]["sequence_number"], rows[-2]["event_hash"], session_id),
        )

    elif operation == "privileged_whole_chain_rewrite":
        # Recompute every chain hash and the saved session head after editing
        # a valid payload. This is a documented limit, not a PASS claim that
        # all tampering is detectable.
        previous = STARTING_HASH
        for index, row in enumerate(rows):
            submission = load_json(row["submission"])
            if index == 1:
                submission["payload"]["reason_code"] = "REWRITTEN"
            digest = calculate_hash(submission, previous)
            connection.execute(
                """UPDATE events SET submission = ?, previous_hash = ?,
                   event_hash = ? WHERE event_id = ?""",
                (canonical_json(submission), previous, digest, row["event_id"]),
            )
            previous = digest
        connection.execute(
            "UPDATE sessions SET last_hash = ? WHERE session_id = ?",
            (previous, session_id),
        )
    else:
        raise ValueError("unknown T16 operation")

    connection.commit()


def main():
    old_path = database.DATABASE_PATH
    checks = {}
    observed = {}
    failure_type = None
    try:
        with tempfile.TemporaryDirectory(prefix="capstone_T16_") as folder:
            temp = Path(folder)
            seed_path = temp / "seed.db"
            database.DATABASE_PATH = seed_path
            database.create_database()
            from main import app

            with TestClient(app) as client:
                result = full_integration.run_case(
                    ClientBackend(client), "allowed", None, None,
                    temp / "fixture",
                )
                session_id = result["session_id"]
                response = client.get(f"/sessions/{session_id}/integrity")
                assert response.status_code == 200
                checks["baseline_valid"] = response.json()["status"] == "VALID"

            expected = {
                "content_modified": "INVALID",
                "middle_deleted": "INVALID",
                "middle_inserted": "INVALID",
                "middle_reordered": "INVALID",
                "tail_deleted_unadjusted": "INVALID",
                "tail_pruned_with_session_rewrite": "VALID",
                "privileged_whole_chain_rewrite": "VALID",
            }
            for operation, wanted in expected.items():
                copy_path = temp / (operation + ".db")
                clone_db(seed_path, copy_path)
                database.DATABASE_PATH = copy_path
                with closing(sqlite3.connect(copy_path)) as connection:
                    connection.row_factory = sqlite3.Row
                    mutate(connection, session_id, operation)
                with TestClient(app) as client:
                    response = client.get(f"/sessions/{session_id}/integrity")
                    status = (response.json().get("status")
                              if response.status_code == 200 else "UNAVAILABLE")
                    observed[operation] = status
                    checks[operation] = status == wanted
                    if operation == "tail_pruned_with_session_rewrite":
                        sessions = client.get("/sessions")
                        assert sessions.status_code == 200
                        item = next(x for x in sessions.json()["items"]
                                    if x["session_id"] == session_id)
                        checks[operation] &= (
                            item["closure_present"] is False
                            and item["run_status"] is None
                        )
    except Exception as exc:
        failure_type = type(exc).__name__
    finally:
        database.DATABASE_PATH = old_path

    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")
    if failure_type:
        print("test_setup: FAIL (" + failure_type + ")")
    overall = "PASS" if (not failure_type and len(checks) == 8
                         and all(checks.values())) else "FAIL"

    evidence = ROOT / "evidence" / "T16_results.json"
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(json.dumps({
        "test_id": "T16",
        "result": overall,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "observed_integrity": observed,
        "failure_type": failure_type,
        "scope": "disposable database copies; seeded scripted session",
        "limits": [
            "A coherently removed tail with updated session metadata can remain VALID but without closure.",
            "A privileged whole-chain rewrite with recomputed hashes can remain VALID.",
            "VALID does not establish original truth or complete capture.",
        ],
    }, indent=2) + "\n", encoding="utf-8")
    print("Evidence:", evidence)
    print("T16:", overall)
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
