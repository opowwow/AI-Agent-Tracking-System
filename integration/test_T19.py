
"""T19 - Uncertain storage acknowledgements must block execution."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "recorder"), str(ROOT / "security")]

from shane_component.core import FileFixture, HttpBackend, RecordingStopped
from shane_component.demo import run

URL = "http://127.0.0.1:8000"


class FaultyAcknowledgement:
    def __init__(self, fault):
        self.real = HttpBackend(URL)
        self.fault = fault
        self.session_id = None
        self.attempted = []

    def post_event(self, event):
        self.session_id = event["session_id"]
        self.attempted.append(event["event_type"])

        if event["event_type"] != "permission_decision":
            return self.real.post_event(event)

        if self.fault == "timeout":
            raise TimeoutError("INJECTED_ACK_TIMEOUT")

        acknowledgement = self.real.post_event(event)

        if self.fault == "wrong_event_id":
            acknowledgement["event_id"] = (
                "00000000-0000-0000-0000-000000000000"
            )
        elif self.fault == "missing_ack":
            return None

        return acknowledgement


outcomes = {}

for fault in ("timeout", "wrong_event_id", "missing_ack"):
    backend = FaultyAcknowledgement(fault)
    executor_calls = []

    def executor_spy(self, request, gate):
        executor_calls.append(request)
        raise AssertionError("Executor must never run")

    with tempfile.TemporaryDirectory(prefix="T19_" + fault + "_") as folder:
        with patch.object(FileFixture, "execute", executor_spy):
            try:
                run(Path(folder), backend=backend, scenario_id="allowed")
                stopped = False
            except RecordingStopped as exc:
                stopped = str(exc) == "STORAGE_UNCERTAIN_NO_RETRY"

        unchanged = (
            (Path(folder) / "demo.txt").read_text(encoding="utf-8")
            == "status=pending\n"
        )

    with urlopen(
        f"{URL}/sessions/{backend.session_id}/events", timeout=10
    ) as response:
        stored = [
            item["submission"]["event_type"]
            for item in json.load(response)["items"]
        ]

    expected = ["session_start", "action_request"]
    if fault != "timeout":
        expected.append("permission_decision")

    passed = all((
        stopped,
        not executor_calls,
        unchanged,
        backend.attempted == [
            "session_start", "action_request", "permission_decision"
        ],
        stored == expected
    ))

    outcomes[fault] = {
        "status": "PASS" if passed else "FAIL",
        "session_id": backend.session_id,
        "stored_events": stored,
        "executor_called": bool(executor_calls),
        "file_unchanged": unchanged
    }

    print(f"{fault:18} {'PASS' if passed else 'FAIL'}")

success = all(item["status"] == "PASS" for item in outcomes.values())
print(f"\nT19: {'PASS' if success else 'FAIL'}")

evidence = ROOT / "evidence"
evidence.mkdir(exist_ok=True)

(evidence / "T19_results.json").write_text(
    json.dumps({"test_id": "T19", "results": outcomes}, indent=2),
    encoding="utf-8"
)

if not success:
    raise SystemExit(1)
