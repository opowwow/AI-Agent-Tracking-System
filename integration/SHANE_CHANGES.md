# Proposed Changes to Shane's Component (for Shane to review)

`shane_security_integration.patch` contains the exact changes, made against Shane's Recorder/Executor ZIP. **Proposed only:** Shane owns this code and decides what to apply. With the patch applied, all of Shane's original 16 tests pass, plus 10 new regression tests (26 total).

Apply from the folder that contains `Shane_Recorder_Executor`:

```
patch -p1 < shane_security_integration.patch
```

Then run his tests with the security package on the path:

```
cd Shane_Recorder_Executor
PYTHONPATH=path/to/dawson_security python -m pytest -q
```

(On Windows PowerShell: `$env:PYTHONPATH="path\to\dawson_security"; python -m pytest -q`.)

## Feedback Point 1: Approval Payload Has No action_id

**Before:** `Gate.release` required `approval["action_id"] == session.action_id`, so the harness had to add an `action_id` that the shared-contract `human_approval` payload doesn't have.

**After:** the gate no longer reads `action_id` from the approval. The approval stays exactly in the contract shape: `request_fingerprint`, `approval_id`, `approver_id`, `decision`. The action is bound through the session: Dawson's ledger only releases the approval for the `action_id` and fingerprint it was issued for, and only once. The gate also now requires the recorded `human_approval` payload to equal the approval it was given.

## Feedback Point 2: Three-Field Executor Request vs Nine-Field Bound Request

**Before:** there was no defined handoff between the security component's nine-field trusted request and the executor's three-field tool request.

**After:** `dawson_security.release.tool_request(trusted_request)` produces the three-field request (`tool`, `resource_id`, `arguments`). That is the only request the gate checks and `FileFixture.execute()` writes. The nine-field object is only used to compute the fingerprint (the three request fields plus the trusted session, action, actor, agent, scope and policy values).

## Feedback Point 3: Recompute the Fingerprint Immediately Before Execution

`Gate.release` takes a new required `security_check` argument and calls it as its last step, after Shane's own checks (committed events, order, single release). The demo passes Dawson's `check_release`, which:

1. Rebuilds the nine bound fields from the **actual three-field request about to run** plus the trusted session context and policy, and recomputes the SHA-256 fingerprint.
2. Requires that fingerprint to equal the recorded decision's fingerprint.
3. Re-derives the decision from the policy and requires it to equal the recorded `permission_decision` payload, so a hand-made ALLOW cannot release anything.
4. For REQUIRE_APPROVAL, requires an APPROVED approval for that fingerprint and consumes it once from the ledger, bound to `session.action_id`.

If `security_check` is missing, the gate refuses (fail closed). Shane's existing fingerprint recompute stays in place as a second check. When the gate releases, it records the fingerprint it released.

**Final check inside the executor, against the exact content written.** `FileFixture.execute()` consumes the release (single use). Then, right before opening the file, it recomputes the fingerprint from the exact `content` string it is about to write, plus the trusted session values, and requires it to equal the fingerprint the gate released. If the executor is handed any other request, it writes nothing, returns `NOT_RUN` / `FINGERPRINT_MISMATCH`, and the release is used up, so it cannot be retried. `Gate.consume()` now returns the released fingerprint instead of `True`; it is only called from `execute()`.

## Other Changes in demo.run()

- **Policy values:** sessions use `scope_id` and `policy_version` from Dawson's policy (`demo_workspace`, `fixture-policy-1`).
- **Scenario IDs:** the decision comes from the policy by scenario. The old `--mode` values map to `allowed`, `denied` and `approval_granted`, and a new `--scenario` option accepts any policy scenario. Unknown scenarios (like `S01`) are denied by default.
- **Real approvals:** the decision and approval come from `process_request()` and `request_approval()`, so nothing is hardcoded. On the command line, the operator prompt appears in the terminal; tests pass a function instead.
- **Rejected requests:** the action_request is recorded as REJECTED, with no permission_decision and an execution_result of NOT_RUN with a null fingerprint. Previously `run()` raised an exception.
- **Reason codes:** these now use the shared contract codes: `SUCCEEDED`, `NOT_RUN`, `EXPECTED_MATCH` / `EXPECTED_MISMATCH` and `ALL_EVIDENCE_RECORDED`.
- **Execution source:** an execution result of `NOT_RUN` is recorded with source `harness`, as the contract requires, even when it comes from the executor's refusal.
- **Event format unchanged:** all events keep the shared format, the recorder is unchanged, and no field is added to any payload.

## New Tests in tests/test_component.py

- The approval payload has exactly the contract fields (no `action_id`), and the approved action runs.
- A rejected approval blocks execution, and the file stays `status=pending`.
- An invalid request gets no decision, a null fingerprint, NOT_RUN, and an unchanged file.
- An unknown scenario (`S01`) is denied.
- The gate refuses when no security check is given.
- The gate refuses a request whose content was changed after approval.
- After release, the executor refuses a different request (allowed and approval paths): nothing is written, the result is `FINGERPRINT_MISMATCH`, and the release is used up.
- The executor writes exactly the checked request once; a second call is `GATE_BLOCKED`.
- The executor writes nothing without a release.

The existing `test_demo_paths` now passes an operator answer (`approval_prompt`), because approval comes from the real prompt instead of being auto-generated.
