import os
import secrets
import sys
import tempfile
import time
import threading
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict

from auth import require_user

ROOT = Path(__file__).resolve().parent.parent
ORIGINS = {"http://127.0.0.1:8000", "http://localhost:8000"}


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Literal["allowed", "denied", "approval_granted", "approval_rejected", "invalid_request", "unknown_scenario", "model_trial"]
    variant: Literal[1, 2, 3] = 1


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    fingerprint: str
    answer: Literal["approve", "reject"]


def install(app):
    if os.environ.get("AI_INSIGHT_DEMO") != "1":
        return
    sys.path.insert(0, str(ROOT / "integration"))
    import full_integration as team
    import model_full_integration as model

    token = secrets.token_urlsafe(32)
    lock = threading.Lock()
    state = {"status": "IDLE"}
    choice = threading.Event()
    active = {"answer": "reject"}

    def authorize(request, mutation=False):
        allow_remote = os.environ.get("AI_INSIGHT_ALLOW_REMOTE") == "1"
        if not allow_remote:
            if request.client.host not in ("127.0.0.1", "::1") or request.headers.get("host") not in ("127.0.0.1:8000", "localhost:8000"):
                raise HTTPException(403, "Local demo only")
        if request.headers.get("x-demo-token") != token and mutation:
            raise HTTPException(403, "Invalid demo token")
        if mutation:
            origin = request.headers.get("origin")
            if allow_remote:
                host = request.headers.get("host")
                allowed_origins = ORIGINS | ({f"http://{host}", f"https://{host}"} if host else set())
                if origin and origin not in allowed_origins:
                    raise HTTPException(403, "Origin mismatch")
            elif origin not in ORIGINS:
                raise HTTPException(403, "Local demo origin required")

    def wait_for_approval(fingerprint):
        with lock:
            state.update(status="AWAITING_APPROVAL", fingerprint=fingerprint)
            active["deadline"] = time.monotonic() + 180
            active["answer"] = "reject"
            choice.clear()
        choice.wait(timeout=180)
        with lock:
            answer = active["answer"]
            state.update(status="RUNNING")
            state.pop("fingerprint", None)
        return answer

    def worker(spec):
        try:
            with tempfile.TemporaryDirectory(prefix="ai_insight_demo_") as folder:
                backend = team.HttpBackend(team.URL)
                if spec.scenario == "model_trial":
                    result = model.run_one(backend, model.OllamaAdapter(), Path(folder), spec.variant, wait_for_approval)
                    fields = {k: result[k] for k in ("model_status", "validation", "decision", "approval", "execution", "verdict", "gate_released", "expected_match", "model_elapsed_ms", "prompt_variant")}
                else:
                    _, scenario, override, answer, _, _ = next(c for c in team.SCENARIOS if c[0] == spec.scenario)
                    result = team.run_case(backend, scenario, override, answer, Path(folder))
                    fields = {k: result[k] for k in ("decision", "execution", "verdict", "released")}
                    fields["approval"] = next((e["payload"]["decision"] for e in result["submitted_events"] if e["event_type"] == "human_approval"), None)
                    fields["expected_match"] = result["observation"]["expected_match"]
                sid = result["session_id"]
                events = team.read_api(f"/sessions/{sid}/events")["items"]
                integrity = team.read_api(f"/sessions/{sid}/integrity")
                model.contract_checker().check_complete_fixture([e["submission"] for e in events])
                fields.update(session_id=sid, stored_event_count=len(events), integrity=integrity["status"], stored_events_match=[e["submission"] for e in events] == result["submitted_events"])
                with lock:
                    state.update(status="FINISHED", result=fields)
        except Exception as exc:
            with lock:
                state.update(status="ERROR", error=type(exc).__name__)
                state.pop("fingerprint", None)

    @app.get("/demo", response_class=HTMLResponse)
    def page(request: Request):
        authorize(request)
        dashboard_url = "/" if os.environ.get("AI_INSIGHT_SERVE_DASHBOARD") == "1" else "http://localhost:5173"
        html = (
            (ROOT / "backend" / "demo.html")
            .read_text(encoding="utf-8")
            .replace("__TOKEN__", token)
            .replace("__DASHBOARD_URL__", dashboard_url)
        )
        return HTMLResponse(html, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"})

    @app.get("/demo/status")
    def status(request: Request):
        authorize(request)
        require_user(request)
        if request.headers.get("x-demo-token") != token:
            raise HTTPException(403, "Invalid demo token")
        with lock:
            return dict(state)

    @app.post("/demo/start", status_code=202)
    def start(spec: Start, request: Request):
        authorize(request, True)
        require_user(request)
        with lock:
            if state["status"] in ("RUNNING", "AWAITING_APPROVAL"):
                raise HTTPException(409, "A demo is already running")
            state.clear()
            state.update(status="RUNNING", run_id=secrets.token_hex(16), scenario=spec.scenario, input_mode="MODEL" if spec.scenario == "model_trial" else "SCRIPTED")
            snapshot = dict(state)
        threading.Thread(target=worker, args=(spec,), daemon=True).start()
        return snapshot

    @app.post("/demo/decision")
    def decision(spec: Decision, request: Request):
        authorize(request, True)
        require_user(request)
        with lock:
            if state["status"] != "AWAITING_APPROVAL" or spec.run_id != state.get("run_id") or spec.fingerprint != state.get("fingerprint") or choice.is_set() or time.monotonic() >= active["deadline"]:
                raise HTTPException(409, "Approval is no longer pending")
            active["answer"] = spec.answer
            choice.set()
        return {"received": True}