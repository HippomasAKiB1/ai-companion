#!/usr/bin/env bash
# Run the AI Personal Companion — Stage 1

set -e

# Load .env if present
if [ -f .env ]; then
  export $(grep -v '^#' .env | xargs)
fi

if [ -z "$OPENROUTER_API_KEY" ]; then
  echo "❌  OPENROUTER_API_KEY is not set."
  echo "    Copy .env.example → .env and add your key."
  exit 1
fi

echo "✅  Starting AI Personal Companion..."
echo "    Open http://localhost:8000 in your browser"
echo ""

cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
