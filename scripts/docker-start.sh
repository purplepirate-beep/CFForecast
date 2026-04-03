#!/bin/bash
set -e

# Start backend
cd /app/backend
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 &

# Start frontend
cd /app/frontend
node server.js &

wait
