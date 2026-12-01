"""
Pre-execution release check, called by the gate immediately before the executor.

    tool = tool_request(result.trusted_request)        # the 3-field request the executor runs
    check = check_release(tool, context, policy, decision_payload, approval_payload, ledger)
    if check.released:
        executor.execute(tool)                          # same object, unchanged

Why it exists:
  * The executor takes the 3-field tool request; the fingerprint covers 9 bound
    fields. check_release rebuilds the 9-field binding from the ACTUAL tool
    request plus the trusted harness context and policy, and recomputes the
    fingerprint right before execution. Any change since the decision fails.
  * The decision is recomputed from the policy and must equal the recorded
    permission_decision payload, so a hand-made "ALLOW" cannot release anything.
  * Approval stays in the shared-contract shape (no action_id field). The
    action is bound through context.action_id when the ledger consumes the
    approval, which can happen only once.

Never raises. Returns a safe reason code; nothing from the request is echoed.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Optional

from .approval import ApprovalLedger
from .authorizer import HarnessContext, Policy, authorize, bind_request
from .fingerprint import request_fingerprint
from .validator import validate_request


@dataclass(frozen=True)
class ReleaseResult:
    released: bool
    reason_code: str


def tool_request(trusted_request: dict) -> dict:
    """The 3-field request for the executor, taken from the bound trusted request."""
    return {
        "tool": trusted_request["tool"],
        "resource_id": trusted_request["resource_id"],
        "arguments": copy.deepcopy(trusted_request["arguments"]),
    }


def check_release(tool: Any, context: HarnessContext, policy: Policy, decision_payload: Any,
                  approval_payload: Optional[dict] = None,
                  ledger: Optional[ApprovalLedger] = None) -> ReleaseResult:
    try:
        return _check(tool, context, policy, decision_payload, approval_payload, ledger)
    except Exception:
        return ReleaseResult(False, "RELEASE_CHECK_ERROR")


def _check(tool, context, policy, decision_payload, approval_payload, ledger) -> ReleaseResult:
    v = validate_request(tool)
    if not v.accepted:
        return ReleaseResult(False, "REQUEST_INVALID")
    context.check()
    trusted = bind_request(context, v.request, policy)
    fp = request_fingerprint(trusted)

    if not isinstance(decision_payload, dict) or decision_payload.get("request_fingerprint") != fp:
        return ReleaseResult(False, "FINGERPRINT_MISMATCH")
    expected = authorize(trusted, fp, context.scenario_id, policy)
    if decision_payload != expected:
        return ReleaseResult(False, "DECISION_MISMATCH")

    decision = expected["decision"]
    if decision == "ALLOW":
        if approval_payload is not None:
            return ReleaseResult(False, "UNEXPECTED_APPROVAL")
        return ReleaseResult(True, "RELEASED")
    if decision == "REQUIRE_APPROVAL":
        if not isinstance(approval_payload, dict) or ledger is None:
            return ReleaseResult(False, "APPROVAL_MISSING")
        if approval_payload.get("decision") != "APPROVED":
            return ReleaseResult(False, "APPROVAL_REJECTED")
        if approval_payload.get("request_fingerprint") != fp:
            return ReleaseResult(False, "FINGERPRINT_MISMATCH")
        if not ledger.consume(approval_payload.get("approval_id"), context.action_id, fp):
            return ReleaseResult(False, "APPROVAL_NOT_VALID")
        return ReleaseResult(True, "RELEASED")
    return ReleaseResult(False, "DENIED")
