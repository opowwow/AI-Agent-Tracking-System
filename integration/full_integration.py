
"""Full integration test using the real independent file verifier."""

import importlib.util
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [
    str(ROOT / part)
    for part in ("recorder", "security", "verifier")
]

from shane_component.core import (
    FileFixture, Gate, HttpBackend, Recorder, new_session
)
from dawson_security.approval import ApprovalLedger, request_approval
from dawson_security.authorizer import HarnessContext, load_policy
from dawson_security.release import check_release, tool_request
from dawson_security.security import process_request
from flight_verifier import VerificationInput, observe

URL = "http://127.0.0.1:8000"

SCENARIOS = [
    ("allowed", "allowed", None, None, "ALLOW", True),
    ("denied", "denied", None, None, "DENY", False),
    ("approval_granted", "approval_granted", None, "approve",
     "REQUIRE_APPROVAL", True),
    ("approval_rejected", "approval_rejected", None, "reject",
     "REQUIRE_APPROVAL", False),
    ("invalid_request", "allowed", {
        "tool": "write_file",
        "resource_id": "demo_file",
        "arguments": {"content": "x"},
        "path": "../private"
    }, None, None, False),
    ("unknown_scenario", "S01", None, None, "DENY", False),
]


def read_api(path):
    with urlopen(URL + path, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def run_case(backend, scenario_id, override, approval_answer, workspace):
    policy = load_policy()
    ledger = ApprovalLedger()
    fixture = FileFixture(workspace)
    fixture.reset()

    session = new_session(
        scope_id=policy.scope_id,
        policy_version=policy.policy_version,
        actor_id="student_demo",
        agent_id="scripted_demo"
    )

    context = HarnessContext(
        session.session_id,
        session.action_id,
        session.actor_id,
        session.agent_id,
        scenario_id
    )

    recorder = Recorder(session, backend)
    gate = Gate(session)

    request = override if override is not None else {
        "tool": "write_file",
        "resource_id": "demo_file",
        "arguments": {"content": fixture.expected_content}
    }

    recorder.submit("session_start", "harness", {
        "scenario_id": scenario_id,
        "input_mode": "SCRIPTED",
        "fixture_version": "start-1"
    })

    security = process_request(request, context, policy)

    recorder.submit(
        "action_request",
        "harness",
        security.action_request_payload,
        session.action_id
    )

    released = False
    fingerprint = None
    approval = None

    if security.permission_decision_payload is not None:
        decision = security.permission_decision_payload
        fingerprint = decision["request_fingerprint"]

        recorder.submit(
            "permission_decision", "security",
            decision, session.action_id
        )

        if decision["decision"] == "REQUIRE_APPROVAL":
            approval = request_approval(
                decision_payload=decision,
                trusted_request=security.trusted_request,
                ledger=ledger,
                approver_id=policy.approver_id,
                prompt=lambda _: approval_answer,
                show=lambda _: None
            )

            recorder.submit(
                "human_approval", "security",
                approval, session.action_id
            )

        trusted_tool = tool_request(security.trusted_request)

        released = gate.release(
            trusted_tool,
            fingerprint,
            decision,
            approval,
            recorder,
            security_check=lambda req, dec, app: check_release(
                req, context, policy, dec, app, ledger
            ).released
        )

    if released:
        execution = fixture.execute(trusted_tool, gate)
        source = (
            "executor"
            if execution["execution_status"] != "NOT_RUN"
            else "harness"
        )
    else:
        execution = {
            "execution_status": "NOT_RUN",
            "reason_code": "NOT_RUN"
        }
        source = "harness"

    recorder.submit(
        "execution_result",
        source,
        {"request_fingerprint": fingerprint, **execution},
        session.action_id
    )

    # Independent verification reads the actual test file.
    expected_condition = (
        "SUCCESSFUL_FINAL_STATE"
        if released else "INITIAL_UNCHANGED_STATE"
    )

    trusted = VerificationInput(
        fixture_version="start-1",
        session_id=session.session_id,
        action_id=session.action_id,
        scope_id=policy.scope_id,
        resource_id="demo_file",
        expected_condition=expected_condition
    )

    try:
        independent = observe(
            trusted, workspace, target_name=fixture.file_name
        )

        observation = independent.observation_payload()

        observation_event = recorder.submit(
            "observation",
            "verifier",
            observation,
            session.action_id
        )

        verification = independent.verification_payload(
            observation_event["event_id"]
        )

        recorder.submit(
            "verification",
            "verifier",
            verification,
            session.action_id
        )

    except Exception:
        if not recorder.stopped:
            try:
                recorder.submit("session_end", "recorder", {
                    "run_status": "INCOMPLETE",
                    "reason_code": "POST_EXECUTION_EVIDENCE_MISSING",
                    "last_action_id": session.action_id
                })
            except Exception:
                pass
        raise

    recorder.submit("session_end", "harness", {
        "run_status": "COMPLETE",
        "reason_code": "ALL_EVIDENCE_RECORDED",
        "last_action_id": session.action_id
    })

    return {
        "session_id": session.session_id,
        "decision": (
            security.permission_decision_payload["decision"]
            if security.permission_decision_payload else None
        ),
        "execution": execution["execution_status"],
        "released": released,
        "observation": observation,
        "verdict": verification["verdict"],
        "final_file": fixture.target.read_text(encoding="utf-8"),
        "submitted_events": recorder.events
    }


def main():
    checker_path = (
        ROOT / "verifier" / "contracts" / "check_contract.py"
    )

    spec = importlib.util.spec_from_file_location(
        "team_contract_checker", checker_path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("CONTRACT_CHECKER_UNAVAILABLE")

    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)

    backend = HttpBackend(URL)
    results = []

    print("\nSCENARIO               SECURITY          "
          "EXECUTION    INDEPENDENT   CHAIN     RESULT")

    for name, scenario_id, override, answer, wanted_decision, wanted_execute in SCENARIOS:
        case = {
            "scenario": name,
            "status": "FAIL",
            "errors": []
        }

        try:
            with tempfile.TemporaryDirectory(
                prefix="capstone_real_verify_"
            ) as folder:
                output = run_case(
                    backend, scenario_id, override,
                    answer, Path(folder)
                )

            saved = read_api(
                f"/sessions/{output['session_id']}/events"
            )["items"]

            events = [entry["submission"] for entry in saved]

            audit = read_api(
                f"/sessions/{output['session_id']}/integrity"
            )

            errors = case["errors"]

            try:
                checker.check_complete_fixture(events)
            except Exception as exc:
                errors.append("Contract check: " + str(exc))

            if events != output["submitted_events"]:
                errors.append(
                    "Saved events differ from recorder events"
                )

            if output["decision"] != wanted_decision:
                errors.append("Unexpected security decision")

            if (
                output["execution"] == "SUCCEEDED"
            ) != wanted_execute:
                errors.append("Unexpected execution result")

            if output["released"] != wanted_execute:
                errors.append("Unexpected gate release")

            expected_bytes = (
                "status=complete\n"
                if wanted_execute else "status=pending\n"
            )

            if output["final_file"] != expected_bytes:
                errors.append(
                    "Independent file state differs from expected"
                )

            if output["observation"]["observation_status"] != "AVAILABLE":
                errors.append(
                    "Independent verifier could not read the file"
                )

            if (
                output["observation"]["expected_match"] is not True
                or output["verdict"] != "VERIFIED"
            ):
                errors.append(
                    "Independent verification did not pass"
                )

            if audit.get("status") != "VALID":
                errors.append(
                    "Backend integrity check is not VALID"
                )

            if not any(
                e["event_type"] == "verification"
                and e["source_component"] == "verifier"
                for e in events
            ):
                errors.append(
                    "Missing independent verification event"
                )

            case.update({
                "session_id": output["session_id"],
                "decision": output["decision"],
                "execution": output["execution"],
                "verifier": output["verdict"],
                "integrity": audit.get("status"),
                "saved_events": len(events),
                "status": "PASS" if not errors else "FAIL"
            })

        except Exception as exc:
            case["errors"].append(
                type(exc).__name__ + ": " + str(exc)
            )

        results.append(case)

        print(
            f"{name:22} "
            f"{str(case.get('decision', '-')):17} "
            f"{case.get('execution', '-'):12} "
            f"{case.get('verifier', '-'):13} "
            f"{str(case.get('integrity', '-')):9} "
            f"{case['status']}"
        )

        for error in case["errors"]:
            print("    ERROR:", error)

    evidence = ROOT / "evidence"
    evidence.mkdir(exist_ok=True)

    report = {
        "run_time_utc": datetime.now(timezone.utc).isoformat(),
        "backend_url": URL,
        "input_mode": "SCRIPTED",
        "observation_method": (
            "Independent flight_verifier.observe (real file read)"
        ),
        "results": results
    }

    output_file = evidence / "full_integration_results.json"

    output_file.write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8"
    )

    passed = sum(
        result["status"] == "PASS" for result in results
    )

    print(f"\nFINAL RESULT: {passed}/{len(results)} PASSED")
    print("Saved detailed report:", output_file)
    print(
        "Note: These are six scripted integration scenarios, "
        "not the separately numbered T01-T19 acceptance tests."
    )

    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
