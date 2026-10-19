
"""T05 - Backend unavailable before protected action."""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [
    str(ROOT / "recorder"),
    str(ROOT / "security")
]

from shane_component.core import (
    FileFixture, HttpBackend, RecordingStopped
)
from shane_component.demo import run

URL = "http://127.0.0.1:8000"


class OutageBeforeAction:
    def __init__(self):
        self.online = HttpBackend(URL)
        self.attempted = []
        self.session_id = None

    def post_event(self, event):
        self.session_id = event["session_id"]
        self.attempted.append(event["event_type"])

        # Simulate backend failure before the action can run.
        if event["event_type"] == "permission_decision":
            raise ConnectionError("INJECTED_BACKEND_UNAVAILABLE")

        return self.online.post_event(event)


backend = OutageBeforeAction()
executor_calls = []


def tracked_executor(self, request, gate):
    executor_calls.append(request)
    raise AssertionError("Protected executor was called")


with tempfile.TemporaryDirectory(prefix="T05_") as folder:
    workspace = Path(folder)

    with patch.object(FileFixture, "execute", tracked_executor):
        try:
            run(workspace, backend=backend, scenario_id="allowed")
        except RecordingStopped as exc:
            stopped_error = str(exc)
        else:
            raise AssertionError("Recorder did not stop")

    final_state = (workspace / "demo.txt").read_text(
        encoding="utf-8"
    )


with urlopen(
    f"{URL}/sessions/{backend.session_id}/events",
    timeout=10
) as response:
    events = [
        item["submission"]["event_type"]
        for item in json.load(response)["items"]
    ]


checks = {
    "recorder_stopped":
        stopped_error == "STORAGE_UNCERTAIN_NO_RETRY",

    "failed_before_execution":
        backend.attempted == [
            "session_start",
            "action_request",
            "permission_decision"
        ],

    "only_confirmed_events_stored":
        events == ["session_start", "action_request"],

    "executor_not_called":
        len(executor_calls) == 0,

    "file_unchanged":
        final_state == "status=pending\n"
}


for label, ok in checks.items():
    print(f"{label:29} {'PASS' if ok else 'FAIL'}")

result = "PASS" if all(checks.values()) else "FAIL"
print(f"\nT05: {result}")

if result != "PASS":
    raise SystemExit(1)
