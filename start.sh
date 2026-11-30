#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

command -v docker >/dev/null || { echo "error: docker is not installed or not on PATH" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "error: 'docker compose' (the Compose plugin) is not available" >&2; exit 1; }

if [ ! -f .env ]; then
  cp .env.example .env
  echo "warning: created .env from .env.example; OPENAI_API_KEY is empty, so live AI is disabled (the stack still starts)." >&2
fi

# Recorded in execution snapshots; stays "unknown" outside a git checkout.
GIT_REVISION="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
export GIT_REVISION

exec docker compose up --build "$@"
