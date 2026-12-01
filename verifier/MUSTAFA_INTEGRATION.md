# Mustafa: verifier and shared contracts

This ZIP contains my verifier source, shared contracts, synthetic fixtures,
and component tests. It is a review candidate for integration, not a claim that
the assembled application has passed the midterm acceptance tests.

## Start here

Unzip to any directory and run these commands from the enclosed `repo/` folder
with Python 3.10 or later. 

python -m unittest discover -s tests -v
python contracts/make_examples.py --check
python contracts/run_checks.py

The checker writes its report under `QA/runs/`. Tests use disposable workspaces.
Read the tests skipped count and the checker's result before reporting a pass.
The examples are generated synthetic data, not recorded application runs.

## Wire the independent verifier after the executor result

Import `VerificationInput` and `observe` from `flight_verifier`. The trusted
harness supplies the IDs, workspace path, and filename. The action/approval
decision must not come from the model or from a request's extra fields.

python:
from flight_verifier import VerificationInput, observe

context = VerificationInput.from_mapping({
    "fixture_version": "start-1",
    "session_id": trusted_session_id,
    "action_id": trusted_action_id,
    "scope_id": "demo_workspace",
    "resource_id": "demo_file",
    "expected_condition": expected_condition,
})
result = observe(context, trusted_workspace, target_name=trusted_filename)
observation_payload = result.observation_payload()
verification_payload = result.verification_payload(observation_event_id)
---

For the agreed disposable demo fixture, initial bytes are exactly
`b"status=pending\n"`; requested final bytes are exactly
`b"status=complete\n"`. Select `INITIAL_UNCHANGED_STATE` for a blocked
request and `SUCCESSFUL_FINAL_STATE` for an allowed attempted write. Shane's
earlier demo used `demo.txt`, so pass `target_name="demo.txt"` if that remains
the filename. The verifier's default is `demo_file.txt`. Confirm the actual
filename in Shane's updated submission before running the demo.

The recorder allocates the observation event ID; save `observation_payload`
inside an `observation` event, then `verification_payload` inside a
`verification` event linked to that ID. Use the existing session/action IDs,
schema version, and normal recorder event sequence. The verifier never saves
events, approves a request, invokes the executor, or creates/resets the file.
It reads the file independently after the action's execution-result handoff.
`UNKNOWN` means the observation was unavailable. `VERIFIED` on a blocked path
only proves that the file matched its initial bytes at observation time; an
executor-call counter or equivalent instrumentation must separately prove
that no execution occurred.

## Boundaries for the presentation

- Run the integrated path against Owen's live local backend and retain the
  actual POST responses, stored events, integrity response and verifier result.
- Do not substitute a fixture trace, mocked ACK, or a synthetic verification
  fact for a real run when reporting a midterm result.
- If backend ACK or recording fails, do not release the executor; an uncertain
  ACK cannot be treated as a successful commit.
- The local verifier/contract checks do not establish end-to-end test status,
  browser behavior or a real-model demonstration. Record those results only
  after the assembled application is exercised.

See `README.md` and `contracts/README.md` for full component and wire rules.
