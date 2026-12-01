"""Keep generated fixtures, embedded schemas, and verifier payloads aligned."""
import json
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "contracts"))
from make_examples import build, encode
from flight_verifier import Observation, VerificationInput


class ExampleTests(unittest.TestCase):
    def test_embedded_schemas_match_their_sources(self):
        folder = ROOT / "contracts/schemas"
        event = json.loads((folder / "event.schema.json").read_text(encoding="utf-8"))
        stored = json.loads((folder / "stored_event.schema.json").read_text(encoding="utf-8"))
        response = json.loads((folder / "events_response.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["properties"]["submission"], event)
        self.assertEqual(response["properties"]["items"]["items"], stored)

    def test_generated_examples_match(self):
        folder = ROOT / "contracts/examples"
        expected = build()
        self.assertEqual(set(expected), {path.name for path in folder.glob("*.json")})
        for name, value in expected.items():
            with self.subTest(file=name):
                self.assertEqual((folder / name).read_bytes(), encode(value))

    def test_verifier_examples_match_real_payloads(self):
        examples = build()
        input_data = examples["component_handoff_examples.json"]["verifier_input"]
        context = VerificationInput.from_mapping(input_data)
        for label, match, reason in (
            ("allowed", True, "EXPECTED_MATCH"),
            ("verification_mismatch", False, "EXPECTED_MISMATCH"),
            ("observation_unavailable", None, "OBSERVATION_UNAVAILABLE"),
            ("tool_failed", False, "EXPECTED_MISMATCH"),
        ):
            with self.subTest(label=label):
                events = examples[label + "_trace.json"]["events"]
                observation = Observation(context, match, reason)
                self.assertEqual(events[-3]["payload"], observation.observation_payload())
                self.assertEqual(
                    events[-2]["payload"],
                    observation.verification_payload(events[-3]["event_id"]),
                )


if __name__ == "__main__":
    unittest.main()
