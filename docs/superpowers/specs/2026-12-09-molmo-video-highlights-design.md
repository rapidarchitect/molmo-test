# Molmo Video Highlights — Design (as built)

## Goal

Local-first app (**Framecut**): paste a YouTube URL or upload a video, provide a prompt, get a timestamped highlight list with in-app seek and copyable links. Target use case: sports/game footage analysis up to ~1 hour.

## Decisions

| Topic | Choice |
| --- | --- |
| Default model (Mac) | `VisualInference/Molmo3-4B-MLX-4bit` via `mlx-vlm` |
| Optional model (CUDA) | `allenai/Molmo3-8B` via Ai2 `molmo3-vllm` / vLLM-Omni |
| Inputs | YouTube URL + file upload |
| Results UX | In-app player seek + copyable timestamp links |
| Scope | Local single-user; job API ready for multi-user later |
| Max duration | 3600s; chunks ~90s with ~8s overlap (env override) |
| Model output | Timed natural-language lines (`[12s] Title — summary`), with JSON fallback parsing |
| Media reuse | On-disk cache under `data/media/cache/` keyed by YouTube id / upload hash |

## Architecture

- **Next.js** UI: Compose → Progress → Results (`apps/web`)
- **FastAPI** API + in-process worker: ingest, chunk, analyze, merge (`services/api`)
- **Backends**: `MOLMO_BACKEND=mlx|vllm|fake`
- On-disk job + media store under `data/`

## Pipeline

1. Create job (prompt + YouTube URL or upload)
2. Resolve media from **cache** when possible (full hit skips download + slice)
3. Else ingest (`yt-dlp` concurrent fragments, or save upload); promote prior job media when present
4. Probe duration; reject if over max
5. Slice into ~90s overlapping chunks (parallel ffmpeg)
6. Analyze each chunk via Molmo (enhanced prompt → timed list; empty → fallback prompt)
7. Parse timed lines or JSON; map times to absolute seconds; merge/dedupe
8. Persist source + chunks into the shared media cache
9. Stream progress via SSE

## Highlight schema

```json
{
  "id": "string",
  "title": "string",
  "summary": "string",
  "startSec": 0,
  "endSec": null,
  "confidence": null,
  "sourceChunk": 0
}
```

## Debugging empty results

- API logs: `MLX chunk N raw …`
- Per-chunk raw text: `data/media/<job_id>/chunks/*.chunkN.txt`
- Prefer concrete prompts (“touchdowns and interceptions”) over vague ones

## Out of scope (v1)

Auth, Redis queue, grounding overlays, full multi-hour games, cloud GPU deploy.
