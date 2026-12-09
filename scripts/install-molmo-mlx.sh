#!/usr/bin/env bash
# Install Molmo3 for Apple Silicon (MLX) — preferred local path on Mac.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${MOLMO_VENV:-$ROOT/.venv-mlx}"
MODEL_ID="${MLX_MODEL_ID:-VisualInference/Molmo3-4B-MLX-4bit}"
export HF_HOME="${HF_HOME:-$ROOT/.cache/huggingface}"
export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-$HF_HOME/hub}"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This installer is for macOS Apple Silicon (MLX)."
  echo "On Linux/CUDA use ./scripts/install-molmo.sh instead."
  exit 1
fi

ARCH="$(uname -m)"
if [[ "$ARCH" != "arm64" && "$ARCH" != "aarch64" ]]; then
  echo "MLX needs Apple Silicon (got $ARCH)."
  exit 1
fi

mkdir -p "$HF_HOME"

if [[ ! -d "$VENV" ]]; then
  python3 -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
pip install -U pip wheel
pip install -U "mlx-vlm>=0.8.3" pillow av torchcodec 2>/dev/null || pip install -U "mlx-vlm>=0.8.3" pillow av

# API deps in the same venv so one process can run FastAPI + MLX
pip install -e "$ROOT/services/api[dev]"

echo "Warming Hugging Face cache for $MODEL_ID ..."
python - <<PY
from huggingface_hub import snapshot_download
path = snapshot_download("$MODEL_ID")
print("Model ready at", path)
PY

cat > "$ROOT/.env.local-mlx" <<EOF
MOLMO_BACKEND=mlx
MLX_MODEL_ID=$MODEL_ID
MOLMO_FAKE=0
MEDIA_CACHE=1
CHUNK_SEC=90
CHUNK_OVERLAP_SEC=8
NEXT_PUBLIC_API_URL=http://127.0.0.1:8080
EOF

echo
echo "MLX Molmo installed."
echo "  venv:   $VENV"
echo "  model:  $MODEL_ID"
echo "  env:    $ROOT/.env.local-mlx"
echo
echo "Start API (loads MLX in-process, no separate vLLM server):"
echo "  source $VENV/bin/activate"
echo "  set -a; source $ROOT/.env.local-mlx; set +a"
echo "  ./scripts/start-api.sh"
echo "  ./scripts/start-web.sh"
