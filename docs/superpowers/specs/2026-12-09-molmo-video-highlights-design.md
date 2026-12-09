# Molmo Video Highlights — Design

## Goal

Local-first app: paste a YouTube URL or upload a video, provide a prompt, get a timestamped highlight list with in-app seek and copyable links. Target use case: sports/game footage analysis up to ~1 hour.

## Decisions

| Topic | Choice |
| --- | --- |
| Model | `allenai/Molmo3-8B` (env override to 4B) |
| Serving | vLLM-Omni via Ai2 `molmo3-vllm` (not SGLang) |
| Inputs | YouTube URL + file upload |
| Results UX | In-app player seek + copyable timestamp links |
| Scope | Local single-user; job API ready for multi-user later |
| Max duration | 3600s; chunks ~180s with light overlap |
| Model output | Structured JSON highlights (text), not grounding overlays |

## Architecture

- **Next.js** UI: Compose → Progress → Results
- **FastAPI** API + in-process worker: ingest, chunk, analyze, merge
- **vLLM-Omni** serves Molmo3 locally; OpenAI-compatible chat completions with `video_url`
- On-disk job + media store under `data/`

## Pipeline

1. Create job (prompt + youtube URL or upload)
2. Ingest media (`yt-dlp` or save upload)
3. Probe duration; reject if over max
4. Slice into ~3 minute chunks
5. Analyze each chunk via Molmo; map times to absolute seconds
6. Merge/dedupe; stream progress via SSE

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

## Out of scope (v1)

Auth, Redis queue, grounding overlays, full multi-hour games, cloud GPU deploy.
