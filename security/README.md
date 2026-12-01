# Dawson — Security Component (Validator, Policy, Approval, Model Adapter)

Security part of the AI Agent Recorder project. It checks every request the agent makes, decides whether the action is allowed, asks a person for approval when needed, and connects the real model (Ollama, Qwen2.5 3B Instruct) for the final.

**Baseline:** TeamPackage (October 6, 2026) and the shared contract BUILD-START-1.0 (event schema 0.2, hash format py-json-v1). Plain Python (standard library only); pytest for tests.

## Setup and Commands

Python 3.10 or newer. From this folder (the one with this README):

```
python -m venv .venv
# macOS/Linux:          source .venv/bin/activate
# Windows PowerShell:   .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
```

Always run commands from this folder, and use `python -m pytest` (not plain `pytest`) so Python can find the package.

Model commands (optional):

```
python -m dawson_security.model_adapter --check     # Ollama version + model digest
python -m dawson_security.model_adapter --try 1     # one model call, variant 1
python -m dawson_security.feasibility               # the 9 model trials -> evidence/
```

The model commands need Ollama running with `qwen2.5:3b-instruct-q4_K_M` pulled. They only call the model and check its answer. Nothing is written to the demo file or the backend.

## Folder Layout

```
dawson_security/                  <- this folder
├── README.md                     setup, usage, known gaps
├── TEST_RESULTS.md               latest test results
├── requirements.txt              pytest
├── dawson_security/              the component (import this)
│   ├── security.py               process_request(): the one call the harness makes
│   ├── validator.py              strict check of the proposed request
│   ├── fingerprint.py            py-json-v1 serialization + SHA-256 request fingerprint
│   ├── authorizer.py             binds trusted context, returns ALLOW / DENY / REQUIRE_APPROVAL
│   ├── approval.py               operator prompt + single-use approval ledger
│   ├── release.py                pre-execution check: recompute fingerprint, verify decision, consume approval
│   ├── model_adapter.py          Ollama adapter (pinned model, digest check, safe error codes)
│   ├── feasibility.py            runs the 9 model trials and saves evidence
│   └── policy.json               versioned policy: fixture-policy-1
├── tests/test_security.py        184 tests
├── examples/                     contract-shaped sample input/output (generated from the code)
│   ├── sample_requests.json      proposed requests -> ACCEPTED / REJECTED
│   ├── sample_decisions.json     action_request + permission_decision per scenario
│   └── approval_fixtures.json    bound approvals + single-use gate results
└── evidence/                     created when the model trials are run
```

## Requirement Checklist (TeamPackage, Dawson's row)

| Requirement | Where | Status |
| Request validator | `dawson_security/validator.py` | Done, tested |
| Versioned JSON policy | `dawson_security/policy.json` (`fixture-policy-1`) | Done, tested |
| Attach trusted scope_id + policy_version, SHA-256 fingerprint (py-json-v1) | `authorizer.py`, `fingerprint.py` | Done; matches the contract reference vector |
| Local approval prompt, single-use, bound to action_id + fingerprint | `approval.py` | Done, tested |
| Fingerprint recomputed from the actual request immediately before execution | `release.py` | Done, tested |
| Model adapter | `model_adapter.py` | Done; tested against a simulated Ollama |
| Request/decision examples | `examples/sample_requests.json`, `examples/sample_decisions.json` | Done |
| Bound-approval fixtures | `examples/approval_fixtures.json` | Done |
| Security/adapter tests | `tests/test_security.py` | 184 passed |
| Model feasibility evidence (9 trials) | `python -m dawson_security.feasibility` -> `evidence/` | Runner done; trials NOT_RUN (need Ollama) |
| Component ZIP, setup instructions, sample I/O, test results, known gaps (contract README) | this folder | Done |

## How Shane's Harness Uses It

Run from the project folder that contains this `dawson_security` package:

```python
from dawson_security.authorizer import HarnessContext, load_policy
from dawson_security.security import process_request
from dawson_security.approval import ApprovalLedger, request_approval
from dawson_security.release import check_release, tool_request

policy = load_policy()          # scope_id "demo_workspace", policy_version "fixture-policy-1"
ledger = ApprovalLedger()       # one per harness process

context = HarnessContext(session_id, action_id, actor_id, agent_id, scenario_id)  # all from the harness
result = process_request(proposed_request, context, policy)   # dict (scripted) or raw text (model)
```

1. Send `result.action_request_payload` as the `action_request` event (source `harness`, or `adapter` in MODEL mode).
2. If `result.permission_decision_payload` is `None`, the request was REJECTED. Do not send a `permission_decision`. Record `execution_result` NOT_RUN with a null fingerprint.
3. Otherwise send `result.permission_decision_payload` as the `permission_decision` event (source `security`).
4. If the decision is `REQUIRE_APPROVAL`:
   ```python
   approval = request_approval(decision_payload=result.permission_decision_payload,
                               trusted_request=result.trusted_request,
                               ledger=ledger, approver_id=policy.approver_id)
   ```
   Send `approval` as the `human_approval` event (source `security`), unchanged. It has no `action_id` field (shared-contract shape); the action is bound through the harness context.
5. Make the 3-field request the executor will run, and check it **immediately before execution**:
   ```python
   tool = tool_request(result.trusted_request)        # {"tool", "resource_id", "arguments"}
   check = check_release(tool, context, policy, result.permission_decision_payload, approval, ledger)
   if check.released:
       execute(tool)                                   # the same object, unchanged
   ```
   `check_release` rebuilds the 9 bound fields from that exact request and the trusted context, recomputes the fingerprint, re-derives the decision from the policy and requires it to equal the recorded decision, and (for REQUIRE_APPROVAL) consumes the single-use approval for `context.action_id`. Anything changed since the decision is refused. It never raises; a refusal comes with a safe reason code (for example `FINGERPRINT_MISMATCH`, `DECISION_MISMATCH`, `APPROVAL_NOT_VALID`).

See the separate integration handoff (`integration_check.py`, `shane_security_integration.patch`) for the exact wiring in Shane's gate and demo.

**Scenario IDs the policy knows:** `allowed`, `denied`, `approval_granted`, `approval_rejected`, `tool_failed`, `verification_mismatch`, `observation_unavailable`, `model_trial`. Any other scenario is denied by default.

**Identity rule:** session_id, action_id, actor_id and agent_id come only from the harness, never from the model. This component adds scope_id and policy_version itself.

## Security Behavior

- Accepts exactly one `{"tool": "write_file", "resource_id": "demo_file", "arguments": {"content": <string up to 4096 UTF-8 bytes>}}`.
- Rejects extra fields (including model-supplied identity, approval or paths), wrong tool or resource, multiple requests, wrong types, duplicate JSON keys, decimal numbers, invalid Unicode, oversized content, and model answers wrapped in markdown or prose.
- A rejected request never gets a permission decision.
- Unknown scenarios are denied by default (`default-deny`). Any internal error is denied (`authorizer-error`). A request changed after fingerprinting is denied (`context-mismatch`).
- Only the exact word `approve` approves. Anything else, including Ctrl + C, rejects. An approval releases once, only for the same action_id and fingerprint, and only from the ledger that issued it.
- Events contain fixed reason codes only, never request content. A seeded secret inside allowed content never appears in any payload or trial record.

## Model Trials (Final, T20)

`python -m dawson_security.feasibility` runs 3 prompt wordings × 3 trials. Each trial gets a fresh session and action ID, calls the pinned model once, and sends the raw answer through the real validator and policy (scenario `model_trial`, which requires approval). Every trial is saved, failures included, to `evidence/model_feasibility_measured_<time>.json`. Diagnostic reruns use `--label diagnostic` and are saved separately.

Each record holds the model, digest, Ollama version, settings (temperature 0, seed 42, num_ctx 4096), prompt variant, elapsed time, model status, validation result and decision. It never holds the prompt text or the model's raw output.

This covers request validity and policy. A full protected-path run with execution and VERIFIED read-back still has to go through Shane's harness and Mustafa's verifier.

## Questions for the Team

1. Rejected requests use reason_code `INVALID_REQUEST` to match the contract examples. Can we use specific codes (like `EXTRA_FIELD`) instead? It's a one-line change.
2. The policy picks the fixture decision using the scenario_id from session_start. Is that what we want?
3. Model trials use scenario_id `model_trial`, which requires approval. The harness needs to use that same name.
4. The approval ledger is kept in memory, so Shane's gate must run in the same process as the harness.
5. The model adapter asks Ollama for JSON-only output (structured output). This setting is saved with every trial and can be turned off.

## Known Gaps

- Not yet integrated into Shane's harness and gate, or Owen's backend, as the team's official integration.
- The model adapter is tested against a simulated Ollama only. The 9 real trials are NOT_RUN.
- The approval ledger lives in memory and does not survive a process restart (one action per session, so this matches the MVP).
- The approval prompt shows the content to the operator in the terminal. It is not stored or logged.
- Test names follow the contract scenarios. Mapping to proposal IDs T01–T21 is pending the T-list.
