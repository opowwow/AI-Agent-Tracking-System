"""
End-to-end integration check: Dawson's security component + Shane's recorder/gate/executor
(with shane_security_integration.patch applied) + Owen's backend.

Runs Shane's own demo flow (shane_component.demo.run) for each scenario, then reads the
stored events back from Owen's API and checks them with Mustafa's contract checker.

Usage (Python 3.10+; Owen's requirements installed: fastapi, uvicorn, pydantic, httpx):

    python integration_check.py \
        --dawson   path/to/dawson_security          (outer folder, contains the dawson_security package)
        --shane    path/to/Shane_Recorder_Executor  (with the patch applied)
        --owen     path/to/Capstone_Backend         (runs in-process on a temporary database)
        --contracts "path/to/Team2 Shared Contracts/contracts"

    Add --backend http://127.0.0.1:8000 to post to a running backend instead of in-process.

The verifier step is still Shane's local stand-in (not Mustafa's independent verifier).
Exit code 0 only if every check passes.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

SCENARIOS = [
    # name, scenario_id, proposed request override, operator answer, expect executed, expect decision
    ("allowed", "allowed", None, None, True, "ALLOW"),
    ("denied", "denied", None, None, False, "DENY"),
    ("approval_granted", "approval_granted", None, "approve", True, "REQUIRE_APPROVAL"),
    ("approval_rejected", "approval_rejected", None, "reject", False, "REQUIRE_APPROVAL"),
    ("invalid_request", "allowed",
     {"tool": "write_file", "resource_id": "demo_file", "arguments": {"content": "x"}, "path": "../private"},
     None, False, None),
    ("unknown_scenario", "S01", None, None, False, "DENY"),
]


def load_checker(contracts: Path):
    spec = importlib.util.spec_from_file_location("team_check_contract", contracts / "check_contract.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dawson", required=True, type=Path)
    ap.add_argument("--shane", required=True, type=Path)
    ap.add_argument("--owen", type=Path)
    ap.add_argument("--contracts", required=True, type=Path)
    ap.add_argument("--backend", help="URL of a running backend instead of in-process")
    args = ap.parse_args()
    if not args.backend and not args.owen:
        ap.error("give --owen (in-process) or --backend URL")

    sys.path[:0] = [str(args.dawson.resolve()), str(args.shane.resolve())]
    from shane_component.core import HttpBackend
    from shane_component.demo import run

    cc = load_checker(args.contracts)

    if args.backend:
        import urllib.request
        backend = HttpBackend(args.backend)
        def get(path):
            with urllib.request.urlopen(args.backend.rstrip("/") + path, timeout=5) as r:
                return json.loads(r.read().decode("utf-8"))
        client_ctx = None
    else:
        sys.path.insert(0, str(args.owen.resolve()))
        import database
        database.DATABASE_PATH = Path(tempfile.mkdtemp()) / "events.db"
        from fastapi.testclient import TestClient
        import main as owen_main
        client_ctx = TestClient(owen_main.app)
        client = client_ctx.__enter__()

        class InProcessBackend:
            def post_event(self, envelope):
                r = client.post("/events", json=envelope)
                if r.status_code != 201:
                    raise RuntimeError(f"backend returned {r.status_code}")
                return r.json()
        backend = InProcessBackend()
        def get(path):
            return client.get(path).json()

    all_ok = True
    print(f"{'scenario':18s} {'decision':17s} {'executed':9s} {'final file':20s} checks")
    try:
        for name, scenario_id, request, answer, expect_exec, expect_decision in SCENARIOS:
            workspace = Path(tempfile.mkdtemp())
            prompt = (lambda _a=answer: (lambda _: _a))() if answer else None
            out = run(workspace, backend, scenario_id=scenario_id, proposed_request=request,
                      approval_prompt=prompt)
            stored = [item["submission"] for item in get(f"/sessions/{out['session_id']}/events")["items"]]
            integrity = get(f"/sessions/{out['session_id']}/integrity")
            decisions = [e["payload"]["decision"] for e in stored if e["event_type"] == "permission_decision"]
            approvals = [e["payload"] for e in stored if e["event_type"] == "human_approval"]
            executed = out["execution"]["execution_status"] == "SUCCEEDED"

            problems = []
            try:
                cc.check_complete_fixture(stored)
            except Exception as e:
                problems.append(f"contract trace: {e}")
            if stored != out["events"]:
                problems.append("stored events differ from what was submitted")
            if integrity.get("status") != "VALID":
                problems.append(f"integrity {integrity.get('status')}")
            if executed != expect_exec:
                problems.append("execution mismatch")
            if (decisions[0] if decisions else None) != expect_decision:
                problems.append("decision mismatch")
            if any("action_id" in a for a in approvals):
                problems.append("approval payload has action_id")
            want_file = "status=complete\n" if expect_exec else "status=pending\n"
            if out["final_content"] != want_file:
                problems.append("file state mismatch")

            all_ok &= not problems
            print(f"{name:18s} {str(decisions[0] if decisions else 'none (rejected)'):17s} "
                  f"{str(executed):9s} {out['final_content']!r:20s} "
                  f"{'PASS (trace OK, chain VALID)' if not problems else 'FAIL: ' + '; '.join(problems)}")
    finally:
        if client_ctx is not None:
            client_ctx.__exit__(None, None, None)

    print("\nALL INTEGRATION CHECKS PASS" if all_ok else "\nSOME INTEGRATION CHECKS FAILED")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
