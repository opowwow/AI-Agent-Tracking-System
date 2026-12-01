# Contracts

BUILD-START-1.0 · schema 0.2 · serialization py-json-v1.

- `schemas/`: event, request, ACK and read-response formats.
- `examples/`: synthetic test inputs. Includes deliberately invalid cases.
- `check_contract.py`: validation helpers for the schema keywords used here.
- `run_checks.py`: fixture, serialization, ACK and trace checks.

Run from the project folder:

python contracts/run_checks.py
```

Reports go to `QA/runs/`. No external packages are needed.
These checks do not replace runtime security, database or integration tests.

Use lowercase UUIDs and hashes. Timestamps use UTC milliseconds and Z.
Sequence numbers define event order. Requests contain only tool, resource_id and
arguments.content, limited to 4096 UTF-8 bytes. Identity and authority come from
the trusted harness. Events must omit raw content and secrets.

The recorder builds the envelope. The backend stores accepted submissions and
adds receipt/hash metadata. Execution requires matching committed ACKs for all
pre-action events, valid permission and any required bound single-use approval.
An uncertain ACK stops the session; do not retry, skip or resume it.

For exact serialization bytes and digests, use the two reference-vector files.
`py-json-v1` is project-specific, not RFC 8785. Backend reproduction of these
vectors is marked NOT_RUN until independently tested.

A valid chain does not prove truth or full capture, and cannot rule out tail
removal or a privileged rewrite. An unchanged final file does not prove that no
execution occurred. Check execution, observation, closure and integrity separately.

## Runtime rules

Serialize string-key objects, arrays, strings, booleans, null and integers within
±9007199254740991. Reject floats, duplicate keys, non-finite values and invalid
Unicode. Use sorted keys, no separator spaces, unescaped Unicode and UTF-8 without
BOM or normalization. Hash {canonicalization_version, previous_hash, submission}.
The first previous_hash is 64 zeros. Receipt time and database IDs are not hashed.

Store each event and chain update in one transaction. POST /events returns 201
only after commit. Reject malformed input with 422 and duplicate/order/closed-run
conflicts with 409. Use 500 for transaction failure, 503 for unavailability and
404 for missing read resources. Errors use safe messages, not exception dumps.

Read APIs: GET /sessions, /sessions/{session_id}/events, /events/{event_id},
and /sessions/{session_id}/integrity. Lists use items; events follow sequence order.
The dashboard reads safe APIs only and does not approve or execute actions.

COMPLETE means all evidence required for that path is recorded with normal closure;
a failed tool action can still have COMPLETE closure. FAILED records an internal
run error with enough evidence to explain it. INCOMPLETE records known missing
evidence when closure can still be saved. A failed or uncertain POST stops further
submissions; show missing closure or backend unavailability as appropriate.
Recording failure does not undo execution. Keep independent test evidence outside
the disposable database. Fixtures are synthetic examples, not executed results.

## Rebuild examples

The examples are synthetic fixtures built by `make_examples.py`, not application
recordings. Fixed UUID inputs and timestamps make them repeatable. The script
calculates fingerprints, chain hashes and reference bytes. It creates all 67
examples; it does not change schemas or run the application.

From the repo folder, compare without changing files:

python contracts/make_examples.py --check
```

Write a fresh copy to a folder that does not already exist:

python contracts/make_examples.py --output ../examples_copy
```

Exit 0 means success; comparison differences return 1 and usage errors return 2.
Keep the examples in Git for review. Check changes independently: the generator
and checker share serialization code, so agreement alone does not prove correctness.
