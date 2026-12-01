#!/bin/bash

cd "$(dirname "$0")"

echo "========================================"
echo "          Welcome to AI Insight"
echo "========================================"

# Check Python environment
if [ ! -f ".venv/bin/python" ]; then
    echo "Python environment is missing."
    echo "Follow the project setup instructions first."
    exit 1
fi

# Check dashboard dependencies
if [ ! -d "dashboard/node_modules" ]; then
    echo "Dashboard dependencies are missing."
    echo "Run npm ci inside the dashboard folder."
    exit 1
fi

# Check Ollama
if ! command -v ollama >/dev/null 2>&1; then
    echo "Please install Ollama first."
    exit 1
fi

# Check the model
if ! ollama list | grep -Fq "qwen2.5:3b-instruct-q4_K_M"; then
    echo "Start Ollama and install the Qwen model first."
    exit 1
fi

# Start backend
echo "Starting backend..."

export AI_INSIGHT_DEMO=1

.venv/bin/python -m uvicorn main:app \
    --app-dir backend \
    --host 127.0.0.1 \
    --port 8000 &

BACKEND_PID=$!

# Start dashboard
echo "Starting dashboard..."

cd dashboard
npm run dev -- --host localhost --port 5173 --strictPort &
DASHBOARD_PID=$!
cd ..

# Stop services when the launcher exits
trap 'kill "$BACKEND_PID" "$DASHBOARD_PID" 2>/dev/null' EXIT
trap 'exit 0' INT TERM

# Wait for both services
for i in {1..30}; do
    if curl -fsS http://127.0.0.1:8000/demo >/dev/null 2>&1 &&
       curl -fsS http://localhost:5173 >/dev/null 2>&1; then

        open "http://127.0.0.1:8000/demo"

        echo "AI Insight is ready!"
        echo "Keep this terminal open."
        echo "Press Control+C to stop."
        wait
        exit 0
    fi

    sleep 1
done

echo "Startup failed. Check the messages above."
exit 1