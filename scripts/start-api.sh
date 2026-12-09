#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/services/api"

# Prefer MLX venv on Apple Silicon when present
if [[ -z "${VIRTUAL_ENV:-}" ]]; then
  if [[ "$(uname -s)" == "Darwin" && -d "$ROOT/.venv-mlx" ]]; then
    # shellcheck disable=SC1091
    source "$ROOT/.venv-mlx/bin/activate"
    export MOLMO_BACKEND="${MOLMO_BACKEND:-mlx}"
  elif [[ -d .venv ]]; then
    # shellcheck disable=SC1091
    source .venv/bin/activate
  else
    python3 -m venv .venv
    # shellcheck disable=SC1091
    source .venv/bin/activate
    pip install -U pip
    pip install -e ".[dev]"
  fi
fi

if [[ -f "$ROOT/.env.local-mlx" && -z "${MOLMO_BACKEND:-}" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env.local-mlx"
  set +a
fi

export PYTHONPATH="$ROOT/services/api${PYTHONPATH:+:$PYTHONPATH}"
mkdir -p "$ROOT/data/jobs" "$ROOT/data/media"

echo "Starting API (MOLMO_BACKEND=${MOLMO_BACKEND:-auto})"
exec uvicorn app.main:app --host "${API_HOST:-0.0.0.0}" --port "${API_PORT:-8080}" --reload
