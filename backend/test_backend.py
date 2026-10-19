
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

import database
from hashing import STARTING_HASH, calculate_hash
from main import app


SESSION_ID = "5c184e18-7a62-56f4-9ac7-5f1a55181b66"
EVENT_ID = "9d1f80ef-6d14-5368-8ea9-fac82f4eda07"
ACTION_ID = "e2106082-f92b-5edb-9f1f-6e1392d822e0"
FIRST_HASH = "b8de4193513b88c0a0d4896ae18b99e5dbfc2e981451b06734e4e75fbe81be0d"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    database.create_database()

    with TestClient(app) as test_client:
        yield test_client


def start_event():
    return {
        "schema_version": "0.2",
        "session_id": SESSION_ID,
        "event_id": EVENT_ID,
        "sequence_number": 1,
        "timestamp_utc": "2026-10-06T15:00:01.000Z",
        "source_component": "harness",
        "event_type": "session_start",
        "action_id": None,
        "actor_id": "student_demo",
        "agent_id": "scripted_demo",
        "payload": {
            "scenario_id": "allowed",
            "input_mode": "SCRIPTED",
            "fixture_version": "start-1"
        },
        "privacy": {
            "data_classification": "synthetic",
            "redacted_fields": []
        }
    }


def action_event():
    event = start_event()

    event["event_id"] = "81dbb7ed-eee7-5919-b365-c56c425ed040"
    event["sequence_number"] = 2
    event["timestamp_utc"] = "2026-10-06T15:00:02.000Z"
    event["event_type"] = "action_request"
    event["action_id"] = ACTION_ID

    event["payload"] = {
        "validation_status": "ACCEPTED",
        "tool": "write_file",
        "resource_id": "demo_file",
        "request_fingerprint": "eb65950abe1f0c8de7a580dada09d6d73474ff6f5d314132802b02957c3f8cf1",
        "reason_code": "VALID_REQUEST"
    }

    return event


def test_save_event(client):
    response = client.post("/events", json=start_event())

    assert response.status_code == 201

    result = response.json()

    assert result["accepted"] is True
    assert result["committed"] is True
    assert result["event_id"] == EVENT_ID
    assert result["session_id"] == SESSION_ID
    assert result["sequence_number"] == 1
    assert result["canonicalization_version"] == "py-json-v1"
    assert result["event_hash"] == FIRST_HASH
    assert "received_at_utc" in result


def test_reference_hash():
    result = calculate_hash(start_event(), STARTING_HASH)
    assert result == FIRST_HASH


def test_duplicate_event(client):
    client.post("/events", json=start_event())

    response = client.post("/events", json=start_event())

    assert response.status_code == 409
    assert "error" in response.json()


def test_session_starts_first(client):
    response = client.post("/events", json=action_event())

    assert response.status_code == 409


def test_event_order(client):
    client.post("/events", json=start_event())

    event = action_event()
    event["sequence_number"] = 4

    response = client.post("/events", json=event)

    assert response.status_code == 409


def test_empty_actor(client):
    event = start_event()
    event["actor_id"] = ""

    response = client.post("/events", json=event)

    assert response.status_code == 422


def test_observation_needs_match(client):
    event = action_event()

    event["event_type"] = "observation"
    event["source_component"] = "verifier"

    event["payload"] = {
        "method": "independent_file_read",
        "scope_id": "demo_workspace",
        "resource_id": "demo_file",
        "observation_status": "AVAILABLE",
        "expected_match": None,
        "reason_code": "EXPECTED_MATCH"
    }

    response = client.post("/events", json=event)

    assert response.status_code == 422


def test_execution_source(client):
    event = action_event()

    event["event_type"] = "execution_result"
    event["source_component"] = "harness"

    event["payload"] = {
        "request_fingerprint": "a" * 64,
        "execution_status": "SUCCEEDED",
        "reason_code": "SUCCEEDED"
    }

    response = client.post("/events", json=event)

    assert response.status_code == 422


def test_error_format(client):
    response = client.get("/events/not-found")

    assert response.status_code == 404
    assert set(response.json()) == {"error"}
    assert set(response.json()["error"]) == {"code", "message"}


def test_read_events(client):
    client.post("/events", json=start_event())
    client.post("/events", json=action_event())

    sessions = client.get("/sessions").json()["items"]

    assert len(sessions) == 1
    assert sessions[0]["session_id"] == SESSION_ID

    response = client.get(f"/sessions/{SESSION_ID}/events")
    events = response.json()["items"]

    assert len(events) == 2
    assert events[0]["submission"]["sequence_number"] == 1
    assert events[1]["submission"]["sequence_number"] == 2

    response = client.get(f"/events/{EVENT_ID}")

    assert response.json()["submission"] == start_event()
    assert response.json()["metadata"]["event_hash"] == FIRST_HASH


def test_integrity_valid(client):
    client.post("/events", json=start_event())
    client.post("/events", json=action_event())

    response = client.get(f"/sessions/{SESSION_ID}/integrity")

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "VALID"
    assert result["checked_event_count"] == 2
    assert result["reason_code"] == "CHAIN_VALID"


def test_changed_event(client):
    client.post("/events", json=start_event())

    changed = start_event()
    changed["payload"]["scenario_id"] = "changed"

    connection = database.get_connection()

    try:
        connection.execute(
            "UPDATE events SET submission = ? WHERE event_id = ?",
            (json.dumps(changed), EVENT_ID)
        )
        connection.commit()
    finally:
        connection.close()

    response = client.get(f"/sessions/{SESSION_ID}/integrity")
    result = response.json()

    assert result["status"] == "INVALID"
    assert result["reason_code"] == "CHAIN_INVALID"
    assert "checked_event_count" in result


def contract_example(filename):
    folders = [Path.cwd(), Path.home() / "Downloads"]

    for folder in folders:
        for path in folder.glob("Team2 Shared Contracts*.zip"):
            with ZipFile(path) as archive:
                matches = [
                    name for name in archive.namelist()
                    if name.endswith("/contracts/examples/" + filename)
                ]

                if matches:
                    return json.loads(archive.read(matches[0]))

    pytest.skip("Put the Team2 Shared Contracts ZIP in Downloads to run contract tests")


@pytest.mark.parametrize("name", [
    "allowed",
    "denied",
    "invalid_request",
    "approval_granted",
    "approval_rejected",
    "tool_failed",
    "verification_mismatch",
    "observation_unavailable",
])
def test_shared_contract_trace(client, name):
    trace = contract_example(name + "_trace.json")["events"]
    expected_acks = contract_example(name + "_acks.json")

    assert len(trace) == len(expected_acks)

    for event, expected in zip(trace, expected_acks):
        response = client.post("/events", json=event)

        assert response.status_code == 201

        result = response.json()

        for field in (
            "accepted",
            "committed",
            "event_id",
            "session_id",
            "sequence_number",
            "event_hash",
            "canonicalization_version",
        ):
            assert result[field] == expected[field]

    session_id = trace[0]["session_id"]

    response = client.get(f"/sessions/{session_id}/events")

    assert response.status_code == 200
    assert [item["submission"] for item in response.json()["items"]] == trace

    response = client.get(f"/sessions/{session_id}/integrity")

    assert response.status_code == 200
    assert response.json()["status"] == "VALID"
    assert response.json()["checked_event_count"] == len(trace)
    assert response.json()["reason_code"] == "CHAIN_VALID"


@pytest.mark.parametrize("filename", [
    "available_observation_null_match.json",
    "event_missing_actor.json",
    "event_bad_date.json",
    "event_extra_hash.json",
    "event_wrong_version.json",
    "event_zero_sequence.json",
    "event_sequence_bool.json",
    "session_with_action_id.json",
    "action_without_action_id.json",
    "event_raw_content.json",
])
def test_invalid_contract_examples(client, filename):
    event = contract_example(filename)

    response = client.post("/events", json=event)

    assert response.status_code == 422
    assert "error" in response.json()
