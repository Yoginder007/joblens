# Start the API locally with no other services (SQLite, tasks in the same process).
# Usage:  cd backend ;  ./run_local.ps1
$env:ENVIRONMENT = "local"
$env:DATABASE_URL = "sqlite:///./jobmatch_local.db"
$env:EMBEDDING_PROVIDER = "deterministic"
$env:CELERY_TASK_ALWAYS_EAGER = "true"
$env:UPLOAD_DIR = "./uploads"

Write-Host "Starting JobLens (local SQLite) on http://localhost:8000/api/docs" -ForegroundColor Cyan
python -m uvicorn app.main:app --reload --port 8000
