
# AI Black Box - Setup and Testing

This folder contains our complete capstone prototype, integration tests, test reports, and presentation screenshots.

## Requirements

- Windows 10 or 11
- Python 3.10 or newer
- Node.js 18 or newer
- npm

## 1. Install Python Requirements

Open the Capstone_Integration folder in VS Code.

Open a terminal and run:

py -m venv .venv

.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r recorder\requirements-dev.txt -r security\requirements.txt pytest

## 2. Start the Backend

From the main Capstone_Integration folder:

.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000

Leave this terminal open.

Backend API:
http://127.0.0.1:8000/docs

## 3. Start the Dashboard

Open a second terminal:

cd dashboard
npm ci
npm run dev

Open:
http://localhost:5173

Leave this terminal open.

## 4. Run Full Integration Tests

Open a third terminal in the main Capstone_Integration folder:

.\.venv\Scripts\python.exe integration\full_integration.py

Expected result:
FINAL RESULT: 6/6 PASSED

This uses the independent file verifier and records events in the running backend.

Refresh the dashboard to see the newly recorded sessions.

## 5. Run Individual Acceptance Tests

From the main project folder, with the backend running:

.\.venv\Scripts\python.exe integration\test_T05.py

.\.venv\Scripts\python.exe integration\test_T14.py

.\.venv\Scripts\python.exe integration\test_T15.py

.\.venv\Scripts\python.exe integration\test_T19.py

Expected result: PASS for each test.

## 6. Run Dashboard Tests

In the dashboard folder:

npm test
npm run build

Expected result:
32 tests passed and build successful.

## 7. Review the Results

- TEST_REPORT.md contains the midterm test summary.
- evidence/ contains generated JSON reports.
- Capstone_Screenshots/ contains screenshots for the presentation.

## Important Notes

- The ZIP does not include installed dependencies.
- A fresh installation starts with an empty local database.
- Running the integration tests creates new test sessions.
- T17 manual accessibility and error-state testing requires final review.
- The tests use synthetic files and scripted actions.
- Shane's original demo runner and the full_integration.py runner are separate.
- Do not use this prototype with real private files or production systems.
