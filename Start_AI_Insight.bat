@echo off
title AI Insight Launcher
cd /d "%~dp0"

echo ========================================
echo           Welcome to AI Insight
echo ========================================
echo.

:: Check Python dependencies
if not exist ".venv\Scripts\python.exe" (
    echo Python dependencies are missing.
    echo Follow the project setup instructions first.
    pause
    exit /b 1
)

:: Check dashboard dependencies
if not exist "dashboard\node_modules" (
    echo Dashboard dependencies are missing.
    echo Run npm ci inside the dashboard folder first.
    pause
    exit /b 1
)

:: Locate Ollama
set "OLLAMA_EXE=ollama.exe"

if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
    set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
)

:: Start Ollama if needed
echo Checking AI model service...

"%OLLAMA_EXE%" list >nul 2>&1

if errorlevel 1 (
    start "AI Insight - Ollama" "%OLLAMA_EXE%" serve
    timeout /t 5 /nobreak >nul
)

:: Check AI model
"%OLLAMA_EXE%" list | findstr /L /C:"qwen2.5:3b-instruct-q4_K_M" >nul

if errorlevel 1 (
    echo Qwen model is unavailable.
    echo Make sure Ollama is running and Qwen is installed.
    pause
    exit /b 1
)

:: Build dashboard
echo Building dashboard...

pushd dashboard
call npm run build

if errorlevel 1 (
    popd
    echo Dashboard build failed.
    pause
    exit /b 1
)

popd

:: Check that port 8000 is available
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { exit 1 }"

if errorlevel 1 (
    echo Port 8000 is already in use.
    echo Close any existing AI Insight backend first.
    pause
    exit /b 1
)

:: Enable single-server configuration
set "AI_INSIGHT_DEMO=1"
set "AI_INSIGHT_SERVE_DASHBOARD=1"

:: Start AI Insight
echo Starting AI Insight...

start "AI Insight - Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000"

:: Wait for the application
echo Waiting for AI Insight to start...

powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { if ((Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8000/demo' -TimeoutSec 2).StatusCode -eq 200 -and (Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8000' -TimeoutSec 2).StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Seconds 1 }; exit 1"

if errorlevel 1 (
    echo AI Insight could not start.
    echo Check the backend window for errors.
    pause
    exit /b 1
)

:: Open AI Insight
start "" "http://127.0.0.1:8000"

echo.
echo ========================================
echo        AI Insight is ready!
echo ========================================
echo.
echo Dashboard: http://127.0.0.1:8000
echo Run AI: http://127.0.0.1:8000/demo
echo.
echo Keep the backend and Ollama running.
pause
