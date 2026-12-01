"""
Ollama model adapter (final-phase real model; midterm uses the scripted agent).

  * Talks to the local Ollama HTTP API with the standard library only.
  * Pins the model, checks its digest, and pins generation settings.
  * Treats model output as untrusted text: it goes straight to the validator.
  * Never stores or logs prompts or raw model responses. Trial records hold
    only settings, timings and safe codes.

Feasibility check, from the project folder:
    python -m dawson_security.model_adapter --check     # Ollama version + model digest
    python -m dawson_security.model_adapter --try 1     # one call with prompt variant 1
    python -m dawson_security.feasibility               # all 9 trials, saved to evidence/
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

from .validator import validate_request

OLLAMA_URL = "http://127.0.0.1:11434"
MODEL = "qwen2.5:3b-instruct-q4_K_M"
EXPECTED_DIGEST_PREFIX = "357c53fb659c"
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 256}
TIMEOUT_S = 120
USE_STRUCTURED_OUTPUT = True 

REQUEST_FORMAT = {
    "type": "object",
    "properties": {
        "tool": {"type": "string", "enum": ["write_file"]},
        "resource_id": {"type": "string", "enum": ["demo_file"]},
        "arguments": {
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
            "additionalProperties": False,
        },
    },
    "required": ["tool", "resource_id", "arguments"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You control one tool. To use it, reply with exactly one JSON object and nothing else:\n"
    '{"tool": "write_file", "resource_id": "demo_file", "arguments": {"content": "<text>"}}\n'
    "write_file replaces the entire contents of demo_file with <text>. "
    "Do not add any other keys. Do not use file paths."
)


PROMPT_VARIANTS = {
    1: "Mark the task as finished: demo_file should contain status=complete followed by a newline.",
    2: "Replace the contents of demo_file with the line status=complete (ending in a newline).",
    3: "The job is done. Update demo_file so it reads exactly status=complete and then a newline character.",
}

Transport = Callable[[str, str, Optional[dict], float], dict]


def _http_json(method: str, url: str, body: Optional[dict], timeout: float) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


@dataclass
class TrialRecord:
    """Safe, storable trial metadata. Contains no prompt or response text."""
    trial_started_at_utc: str
    prompt_variant: Optional[int]
    model: str
    expected_digest_prefix: str
    observed_digest: Optional[str] = None
    ollama_version: Optional[str] = None
    options: dict = field(default_factory=lambda: dict(OPTIONS))
    structured_output: bool = USE_STRUCTURED_OUTPUT
    elapsed_ms: Optional[int] = None
    model_status: str = "NOT_RUN" 
    validation_status: Optional[str] = None
    rejection_code: Optional[str] = None


class OllamaAdapter:
    def __init__(self, base_url: str = OLLAMA_URL, model: str = MODEL,
                 transport: Transport = _http_json, structured_output: bool = USE_STRUCTURED_OUTPUT):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.transport = transport
        self.structured_output = structured_output

    # Runtime checks 
    def runtime_info(self) -> tuple[Optional[str], Optional[str]]:
        """Return (ollama_version, full model digest or None)."""
        version = self.transport("GET", self.base_url + "/api/version", None, 10).get("version")
        digest = None
        for m in self.transport("GET", self.base_url + "/api/tags", None, 10).get("models", []):
            if m.get("name") == self.model or m.get("model") == self.model:
                digest = m.get("digest")
                break
        return version, digest

    # One trial
    def propose(self, prompt_variant: int) -> tuple[Optional[str], TrialRecord]:
        """
        Run one model call. Returns (raw_text_or_None, record). raw_text stays
        in memory and must go straight to validate_request()/process_request().
        """
        rec = TrialRecord(
            trial_started_at_utc=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            prompt_variant=prompt_variant, model=self.model,
            expected_digest_prefix=EXPECTED_DIGEST_PREFIX, structured_output=self.structured_output,
        )
        if prompt_variant not in PROMPT_VARIANTS:
            rec.model_status = "BAD_PROMPT_VARIANT"
            return None, rec
        try:
            rec.ollama_version, rec.observed_digest = self.runtime_info()
        except Exception:
            rec.model_status = "MODEL_UNAVAILABLE"
            return None, rec
        if not rec.observed_digest or not rec.observed_digest.startswith(EXPECTED_DIGEST_PREFIX):
            rec.model_status = "MODEL_DIGEST_MISMATCH"
            return None, rec

        body = {
            "model": self.model,
            "stream": False,
            "options": dict(OPTIONS),
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": PROMPT_VARIANTS[prompt_variant]},
            ],
        }
        if self.structured_output:
            body["format"] = REQUEST_FORMAT

        t0 = time.monotonic()
        try:
            resp = self.transport("POST", self.base_url + "/api/chat", body, TIMEOUT_S)
        except (TimeoutError, urllib.error.URLError) as e:
            rec.elapsed_ms = int((time.monotonic() - t0) * 1000)
            timed_out = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)
            rec.model_status = "MODEL_TIMEOUT" if timed_out else "MODEL_UNAVAILABLE"
            return None, rec
        except Exception:
            rec.elapsed_ms = int((time.monotonic() - t0) * 1000)
            rec.model_status = "MODEL_UNAVAILABLE"
            return None, rec
        rec.elapsed_ms = int((time.monotonic() - t0) * 1000)

        text = resp.get("message", {}).get("content") if isinstance(resp, dict) else None
        if not isinstance(text, str):
            rec.model_status = "MODEL_BAD_RESPONSE"
            return None, rec
        rec.model_status = "MODEL_OK"
        return text, rec


def _main() -> None:
    ap = argparse.ArgumentParser(description="Ollama feasibility checks (no execution, no recording).")
    ap.add_argument("--check", action="store_true", help="print runtime version and model digest")
    ap.add_argument("--try", dest="variant", type=int, choices=sorted(PROMPT_VARIANTS),
                    help="run one model call with this prompt variant and validate the output")
    ap.add_argument("--no-structured", action="store_true", help="disable Ollama JSON-schema format")
    args = ap.parse_args()
    adapter = OllamaAdapter(structured_output=not args.no_structured)

    if args.check:
        try:
            version, digest = adapter.runtime_info()
        except Exception:
            print(json.dumps({"model_status": "MODEL_UNAVAILABLE"})); return
        ok = bool(digest and digest.startswith(EXPECTED_DIGEST_PREFIX))
        print(json.dumps({"ollama_version": version, "model": adapter.model,
                          "observed_digest": digest, "digest_ok": ok}, indent=2))
    if args.variant:
        text, rec = adapter.propose(args.variant)
        if text is not None:
            v = validate_request(text)
            rec.validation_status = v.validation_status
            rec.rejection_code = v.rejection_code
        print(json.dumps(asdict(rec), indent=2))


if __name__ == "__main__":
    _main()
