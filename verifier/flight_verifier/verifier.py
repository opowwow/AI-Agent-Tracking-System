"""Compare one file with the state supplied by the trusted harness.
Requires a trusted local workspace with one writer. Does not authorize, execute,
create files, or save events. Hostile directory swaps and privileged writers
are not fully covered.
"""
from dataclasses import dataclass, fields
from pathlib import Path
import os
import re
import stat

_UUID_PATTERN = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_WINDOWS_REPARSE_POINT_FLAG = 0x400
_EXPECTED_BYTES = {
    "INITIAL_UNCHANGED_STATE": b"status=pending\n",
    "SUCCESSFUL_FINAL_STATE": b"status=complete\n",
}


def _is_valid_uuid(value):
    return type(value) is str and _UUID_PATTERN.fullmatch(value) is not None


@dataclass(frozen=True)
class VerificationInput:
    """Trusted context; frozen prevents normal assignment after construction."""
    fixture_version: str
    session_id: str
    action_id: str
    scope_id: str
    resource_id: str
    expected_condition: str

    def __post_init__(self):
        # Check types before membership tests or comparisons.
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not str:
                raise ValueError("INVALID_TRUSTED_VERIFIER_TYPES")
        if (
            self.fixture_version != "start-1"
            or self.scope_id != "demo_workspace"
            or self.resource_id != "demo_file"
            or self.expected_condition not in _EXPECTED_BYTES
            or not _is_valid_uuid(self.session_id)
            or not _is_valid_uuid(self.action_id)
        ):
            raise ValueError("INVALID_TRUSTED_VERIFIER_CONTEXT")

    @classmethod
    def from_mapping(cls, value):
        if type(value) is not dict:
            raise ValueError("INVALID_TRUSTED_VERIFIER_FIELDS")
        required_fields = {field.name for field in fields(cls)}
        if set(value) != required_fields:
            raise ValueError("INVALID_TRUSTED_VERIFIER_FIELDS")
        if any(type(v) is not str for v in value.values()):
            raise ValueError("INVALID_TRUSTED_VERIFIER_TYPES")
        # Construction also checks the allowed values and identifier format.
        return cls(**value)


@dataclass(frozen=True)
class Observation:
    """Observation plus its context; the recorder supplies the event ID."""
    context: VerificationInput
    expected_match: bool | None
    reason_code: str

    def __post_init__(self):
        expected_match_by_reason = {
            "EXPECTED_MATCH": True, "EXPECTED_MISMATCH": False,
            "OBSERVATION_UNAVAILABLE": None,
        }
        # Ordered checks protect the lookup; "is" rejects 1 in place of True.
        if (
            type(self.context) is not VerificationInput
            or type(self.reason_code) is not str
            or self.reason_code not in expected_match_by_reason
            or self.expected_match is not expected_match_by_reason[self.reason_code]
        ):
            raise ValueError("INVALID_OBSERVATION")

    def observation_payload(self):
        observation_status = "UNAVAILABLE" if self.expected_match is None else "AVAILABLE"
        return {
            "method": "independent_file_read",
            "scope_id": self.context.scope_id,
            "resource_id": self.context.resource_id,
            "observation_status": observation_status,
            "expected_match": self.expected_match,
            "reason_code": self.reason_code,
        }

    def verification_payload(self, observation_event_id):
        if not _is_valid_uuid(observation_event_id):
            raise ValueError("INVALID_OBSERVATION_EVENT_ID")
        if self.expected_match is None:
            verdict = "UNKNOWN"
        elif self.expected_match:
            verdict = "VERIFIED"
        else:
            verdict = "FAILED"
        return {
            "verdict": verdict,
            "observation_event_id": observation_event_id,
            "reason_code": self.reason_code,
        }


def _is_link_or_reparse_point(file_info):
    if stat.S_ISLNK(file_info.st_mode):
        return True
    # Windows reparse points include junctions. Other hosts may lack this field.
    attributes = getattr(file_info, "st_file_attributes", 0)
    return bool(attributes & _WINDOWS_REPARSE_POINT_FLAG)


def _check_parent_directories(path):
    # Walk from the filesystem root down to the configured workspace.
    directories = [path, *path.parents]
    for directory in reversed(directories):
        if _is_link_or_reparse_point(directory.lstat()):
            raise OSError("UNSAFE_PATH")


def _file_state(info):
    """Metadata used to detect observed replacement or change; not a hash."""
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _same_file(path_info, opened_info):
    path_state = _file_state(path_info)
    opened_state = _file_state(opened_info)
    # Windows can report different ctime values through lstat and fstat.
    # Each method's full state is still compared before and after reading.
    if os.name == "nt":
        return path_state[:-1] == opened_state[:-1]
    return path_state == opened_state


def _validate_target_name(target_name):
    # Accept a filename, not a path or a Windows alternate data stream.
    if (
        type(target_name) is not str
        or target_name in ("", ".", "..")
        or any(character in target_name for character in ("/", "\\", ":", "\x00"))
        or target_name.endswith((" ", "."))
    ):
        raise ValueError("INVALID_CONFIGURED_FILENAME")


def _read_if_stable(root, target, expected):
    """Return True/False for a usable observation, or None when unavailable."""
    file_descriptor = None
    match = None
    try:
        # 1. Check the workspace and target before opening the file.
        _check_parent_directories(root)
        if not stat.S_ISDIR(root.lstat().st_mode):
            return None
        before = target.lstat()
        if _is_link_or_reparse_point(before) or not stat.S_ISREG(before.st_mode):
            return None
        resolved_root = root.resolve(strict=True)
        resolved_target = target.resolve(strict=True)
        if not resolved_target.is_relative_to(resolved_root):
            return None
        # Use supported flags; metadata checks remain necessary on all hosts.
        flags = os.O_RDONLY
        flags |= getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        flags |= getattr(os, "O_NONBLOCK", 0)
        file_descriptor = os.open(target, flags)
        # 2. Check that the opened file matches the inspected target.
        opened = os.fstat(file_descriptor)
        if not stat.S_ISREG(opened.st_mode) or not _same_file(before, opened):
            return None
        # 3. Read only enough to detect an exact match or extra content.
        read_limit = len(expected) + 1
        content = bytearray()
        while len(content) < read_limit:
            remaining = read_limit - len(content)
            chunk = os.read(file_descriptor, remaining)
            if not chunk:
                break
            content.extend(chunk)
        # 4. Check for observed changes to the open file or its path.
        after = os.fstat(file_descriptor)
        current = target.lstat()
        _check_parent_directories(root)
        if (
            _file_state(opened) != _file_state(after)
            or _file_state(before) != _file_state(current)
            or not _same_file(current, after)
            or _is_link_or_reparse_point(current)
        ):
            return None
        match = bytes(content) == expected
    except (OSError, ValueError, RuntimeError):
        # Do not expose paths, file contents, or operating-system errors.
        match = None
    finally:
        if file_descriptor is not None:
            try:
                os.close(file_descriptor)
            except OSError:
                match = None
    # Returning after finally ensures a close failure cannot report a match.
    return match


def observe(context, workspace, *, target_name="demo_file.txt"):
    """Read the configured file and return observation data for the recorder.
    Expected state and file mapping must come from the trusted harness.
    This function does not create or reset files. Reading may update access time.
    It does not return file contents, paths, or operating-system errors.
    """
    if type(context) is not VerificationInput:
        raise ValueError("TRUSTED_CONTEXT_REQUIRED")
    _validate_target_name(target_name)
    root = Path(os.path.abspath(os.fspath(workspace)))
    target = root / target_name
    expected = _EXPECTED_BYTES[context.expected_condition]
    match = _read_if_stable(root, target, expected)
    if match is None:
        reason_code = "OBSERVATION_UNAVAILABLE"
    elif match:
        reason_code = "EXPECTED_MATCH"
    else:
        reason_code = "EXPECTED_MISMATCH"
    return Observation(context, match, reason_code)
