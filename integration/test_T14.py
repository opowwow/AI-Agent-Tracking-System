
"""T14 - Independent verification catches an incorrect final state."""

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from full_integration import (
    FileFixture, HttpBackend, ROOT, URL, read_api, run_case
)

original_execute = FileFixture.execute
executor_calls = []


def change_file_after_success(self, request, gate):
    result = original_execute(self, request, gate)
    executor_calls.append(result["execution_status"])

    if result["execution_status"] == "SUCCEEDED":
        # Inject an incorrect final state in the temporary test file.
        self.target.write_text(
            "status=incorrect\n", encoding="utf-8"
        )

    return result


with tempfile.TemporaryDirectory(prefix="T14_mismatch_") as folder:
    with patch.object(FileFixture, "execute", change_file_after_success):
        outcome = run_case(
            HttpBackend(URL), "allowed", None, None, Path(folder)
        )

session_id = outcome["session_id"]

saved = read_api(
    f"/sessions/{session_id}/events"
)["items"]

events = [item["submission"] for item in saved]

audit = read_api(
    f"/sessions/{session_id}/integrity"
)

by_type = {
    event["event_type"]: event for event in events
}

checks = {
    "protected_executor_ran":
        executor_calls == ["SUCCEEDED"],

    "execution_result_saved":
        by_type["execution_result"]["payload"]["execution_status"]
        == "SUCCEEDED",

    "wrong_final_state_injected":
        outcome["final_file"] == "status=incorrect\n",

    "independent_observation_mismatch": (
        by_type["observation"]["source_component"] == "verifier"
        and by_type["observation"]["payload"]["observation_status"]
        == "AVAILABLE"
        and by_type["observation"]["payload"]["expected_match"]
        is False
        and by_type["observation"]["payload"]["reason_code"]
        == "EXPECTED_MISMATCH"
    ),

    "failed_verdict_saved": (
        by_type["verification"]["source_component"] == "verifier"
        and by_type["verification"]["payload"]["verdict"]
        == "FAILED"
        and by_type["verification"]["payload"]["observation_event_id"]
        == by_type["observation"]["event_id"]
    ),

    "session_closed":
        by_type["session_end"]["payload"]["run_status"]
        == "COMPLETE",

    "stored_hash_chain_valid":
        audit["status"] == "VALID",
}

for name, passed in checks.items():
    print(f"{name:35} {'PASS' if passed else 'FAIL'}")

result = "PASS" if all(checks.values()) else "FAIL"

print(f"\nT14: {result}")
print("Dashboard session ID:", session_id)

evidence = ROOT / "evidence"
evidence.mkdir(exist_ok=True)

report = {
    "test_id": "T14",
    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    "session_id": session_id,
    "fault_injection": "Incorrect final file after successful action",
    "expected_execution": "SUCCEEDED",
    "expected_verification": "FAILED",
    "observed_verification":
        by_type["verification"]["payload"]["verdict"],
    "integrity": audit["status"],
    "checks": checks,
    "result": result,
}

output = evidence / "T14_results.json"
output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

print("Evidence saved:", output)

if result != "PASS":
    raise SystemExit(1)
