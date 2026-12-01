"""
py-json-v1 serialization profile and the trusted-request fingerprint.

Matches contracts/check_contract.py (package BUILD-START-1.0):
  * objects with string keys, arrays, strings, booleans, null, and integers
    within +/-9007199254740991
  * no floats, NaN/Infinity, duplicate keys, or invalid Unicode scalar values
  * json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    allow_nan=False), UTF-8 encoded, no BOM, no normalization
This profile does not claim RFC 8785 compliance.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

CANONICALIZATION_VERSION = "py-json-v1"
MAX_INT = 9007199254740991

FINGERPRINT_FIELDS = (
    "session_id", "action_id", "actor_id", "agent_id",
    "scope_id", "policy_version",
    "tool", "resource_id", "arguments",
)


class ProfileError(ValueError):
    """Value is outside the py-json-v1 profile. Message is always a safe code."""


def check_profile(value: Any) -> None:
    if value is None or type(value) is bool:
        return
    if type(value) is int:
        if abs(value) > MAX_INT:
            raise ProfileError("INTEGER_RANGE")
    elif type(value) is str:
        try:
            value.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            raise ProfileError("INVALID_UNICODE") from None
    elif type(value) is list:
        for item in value:
            check_profile(item)
    elif type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ProfileError("OBJECT_KEY_TYPE")
            check_profile(key)
            check_profile(item)
    else:
        raise ProfileError("UNSUPPORTED_JSON_TYPE")


def strict_loads(text: str) -> Any:
    """Parse JSON text, rejecting duplicate keys, floats and non-finite values."""

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ProfileError("DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    def reject_number(_):
        raise ProfileError("FLOAT_OR_NONFINITE")

    try:
        value = json.loads(text, object_pairs_hook=unique_object,
                           parse_float=reject_number, parse_constant=reject_number)
    except ProfileError:
        raise
    except (ValueError, RecursionError):
        raise ProfileError("NOT_JSON") from None
    check_profile(value)
    return value


def canonical_bytes(value: Any) -> bytes:
    check_profile(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def request_fingerprint(trusted_request: dict) -> str:
    """SHA-256 over exactly the nine bound fields. Extra or missing keys are an error."""
    if type(trusted_request) is not dict or set(trusted_request) != set(FINGERPRINT_FIELDS):
        raise ProfileError("FINGERPRINT_FIELDS")
    return hashlib.sha256(canonical_bytes(trusted_request)).hexdigest()
