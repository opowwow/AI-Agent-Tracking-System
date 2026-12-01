
import re
from datetime import datetime
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)


UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
HASH_PATTERN = r"[0-9a-f]{64}"
CODE_PATTERN = r"[A-Z][A-Z0-9_]{0,63}"
LABEL_PATTERN = r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"
PERMISSION_PATTERN = r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}"


def is_uuid(value):
    return isinstance(value, str) and re.fullmatch(UUID_PATTERN, value) is not None


def is_hash(value):
    return isinstance(value, str) and re.fullmatch(HASH_PATTERN, value) is not None


class CleanModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Privacy(CleanModel):
    data_classification: Literal["synthetic"]
    redacted_fields: list[str]

    @field_validator("redacted_fields")
    @classmethod
    def check_redacted_fields(cls, values):
        if any(not isinstance(value, str) or not re.fullmatch(LABEL_PATTERN, value) for value in values):
            raise ValueError("Invalid redacted field label")
        return values


class SessionStart(CleanModel):
    scenario_id: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")
    input_mode: Literal["SCRIPTED", "MODEL"]
    fixture_version: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")


class ActionRequest(CleanModel):
    validation_status: Literal["ACCEPTED", "REJECTED"]
    tool: Literal["write_file"] | None
    resource_id: Literal["demo_file"] | None
    request_fingerprint: str | None
    reason_code: str = Field(pattern=f"^{CODE_PATTERN}$")

    @model_validator(mode="after")
    def check_request(self):
        if self.validation_status == "ACCEPTED":
            if (
                self.tool != "write_file"
                or self.resource_id != "demo_file"
                or not is_hash(self.request_fingerprint)
            ):
                raise ValueError("Invalid accepted request")
        else:
            if (
                self.tool is not None
                or self.resource_id is not None
                or self.request_fingerprint is not None
            ):
                raise ValueError("Rejected request must use null values")

        return self


class PermissionDecision(CleanModel):
    request_fingerprint: str
    decision: Literal["ALLOW", "DENY", "REQUIRE_APPROVAL"]
    policy_version: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")
    rule_id: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")
    scope_id: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")
    required_permission: str = Field(min_length=1, max_length=64, pattern=f"^{PERMISSION_PATTERN}$")
    effective_permission: str = Field(min_length=1, max_length=64, pattern=f"^{PERMISSION_PATTERN}$")
    reason_code: str = Field(pattern=f"^{CODE_PATTERN}$")


class HumanApproval(CleanModel):
    request_fingerprint: str
    approval_id: str
    approver_id: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")
    decision: Literal["APPROVED", "REJECTED"]


class ExecutionResult(CleanModel):
    request_fingerprint: str | None
    execution_status: Literal["SUCCEEDED", "FAILED", "NOT_RUN"]
    reason_code: str = Field(pattern=f"^{CODE_PATTERN}$")


class Observation(CleanModel):
    method: Literal["independent_file_read"]
    scope_id: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")
    resource_id: Literal["demo_file"]
    observation_status: Literal["AVAILABLE", "UNAVAILABLE"]
    expected_match: StrictBool | None
    reason_code: str = Field(pattern=f"^{CODE_PATTERN}$")

    @model_validator(mode="after")
    def check_observation(self):
        if self.observation_status == "AVAILABLE":
            if self.expected_match is None:
                raise ValueError("Available observation needs a match result")

        if self.observation_status == "UNAVAILABLE":
            if self.expected_match is not None:
                raise ValueError("Unavailable observation must have a null match")

        return self


class Verification(CleanModel):
    verdict: Literal["VERIFIED", "FAILED", "UNKNOWN"]
    observation_event_id: str
    reason_code: str = Field(pattern=f"^{CODE_PATTERN}$")


class SessionEnd(CleanModel):
    run_status: Literal["COMPLETE", "FAILED", "INCOMPLETE"]
    reason_code: str = Field(pattern=f"^{CODE_PATTERN}$")
    last_action_id: str | None


PAYLOAD_TYPES = {
    "session_start": SessionStart,
    "action_request": ActionRequest,
    "permission_decision": PermissionDecision,
    "human_approval": HumanApproval,
    "execution_result": ExecutionResult,
    "observation": Observation,
    "verification": Verification,
    "session_end": SessionEnd,
}


SOURCE_TYPES = {
    "session_start": ("harness",),
    "action_request": ("harness", "adapter"),
    "permission_decision": ("security",),
    "human_approval": ("security",),
    "observation": ("verifier",),
    "verification": ("verifier",),
    "session_end": ("harness", "recorder"),
}


class Event(CleanModel):
    schema_version: Literal["0.2"]
    session_id: str
    event_id: str
    sequence_number: StrictInt = Field(ge=1, le=9007199254740991)
    timestamp_utc: str
    source_component: Literal[
        "harness", "adapter", "security",
        "executor", "verifier", "recorder"
    ]
    event_type: Literal[
        "session_start",
        "action_request",
        "permission_decision",
        "human_approval",
        "execution_result",
        "observation",
        "verification",
        "session_end",
    ]
    action_id: str | None
    actor_id: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")
    agent_id: str = Field(min_length=1, max_length=64, pattern=f"^{LABEL_PATTERN}$")
    payload: dict[str, Any]
    privacy: Privacy

    @field_validator("session_id", "event_id")
    @classmethod
    def check_id(cls, value):
        if not is_uuid(value):
            raise ValueError("Invalid UUID")
        return value

    @field_validator("timestamp_utc")
    @classmethod
    def check_timestamp(cls, value):
        pattern = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z"

        if not re.fullmatch(pattern, value):
            raise ValueError("Invalid UTC timestamp")

        try:
            datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
        except ValueError:
            raise ValueError("Invalid date or time") from None

        return value

    @model_validator(mode="after")
    def check_event(self):
        if not self.actor_id.strip() or not self.agent_id.strip():
            raise ValueError("Actor and agent IDs cannot be empty")

        if self.event_type in ("session_start", "session_end"):
            if self.action_id is not None:
                raise ValueError("Session events cannot have an action ID")
        elif not is_uuid(self.action_id):
            raise ValueError("Invalid action ID")

        payload = PAYLOAD_TYPES[self.event_type].model_validate(self.payload)

        if self.event_type == "execution_result":
            if payload.execution_status == "NOT_RUN":
                if self.source_component != "harness":
                    raise ValueError("NOT_RUN must come from harness")
            elif self.source_component != "executor":
                raise ValueError("Execution must come from executor")

        elif self.source_component not in SOURCE_TYPES[self.event_type]:
            raise ValueError("Wrong source for event type")

        if self.event_type in ("permission_decision", "human_approval"):
            if not is_hash(payload.request_fingerprint):
                raise ValueError("Invalid request fingerprint")

        if self.event_type == "execution_result":
            if payload.request_fingerprint is not None:
                if not is_hash(payload.request_fingerprint):
                    raise ValueError("Invalid request fingerprint")

            if payload.execution_status != "NOT_RUN":
                if payload.request_fingerprint is None:
                    raise ValueError("Execution needs a fingerprint")

        if self.event_type == "human_approval":
            if not is_uuid(payload.approval_id):
                raise ValueError("Invalid approval ID")

        if self.event_type == "verification":
            if not is_uuid(payload.observation_event_id):
                raise ValueError("Invalid observation event ID")

        if self.event_type == "session_end":
            if payload.last_action_id is not None:
                if not is_uuid(payload.last_action_id):
                    raise ValueError("Invalid last action ID")

        return self
