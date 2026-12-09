#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${MOLMO_VENV:-$ROOT/.venv-molmo}"
MODEL_ID="${MOLMO_HF_ID:-allenai/Molmo3-8B}"
SERVED_NAME="${MOLMO_MODEL_ID:-molmo3}"
PORT="${VLLM_PORT:-8000}"
MEDIA_PATH="${ALLOWED_LOCAL_MEDIA_PATH:-$ROOT/data}"
export HF_HOME="${HF_HOME:-$ROOT/.cache/huggingface}"
export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-$HF_HOME/hub}"

mkdir -p "$MEDIA_PATH"

if [[ ! -x "$VENV/bin/vllm-omni" ]]; then
  echo "Molmo/vLLM not installed. Run: ./scripts/install-molmo.sh"
  exit 1
fi

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "ERROR: No NVIDIA GPU detected (nvidia-smi missing)."
  echo "Molmo3 via vllm-omni requires CUDA. Install completed weights are in:"
  echo "  $HF_HOME"
  echo "Run this script on a GPU machine after ./scripts/install-molmo.sh"
  exit 1
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "Starting Molmo3 via vllm-omni"
echo "  model:       $MODEL_ID"
echo "  served as:   $SERVED_NAME"
echo "  port:        $PORT"
echo "  media path:  $MEDIA_PATH"
echo "  HF_HOME:     $HF_HOME"

exec vllm-omni serve "$MODEL_ID" \
  --omni \
  --served-model-name "$SERVED_NAME" \
  --dtype bfloat16 \
  --max-model-len 12800 \
  --max-num-batched-tokens 12800 \
  --limit-mm-per-prompt '{"image": 5, "video": 1}' \
  --allowed-local-media-path "$MEDIA_PATH" \
  --port "$PORT"
