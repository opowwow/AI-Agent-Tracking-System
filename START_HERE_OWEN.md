# AI Agent Tracking System - clean integration handoff

This is a review snapshot assembled November 30, 2026 from the uploaded post-midterm Capstone_Integration(1).zip and dashboard(2).zip. It is not a verified copy of the current laptop or GitHub state. Existing application source and historical JSON evidence are unchanged. The dashboard has its own source and npm lockfile. Do not reapply the historical T13/T17/T21 patch; the available corrected source is included.

## Run on Windows (PowerShell)
Extract the entire archive. Open a terminal in Capstone_Integration. Python 3.12 and Node 22 match the documented historical environments more closely than older versions.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r recorder\requirements-dev.txt -r security\requirements.txt pytest jsonschema
.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```
Leave that terminal running. In a second terminal in the project root:

```powershell
cd dashboard
npm ci
npm run dev
```
Open http://localhost:5173 (or the URL printed by Vite). In a third terminal in the project root:

```powershell
.\.venv\Scripts\python.exe integration\full_integration.py
```
Refresh the dashboard. The backend starts with an empty database; the integration runner generates synthetic sessions. The six scripted scenarios are not a complete final acceptance test.

## Testing
From the project root, with the backend running if using --live-backend:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\test_backend.py -q
$env:PYTHONPATH = "$PWD\recorder;$PWD\security"
.\.venv\Scripts\python.exe -m pytest recorder\tests -q
.\.venv\Scripts\python.exe run_regression.py --live-backend
```
The root Team2 Shared Contracts.zip is regenerated directly from the unchanged verifier/contracts directory for the existing backend tests. In dashboard, use npm test and npm run build after npm ci. For the real-model path, run Ollama locally with the documented Qwen model and follow security/README.md and integration/model_full_integration.py; approval is interactive. Do not bypass it.

## Remaining work and evidence
Historical reports in evidence/ and security/evidence/ are October results, not fresh acceptance evidence. T13 browser privacy remains inconclusive; T17 and T21 browser acceptance remain open. Nine historical model feasibility trials are adapter-only; two separate approved full-path runs reached VERIFIED. Performance, storage and outside-team usability measurements remain to be confirmed. Existing README and TEST_REPORT.md preserve earlier project history; older counts or references to screenshots should not be read as current acceptance claims. The dashboard still contains its original MIDTERM MVP label.

Excluded from this share: local database, installed dependencies, caches, build output, backup/fix archives, and screenshots not privacy-reviewed. Original uploads are unchanged. This prototype is only for synthetic local files, not production or private data.
