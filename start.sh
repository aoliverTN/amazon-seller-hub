#!/bin/bash
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
  source .venv/bin/activate
  pip install --upgrade pip
  pip install -r requirements.txt
else
  source .venv/bin/activate
fi

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example — please fill in your API keys."
fi

mkdir -p data logs

echo "Starting Amazon Seller Hub on http://localhost:8001..."
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
