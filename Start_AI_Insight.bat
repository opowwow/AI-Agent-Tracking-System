@echo off
title AI Insight Launcher
cd /d "%~dp0"

echo ========================================
echo           Welcome to AI Insight
echo ========================================
echo.

:: Check that dependencies are installed
if not exist ".venv\Scripts\python.exe" (
    echo Python dependencies are missing.
    echo Follow the project setup instructions first.
    pause
    exit /b 1
)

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

:: Check that the AI model is installed
"%OLLAMA_EXE%" list | findstr /L /C:"qwen2.5:3b-instruct-q4_K_M" >nul

if errorlevel 1 (
    echo Qwen model is unavailable.
    echo Make sure Ollama is running and Qwen is installed.
    pause
    exit /b 1
)

:: Start the backend
echo Starting backend...

start "AI Insight - Backend" cmd /k "set AI_INSIGHT_DEMO=1&& .venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000"

:: Start the dashboard
echo Starting dashboard...

start "AI Insight - Dashboard" /D "%CD%\dashboard" cmd /k "npm run dev -- --host localhost --port 5173 --strictPort"

:: Wait for both services
echo Waiting for AI Insight to start...

powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { if ((Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8000/demo' -TimeoutSec 2).StatusCode -eq 200 -and (Invoke-WebRequest -UseBasicParsing 'http://localhost:5173' -TimeoutSec 2).StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Seconds 1 }; exit 1"

if errorlevel 1 (
    echo AI Insight could not start.
    echo Check the backend and dashboard windows.
    pause
    exit /b 1
)

:: Open AI Insight
start "" "http://127.0.0.1:8000/demo"

echo.
echo ========================================
echo        AI Insight is ready!
echo ========================================
echo.
echo Keep the backend and dashboard windows open.
pause