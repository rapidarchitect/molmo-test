#!/usr/bin/env bash
# Install Ai2 molmo3-vllm + download Molmo3 weights into the local HF cache.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${MOLMO_VENV:-$ROOT/.venv-molmo}"
MODEL_ID="${MOLMO_HF_ID:-allenai/Molmo3-8B}"
PLUGIN_DIR="${MOLMO3_VLLM_DIR:-$ROOT/third_party/molmo3-vllm}"
export HF_HOME="${HF_HOME:-$ROOT/.cache/huggingface}"
export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-$HF_HOME/hub}"

mkdir -p "$ROOT/third_party" "$HF_HOME"

if [[ ! -d "$PLUGIN_DIR/.git" ]]; then
  git clone --depth 1 https://github.com/allenai/molmo3-vllm.git "$PLUGIN_DIR"
fi

# Upstream molmo3-vllm pins transformers>=5.26, which conflicts with
# vllm-omni's diffusers==0.38.0 (huggingface-hub major). Prefer 5.5.3.
if grep -q 'transformers>=5.26' "$PLUGIN_DIR/pyproject.toml"; then
  python3 - <<PY
from pathlib import Path
path = Path("$PLUGIN_DIR/pyproject.toml")
text = path.read_text()
text = text.replace(
    '"transformers>=5.26"',
    '"transformers>=5.5.3,<5.26"',
)
path.write_text(text)
print("Patched molmo3-vllm transformers pin for hub compatibility")
PY
fi

if [[ ! -d "$VENV" ]]; then
  python3 -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
pip install -U 'pip<26' wheel

echo "Installing vLLM / vllm-omni / Molmo3 plugin..."
pip install 'vllm==0.26.0' 'vllm-omni==0.26.0' 'transformers==5.5.3' einops pillow numpy torchcodec
pip install -e "$PLUGIN_DIR"

echo "Downloading $MODEL_ID into $HF_HOME ..."
python - <<PY
from huggingface_hub import snapshot_download
path = snapshot_download("$MODEL_ID")
print("Model ready at", path)
PY

echo
echo "Installed."
echo "  venv:   $VENV"
echo "  model:  $MODEL_ID"
echo "  serve:  ./scripts/start-vllm.sh"
echo
if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "NOTE: No NVIDIA GPU detected on this machine."
  echo "      Weights and the Python stack are installed, but vllm-omni serve needs a CUDA GPU."
fi
