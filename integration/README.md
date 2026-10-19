# Security Integration Handoff

Files in this folder:

- `integration_check.py` is the integration script referenced in TEST_RESULTS.md. It runs Shane's own demo flow (`shane_component.demo.run`) with Dawson's security component against Owen's backend for 6 scenarios. It then reads the stored events back and checks them with Mustafa's contract checker and Owen's integrity endpoint.
- `shane_security_integration.patch` holds the exact proposed changes to Shane's component.
- `SHANE_CHANGES.md` explains each change and maps it to the integration feedback.

## Run It

1. Apply the patch to a copy of Shane's ZIP (see SHANE_CHANGES.md).
2. Install Owen's requirements (`fastapi`, `uvicorn`, `pydantic`, `httpx`) and pytest.
3. Run:

```
python integration_check.py \
    --dawson    path/to/dawson_security \
    --shane     path/to/Shane_Recorder_Executor \
    --owen      path/to/Capstone_Backend \
    --contracts "path/to/Team2 Shared Contracts/contracts"
```

`--dawson` is the outer folder from dawson_security.zip, the one containing the `dawson_security` package. Owen's backend runs in-process on a temporary database. To post to a running server instead, use `--backend http://127.0.0.1:8000` in place of `--owen`.

## Result (October 13, 2026: Owen backend v3, Shane's ZIP + patch, Dawson security component)

| Scenario | Decision | Executed | Final file | Checks |
|---|---|---|---|---|
| allowed | ALLOW | yes | status=complete | PASS: trace OK, chain VALID |
| denied | DENY | no | status=pending | PASS: trace OK, chain VALID |
| approval_granted | REQUIRE_APPROVAL → APPROVED | yes | status=complete | PASS: trace OK, chain VALID |
| approval_rejected | REQUIRE_APPROVAL → REJECTED | no | status=pending | PASS: trace OK, chain VALID |
| invalid_request | none (REJECTED request) | no | status=pending | PASS: trace OK, chain VALID |
| unknown scenario (S01) | DENY (default) | no | status=pending | PASS: trace OK, chain VALID |

Each scenario also checks that:

- the stored events are identical to what was submitted;
- no `human_approval` payload contains `action_id`;
- the file changed only when the action was released.

With the patch applied, Shane's own tests pass: 26 total (his 16 plus 10 new regression tests).

**Not covered yet:** Mustafa's independent verifier (Shane's local stand-in observation is used), a real model request, and the official integration runner.
