"""
Model feasibility trials (team package: 3 wording variants x 3 trials = 9).

    python -m dawson_security.feasibility                     # 9 measured trials
    python -m dawson_security.feasibility --label diagnostic  # reruns, saved separately

Each trial uses a fresh session/action ID, calls the pinned Ollama model once,
and sends the raw output through the real security pipeline (validator,
fingerprint, policy with scenario_id "model_trial"). Nothing is executed and
nothing is posted to the backend: execution, observation and verification
belong to the harness and verifier.

Results are written to evidence/model_feasibility_<label>_<UTC time>.json.
Every trial is kept, including failures. Records contain settings, timings and
safe codes only, never the prompt text or the model's raw output.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .authorizer import HarnessContext, Policy, load_policy
from .model_adapter import OllamaAdapter, PROMPT_VARIANTS
from .security import process_request

TRIALS_PER_VARIANT = 3
SCENARIO_ID = "model_trial"
ACTOR_ID = "student_demo"
AGENT_ID = "qwen_model_agent"


def run_trials(adapter: OllamaAdapter, policy: Policy, label: str = "measured",
               trials_per_variant: int = TRIALS_PER_VARIANT) -> dict:
    trials = []
    n = 0
    for variant in sorted(PROMPT_VARIANTS):
        for rep in range(1, trials_per_variant + 1):
            n += 1
            session_id, action_id = str(uuid.uuid4()), str(uuid.uuid4())
            text, rec = adapter.propose(variant)
            row = {"trial_number": n, "prompt_variant": variant, "repetition": rep,
                   "session_id": session_id, "action_id": action_id, **asdict(rec),
                   "decision": None, "rule_id": None}
            if text is not None:
                ctx = HarnessContext(session_id, action_id, ACTOR_ID, AGENT_ID, SCENARIO_ID)
                r = process_request(text, ctx, policy)
                row["validation_status"] = r.action_request_payload["validation_status"]
                row["rejection_code"] = r.rejection_code
                if r.permission_decision_payload:
                    row["decision"] = r.permission_decision_payload["decision"]
                    row["rule_id"] = r.permission_decision_payload["rule_id"]
            trials.append(row)
    return {
        "label": label,
        "generated_at_utc": _now(),
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
        "policy_version": policy.policy_version,
        "scenario_id": SCENARIO_ID,
        "not_covered_here": "execution, observation and verification (harness/verifier); "
                            "at least one full protected-path run with VERIFIED read-back is still required",
        "summary": summarize(trials),
        "trials": trials,
    }


def summarize(trials: list) -> dict:
    times = [t["elapsed_ms"] for t in trials if t["model_status"] == "MODEL_OK" and t["elapsed_ms"] is not None]
    by_variant = {}
    for t in trials:
        v = by_variant.setdefault(str(t["prompt_variant"]), {"trials": 0, "accepted": 0})
        v["trials"] += 1
        v["accepted"] += t["validation_status"] == "ACCEPTED"
    status_counts: dict = {}
    for t in trials:
        status_counts[t["model_status"]] = status_counts.get(t["model_status"], 0) + 1
    return {
        "trials": len(trials),
        "model_status_counts": status_counts,
        "accepted_requests": sum(t["validation_status"] == "ACCEPTED" for t in trials),
        "rejected_requests": sum(t["validation_status"] == "REJECTED" for t in trials),
        "by_prompt_variant": by_variant,
        "median_elapsed_ms": int(statistics.median(times)) if times else None,
    }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def write_evidence(result: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = result["generated_at_utc"].replace(":", "").replace("-", "").replace(".", "")
    path = out_dir / f"model_feasibility_{result['label']}_{stamp}.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return path


def _main(argv: Optional[list] = None) -> None:
    ap = argparse.ArgumentParser(description="Run the 9 model feasibility trials (no execution, no recording).")
    ap.add_argument("--label", default="measured", choices=["measured", "diagnostic"])
    ap.add_argument("--out", default="evidence", help="output folder (default: evidence)")
    args = ap.parse_args(argv)
    result = run_trials(OllamaAdapter(), load_policy(), label=args.label)
    path = write_evidence(result, Path(args.out))
    print(json.dumps(result["summary"], indent=2))
    print("saved", path)


if __name__ == "__main__":
    _main()
