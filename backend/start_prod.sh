#!/usr/bin/env bash
# Starts the API on Render, from the backend/ folder: first the database changes, then
# the server. An empty database fills itself: see catch_up in domains/ingestion/service.py.
set -e

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
