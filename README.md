# Framecut — Molmo Video Highlights

Analyze a YouTube URL or uploaded video with **Molmo3-8B** (via local vLLM-Omni) and get a timestamped highlight list you can seek in-app or share as links.

## Architecture

- `apps/web` — Next.js UI (Compose → Progress → Results)
- `services/api` — FastAPI jobs API + analysis worker (`yt-dlp`, `ffmpeg`, Molmo client)
- `scripts/start-vllm.sh` — serve Molmo3 with Ai2’s `molmo3-vllm` / `vllm-omni`

## Prerequisites

- Node 20+
- Python 3.11+
- `ffmpeg` / `ffprobe`
- `yt-dlp` (on `PATH`)
- **NVIDIA GPU** with enough VRAM for Molmo3-8B (~24GB+ recommended; use `allenai/Molmo3-4B` if tighter)

## Install real Molmo3 (vLLM)

```bash
./scripts/install-molmo.sh
# Optional lighter weights:
# MOLMO_HF_ID=allenai/Molmo3-4B ./scripts/install-molmo.sh
```

This creates `.venv-molmo`, installs Ai2 [`molmo3-vllm`](https://github.com/allenai/molmo3-vllm) + `vllm-omni==0.26.0`, and downloads weights into `.cache/huggingface` (~33GB for 8B).

## Quick start (dev)

```bash
cp .env.example .env

# Terminal 1 — model server (requires CUDA GPU)
./scripts/start-vllm.sh

# Terminal 2 — API
# UI/API smoke without GPU or YouTube download (synthetic clip + fake model):
MOLMO_FAKE=1 ./scripts/start-api.sh
# Real pipeline against local vLLM:
# ./scripts/start-api.sh

# Terminal 3 — web UI
./scripts/start-web.sh
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000).

### Fall back to Molmo3-4B

```bash
MOLMO_HF_ID=allenai/Molmo3-4B ./scripts/install-molmo.sh
MOLMO_HF_ID=allenai/Molmo3-4B ./scripts/start-vllm.sh
```

Keep `MOLMO_MODEL_ID=molmo3` (served name) unless you change `--served-model-name`.

## Manual smoke path

1. Start API with `MOLMO_FAKE=1` (or real vLLM).
2. Start web UI.
3. Paste a short public YouTube URL + prompt like “List the main moments”.
4. Confirm progress updates, then results with seek + **Copy link**.
5. Repeat with a small local MP4 upload.

## API tests

```bash
cd services/api
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
MOLMO_FAKE=1 pytest -q
```

## Limits (v1)

- Max duration ~60 minutes (chunked ~3 minutes)
- Local single-user; no auth
- Structured JSON highlights (not grounding overlays)
