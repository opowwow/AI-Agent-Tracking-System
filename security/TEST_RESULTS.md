# Security Test Results

Date: October 13, 2026
Tester: Dawson
Baseline: TeamPackage (October 6, 2026), shared contract BUILD-START-1.0

## Unit Tests

Command: `python -m pytest -q`

Result: **184 passed, 0 failed** (Python 3.13.16, pytest 9.1.1, run from a clean copy of this folder)

| Area | Tests | Result |
| Request checking (validator) | 49 | PASS |
| Decisions and policy | 33 | PASS |
| Human approval | 19 | PASS |
| Team contract matching | 37 | PASS |
| Seeded secret and model adapter | 25 | PASS |
| Model trials runner and handoff examples | 5 | PASS |
| Pre-execution release check | 16 | PASS |
| **Total** | **184** | **PASS** |

## Contract Check (Mustafa's checker)

Checked separately against the Team2 Shared Contracts folder using Mustafa's own checker (contracts/check_contract.py).

Result: **10/10 checks passed**

- The fingerprint reproduces the reference vector exactly (bytes and SHA-256).
- The validator agrees with all 7 request examples in case_index.json.
- All 8 example traces are reproduced: action_request, permission_decision and human_approval payloads match exactly, and invalid requests get no decision.
- Every emitted payload passes event.schema.json.

## Integration Check (integration_check.py, not yet the official team integration)

Shane's own demo flow (`shane_component.demo.run`, with the proposed `shane_security_integration.patch` applied) was run with this component against Owen's backend (v3). The stored events were read back through Owen's API and checked with Mustafa's contract checker. The verifier step is Shane's local stand-in, since Mustafa's independent verifier is not available yet.

| Scenario | Decision | Action ran | Final file | Contract trace | Hash chain |
| allowed | ALLOW | yes | status=complete | PASS | VALID |
| denied | DENY | no | status=pending | PASS | VALID |
| approval_granted | REQUIRE_APPROVAL → APPROVED | yes | status=complete | PASS | VALID |
| approval_rejected | REQUIRE_APPROVAL → REJECTED | no | status=pending | PASS | VALID |
| invalid_request | none (request REJECTED) | no | status=pending | PASS | VALID |
| unknown scenario (S01) | DENY | no | status=pending | PASS | VALID |

No stored `human_approval` payload contains `action_id`, and the executor runs only the 3-field request that passed `check_release` immediately before execution. With the patch applied, Shane's own tests pass: 26 total (his 16 plus 10 new regression tests). The executor also recomputes the fingerprint from the exact content it is about to write and refuses anything that differs from what the gate released.

## What Was Tested

- Valid write_file requests are accepted, including empty content and exactly 4096 bytes.
- Extra fields, model-supplied identity, file paths, wrong tools, multiple requests and oversized content are rejected.
- Duplicate keys, decimal numbers, invalid Unicode, and markdown- or prose-wrapped answers are rejected.
- Rejected requests never get a permission decision.
- Decisions match the team example traces field for field. Unknown scenarios are denied by default, and internal errors result in DENY.
- A request changed after its fingerprint was made is denied.
- Only the exact word "approve" approves. An approval works once, only for the same action and request.
- A seeded secret inside the content never appears in any payload or trial record.
- Model errors (not running, wrong model version, timeout, bad response) return safe codes.
- The trial runner runs 9 trials (3 variants × 3), keeps failures, uses a fresh session per trial, and never saves raw text.
- The files in examples/ match the team contract traces and show single-use approval.
- Right before execution, the fingerprint is recomputed from the actual 3-field request; a changed request, another action's context, a hand-made ALLOW, a rejected approval, or a reused approval is refused.

## Checking the Tests

Deliberate bugs were added one at a time to confirm that the tests catch them: allowing extra fields, loosening the byte limit, skipping the fingerprint recheck, defaulting to allow, reusing approvals, accepting a loose "approve", skipping the model version check, escaping non-ASCII characters in the fingerprint, and changing a policy reason code, skipping the pre-execution fingerprint recompute, trusting the recorded decision without re-deriving it, and skipping the approval consume. Every one was caught.

## Not Run Yet

| Item | Status | Needs |
| 9 real model trials (T20) | NOT_RUN | Ollama with qwen2.5:3b-instruct-q4_K_M on a team machine |
| Full protected path with a real model request and VERIFIED read-back | NOT_RUN | Shane's harness + Mustafa's verifier |
| Official team integration (T01–T05, T18) | NOT_RUN | Shane's harness changes, Mustafa's integration runner |
| Mapping tests to proposal IDs T01–T21 | Pending | The T-list |
