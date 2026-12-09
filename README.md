# Framecut — Molmo Video Highlights

Analyze a YouTube URL or uploaded video with **Molmo3** and get a timestamped highlight list you can seek in-app or share as links.

## Local on Mac (recommended)

Molmo3 runs on Apple Silicon via **MLX** (`mlx-vlm`). No NVIDIA / vLLM needed.

```bash
./scripts/install-molmo-mlx.sh
# downloads VisualInference/Molmo3-4B-MLX-4bit (~4GB weights; fits 8GB+ Macs)

source .venv-mlx/bin/activate
set -a; source .env.local-mlx; set +a
./scripts/start-api.sh    # loads MLX in-process
./scripts/start-web.sh
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000).

Optional heavier models (more RAM): convert `allenai/Molmo3-8B` with `mlx_vlm convert`, then set `MLX_MODEL_ID` to that path.

## Architecture

- `apps/web` — Next.js UI (Compose → Progress → Results)
- `services/api` — FastAPI jobs API + analysis worker (`yt-dlp`, `ffmpeg`)
- **Backends**
  - `MOLMO_BACKEND=mlx` — Apple Silicon via `mlx-vlm` (default on Darwin arm64)
  - `MOLMO_BACKEND=vllm` — NVIDIA via Ai2 `molmo3-vllm` / vLLM-Omni
  - `MOLMO_BACKEND=fake` / `MOLMO_FAKE=1` — synthetic clip + fixture answers
- Design notes: [`docs/superpowers/specs/2026-12-09-molmo-video-highlights-design.md`](docs/superpowers/specs/2026-12-09-molmo-video-highlights-design.md)

## CUDA / vLLM (optional)

```bash
./scripts/install-molmo.sh          # Linux + NVIDIA
./scripts/start-vllm.sh
MOLMO_BACKEND=vllm ./scripts/start-api.sh
./scripts/start-web.sh
```

## Prerequisites

- Node 20+
- Python 3.11+
- `ffmpeg` / `ffprobe`
- `yt-dlp` on `PATH`
- **Mac:** Apple Silicon + `./scripts/install-molmo-mlx.sh`
- **Linux GPU:** CUDA GPU + `./scripts/install-molmo.sh`

## Smoke without a model

```bash
MOLMO_FAKE=1 ./scripts/start-api.sh
./scripts/start-web.sh
```

## API tests

```bash
cd services/api
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
MOLMO_FAKE=1 pytest -q
```

## Media cache

Repeat runs of the **same YouTube video** (or identical upload bytes) skip download and chunking when `MEDIA_CACHE=1` (default).

| | |
| --- | --- |
| Location | `data/media/cache/yt_<id>/` or `…/upload_<hash>/` |
| Full hit | Progress: **Cache hit — skipped download + slice** |
| Settings change | `CHUNK_SEC` / overlap / `YT_MAX_HEIGHT` → keep source, re-slice |
| Disable | `MEDIA_CACHE=0` |
| Clear | `rm -rf data/media/cache` |

Prior job folders are promoted into the cache on first lookup for a YouTube id, so you usually do not re-download after upgrading.

## Analysis behavior

- User prompts are expanded into timed-list instructions (`[12s] Title — summary`)
- Empty chunk → simpler fallback prompt
- Parser accepts timed lines **or** JSON
- Raw Molmo text is logged and saved as `data/media/<job>/chunks/*.chunkN.txt`

## Performance knobs

| Env | Default | Purpose |
| --- | --- | --- |
| `MEDIA_CACHE` | 1 | Reuse download + chunks across jobs |
| `SLICE_WORKERS` | 4 | Parallel ffmpeg chunk cuts |
| `ANALYZE_WORKERS` | 2 | Parallel chunk analysis (MLX still serializes GPU generate) |
| `YT_CONCURRENT_FRAGMENTS` | 8 | Parallel YouTube fragment download |
| `YT_MAX_HEIGHT` | 720 | Cap download resolution for speed |
| `CHUNK_SEC` | 90 | Clip length sent to Molmo |
| `CHUNK_OVERLAP_SEC` | 8 | Overlap between clips |

Copy `.env.example` or use `.env.local-mlx` from the Mac installer.

## Limits (v1)

- Max duration ~60 minutes (chunked ~90s by default)
- Local single-user; no auth
- Timed-list / JSON highlights (not Molmo grounding overlays)
- MLX path defaults to Molmo3-4B 4-bit (Mac-friendly); 8B MLX is optional
