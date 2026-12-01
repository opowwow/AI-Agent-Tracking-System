import argparse
import importlib.util
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

import full_integration as team
from dawson_security.model_adapter import EXPECTED_DIGEST_PREFIX, OllamaAdapter


def contract_checker():
    path = team.ROOT / "verifier" / "contracts" / "check_contract.py"
    spec = importlib.util.spec_from_file_location("model_trial_contract", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_one(backend, adapter, workspace, prompt_variant=1, approval_prompt=None):
    policy = team.load_policy()
    ledger = team.ApprovalLedger()
    fixture = team.FileFixture(workspace)
    fixture.reset()

    session = team.new_session(
        scope_id=policy.scope_id,
        policy_version=policy.policy_version,
        actor_id="student_demo",
        agent_id="qwen_model_agent",
    )

    context = team.HarnessContext(
        session.session_id,
        session.action_id,
        session.actor_id,
        session.agent_id,
        "model_trial",
    )

    recorder = team.Recorder(session, backend)
    gate = team.Gate(session)

    recorder.submit("session_start", "harness", {
        "scenario_id": "model_trial",
        "input_mode": "MODEL",
        "fixture_version": "start-1",
    })

    print(
        f"Calling the local Ollama model (prompt variant {prompt_variant})...",
        flush=True
    )

    raw_text, trial = adapter.propose(prompt_variant)

    # Never print or save the raw model reply.
    # The validator sees it directly.
    security = team.process_request(
        raw_text if raw_text is not None else "",
        context,
        policy
    )

    recorder.submit(
        "action_request",
        "adapter",
        security.action_request_payload,
        session.action_id
    )

    decision = security.permission_decision_payload

    fingerprint = (
        decision["request_fingerprint"]
        if decision else None
    )

    approval = None
    released = False

    if decision is not None:

        recorder.submit(
            "permission_decision",
            "security",
            decision,
            session.action_id
        )

        if decision["decision"] == "REQUIRE_APPROVAL":

            print(
                "Review the proposed content below. "
                "Type approve only if it is exactly "
                "status=complete with a newline."
            )

            # Allow approval through the browser or terminal.
            # Browser approval is limited to the expected synthetic content.
            approval_options = {} if approval_prompt is None else {
                "show": lambda _: None,
                "prompt": lambda _: approval_prompt(fingerprint)
                if security.trusted_request["arguments"]["content"]
                == fixture.expected_content
                else "reject",
            }

            approval = team.request_approval(
                decision_payload=decision,
                trusted_request=security.trusted_request,
                ledger=ledger,
                approver_id=policy.approver_id,
                **approval_options,
            )

            recorder.submit(
                "human_approval",
                "security",
                approval,
                session.action_id
            )

        trusted_tool = team.tool_request(
            security.trusted_request
        )

        released = gate.release(
            trusted_tool,
            fingerprint,
            decision,
            approval,
            recorder,
            security_check=lambda req, dec, app: team.check_release(
                req,
                context,
                policy,
                dec,
                app,
                ledger
            ).released,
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
        {
            "request_fingerprint": fingerprint,
            **execution
        },
        session.action_id
    )

    # Independently check the file's actual state.
    expected_condition = (
        "SUCCESSFUL_FINAL_STATE"
        if execution["execution_status"] == "SUCCEEDED"
        else "INITIAL_UNCHANGED_STATE"
    )

    trusted = team.VerificationInput(
        fixture_version="start-1",
        session_id=session.session_id,
        action_id=session.action_id,
        scope_id=policy.scope_id,
        resource_id="demo_file",
        expected_condition=expected_condition,
    )

    independent = team.observe(
        trusted,
        workspace,
        target_name=fixture.file_name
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

    recorder.submit("session_end", "harness", {
        "run_status": "COMPLETE",
        "reason_code": "ALL_EVIDENCE_RECORDED",
        "last_action_id": session.action_id,
    })

    return {
        "session_id": session.session_id,
        "model_status": trial.model_status,
        "model": trial.model,
        "observed_digest": trial.observed_digest,
        "ollama_version": trial.ollama_version,
        "prompt_variant": trial.prompt_variant,
        "options": trial.options,
        "structured_output": trial.structured_output,
        "model_elapsed_ms": trial.elapsed_ms,
        "validation": security.action_request_payload["validation_status"],
        "decision": decision["decision"] if decision else None,
        "approval": approval["decision"] if approval else None,
        "gate_released": released,
        "execution": execution["execution_status"],
        "observation": observation["observation_status"],
        "expected_match": observation["expected_match"],
        "verdict": verification["verdict"],
        "actual_file_matches_expected":
            fixture.target.read_bytes() == b"status=complete\n",
        "submitted_events": recorder.events,
    }


def main():

    parser = argparse.ArgumentParser(
        description="Run a real local model approval trial."
    )

    parser.add_argument(
        "--variant",
        type=int,
        choices=(1, 2, 3),
        default=1
    )

    args = parser.parse_args()

    print(
        "Model full-path trial: local model -> validation -> "
        "human approval -> tool -> independent read-back -> "
        "backend integrity"
    )

    # Check that the backend is running.
    try:

        with urlopen(team.URL + "/docs", timeout=5) as response:

            if response.status != 200:
                raise RuntimeError("BACKEND_NOT_READY")

    except Exception:

        print(
            "PRECHECK FAILED: Start the FastAPI backend "
            "on 127.0.0.1:8000 first."
        )

        return 1

    # Check that Ollama and the expected model are available.
    adapter = OllamaAdapter()

    try:

        _, digest = adapter.runtime_info()

    except Exception:

        print(
            "PRECHECK FAILED: Start Ollama and check "
            "the model is installed."
        )

        return 1

    if not digest or not digest.startswith(EXPECTED_DIGEST_PREFIX):

        print(
            "PRECHECK FAILED: Expected model or model digest "
            "is unavailable; no file was changed."
        )

        return 1

    result = {
        "status": "FAIL",
        "checks_failed": []
    }

    try:

        with tempfile.TemporaryDirectory(
            prefix="capstone_model_verify_"
        ) as folder:

            output = run_one(
                team.HttpBackend(team.URL),
                adapter,
                Path(folder),
                args.variant
            )

        result.update({
            key: value
            for key, value in output.items()
            if key != "submitted_events"
        })

        session_id = output["session_id"]

        saved = team.read_api(
            f"/sessions/{session_id}/events"
        )["items"]

        events = [
            item["submission"]
            for item in saved
        ]

        audit = team.read_api(
            f"/sessions/{session_id}/integrity"
        )

        # Validate the recorded event structure.
        try:

            contract_checker().check_complete_fixture(events)

            result["contract"] = "PASS"

        except Exception:

            result["contract"] = "FAIL"
            result["checks_failed"].append("CONTRACT")

        result["stored_events_equal_submitted"] = (
            events == output["submitted_events"]
        )

        result["stored_event_count"] = len(events)

        result["integrity"] = audit.get("status")

        expected = {
            "model_status": "MODEL_OK",
            "validation": "ACCEPTED",
            "decision": "REQUIRE_APPROVAL",
            "approval": "APPROVED",
            "gate_released": True,
            "execution": "SUCCEEDED",
            "observation": "AVAILABLE",
            "expected_match": True,
            "verdict": "VERIFIED",
            "actual_file_matches_expected": True,
            "stored_events_equal_submitted": True,
            "integrity": "VALID",
        }

        for key, wanted in expected.items():

            if result.get(key) != wanted:

                result["checks_failed"].append(key.upper())

        result["status"] = (
            "PASS"
            if not result["checks_failed"]
            else "FAIL"
        )

    except Exception as exc:

        # Avoid saving potentially sensitive exception text.
        result["checks_failed"].append(
            "RUN_" + type(exc).__name__.upper()
        )

    # Save the test evidence.
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_mode": "MODEL",
        "scope": "One local, synthetic file and one human-approved action",
        "result": result,
    }

    evidence_dir = team.ROOT / "evidence"
    evidence_dir.mkdir(exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    path = evidence_dir / f"model_full_path_{stamp}.json"

    path.write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8"
    )

    print("FINAL RESULT:", result["status"])

    print(
        "CHECKS FAILED:",
        ", ".join(result["checks_failed"]) or "none"
    )

    for key in (
        "session_id",
        "model_status",
        "decision",
        "approval",
        "execution",
        "verdict",
        "integrity"
    ):

        if key in result:
            print(f"{key}: {result[key]}")

    print("Evidence:", path)

    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())