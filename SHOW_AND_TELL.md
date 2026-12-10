# AI Insight - Show-and-Tell Setup

Team 2 | December 1, 2026

## 1. Download the Project

GitHub:
https://github.com/opowwow/AI-Agent-Tracking-System

Download the latest final-development branch once it is published, using GitHub Desktop or the Download ZIP option.

Open the project folder in Visual Studio Code.

If you already have the project downloaded, switch to the correct branch and pull the latest changes.

## 2. Required Software

Make sure the following are installed:

- Python 3.12 or newer
- Node.js 22
- Ollama
- Visual Studio Code

Download links:

- Python: https://www.python.org/downloads/
- Node.js: https://nodejs.org/
- Ollama: https://ollama.com/download

## 3. Windows Setup

Open a PowerShell terminal in the main project folder.

Run these commands one at a time:

```powershell
py -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r recorder\requirements-dev.txt -r security\requirements.txt pytest jsonschema
```

```powershell
cd dashboard
npm ci
cd ..
```

Make sure Ollama is running and download the AI model:

```powershell
ollama pull qwen2.5:3b-instruct-q4_K_M
```

If the model is already installed, you do not need to download it again.

## 4. Mac Setup

Open a terminal in the main project folder.

Run these commands one at a time:

```bash
python3 -m venv .venv
```

```bash
.venv/bin/python -m pip install -r backend/requirements.txt -r recorder/requirements-dev.txt -r security/requirements.txt pytest jsonschema
```

```bash
cd dashboard
npm ci
cd ..
```

Open the Ollama application and run:

```bash
ollama pull qwen2.5:3b-instruct-q4_K_M
```

If the model is already installed, skip the download.

## 5. Start the Application

### Windows

Double-click:

Start_AI_Insight.bat

### Mac

Run the following from the main project folder:

```bash
bash Start_AI_Insight.command
```

If the Mac launcher has Windows line endings, open it in VS Code, change CRLF to LF in the bottom-right corner, and save it.

Keep the terminal windows open while using the application.

## 6. Application Links

The application should automatically open in your browser.

If it does not, use these links:

Run AI:
http://127.0.0.1:8000/demo

Activity Dashboard:
http://localhost:5173

## 7. What to Demonstrate

### Demo 1 - Approve an AI Action

1. Open AI Insight.
2. Select "Mark the task as complete."
3. Click Run AI.
4. Wait for the AI to request permission.
5. Review the requested action.
6. Click Approve.
7. Show the completed action and verification results.
8. Show the recorded activity history.

Expected result:

- AI response received.
- Human permission required.
- Action approved.
- Action completed.
- Expected file update confirmed.
- Integrity check passed.

### Demo 2 - Reject an AI Action

1. Click Run AI again.
2. Wait for the approval request.
3. Click Reject.
4. Show that the AI was prevented from performing the action.

Expected result:

- Action rejected.
- Action was not performed.
- Expected unchanged file confirmed.
- Integrity check passed.

### Demo 3 - Review the Dashboard

1. Click Activity Dashboard.
2. Open AI Sessions.
3. Select one of the recent real AI sessions.
4. Show the Activity Timeline.
5. Explain the steps that were recorded.
6. Open Integrity Check.
7. Click Check Records.

## 8. How to Explain the Project

AI Insight works like a black box for AI agents.

It records what an AI is trying to do, checks whether it has permission, records whether the action was performed, and independently verifies the result.

Users can review previous activity and check the stored records for detectable changes.

The current prototype uses controlled demonstration files instead of allowing unrestricted access to personal files.

## 9. Troubleshooting

If Ollama is not working:

- Make sure the Ollama application is open.
- Run ollama list to confirm the Qwen model is installed.
- Restart your terminal if Ollama is not recognized.

If the application is not working:

- Make sure all dependencies are installed.
- Make sure you are in the main project folder.
- Close any previously running backend and dashboard servers.
- Run the startup script again.

If the startup script does not work, use the manual startup instructions below.

### Manual Windows Startup

Terminal 1:

```powershell
$env:AI_INSIGHT_DEMO = "1"
.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
cd dashboard
npm run dev -- --host localhost --port 5173 --strictPort
```

### Manual Mac Startup

Terminal 1:

```bash
export AI_INSIGHT_DEMO=1
.venv/bin/python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Terminal 2:

```bash
cd dashboard
npm run dev -- --host localhost --port 5173 --strictPort
```

## 10. Before Show-and-Tell

- Confirm Qwen is installed.
- Confirm the application starts.
- Test approving an AI action.
- Test rejecting an AI action.
- Confirm both sessions appear on the dashboard.
- Confirm the activity timeline works.
- Confirm the integrity check works.

Please test everything before class so we do not have to install or troubleshoot the project during the demonstration.
