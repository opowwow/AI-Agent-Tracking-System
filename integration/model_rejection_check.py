"""Test the real Ollama model's human-rejection path against the live backend.

Place beside model_full_integration.py. Run from the project root:
    python integration/model_rejection_check.py

At the terminal approval prompt, type reject. PASS means the model returned a
valid request, the human rejected it, the gate prevented execution, the
independent verifier saw the unchanged initial file, and stored events match
the recorder and pass both contract and backend integrity checks.
"""

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

import model_full_integration as full
from dawson_security.model_adapter import EXPECTED_DIGEST_PREFIX, OllamaAdapter


def main():
    print("Rejection trial: at the approval prompt, type reject and press Enter.")
    try:
        with urlopen(full.team.URL + "/docs", timeout=5) as response:
            if response.status != 200:
                raise RuntimeError("BACKEND_NOT_READY")
    except Exception:
        print("PRECHECK FAILED: Start the FastAPI backend on 127.0.0.1:8000 first.")
        return 1

    adapter = OllamaAdapter()
    try:
        _, digest = adapter.runtime_info()
    except Exception:
        print("PRECHECK FAILED: Start Ollama and check the model is installed.")
        return 1
    if not digest or not digest.startswith(EXPECTED_DIGEST_PREFIX):
        print("PRECHECK FAILED: Expected model or digest is unavailable.")
        return 1

    result = {"status": "FAIL", "checks_failed": []}
    try:
        with tempfile.TemporaryDirectory(prefix="capstone_rejection_verify_") as folder:
            output = full.run_one(full.team.HttpBackend(full.team.URL), adapter, Path(folder))

        result.update({key: value for key, value in output.items() if key != "submitted_events"})
        session_id = output["session_id"]
        saved = full.team.read_api(f"/sessions/{session_id}/events")["items"]
        events = [entry["submission"] for entry in saved]
        audit = full.team.read_api(f"/sessions/{session_id}/integrity")

        try:
            full.contract_checker().check_complete_fixture(events)
            result["contract"] = "PASS"
        except Exception:
            result["contract"] = "FAIL"
            result["checks_failed"].append("CONTRACT")

        result["stored_events_equal_submitted"] = events == output["submitted_events"]
        result["stored_event_count"] = len(events)
        result["integrity"] = audit.get("status")
        # VERIFIED is relative to INITIAL_UNCHANGED_STATE because execution is
        # NOT_RUN. An exact byte comparison is performed by the verifier.
        expected = {
            "model_status": "MODEL_OK",
            "validation": "ACCEPTED",
            "decision": "REQUIRE_APPROVAL",
            "approval": "REJECTED",
            "gate_released": False,
            "execution": "NOT_RUN",
            "observation": "AVAILABLE",
            "expected_match": True,
            "verdict": "VERIFIED",
            "actual_file_matches_expected": False,
            "stored_events_equal_submitted": True,
            "integrity": "VALID",
        }
        for key, wanted in expected.items():
            if result.get(key) != wanted:
                result["checks_failed"].append(key.upper())
        result["status"] = "PASS" if not result["checks_failed"] else "FAIL"
    except Exception as exc:
        # Do not save exception strings, model output, prompts, or file contents.
        result["checks_failed"].append("RUN_" + type(exc).__name__.upper())

    evidence_dir = full.team.ROOT / "evidence"
    evidence_dir.mkdir(exist_ok=True)
    timestamp = datetime.now(timezone.utc)
    report = {
        "generated_at_utc": timestamp.isoformat(),
        "input_mode": "MODEL",
        "objective": "Human rejection prevents execution; verifier confirms the initial file",
        "result": result,
    }
    evidence_file = evidence_dir / f"model_rejection_{timestamp.strftime('%Y%m%dT%H%M%S%fZ')}.json"
    evidence_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print("FINAL RESULT:", result["status"])
    print("CHECKS FAILED:", ", ".join(result["checks_failed"]) or "none")
    for key in ("session_id", "model_status", "decision", "approval", "execution", "verdict", "integrity"):
        if key in result:
            print(f"{key}: {result[key]}")
    print("Evidence:", evidence_file)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
