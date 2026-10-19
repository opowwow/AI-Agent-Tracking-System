
"""T15 - Independent verification unavailable."""
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from full_integration import ROOT, URL, HttpBackend, read_api, run_case
from flight_verifier import observe as real_observe


def temporarily_hide_file(context, workspace, *, target_name):
    target = Path(workspace) / target_name
    hidden = target.with_name(target.name + ".temporarily_hidden")
    target.rename(hidden)
    try:
        return real_observe(context, workspace, target_name=target_name)
    finally:
        hidden.rename(target)


with tempfile.TemporaryDirectory(prefix="T15_unavailable_") as folder:
    with patch("full_integration.observe", side_effect=temporarily_hide_file):
        result = run_case(HttpBackend(URL), "allowed", None, None, Path(folder))

session_id = result["session_id"]
events = [
    item["submission"]
    for item in read_api(f"/sessions/{session_id}/events")["items"]
]
audit = read_api(f"/sessions/{session_id}/integrity")
by_type = {event["event_type"]: event for event in events}
observation = by_type["observation"]["payload"]
verification = by_type["verification"]["payload"]

checks = {
    "execution_succeeded":
        by_type["execution_result"]["payload"]["execution_status"]
        == "SUCCEEDED",

    "independent_file_unavailable":
        observation["observation_status"] == "UNAVAILABLE"
        and observation["expected_match"] is None,

    "unavailable_reason_saved":
        observation["reason_code"] == "OBSERVATION_UNAVAILABLE",

    "verdict_unknown":
        verification["verdict"] == "UNKNOWN"
        and verification["reason_code"] == "OBSERVATION_UNAVAILABLE",

    "observation_linked":
        verification["observation_event_id"]
        == by_type["observation"]["event_id"],

    "chain_valid": audit["status"] == "VALID",
}

for name, success in checks.items():
    print(f"{name:32} {'PASS' if success else 'FAIL'}")

status = "PASS" if all(checks.values()) else "FAIL"
print(f"\nT15: {status}")
print("Session ID:", session_id)

evidence = ROOT / "evidence"
evidence.mkdir(exist_ok=True)
(evidence / "T15_results.json").write_text(
    json.dumps({
        "test_id": "T15",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "fault_injection": "File temporarily hidden during real observation",
        "checks": checks,
        "result": status
    }, indent=2) + "\n",
    encoding="utf-8"
)

if status != "PASS":
    raise SystemExit(1)
