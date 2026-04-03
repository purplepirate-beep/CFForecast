#!/bin/bash
set -e

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PIDS_DIR="$PROJECT_ROOT/.pids"
mkdir -p "$PIDS_DIR"

# Kill any existing processes on our ports
for port in 8000 3000; do
    pid=$(lsof -ti :$port 2>/dev/null || true)
    if [ -n "$pid" ]; then
        echo "Killing existing process on port $port (PID $pid)"
        kill $pid 2>/dev/null || true
        sleep 1
    fi
done

echo "Starting CFForecast..."

# Start backend
cd "$PROJECT_ROOT/backend"
if [ ! -d ".venv" ]; then
    echo "Installing backend dependencies..."
    uv sync
fi

echo "Starting backend on http://localhost:8000"
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
echo $! > "$PIDS_DIR/backend.pid"

# Start frontend
cd "$PROJECT_ROOT/frontend"
if [ ! -d "node_modules" ]; then
    echo "Installing frontend dependencies..."
    npm install
fi

echo "Starting frontend on http://localhost:3000"
npm run dev -- --port 3000 &
echo $! > "$PIDS_DIR/frontend.pid"

echo ""
echo "CFForecast is running!"
echo "  Frontend: http://localhost:3000"
echo "  Backend:  http://localhost:8000"
echo ""
echo "Run scripts/stop-mac.sh to stop."
