# File verifier

Version 0.8-review, based on 0.8.
Contract: BUILD-START-1.0. Schema: 0.2. Serialization: py-json-v1.

Reads one configured file and compares its bytes with the expected state.
Returns observation and verification payloads for the recorder.

## Run checks

Use Python 3.10 or later. No third-party packages are required.
The test report records the Python version and operating system actually tested.

python -m unittest discover -s tests -v
python contracts/run_checks.py
```

Tests use temporary synthetic files. Contract reports go to `QA/runs/`, which
Git ignores. Unit tests exit 0 on success and 1 on failure. Read the skipped-test
count: a successful exit alone does not mean every test ran. Contract checks exit
0 when all checks pass and 1 when any check fails.

These commands do not test the backend, browser, real model or application
acceptance cases T01–T21.

## Use from Python

from flight_verifier import VerificationInput, observe

context = VerificationInput.from_mapping(trusted_context)
result = observe(context, workspace, target_name="demo_file.txt")
observation = result.observation_payload()
verification = result.verification_payload(observation_event_id)
```

The harness supplies trusted context and the file mapping. It selects
`INITIAL_UNCHANGED_STATE` for blocked actions and `SUCCESSFUL_FINAL_STATE` for
allowed attempted actions. Never take identity or expected state from model output.
The in-process API does not authenticate the caller.

The recorder assigns the observation event ID, binds it to the session/action,
builds the event envelopes and stores them. The verifier does not allocate IDs,
record events or authorize execution.

## Command line

python -m flight_verifier 
```

Supply a trusted workspace, session ID, action ID, observation event ID and
expected state. The default filename is `demo_file.txt`; `--target-name` changes
this local mapping, not the wire contract. The harness creates and resets the file.
CLI exits: 0 = VERIFIED, 1 = FAILED, 2 = UNKNOWN or invalid input.
Invalid input returns a fixed error on stderr instead of payloads.

## Expected states and limits

- Initial bytes: `status=pending` plus one LF. Successful bytes: `status=complete`
  plus one LF. CRLF and extra newlines are mismatches.
- VERIFIED on a blocked path means the initial state matches. Also check executor
  call counts: a final file alone cannot prove no temporary action occurred.
- Reads at most expected length plus one byte. Missing, unsafe, non-regular,
  unreadable or detectably changing files give UNKNOWN.
- Checks symlinks, reparse points and observed replacements. Requires a trusted
  local single-writer fixture; hostile directory swaps and privileged writers
  are not fully covered.
- Does not write or reset the file. Reading may update access time. Outputs omit
  file contents, paths and OS errors.
- The permission-error test injects an OS error; it does not test Windows ACLs.
  Output-privacy tests cover this component, not full application test T13.

## Files

| Path | Purpose |
| --- | --- |
| `flight_verifier/` | Verifier and CLI |
| `contracts/` | Schemas, synthetic examples and checker |
| `tests/` | Verifier, CLI and example-generation tests |


The checker supports only the bundled schema keywords. It does not prove live
persistence, truth, complete capture or protection from a privileged chain rewrite.
The backend must independently reproduce the reference hashes. Component owners
must test their own runtime behavior before integration.
