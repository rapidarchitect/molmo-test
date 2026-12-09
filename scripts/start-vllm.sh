#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODEL_ID="${MOLMO_HF_ID:-allenai/Molmo3-8B}"
SERVED_NAME="${MOLMO_MODEL_ID:-molmo3}"
PORT="${VLLM_PORT:-8000}"
MEDIA_PATH="${ALLOWED_LOCAL_MEDIA_PATH:-$ROOT/data}"

export DATA_DIR="${DATA_DIR:-$ROOT/data}"
mkdir -p "$MEDIA_PATH"

if ! command -v vllm-omni >/dev/null 2>&1; then
  echo "vllm-omni not found. Install Ai2 molmo3-vllm first:"
  echo "  git clone https://github.com/allenai/molmo3-vllm.git"
  echo "  cd molmo3-vllm && pip install -e . && pip install torchcodec"
  exit 1
fi

echo "Starting Molmo3 via vllm-omni"
echo "  model:       $MODEL_ID"
echo "  served as:   $SERVED_NAME"
echo "  port:        $PORT"
echo "  media path:  $MEDIA_PATH"

exec vllm-omni serve "$MODEL_ID" \
  --omni \
  --served-model-name "$SERVED_NAME" \
  --dtype bfloat16 \
  --max-model-len 12800 \
  --max-num-batched-tokens 12800 \
  --limit-mm-per-prompt '{"image": 5, "video": 1}' \
  --allowed-local-media-path "$MEDIA_PATH" \
  --port "$PORT"
