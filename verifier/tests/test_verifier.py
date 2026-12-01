"""Exercise verifier observations, safe failure paths, fixture alignment, and CLI."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from flight_verifier import Observation, VerificationInput, observe

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "contracts"))
from check_contract import validate

EX = ROOT / "contracts/examples"
INPUT = json.loads((EX / "component_handoff_examples.json").read_text(encoding="utf-8"))["verifier_input"]
OBS_ID = "0ba2fc81-e2b7-500c-9775-16853eaa8e6b"
FINAL_BYTES = b"status=complete\n"
INITIAL_BYTES = b"status=pending\n"


class VerifierTests(unittest.TestCase):
    def test_direct_constructor_rejects_wrong_type(self):
        with self.assertRaises(ValueError):
            VerificationInput(**{**INPUT, "fixture_version": ["start-1"]})

    def test_invalid_reason_type(self):
        with self.assertRaises(ValueError):
            Observation(self.context, None, [])

    def test_close_error_returns_safe_unknown(self):
        self.file.write_bytes(FINAL_BYTES)
        original_close = os.close

        def failing_close(fd):
            original_close(fd)
            raise OSError("PRIVATE_PATH")
        with patch("flight_verifier.verifier.os.close", side_effect=failing_close):
            result = observe(self.context, self.root)
        self.assertIsNone(result.expected_match)
        self.assertNotIn("PRIVATE_PATH", json.dumps(result.observation_payload()))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.file = self.root / "demo_file.txt"
        self.context = VerificationInput.from_mapping(INPUT)

    def result(self, content):
        self.file.write_bytes(content)
        return observe(self.context, self.root)

    def test_match(self):
        self.assertIs(self.result(FINAL_BYTES).expected_match, True)

    def test_mismatch(self):
        self.assertIs(self.result(INITIAL_BYTES).expected_match, False)

    def test_empty_is_mismatch(self):
        self.assertIs(self.result(b"").expected_match, False)

    def test_exact_newline(self):
        for content in (b"status=complete", b"status=complete\r\n", FINAL_BYTES + b"\n"):
            with self.subTest(content=content):
                self.assertIs(self.result(content).expected_match, False)

    def test_binary_is_mismatch(self):
        self.assertIs(self.result(b"\xff\x00").expected_match, False)

    def test_long_prefix_is_not_match(self):
        self.assertIs(self.result(FINAL_BYTES + b"x" * 100000).expected_match, False)

    def test_read_is_bounded(self):
        self.file.write_bytes(b"x" * 100000)
        original_read = os.read
        counts = []

        def read(fd, size):
            counts.append(size)
            return original_read(fd, size)
        with patch("flight_verifier.verifier.os.read", side_effect=read):
            observe(self.context, self.root)
        self.assertTrue(counts)
        self.assertLessEqual(sum(counts), len(FINAL_BYTES) + 1)

    def test_short_reads(self):
        self.file.write_bytes(FINAL_BYTES)
        original_read = os.read
        with patch("flight_verifier.verifier.os.read", side_effect=lambda fd, n: original_read(fd, min(n, 2))):
            self.assertIs(observe(self.context, self.root).expected_match, True)

    def test_blocked_expected_unchanged(self):
        context = VerificationInput.from_mapping({**INPUT, "expected_condition": "INITIAL_UNCHANGED_STATE"})
        self.file.write_bytes(INITIAL_BYTES)
        result = observe(context, self.root)
        self.assertEqual(result.verification_payload(OBS_ID)["verdict"], "VERIFIED")
        self.assertNotIn("execution_status", result.observation_payload())

    def test_blocked_changed(self):
        context = VerificationInput.from_mapping({**INPUT, "expected_condition": "INITIAL_UNCHANGED_STATE"})
        self.file.write_bytes(FINAL_BYTES)
        self.assertIs(observe(context, self.root).expected_match, False)

    def test_missing_unknown(self):
        result = observe(self.context, self.root)
        self.assertIsNone(result.expected_match)
        self.assertEqual(result.verification_payload(OBS_ID)["verdict"], "UNKNOWN")
        self.assertFalse(self.file.exists())

    def test_missing_root_unknown(self):
        self.assertIsNone(observe(self.context, self.root / "absent").expected_match)

    def test_directory_unknown(self):
        self.file.mkdir()
        self.assertIsNone(observe(self.context, self.root).expected_match)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO unsupported")
    def test_fifo_unknown_without_blocking(self):
        os.mkfifo(self.file)
        self.assertIsNone(observe(self.context, self.root).expected_match)

    def test_permission_error_safe(self):
        self.file.write_bytes(FINAL_BYTES)
        with patch("flight_verifier.verifier.os.open", side_effect=PermissionError("SECRET_PATH")):
            result = observe(self.context, self.root)
        self.assertIsNone(result.expected_match)
        self.assertNotIn("SECRET", json.dumps(result.observation_payload()))

    def test_read_error_safe_and_closed(self):
        self.file.write_bytes(FINAL_BYTES)
        original_close = os.close
        with patch("flight_verifier.verifier.os.read", side_effect=OSError("SECRET")), \
                patch("flight_verifier.verifier.os.close", wraps=original_close) as close:
            result = observe(self.context, self.root)
        self.assertIsNone(result.expected_match)
        close.assert_called_once()

    def symlink(self, target, link):
        try:
            link.symlink_to(target, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable on this host")

    def test_symlink_even_inside_root_unknown(self):
        other = self.root / "other.txt"
        other.write_bytes(FINAL_BYTES)
        self.symlink(other, self.file)
        self.assertIsNone(observe(self.context, self.root).expected_match)

    def test_symlink_escape_unknown(self):
        with tempfile.TemporaryDirectory() as outside:
            other = Path(outside) / "outside.txt"
            other.write_bytes(FINAL_BYTES)
            self.symlink(other, self.file)
            self.assertIsNone(observe(self.context, self.root).expected_match)

    def test_symlink_root_unknown(self):
        actual = self.root / "actual"
        actual.mkdir()
        (actual / "demo_file.txt").write_bytes(FINAL_BYTES)
        link = self.root / "link"
        self.symlink(actual, link)
        self.assertIsNone(observe(self.context, link).expected_match)

    def test_symlink_ancestor_unknown(self):
        actual = self.root / "actual"
        actual.mkdir()
        (actual / "child").mkdir()
        (actual / "child/demo_file.txt").write_bytes(FINAL_BYTES)
        link = self.root / "link"
        self.symlink(actual, link)
        self.assertIsNone(observe(self.context, link / "child").expected_match)

    def test_detect_observed_mutation_during_read(self):
        self.file.write_bytes(FINAL_BYTES)
        original_read = os.read

        def changing(fd, size):
            data = original_read(fd, size)
            self.file.write_bytes(b"changed-state\n")
            return data
        with patch("flight_verifier.verifier.os.read", side_effect=changing):
            self.assertIsNone(observe(self.context, self.root).expected_match)

    def test_detect_replacement_before_open(self):
        self.file.write_bytes(FINAL_BYTES)
        original_open = os.open

        def replacing(path, flags):
            replacement = self.root / "replacement"
            replacement.write_bytes(FINAL_BYTES)
            os.replace(replacement, self.file)
            return original_open(path, flags)
        with patch("flight_verifier.verifier.os.open", side_effect=replacing):
            self.assertIsNone(observe(self.context, self.root).expected_match)

    def test_detect_replacement_during_read(self):
        self.file.write_bytes(FINAL_BYTES)
        original_read = os.read

        def replacing(fd, size):
            data = original_read(fd, size)
            replacement = self.root / "replacement"
            replacement.write_bytes(FINAL_BYTES)
            os.replace(replacement, self.file)
            return data
        with patch("flight_verifier.verifier.os.read", side_effect=replacing):
            self.assertIsNone(observe(self.context, self.root).expected_match)

    def test_unchanged_contents_and_mtime(self):
        self.file.write_bytes(FINAL_BYTES)
        stamp = self.file.stat().st_mtime_ns
        observe(self.context, self.root)
        self.assertEqual(self.file.read_bytes(), FINAL_BYTES)
        self.assertEqual(self.file.stat().st_mtime_ns, stamp)

    def test_custom_trusted_filename(self):
        (self.root / "agreed.txt").write_bytes(FINAL_BYTES)
        self.assertIs(observe(self.context, self.root, target_name="agreed.txt").expected_match, True)

    def test_bad_filenames_rejected(self):
        for name in ("../x", "a/b", "a\\b", "/tmp/x", "C:x", "x:stream", "", ".", "..", "x\x00", "x.", "x "):
            with self.subTest(name=name), self.assertRaises(ValueError):
                observe(self.context, self.root, target_name=name)

    def test_raw_context_rejected(self):
        with self.assertRaises(ValueError):
            observe(INPUT, self.root)

    def test_untrusted_fields_rejected(self):
        for field in ("workspace_path", "content", "execution_status", "approval"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                VerificationInput.from_mapping({**INPUT, field: "injected"})

    def test_missing_context_fields(self):
        for field in INPUT:
            data = {k: v for k, v in INPUT.items() if k != field}
            with self.subTest(field=field), self.assertRaises(ValueError):
                VerificationInput.from_mapping(data)

    def test_invalid_context(self):
        cases = {"fixture_version": "unknown", "scope_id": "other", "resource_id": "../secret",
                 "session_id": INPUT["session_id"].upper(), "action_id": "bad",
                 "expected_condition": "MODEL_SAID_SUCCESS"}
        for field, value in cases.items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                VerificationInput.from_mapping({**INPUT, field: value})

    def test_wrong_context_types(self):
        for field in INPUT:
            with self.subTest(field=field), self.assertRaises(ValueError):
                VerificationInput.from_mapping({**INPUT, field: True})

    def test_bad_observation_id_rejected(self):
        result = self.result(FINAL_BYTES)
        for event_id in (None, OBS_ID + "\n", OBS_ID.upper(), "bad"):
            with self.subTest(event_id=event_id), self.assertRaises(ValueError):
                result.verification_payload(event_id)

    def test_inconsistent_observation_rejected(self):
        for match, reason in ((True, "EXPECTED_MISMATCH"), (None, "EXPECTED_MATCH"), (1, "EXPECTED_MATCH")):
            with self.subTest(match=match, reason=reason), self.assertRaises(ValueError):
                Observation(self.context, match, reason)

    def test_no_content_or_path_leakage(self):
        result = self.result(b"SYNTHETIC_SECRET_ABC")
        output = json.dumps([result.observation_payload(), result.verification_payload(OBS_ID)])
        for forbidden in ("SYNTHETIC_SECRET_ABC", str(self.root), "status=complete"):
            self.assertNotIn(forbidden, output)

    def test_returned_payload_mutation_does_not_change_result(self):
        result = self.result(FINAL_BYTES)
        result.observation_payload()["expected_match"] = False
        self.assertEqual(result.verification_payload(OBS_ID)["verdict"], "VERIFIED")

    def test_current_wire_schema_compatibility(self):
        trace = json.loads((EX / "allowed_trace.json").read_text(encoding="utf-8"))["events"]
        for content in (FINAL_BYTES, b"different", None):
            with self.subTest(content=content):
                if content is None:
                    self.file.unlink(missing_ok=True)
                    result = observe(self.context, self.root)
                else:
                    result = self.result(content)
                obs = copy.deepcopy(next(e for e in trace if e["event_type"] == "observation"))
                ver = copy.deepcopy(next(e for e in trace if e["event_type"] == "verification"))
                obs["payload"] = result.observation_payload()
                ver["payload"] = result.verification_payload(obs["event_id"])
                validate("event.schema.json", obs)
                validate("event.schema.json", ver)

    def test_real_observations_match_example_payloads(self):
        for label, content in (
            ("allowed", FINAL_BYTES),
            ("verification_mismatch", b"different"),
            ("observation_unavailable", None),
            ("tool_failed", b"different"),
        ):
            with self.subTest(label=label):
                if content is None:
                    self.file.unlink(missing_ok=True)
                    result = observe(self.context, self.root)
                else:
                    result = self.result(content)
                events = json.loads((EX / (label + "_trace.json")).read_text(encoding="utf-8"))["events"]
                self.assertEqual(result.observation_payload(), events[-3]["payload"])
                self.assertEqual(
                    result.verification_payload(events[-3]["event_id"]),
                    events[-2]["payload"],
                )

    def test_cli_outcomes(self):
        args = [sys.executable, "-m", "flight_verifier", "--workspace", str(self.root),
                "--session-id", INPUT["session_id"], "--action-id", INPUT["action_id"],
                "--observation-event-id", OBS_ID, "--expected", "SUCCESSFUL_FINAL_STATE"]
        for content, code, verdict in (
            (FINAL_BYTES, 0, "VERIFIED"),
            (b"wrong", 1, "FAILED"),
            (None, 2, "UNKNOWN"),
        ):
            with self.subTest(verdict=verdict):
                if content is None:
                    self.file.unlink(missing_ok=True)
                else:
                    self.file.write_bytes(content)
                run = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=10)
                self.assertEqual(run.returncode, code, run.stderr)
                self.assertEqual(json.loads(run.stdout)["verification_payload"]["verdict"], verdict)


if __name__ == "__main__":
    unittest.main()
