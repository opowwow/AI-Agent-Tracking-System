

import hashlib
import json

CANONICALIZATION_VERSION = "py-json-v1"
STARTING_HASH = "0" * 64
MAX_SAFE_INT = 9007199254740991


class InvalidJSON(ValueError):
    pass


def check_values(value):
    if value is None or isinstance(value, bool):
        return

    if isinstance(value, int):
        if abs(value) > MAX_SAFE_INT:
            raise InvalidJSON("Integer is outside the supported range")

    elif isinstance(value, str):
        if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
            raise InvalidJSON("Invalid Unicode character")

    elif isinstance(value, list):
        for item in value:
            check_values(item)

    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise InvalidJSON("Object keys must be strings")
            check_values(key)
            check_values(item)

    else:
        raise InvalidJSON("Unsupported JSON number or value")


def check_pairs(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise InvalidJSON("Duplicate JSON field")
        result[key] = value

    return result


def reject_number(value):
    raise InvalidJSON("Floating-point numbers are not allowed")


def load_json(text):
    try:
        data = json.loads(
            text,
            object_pairs_hook=check_pairs,
            parse_float=reject_number,
            parse_constant=reject_number,
        )
        check_values(data)
        return data

    except (UnicodeError, json.JSONDecodeError, TypeError, RecursionError) as error:
        raise InvalidJSON("Invalid JSON") from error


def canonical_json(value):
    check_values(value)

    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def calculate_hash(submission, previous_hash):
    data = {
        "canonicalization_version": CANONICALIZATION_VERSION,
        "previous_hash": previous_hash,
        "submission": submission,
    }

    message = canonical_json(data).encode("utf-8")

    return hashlib.sha256(message).hexdigest()
