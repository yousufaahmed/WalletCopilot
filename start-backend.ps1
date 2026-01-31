# PowerShell script to start the FastAPI backend
Write-Host "Starting FastAPI backend..." -ForegroundColor Green
uv run uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
