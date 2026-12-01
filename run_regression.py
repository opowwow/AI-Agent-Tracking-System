"""Run known, noninteractive Capstone_Integration regression checks.

Copy this file to the project root and run with .venv/Scripts/python.exe.
This runner does not download dependencies or run Ollama or interactive approval.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CASES = [
    ("T06", "integration/test_T06.py", 120),
    ("T07–T11", "integration/test_T07_T11.py", 180),
    ("T12", "integration/test_T12.py", 120),
    ("T13 automated", "integration/test_T13.py", 120),
    ("T16", "integration/test_T16.py", 180),
    ("T18", "integration/test_T18.py", 180),
    ("T20 negative inputs", "integration/test_T20_negative.py", 120),
    ("T21 backend", "integration/test_T21_backend.py", 120),
]
LIVE = [
    ("T05 live backend", "integration/test_T05.py", 120),
    ("T14 live backend", "integration/test_T14.py", 120),
    ("T15 live backend", "integration/test_T15.py", 120),
    ("T19 live backend", "integration/test_T19.py", 120),
]


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def run_case(label, script, timeout):
    path = ROOT / script
    if not path.is_file():
        return {"name": label, "status": "NOT_RUN", "reason": "script missing", "script": script}
    start = time.monotonic()
    try:
        result = subprocess.run([sys.executable, str(path)], cwd=ROOT,
                                capture_output=True, text=True, errors="replace",
                                timeout=timeout)
        exit_code = result.returncode
        # Suppress captured output: failed privacy tests may contain a synthetic secret.
        status = ("INCONCLUSIVE" if label == "T13 automated" and exit_code == 2
                  else "PASS" if exit_code == 0 else "FAIL")
        reason = ("T13 browser privacy still untested" if status == "INCONCLUSIVE"
                  else "check script exit status" if status == "FAIL" else "")
    except subprocess.TimeoutExpired:
        exit_code, status, reason = None, "FAIL", f"timeout after {timeout}s"
    return {"name": label, "status": status, "reason": reason,
            "script": script, "script_sha256": digest(path),
            "exit_code": exit_code, "elapsed_seconds": round(time.monotonic() - start, 2)}


def dashboard_case(name, args):
    dashboard = ROOT / "dashboard"
    package = dashboard / "package.json"
    if not package.is_file():
        return {"name": name, "status": "NOT_RUN", "reason": "dashboard missing"}
    if not (dashboard / "node_modules").is_dir():
        return {"name": name, "status": "NOT_RUN", "reason": "node_modules missing; install dashboard dependencies first"}
    npm = shutil.which("npm.cmd") if os.name == "nt" else shutil.which("npm")
    if not npm:
        return {"name": name, "status": "NOT_RUN", "reason": "npm unavailable"}
    start = time.monotonic()
    try:
        result = subprocess.run([npm, *args], cwd=dashboard, capture_output=True,
                                text=True, errors="replace", timeout=180)
        status = "PASS" if result.returncode == 0 else "FAIL"
        code, reason = result.returncode, "" if status == "PASS" else "npm command failed"
    except subprocess.TimeoutExpired:
        code, status, reason = None, "FAIL", "timeout after 180s"
    return {"name": name, "status": status, "reason": reason,
            "exit_code": code, "elapsed_seconds": round(time.monotonic() - start, 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-backend", action="store_true",
                        help="also run T05/T14/T15/T19 against an already running backend on 127.0.0.1:8000")
    args = parser.parse_args()
    if not (ROOT / "integration").is_dir():
        parser.error("copy this file into the Capstone_Integration project root first")
    report = {"generated_at_utc": now(), "python": sys.version.split()[0],
              "mode": "offline plus live backend" if args.live_backend else "offline only",
              "results": []}
    for label, script, timeout in CASES:
        item = run_case(label, script, timeout)
        report["results"].append(item)
        print(f"{label}: {item['status']}" + (f" ({item['reason']})" if item.get("reason") else ""), flush=True)
    if args.live_backend:
        from urllib.request import urlopen
        try:
            with urlopen("http://127.0.0.1:8000/sessions", timeout=5) as response:
                if response.status != 200:
                    raise RuntimeError(f"backend returned {response.status}")
        except Exception:
            print("Live backend unavailable; skipping T05/T14/T15/T19.")
            for label, script, _ in LIVE:
                report["results"].append({"name": label, "status": "NOT_RUN", "reason": "backend unavailable", "script": script})
        else:
            for label, script, timeout in LIVE:
                item = run_case(label, script, timeout)
                report["results"].append(item)
                print(f"{label}: {item['status']}", flush=True)
    for name, command in [("T17/T21 dashboard unit", ["test"]),
                          ("Dashboard production build", ["run", "build"])]:
        item = dashboard_case(name, command)
        report["results"].append(item)
        print(f"{name}: {item['status']}" + (f" ({item['reason']})" if item.get("reason") else ""), flush=True)
    report["outside_this_run"] = [
        "T01–T04 and other tests not explicitly listed above",
        "T20 genuine Ollama model protected-path and interactive human approval",
        "T13 privacy in a real browser; T17 live browser accessibility and contrast",
        "T21 browser review and acceptance mapping by the team",
    ]
    report["result"] = "FAIL" if any(item["status"] == "FAIL" for item in report["results"]) else "INCOMPLETE" if any(item["status"] != "PASS" for item in report["results"]) else "AUTOMATED_CHECKS_PASS"
    output = ROOT / "evidence" / ("regression_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Report:", output)
    print("Runner status:", report["result"], "(only the listed automated checks)")
    return 1 if report["result"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
