"""Check bundled schemas and synthetic traces using the standard library.
Reads local schemas. Not a full JSON Schema validator, runtime permission gate,
backend, or privacy filter. JSON encoding follows py-json-v1, not RFC 8785.
"""
import json
import re
import hashlib
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_INT = 9007199254740991
_MAX_CONTENT_BYTES = 4096
_JSON_TYPES = {
    "null": type(None), "boolean": bool, "integer": int,
    "string": str, "object": dict, "array": list,
}
_LENGTH_RULES = {
    list: ("minItems", "maxItems", "items length"),
    str: ("minLength", "maxLength", "string length"),
}


def profile(value):
    """Validate the allowed Python values before JSON encoding or hashing."""
    if value is None or type(value) is bool:
        return
    if type(value) is int:
        if abs(value) > MAX_INT:
            raise ValueError('INTEGER_RANGE')
    elif type(value) is str:
        value.encode('utf-8', errors='strict')
    elif type(value) is list:
        for item in value:
            profile(item)
    elif type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError('OBJECT_KEY_TYPE')
            profile(key)
            profile(item)
    else:
        raise ValueError('UNSUPPORTED_JSON_TYPE')


def load_json(text):
    """Read JSON while rejecting duplicate keys, floats, and invalid values."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('DUPLICATE_JSON_KEY')
            result[key] = value
        return result

    def reject_number(_):
        raise ValueError('FLOAT_OR_NONFINITE')

    value = json.loads(text, object_pairs_hook=unique_object,
                       parse_float=reject_number, parse_constant=reject_number)
    profile(value)
    return value


def canonical_bytes(value):
    """Encode stable JSON bytes using py-json-v1, not RFC 8785."""
    profile(value)
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')


def digest(value):
    """Return the SHA-256 hex digest of the stable JSON bytes."""
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


SUPPORTED = {'$schema', '$id', 'title', 'description', '$comment',
             'type', 'const', 'enum', 'required', 'properties',
             'additionalProperties', 'items', 'minItems', 'maxItems',
             'minLength', 'maxLength', 'minimum', 'maximum', 'pattern', 'oneOf'}


def audit_subset(schema):
    """Reject unsupported keywords; not full schema-definition validation."""
    unknown = set(schema) - SUPPORTED
    if unknown:
        raise ValueError('UNSUPPORTED_SCHEMA_KEYWORDS ' + repr(sorted(unknown)))
    for child in schema.get('properties', {}).values():
        audit_subset(child)
    if 'items' in schema:
        audit_subset(schema['items'])
    for child in schema.get('oneOf', []):
        audit_subset(child)


def schema_errors(schema, value, path='$'):
    """Collect violations of the schema rules supported by this package."""
    errors = []
    if 'oneOf' in schema:
        # Exactly one alternative must match.
        matching_options = sum(
            not schema_errors(option, value, path) for option in schema['oneOf']
        )
        if matching_options != 1:
            errors.append(path + ': oneOf')
    if 'type' in schema:
        allowed_types = schema['type']
        if not isinstance(allowed_types, list):
            allowed_types = [allowed_types]
        # Exact types reject True where integer 1 is required.
        if not any(type(value) is _JSON_TYPES.get(name) for name in allowed_types):
            return errors + [path + ': type']
    if 'const' in schema and (value != schema['const'] or type(value) is not type(schema['const'])):
        errors.append(path + ': const')
    if 'enum' in schema and not any(value == v and type(value) is type(v) for v in schema['enum']):
        errors.append(path + ': enum')
    if type(value) is dict:
        for key in schema.get('required', []):
            if key not in value:
                errors.append(path + ': missing ' + key)
        properties = schema.get('properties', {})
        if schema.get('additionalProperties') is False and set(value) - set(properties):
            errors.append(path + ': extra properties')
        for key in set(value) & set(properties):
            errors.extend(schema_errors(properties[key], value[key], path + '.' + key))
    if type(value) in _LENGTH_RULES:
        lower, upper, message = _LENGTH_RULES[type(value)]
        if not schema.get(lower, 0) <= len(value) <= schema.get(upper, float('inf')):
            errors.append(path + ': ' + message)
    if type(value) is list and 'items' in schema:
        for index, item in enumerate(value):
            errors.extend(schema_errors(schema['items'], item, f'{path}[{index}]'))
    if type(value) is str and 'pattern' in schema and re.search(schema['pattern'], value) is None:
        errors.append(path + ': pattern')
    if type(value) is int:
        if not schema.get('minimum', -float('inf')) <= value <= schema.get('maximum', float('inf')):
            errors.append(path + ': range')
    return errors


def _check_dates(value):
    """Check calendar validity; schemas check timestamp spelling."""
    if type(value) is dict:
        for key, child in value.items():
            if (key.endswith("_at_utc") or key == "timestamp_utc") and child is not None:
                datetime.strptime(child, "%Y-%m-%dT%H:%M:%S.%fZ")
            _check_dates(child)
    elif type(value) is list:
        for child in value:
            _check_dates(child)


def validate(schema_name, value):
    """Validate against a trusted bundled schema and the project JSON rules."""
    profile(value)
    schema = load_json((HERE / 'schemas' / schema_name).read_text(encoding='utf-8'))
    audit_subset(schema)
    errors = schema_errors(schema, value)
    if errors:
        raise ValueError('; '.join(errors))
    _check_dates(value)
    if schema_name == 'request.schema.json':
        content_bytes = value['arguments']['content'].encode('utf-8')
        if len(content_bytes) > _MAX_CONTENT_BYTES:
            raise ValueError('CONTENT_UTF8_BYTES')
    return value


def ack_matches(event, ack):
    """Check ACK structure and event identity; not proof of a live commit."""
    validate('event.schema.json', event)
    validate('ack.schema.json', ack)
    if any(event[k] != ack[k] for k in ('event_id', 'session_id', 'sequence_number')):
        raise ValueError('ACK_MISMATCH')
    return True


def check_complete_fixture(events):
    """Check complete synthetic traces. Partial evidence uses separate examples."""
    for event in events:
        validate("event.schema.json", event)
    if (
        not events
        or events[0]["event_type"] != "session_start"
        or events[-1]["event_type"] != "session_end"
    ):
        raise ValueError("FIXTURE_BOUNDARIES")
    # Each complete fixture represents one session and one action.
    if len({event["event_id"] for event in events}) != len(events):
        raise ValueError("DUPLICATE_EVENT")
    sequence_numbers = [event["sequence_number"] for event in events]
    if sequence_numbers != list(range(1, len(events) + 1)):
        raise ValueError("FIXTURE_SEQUENCE")
    for field in ("session_id", "actor_id", "agent_id"):
        if len({event[field] for event in events}) != 1:
            raise ValueError("IDENTITY_MISMATCH")
    action_ids = {event["action_id"] for event in events if event["action_id"] is not None}
    if len(action_ids) != 1 or events[-1]["payload"]["last_action_id"] not in action_ids:
        raise ValueError("ACTION_MISMATCH")
    event_types = [event["event_type"] for event in events]
    if len(set(event_types)) != len(event_types):
        raise ValueError("REPEATED_EVENT_TYPE")
    # The decision path determines which events must appear, in order.
    events_by_type = {event["event_type"]: event for event in events}
    request = events_by_type["action_request"]["payload"]
    expected_types = ["session_start", "action_request"]
    authorized = False
    if request["validation_status"] == "ACCEPTED":
        permission = events_by_type["permission_decision"]["payload"]
        expected_types.append("permission_decision")
        authorized = permission["decision"] == "ALLOW"
        if permission["decision"] == "REQUIRE_APPROVAL":
            expected_types.append("human_approval")
            approval = events_by_type["human_approval"]["payload"]
            authorized = approval["decision"] == "APPROVED"
    expected_types += ["execution_result", "observation", "verification", "session_end"]
    if event_types != expected_types:
        raise ValueError("FIXTURE_LIFECYCLE")
    for event in events:
        payload = event["payload"]
        if (
            "request_fingerprint" in payload
            and payload["request_fingerprint"] != request["request_fingerprint"]
        ):
            raise ValueError("FINGERPRINT_MISMATCH")
    execution = events_by_type["execution_result"]["payload"]
    executed = execution["execution_status"] != "NOT_RUN"
    if executed != authorized:
        raise ValueError("FIXTURE_GATE_CONTRADICTION")
    observation = events_by_type["observation"]
    verification = events_by_type["verification"]["payload"]
    match = observation["payload"]["expected_match"]
    expected_verdict = {True: "VERIFIED", False: "FAILED", None: "UNKNOWN"}[match]
    if (
        verification["observation_event_id"] != observation["event_id"]
        or verification["verdict"] != expected_verdict
    ):
        raise ValueError("VERIFICATION_LINK_OR_VERDICT")
    if events[-1]["payload"]["run_status"] != "COMPLETE":
        raise ValueError("NOT_COMPLETE_FIXTURE")
    return True
