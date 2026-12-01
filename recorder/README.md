**Latest Dawson integration:** Read `DAWSON_INTEGRATION_NOTES.md` first. This version requires Dawson’s `dawson_security` package on `PYTHONPATH`; the earlier standalone README commands alone are not sufficient.

# Shane — Scripted Agent, Recorder, Gate, and Protected File Executor

**Baseline:** `TeamPackage (2).pdf`, October 6, 2026; event schema version 0.2. This ZIP is Shane's *runnable isolated handoff*. It does not replace Dawson's validator/policy, Owen's FastAPI+SQLite backend, or Mustafa's independent verifier. It does not claim full end-to-end integration or a real Ollama model trial.

## Exact setup and commands

From the ZIP's extracted `Shane_Recorder_Executor` directory, with Python 3.10+ installed:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m shane_component.demo --workspace runtime --mode ALLOW --backend mock > examples/latest_run.json
python -m shane_component.demo --workspace runtime --mode DENY --backend mock
python -m shane_component.demo --workspace runtime --mode REQUIRE_APPROVAL --backend mock
python -m shane_component.demo --workspace runtime --reset-only
```

**Against Owen's running server** (only once his `POST /events` accepts the attached v0.2 contract):

```bash
python -m shane_component.demo --workspace runtime --mode ALLOW --backend http://127.0.0.1:8000
```

Every run resets disposable `runtime/demo.txt` to the literal UTF-8 bytes `status=pending\n`; an allowed run writes `status=complete\n`. Never point `--workspace` at an important file directory. The controlled executor accepts only `tool=write_file`, `resource_id=demo_file`, one `arguments.content` string at most 4096 UTF-8 bytes. Model-supplied paths are rejected. Existing symlinks and hardlinks are rejected. One writer per workspace is assumed; this demo is not hardened against hostile concurrent filesystem writers.

## Components and ownership

- `Session/new_session` creates trusted UUID session/action IDs and synthetic actor/agent IDs. Model text **never** supplies them.
- `validate_request` enforces the exact bounded request shape. **Dawson still owns authoritative validation, policy decision, and bound approval.**
- `fingerprint` SHA-256 binds trusted IDs, scope/policy, tool, resource and all arguments using `py-json-v1` serialization.
- `Recorder` validates an event's field keys, sanitizes by strict allow-list (does not store raw content), timestamps, creates event UUIDs, submits *synchronously* to Owen's `POST /events`, and advances sequence only on matching committed HTTP 201 ACK.
- `Gate` releases a protected action only after matching committed request, security decision and optional bound approval. It is single-use.
- `FileFixture` resets and executes exactly one controlled local write with symlink/escape precautions.
- `observation_and_verification` accepts **Mustafa-authored facts**, assigns the observation event UUID, and writes observation first, then verification referencing the observation ID via Owen's backend. The local demo currently uses a **stand-in observation** to show wiring; it is NOT independent verification evidence.

## Mustafa integration data exchange

1. Shane resets `demo.txt` and supplies trusted `session.session_id`, `session.action_id`, `scope_id`, `actor_id`, `agent_id`; start a fresh session for every trial.
2. Dawson validates the proposed request, attaches scope/policy, and returns the request fingerprint and decision. Shane records the acknowledged request/decision and any approved single-use release evidence.
3. After the ACKed pre-action events, Shane checks the gate and executes at most once; it records `execution_result` (or `NOT_RUN` if blocked).
4. Shane hands Mustafa the **trusted fixture target locator** (local workspace `demo.txt`, not model-provided) and the **expected state**: `status=complete\n` after permitted successful write, or `status=pending\n` for a blocked execution. This handoff occurs outside the stored event envelope; no raw file data is persisted through `POST /events`.
5. Mustafa independently reads the file and produces observation `{method,scope_id,resource_id,observation_status,expected_match,reason_code}` plus verification `{verdict,reason_code}`. Shane calls `recorder.observation_and_verification(observation,verification)`, which creates/stores `observation.event_id`, then copies it into verification's `observation_event_id` field. Only after committed ACKs does Shane submit `session_end`.
6. If an ACK is rejected, lost, timed out or mismatched, the recorder **stops permanently** for that session; never retry/skip/resume and never claim a stored INCOMPLETE event. A separate diagnostic observation can remain outside storage. If the executor ran but reporting failed, do not infer rollback.

## Sample input / output

See `examples/request.json`, `examples/verifier_handoff.json`, and `examples/sample_output.json`. Running the demo prints the full sanitized event submissions and IDs for your local session; UUIDs, UTC timestamps and hashes vary by run.

## Interface differences and open questions (must confirm with owners)

1. **Missing attached contracts:** The PDF refers to authoritative `contracts/` JSON schemas/serialization byte vectors, but only the PDF was provided. Field sets and `py-json-v1` are transcribed from the PDF, not verified against those files. Mustafa: provide `contracts/` and acceptance fixtures; re-run interoperability tests.
2. **Approval handoff:** TeamPackage human_approval payload omits `action_id`, but gate release must bind `action_id` and fingerprint. This package accepts `action_id` as **trusted in-process approval metadata only**, and stores the documented payload without it. Dawson/Mustafa should confirm the release object shape.
3. **Verifier interface:** The PDF defines observation/verification event fields, not a callable verifier endpoint/signature or expected-file-state handoff. This code exposes `observation_and_verification` plus a documented out-of-band expected-state handoff. Mustafa needs to supply independent verifier function, not rely on demo's stand-in.
4. **Backend ACK/schema:** Expected HTTP 201 response: `accepted`, `committed`, `event_id`, `session_id`, `sequence_number`, `event_hash`, `canonicalization_version`, `received_at_utc`. Owen must confirm endpoints and actual examples. Mock backend does NOT demonstrate SQLite atomic commits.
5. **Identity and producer trust:** A local trusted-process boundary only. The `source_component` tag isn't authenticated; producer facts and allowed reason codes still require integration review. Hardening against malicious plugin callers is out of MVP scope.
6. **Model trials:** Scripted path is runnable. Dawson's Ollama Qwen2.5 3B adapter and real model integration are pending; no live model trials claimed.
7. **Strict schema conformance:** The recorder checks exact per-event payload keys and enum values, but the authoritative JSON Schema may impose additional constraints. `actor_id`/`agent_id` and other code/string semantic rules need confirmation against `contracts/`.

## Current progress / blockers

**Progress:** implemented bounded scripted request and fixture reset, trusted IDs/fingerprint, ACK-gated sequence/event recorder, approval gate, controlled executor, privacy field allow-lists, mock server ACK shape, verifier-fact event linking, and automated local tests.

**Blockers:** awaiting Mustafa's exact `contracts/` and independent verifier interface; Dawson's real policy/approval and model adapter; Owen's live FastAPI endpoint and canonical ACK examples. Full team end-to-end acceptance T01–T21 and nine real model trials are **NOT_RUN**, not PASS.

**Known issues / limitations:** local mock makes optimistic committed ACKs only for unit testing; stand-in observation is not independent; no retries by design; in-process gate has no restart persistence; no automatic model invocation; limited control against filesystem races; only one protected action per session.
