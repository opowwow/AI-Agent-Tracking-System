"""
One entry point for the harness (scripted mode) and the model adapter.

    result = process_request(proposed, context, policy)

  result.action_request_payload       -> payload for the action_request event
  result.permission_decision_payload  -> payload for permission_decision, or
                                         None when the request was REJECTED
                                         (the contract forbids inventing one)
  result.trusted_request              -> bound request for executor/approval, or None
  result.rejection_code               -> local diagnostic code, never stored

Event ordering, recording and acknowledgements stay with the recorder.
A malformed HarnessContext raises ContextError: that is a harness setup
fault (run_status FAILED), not a model rejection.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .authorizer import HarnessContext, Policy, authorize, bind_request
from .fingerprint import request_fingerprint
from .validator import ValidationResult, action_request_payload, validate_request


@dataclass(frozen=True)
class SecurityResult:
    action_request_payload: dict
    permission_decision_payload: Optional[dict]
    trusted_request: Optional[dict]
    rejection_code: Optional[str]


def process_request(proposed: Any, context: HarnessContext, policy: Policy) -> SecurityResult:
    context.check() 
    result = validate_request(proposed)
    if not result.accepted:
        return SecurityResult(action_request_payload(result, None), None, None, result.rejection_code)

    trusted = bind_request(context, result.request, policy)
    try:
        fp = request_fingerprint(trusted)
    except Exception:
        rejected = ValidationResult(False, "FINGERPRINT_ERROR", None)
        return SecurityResult(action_request_payload(rejected, None), None, None, "FINGERPRINT_ERROR")

    return SecurityResult(
        action_request_payload=action_request_payload(result, fp),
        permission_decision_payload=authorize(trusted, fp, context.scenario_id, policy),
        trusted_request=trusted,
        rejection_code=None,
    )
