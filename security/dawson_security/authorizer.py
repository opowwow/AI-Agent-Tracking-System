"""
Request binding and authorization.

bind_request(context, validated_request, policy) -> trusted request (9 fields)
authorize(trusted_request, fingerprint, scenario_id, policy) -> permission_decision payload

Identity (session/action/actor/agent) comes only from the trusted harness
context; scope_id and policy_version come only from the policy. Nothing in the
model's request can set them.

Design rules:
  * Default deny: an unknown scenario or unprotected action -> DENY.
  * Fail closed: any internal error -> DENY (rule authorizer-error).
  * REQUIRE_APPROVAL means approval is required, not granted.
  * Output is exactly the contract payload; reason codes are fixed strings,
    never request content.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .fingerprint import request_fingerprint

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
REASON_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
DECISIONS = {"ALLOW", "DENY", "REQUIRE_APPROVAL"}
REQUIRED_RULES = {"default-deny", "context-mismatch", "authorizer-error"}

DEFAULT_POLICY_PATH = Path(__file__).resolve().parent / "policy.json"


class PolicyError(Exception):
    pass


class ContextError(ValueError):
    """Trusted harness context is malformed. Message is a safe code."""


@dataclass(frozen=True)
class Policy:
    policy_version: str
    policy_sha256: str
    scope_id: str
    protected_actions: dict 
    rules: dict  
    scenario_rules: dict 
    approver_id: str


@dataclass(frozen=True)
class HarnessContext:
    """Trusted values from Shane's harness. Never built from model output."""
    session_id: str
    action_id: str
    actor_id: str
    agent_id: str
    scenario_id: str

    def check(self) -> None:
        for name in ("session_id", "action_id"):
            v = getattr(self, name)
            if type(v) is not str or not UUID_RE.match(v):
                raise ContextError("CONTEXT_" + name.upper())
        for name in ("actor_id", "agent_id", "scenario_id"):
            v = getattr(self, name)
            if type(v) is not str or not v:
                raise ContextError("CONTEXT_" + name.upper())

# Policy


def load_policy(path: str | Path = DEFAULT_POLICY_PATH) -> Policy:
    raw = Path(path).read_bytes()
    try:
        d = json.loads(raw)
        rules = d["rules"]
        for rid, r in rules.items():
            if r["decision"] not in DECISIONS:
                raise PolicyError(f"rule {rid}: bad decision")
            if not REASON_RE.match(r["reason_code"]):
                raise PolicyError(f"rule {rid}: bad reason_code")
            if not isinstance(r["effective_permission"], str) or not r["effective_permission"]:
                raise PolicyError(f"rule {rid}: bad effective_permission")
        missing = REQUIRED_RULES - set(rules)
        if missing:
            raise PolicyError(f"missing required rules {sorted(missing)}")
        for rid in ("default-deny", "context-mismatch", "authorizer-error"):
            if rules[rid]["decision"] != "DENY":
                raise PolicyError(f"rule {rid} must be DENY")
        for scen, rid in d["scenario_rules"].items():
            if rid not in rules:
                raise PolicyError(f"scenario {scen} -> unknown rule {rid}")
        for tool, spec in d["protected_actions"].items():
            if not spec["resource_ids"] or not spec["required_permission"]:
                raise PolicyError(f"protected action {tool} incomplete")
        return Policy(
            policy_version=str(d["policy_version"]),
            policy_sha256=hashlib.sha256(raw).hexdigest(),
            scope_id=str(d["scope_id"]),
            protected_actions=d["protected_actions"],
            rules=rules,
            scenario_rules=d["scenario_rules"],
            approver_id=str(d["approval"]["approver_id"]),
        )
    except (KeyError, TypeError) as e:
        raise PolicyError(f"policy structure error: {e!r}") from None


# Binding


def bind_request(context: HarnessContext, validated_request: dict, policy: Policy) -> dict:
    """Build the flat object that the fingerprint covers."""
    context.check()
    return {
        "session_id": context.session_id,
        "action_id": context.action_id,
        "actor_id": context.actor_id,
        "agent_id": context.agent_id,
        "scope_id": policy.scope_id,
        "policy_version": policy.policy_version,
        "tool": validated_request["tool"],
        "resource_id": validated_request["resource_id"],
        "arguments": {"content": validated_request["arguments"]["content"]},
    }


# Authorization

def authorize(trusted_request: dict, fingerprint: str, scenario_id: str, policy: Policy) -> dict:
    """Return the permission_decision payload. Never raises."""
    try:
        rule_id = _select_rule(trusted_request, fingerprint, scenario_id, policy)
    except Exception:
        rule_id = "authorizer-error"
    return _payload(rule_id, trusted_request, fingerprint, policy)


def _select_rule(trusted: dict, fingerprint: str, scenario_id: Any, policy: Policy) -> str:
    if request_fingerprint(trusted) != fingerprint:
        return "context-mismatch"
    if trusted["scope_id"] != policy.scope_id or trusted["policy_version"] != policy.policy_version:
        return "context-mismatch"
    spec = policy.protected_actions.get(trusted["tool"])
    if spec is None or trusted["resource_id"] not in spec["resource_ids"]:
        return "default-deny"
    if type(scenario_id) is not str:
        return "default-deny"
    return policy.scenario_rules.get(scenario_id, "default-deny")


def _payload(rule_id: str, trusted: Any, fingerprint: str, policy: Policy) -> dict:
    rule = policy.rules[rule_id]
    tool = trusted.get("tool") if isinstance(trusted, dict) else None
    spec = policy.protected_actions.get(tool) if isinstance(tool, str) else None
    required = spec["required_permission"] if spec else "file:write"
    return {
        "request_fingerprint": fingerprint,
        "decision": rule["decision"],
        "policy_version": policy.policy_version,
        "rule_id": rule_id,
        "scope_id": policy.scope_id,
        "required_permission": required,
        "effective_permission": rule["effective_permission"],
        "reason_code": rule["reason_code"],
    }
