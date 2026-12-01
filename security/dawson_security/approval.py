"""
Local human-approval workflow and single-use approval ledger.

Flow for a REQUIRE_APPROVAL decision:
  1. request_approval(...) shows the operator the bound request and asks.
     Only the exact answer "approve" approves. Anything else, empty input,
     EOF or Ctrl-C is REJECTED (fail closed).
  2. It returns the contract human_approval payload and records the approval
     in the ledger, bound to action_id + request_fingerprint.
  3. Shane's gate calls ledger.consume(approval_id, action_id, fingerprint)
     immediately before execution. It returns True exactly once, and only for
     an APPROVED record whose action_id and fingerprint both match. Any
     change to the request changes the fingerprint, so it needs a fresh
     decision and a fresh approval.

This is a trusted local-process boundary, not producer authentication.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

APPROVED = "APPROVED"
REJECTED = "REJECTED"
APPROVE_WORD = "approve"


class ApprovalError(ValueError):
    """Approval was requested for something that cannot be approved. Safe code."""


@dataclass
class _Record:
    action_id: str
    request_fingerprint: str
    decision: str
    used: bool = False


class ApprovalLedger:
    """In-process store of issued approvals. One ledger per harness process."""

    def __init__(self) -> None:
        self._records: dict[str, _Record] = {}
        self._lock = threading.Lock()

    def _issue(self, action_id: str, fingerprint: str, decision: str) -> str:
        with self._lock:
            for r in self._records.values():
                if r.action_id == action_id:
                    raise ApprovalError("APPROVAL_ALREADY_ISSUED")
            approval_id = str(uuid.uuid4())
            self._records[approval_id] = _Record(action_id, fingerprint, decision)
            return approval_id

    def consume(self, approval_id: str, action_id: str, request_fingerprint: str) -> bool:
        """True only once, only for a matching APPROVED record. Never raises."""
        with self._lock:
            r = self._records.get(approval_id) if isinstance(approval_id, str) else None
            if r is None or r.used:
                return False
            if r.action_id != action_id or r.request_fingerprint != request_fingerprint:
                return False
            if r.decision != APPROVED:
                return False
            r.used = True
            return True


def _default_prompt(text: str) -> str:
    return input(text)


def request_approval(
    *,
    decision_payload: dict,
    trusted_request: dict,
    ledger: ApprovalLedger,
    approver_id: str,
    prompt: Callable[[str], str] = _default_prompt,
    show: Callable[[str], None] = print,
) -> dict:
    """Ask the local operator and return the human_approval payload."""
    if decision_payload.get("decision") != "REQUIRE_APPROVAL":
        raise ApprovalError("APPROVAL_NOT_REQUIRED")
    fingerprint = decision_payload["request_fingerprint"]
    action_id = trusted_request["action_id"]

    content = trusted_request["arguments"]["content"]
    show(
        "\n=== APPROVAL REQUIRED ===\n"
        f"  action_id    : {action_id}\n"
        f"  actor/agent  : {trusted_request['actor_id']} / {trusted_request['agent_id']}\n"
        f"  tool         : {trusted_request['tool']}\n"
        f"  resource_id  : {trusted_request['resource_id']}\n"
        f"  content      : {_preview(content)}\n"
        f"  fingerprint  : {fingerprint}\n"
        f"  rule         : {decision_payload['rule_id']} ({decision_payload['policy_version']})\n"
        f"Type '{APPROVE_WORD}' to approve. Anything else rejects."
    )
    try:
        answer = prompt("> ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    decision = APPROVED if isinstance(answer, str) and answer.strip() == APPROVE_WORD else REJECTED

    approval_id = ledger._issue(action_id, fingerprint, decision)
    return {
        "request_fingerprint": fingerprint,
        "approval_id": approval_id,
        "approver_id": approver_id,
        "decision": decision,
    }


def _preview(content: str, limit: int = 120) -> str:
    """Operator-facing terminal preview only. Never stored or logged."""
    n = len(content.encode("utf-8"))
    shown = content if len(content) <= limit else content[:limit] + "..."
    return f"{shown!r} ({n} bytes)"
