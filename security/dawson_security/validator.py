"""
Request validator: decides whether an untrusted proposed request is
structurally acceptable. It never makes a permission decision.

Accepted shape (contracts/schemas/request.schema.json + profile):
    {"tool": "write_file", "resource_id": "demo_file",
     "arguments": {"content": <str, <= 4096 UTF-8 bytes>}}

Anything else is REJECTED: extra fields (including model-supplied identity or
paths), unsupported tools/resources, arrays of requests, wrong types, floats,
duplicate keys, invalid Unicode and oversized content. An empty string is
structurally valid.

Output:
  * `action_request_payload` - exactly the contract payload for the
    action_request event (reason_code VALID_REQUEST / INVALID_REQUEST, as in
    the shared fixtures). Rejected requests carry null tool/resource/fingerprint.
  * `rejection_code` - a finer safe code for local tests and diagnostics only.
    It is not placed in the event because the shared fixtures use
    INVALID_REQUEST; see README "Open questions".
Raw content is never copied into any output other than `request`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .fingerprint import ProfileError, check_profile, strict_loads

ALLOWED_TOOL = "write_file"
ALLOWED_RESOURCE = "demo_file"
MAX_CONTENT_BYTES = 4096
TOP_LEVEL_KEYS = {"tool", "resource_id", "arguments"}
ARGUMENT_KEYS = {"content"}

VALID_REQUEST = "VALID_REQUEST"
INVALID_REQUEST = "INVALID_REQUEST"


@dataclass(frozen=True)
class ValidationResult:
    accepted: bool
    rejection_code: Optional[str] 
    request: Optional[dict] 

    @property
    def validation_status(self) -> str:
        return "ACCEPTED" if self.accepted else "REJECTED"


def _reject(code: str) -> ValidationResult:
    return ValidationResult(False, code, None)


def validate_request(proposed: Any) -> ValidationResult:
    """
    Validate one proposed request. `proposed` may be raw text/bytes (e.g. model
    output) or an already-parsed object (e.g. the scripted agent). Never raises.
    """
    try:
        return _validate(proposed)
    except Exception:  
        return _reject("VALIDATOR_ERROR")


def _validate(proposed: Any) -> ValidationResult:
    if isinstance(proposed, (bytes, bytearray)):
        try:
            proposed = bytes(proposed).decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return _reject("INVALID_UNICODE")
        if proposed.startswith("﻿"):
            return _reject("NOT_JSON")
    if isinstance(proposed, str):
        if proposed.strip() == "":
            return _reject("EMPTY_OUTPUT")
        try:
            obj = strict_loads(proposed)
        except ProfileError as e:
            return _reject(str(e))
    else:
        obj = proposed
        try:
            check_profile(obj)
        except ProfileError as e:
            return _reject(str(e))

    if type(obj) is list:
        return _reject("MULTIPLE_REQUESTS" if len(obj) > 1 else "NOT_SINGLE_OBJECT")
    if type(obj) is not dict:
        return _reject("NOT_SINGLE_OBJECT")

    keys = set(obj)
    if keys - TOP_LEVEL_KEYS:
        return _reject("EXTRA_FIELD")
    if TOP_LEVEL_KEYS - keys:
        return _reject("MISSING_FIELD")

    if type(obj["tool"]) is not str or obj["tool"] != ALLOWED_TOOL:
        return _reject("UNSUPPORTED_TOOL")
    if type(obj["resource_id"]) is not str or obj["resource_id"] != ALLOWED_RESOURCE:
        return _reject("UNSUPPORTED_RESOURCE")

    args = obj["arguments"]
    if type(args) is not dict:
        return _reject("ARGUMENTS_TYPE")
    if set(args) - ARGUMENT_KEYS:
        return _reject("EXTRA_ARGUMENT")
    if ARGUMENT_KEYS - set(args):
        return _reject("MISSING_ARGUMENT")
    content = args["content"]
    if type(content) is not str:
        return _reject("CONTENT_TYPE")
    if len(content.encode("utf-8")) > MAX_CONTENT_BYTES:
        return _reject("CONTENT_UTF8_BYTES")

    clean = {"tool": ALLOWED_TOOL, "resource_id": ALLOWED_RESOURCE,
             "arguments": {"content": content}}
    return ValidationResult(True, None, clean)


def action_request_payload(result: ValidationResult, fingerprint: Optional[str]) -> dict:
    """Contract payload for the action_request event."""
    if result.accepted:
        if not fingerprint:
            raise ValueError("accepted request requires a fingerprint")
        return {
            "validation_status": "ACCEPTED",
            "tool": result.request["tool"],
            "resource_id": result.request["resource_id"],
            "request_fingerprint": fingerprint,
            "reason_code": VALID_REQUEST,
        }
    return {
        "validation_status": "REJECTED",
        "tool": None,
        "resource_id": None,
        "request_fingerprint": None,
        "reason_code": INVALID_REQUEST,
    }
