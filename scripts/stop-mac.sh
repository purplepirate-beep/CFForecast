#!/bin/bash

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PIDS_DIR="$PROJECT_ROOT/.pids"

echo "Stopping CFForecast..."

# Kill from PID files
for pidfile in "$PIDS_DIR"/*.pid; do
    if [ -f "$pidfile" ]; then
        pid=$(cat "$pidfile")
        name=$(basename "$pidfile" .pid)
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null
            echo "Stopped $name (PID $pid)"
        else
            echo "$name (PID $pid) was not running"
        fi
        rm "$pidfile"
    fi
done

# Also kill anything still on our ports
for port in 8000 3000; do
    pid=$(lsof -ti :$port 2>/dev/null || true)
    if [ -n "$pid" ]; then
        kill $pid 2>/dev/null || true
        echo "Killed process on port $port (PID $pid)"
    fi
done

echo "Done."
