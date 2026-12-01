"""One read-only observation. Does not allocate/persist recorder events."""
import argparse
import json
from .verifier import VerificationInput, observe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--target-name", default="demo_file.txt")
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--action-id", required=True)
    parser.add_argument("--observation-event-id", required=True,
                        help="ID allocated by recorder, not proof of persistence")
    parser.add_argument("--expected", required=True,
                        choices=["INITIAL_UNCHANGED_STATE", "SUCCESSFUL_FINAL_STATE"])
    args = parser.parse_args()
    try:
        context = VerificationInput(
            fixture_version="start-1", session_id=args.session_id,
            action_id=args.action_id, scope_id="demo_workspace",
            resource_id="demo_file", expected_condition=args.expected,
        )
        result = observe(context, args.workspace, target_name=args.target_name)
        payload = result.verification_payload(args.observation_event_id)
    except (ValueError, TypeError):
        parser.exit(2, "INVALID_VERIFIER_INPUT\n")
    print(json.dumps({
        "observation_payload": result.observation_payload(),
        "verification_payload": payload,
    }, indent=2))
    return {"VERIFIED": 0, "FAILED": 1, "UNKNOWN": 2}[payload["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
