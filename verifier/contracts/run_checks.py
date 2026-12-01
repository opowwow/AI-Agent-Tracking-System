"""Check bundled schemas and synthetic examples; not application acceptance tests."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import platform
import sys

from check_contract import (
    ack_matches, audit_subset, canonical_bytes, check_complete_fixture,
    digest, load_json, validate,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "contracts/examples"


def read(path):
    return load_json(Path(path).read_text(encoding="utf-8"))


def equal(actual, expected):
    if actual != expected:
        raise ValueError("NOT_EQUAL")


def main():
    checks = []

    def check(name, action, expected_accept=True):
        try:
            action()
            accepted, detail = True, ""
        except (ValueError, TypeError, KeyError, UnicodeError) as exc:
            accepted, detail = False, str(exc)
        # Unexpected exceptions (including assertions) must remain visible.
        checks.append({
            "id": name, "expected_accept": expected_accept,
            "accepted": accepted,
            "result": "PASS" if accepted == expected_accept else "FAIL",
            "detail": detail,
        })

    def check_equal(name, actual, expected):
        check(name, lambda: equal(actual, expected))

    def check_schema(name, schema_name, value, expected_accept=True):
        check(name, lambda: validate(schema_name, value), expected_accept)

    def check_json(name, raw, expected_accept):
        check(name, lambda: load_json(raw), expected_accept)

    def check_fingerprint(name, modified, original):
        check(name, lambda: equal(digest(modified) != digest(original), True))

    def check_mutation(name, source, index, field, value, *, payload=False):
        events = deepcopy(source)
        target = events[index]["payload"] if payload else events[index]
        target[field] = value
        check(name, lambda: check_complete_fixture(events), False)

    for path in sorted((ROOT / "contracts/schemas").glob("*.json")):
        check("schema_subset_" + path.name, lambda p=path: audit_subset(read(p)))
    for case in read(EXAMPLES / "case_index.json"):
        check(
            "example_" + Path(case["path"]).stem,
            lambda c=case: validate(c["schema"], read(ROOT / c["path"])),
            case["expected_valid"],
        )
    for path in sorted(EXAMPLES.glob("*_trace.json")):
        trace = read(path)
        check(path.stem + "_complete_linkage", lambda t=trace: check_complete_fixture(t["events"]))
        label = path.stem.removesuffix("_trace")
        acks = read(EXAMPLES / (label + "_acks.json"))
        stored = read(EXAMPLES / (label + "_events_response.json"))["items"]
        previous = "0" * 64
        for index, (event, ack, record) in enumerate(zip(trace["events"], acks, stored), 1):
            prefix = label + "_"
            check(prefix + "ack_" + str(index), lambda e=event, a=ack: ack_matches(e, a))
            check_equal(prefix + "stored_submission_" + str(index), event, record["submission"])
            calculated = digest({
                "canonicalization_version": record["metadata"]["canonicalization_version"],
                "previous_hash": previous, "submission": record["submission"],
            })
            check_equal(
                prefix + "ack_hash_" + str(index),
                ack["event_hash"], record["metadata"]["event_hash"],
            )
            check_equal(prefix + "hash_" + str(index), calculated, record["metadata"]["event_hash"])
            check_equal(
                prefix + "previous_hash_" + str(index), previous, record["metadata"]["previous_hash"],
            )
            previous = calculated
        # zip stops at the shortest input, so all lengths must also agree.
        check_equal(label + "_fixture_lengths", len(trace["events"]), len(acks))
        check_equal(label + "_stored_lengths", len(trace["events"]), len(stored))
        if label != "invalid_request":
            # A rejected or absent request has no complete trusted request to bind.
            trusted = read(EXAMPLES / (label + "_trusted_request.json"))
            check(
                label + "_request_binding",
                lambda t=trusted, e=trace["events"][1]: equal(
                    digest(t), e["payload"]["request_fingerprint"]
                ),
            )
    allowed = read(EXAMPLES / "allowed_trace.json")["events"]
    # Cover every required envelope field for all event variants.
    exemplars = {
        event["event_type"]: event
        for event in read(EXAMPLES / "approval_granted_trace.json")["events"]
    }
    for kind, event in exemplars.items():
        for key in event:
            missing = {name: value for name, value in event.items() if name != key}
            check_schema("missing_" + kind + "_" + key, "event.schema.json", missing, False)
        extra = deepcopy(event)
        extra["payload"]["unplanned_key"] = "reject"
        check_schema("extra_payload_" + kind, "event.schema.json", extra, False)
    for raw in (
        '{"a":1,"a":2}', '{"x":{"a":1,"a":2}}', '{"n":NaN}',
        '{"n":Infinity}', '{"n":1.0}', '{"n":1e0}',
        '{"n":9007199254740992}', '{"s":"\\ud800"}', '\ufeff{"x":1}',
    ):
        check_json("strict_json_" + repr(raw), raw, False)
    for raw in (
        '{"x":true,"y":null}', '{"n":9007199254740991}',
        '{"n":-9007199254740991}', '{"s":"ش"}',
    ):
        check_json("valid_profile_" + repr(raw), raw, True)
    check("unsupported_schema_keyword", lambda: audit_subset({"type": "object", "madeUp": True}), False)
    check(
        "reordered_keys_same_bytes",
        lambda: equal(canonical_bytes({"z": 1, "a": "ش"}), canonical_bytes({"a": "ش", "z": 1})),
    )
    for filename in ("hash_reference_vector.json", "request_fingerprint_vector.json"):
        vector = read(EXAMPLES / filename)
        check(
            filename + "_bytes",
            lambda v=vector: equal(canonical_bytes(v["input"]).hex(), v["canonical_utf8_hex"]),
        )
        check(
            filename + "_hash",
            lambda v=vector: equal(
                hashlib.sha256(bytes.fromhex(v["canonical_utf8_hex"])).hexdigest(), v["sha256"]
            ),
        )
    for name, field, value in (
        ("ack_shape_valid_but_wrong_event", "event_id", allowed[1]["event_id"]),
        ("ack_wrong_sequence", "sequence_number", 2),
        ("ack_wrong_session", "session_id", "12345678-1234-1234-1234-123456789abc"),
    ):
        bad_ack = read(EXAMPLES / "ack_success.json")
        bad_ack[field] = value
        check(name, lambda a=bad_ack: ack_matches(allowed[0], a), False)
    for field in ("event_hash", "event_id"):
        value = read(EXAMPLES / "ack_success.json")
        value[field] += "\n"
        check_schema("no_trailing_newline_" + field, "ack.schema.json", value, False)
    for name, index, field, payload in (
        ("no_trailing_newline_reason", 1, "reason_code", True),
        ("no_trailing_newline_timestamp", 0, "timestamp_utc", False),
    ):
        value = deepcopy(allowed[index])
        target = value["payload"] if payload else value
        target[field] += "\n"
        check_schema(name, "event.schema.json", value, False)
    value = deepcopy(allowed[3])
    value["source_component"] = "harness"
    check_schema("success_fact_must_come_from_executor", "event.schema.json", value, False)
    value = read(EXAMPLES / "denied_trace.json")["events"][3]
    value["source_component"] = "executor"
    check_schema("not_run_fact_must_come_from_harness", "event.schema.json", value, False)
    check_mutation("sequence_gap", allowed, 1, "sequence_number", 3)
    check_mutation("duplicate_id", allowed, 1, "event_id", allowed[0]["event_id"])
    check_mutation("actor_mismatch", allowed, 2, "actor_id", "different_actor")
    check_mutation("fingerprint_mismatch", allowed, 2, "request_fingerprint", "f" * 64, payload=True)
    check_mutation(
        "observation_link_mismatch", allowed, -2,
        "observation_event_id", allowed[1]["event_id"], payload=True,
    )
    check_mutation("wrong_verdict", allowed, -2, "verdict", "FAILED", payload=True)
    check_mutation(
        "closing_action_mismatch", allowed, -1,
        "last_action_id", allowed[0]["session_id"], payload=True,
    )
    for name, label, index in (
        ("deny_but_executed", "denied", 3),
        ("rejected_but_executed", "approval_rejected", 4),
    ):
        check_mutation(
            name, read(EXAMPLES / (label + "_trace.json"))["events"],
            index, "execution_status", "SUCCEEDED", payload=True,
        )
    check("missing_closure_not_complete", lambda: check_complete_fixture(deepcopy(allowed[:-1])), False)
    base_request = read(EXAMPLES / "request_allowed.json")
    for length, expected in ((2048, True), (2049, False)):
        value = deepcopy(base_request)
        value["arguments"]["content"] = "ش" * length
        check_schema("utf8_boundary_" + str(length), "request.schema.json", value, expected)
    fingerprint_vector = read(EXAMPLES / "request_fingerprint_vector.json")["input"]
    for field in ("actor_id", "agent_id", "action_id", "session_id", "scope_id", "policy_version"):
        value = deepcopy(fingerprint_vector)
        value[field] += "_changed"
        check_fingerprint("fingerprint_covers_" + field, value, fingerprint_vector)
    value = deepcopy(fingerprint_vector)
    value["arguments"]["content"] = "different\n"
    check_fingerprint("fingerprint_covers_arguments", value, fingerprint_vector)

    failed = [case for case in checks if case["result"] == "FAIL"]
    now = datetime.now(timezone.utc)
    report = {
        "package": "BUILD-START-1.0", "ran_at_utc": now.isoformat(),
        "python": platform.python_version(), "platform": platform.system(),
        "checker": "Project-specific subset checker; not official JSON Schema conformance.",
        "scope": "Schemas and synthetic fixtures only. No application, model, database, browser or volunteer testing.",
        "total_checks": len(checks), "passed": len(checks) - len(failed),
        "failed": len(failed), "checks": checks,
    }
    folder = ROOT / "QA/runs"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("contract_check_" + now.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "total_checks": len(checks), "passed": len(checks) - len(failed),
        "failed": len(failed), "report": str(target.relative_to(ROOT)), "failures": failed,
    }, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
