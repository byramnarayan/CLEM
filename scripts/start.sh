#!/usr/bin/env bash
# Starts CLEM on Mac or Linux without Docker. Needs Python 3.12 or newer.
set -e
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "The .env file is missing. Copy .env.example to .env and fill it in first."; exit 1; }
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install --quiet --disable-pip-version-check -r backend/requirements.txt
cd backend
exec ../.venv/bin/uvicorn app.main:app --port 8000
