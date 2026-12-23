#!/usr/bin/env bash
# Starts CLEM on Mac or Linux without Docker. Needs uv: https://docs.astral.sh/uv/
set -e
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "The .env file is missing. Copy .env.example to .env and fill it in first."; exit 1; }
command -v uv >/dev/null || { echo "Please install uv first: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
cd backend
exec uv run --frozen --no-dev uvicorn app.main:app --port 8000
