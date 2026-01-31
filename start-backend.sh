#!/bin/bash
# Bash script to start the FastAPI backend
echo "Starting FastAPI backend..."
uv run uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
