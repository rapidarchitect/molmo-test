from __future__ import annotations

import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any, Protocol

from openai import OpenAI

from app.chunks import absolute_start
from app.config import settings
from app.models import Highlight
from app.prompt_enhance import enhance_prompt, fallback_prompt

logger = logging.getLogger(__name__)

SYSTEM_INSTRUCTION = (
    "Answer with timed event lines like `[12s] Title — summary`. "
    "Times are from the start of THIS clip. If nothing matches, reply NONE."
)


class MolmoClient(Protocol):
    def analyze_chunk(
        self,
        video_path: Path,
        prompt: str,
        chunk_index: int,
        chunk_start: float,
    ) -> list[Highlight]:
        ...


class OpenAIMolmoClient:
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.base_url = base_url or settings.vllm_base_url
        self.model = model or settings.molmo_model_id
        self.client = OpenAI(base_url=self.base_url, api_key="none")

    def analyze_chunk(
        self,
        video_path: Path,
        prompt: str,
        chunk_index: int,
        chunk_start: float,
    ) -> list[Highlight]:
        primary = enhance_prompt(prompt) if "Watch this video clip" not in prompt else prompt
        highlights = self._run_once(
            video_path,
            primary,
            chunk_index=chunk_index,
            chunk_start=chunk_start,
            temperature=0.2,
        )
        if highlights:
            return highlights
        return self._run_once(
            video_path,
            fallback_prompt(prompt),
            chunk_index=chunk_index,
            chunk_start=chunk_start,
            temperature=0.4,
        )

    def _run_once(
        self,
        video_path: Path,
        prompt_text: str,
        *,
        chunk_index: int,
        chunk_start: float,
        temperature: float,
    ) -> list[Highlight]:
        file_url = video_path.resolve().as_uri()
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "video_url", "video_url": {"url": file_url}},
                        {"type": "text", "text": f"{prompt_text}\n\n{SYSTEM_INSTRUCTION}"},
                    ],
                }
            ],
            max_tokens=768,
            temperature=temperature,
        )
        content = response.choices[0].message.content or ""
        logger.info("vLLM chunk %s raw (%s chars): %s", chunk_index, len(content), content[:800])
        return parse_highlights_response(content, chunk_index=chunk_index, chunk_start=chunk_start)


class FakeMolmoClient:
    """Deterministic client for tests and offline demos."""

    def __init__(self, fixtures: dict[int, list[dict[str, Any]]] | None = None) -> None:
        self.fixtures = fixtures or {
            0: [
                {
                    "title": "Opening kickoff",
                    "summary": "Game starts with the kickoff.",
                    "start_sec": 5,
                    "end_sec": 12,
                    "confidence": 0.9,
                }
            ]
        }

    def analyze_chunk(
        self,
        video_path: Path,
        prompt: str,
        chunk_index: int,
        chunk_start: float,
    ) -> list[Highlight]:
        raw = self.fixtures.get(chunk_index, self.fixtures.get(0, []))
        payload = {"highlights": raw}
        return parse_highlights_response(
            json.dumps(payload),
            chunk_index=chunk_index,
            chunk_start=chunk_start,
        )


def parse_highlights_response(
    content: str,
    *,
    chunk_index: int,
    chunk_start: float,
) -> list[Highlight]:
    text = (content or "").strip()
    if not text or text.upper() == "NONE":
        return []

    from_json = _parse_json_highlights(text, chunk_index=chunk_index, chunk_start=chunk_start)
    if from_json:
        return from_json

    return _parse_freeform_highlights(text, chunk_index=chunk_index, chunk_start=chunk_start)


def _parse_json_highlights(
    content: str,
    *,
    chunk_index: int,
    chunk_start: float,
) -> list[Highlight]:
    data = _extract_json(content)
    items = data.get("highlights", data if isinstance(data, list) else [])
    if not isinstance(items, list):
        return []
    highlights: list[Highlight] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        highlight = _highlight_from_fields(
            title=str(item.get("title") or item.get("label") or "Moment").strip(),
            summary=str(item.get("summary") or item.get("description") or "").strip(),
            relative=item.get("start_sec", item.get("startSec", item.get("time"))),
            end_raw=item.get("end_sec", item.get("endSec")),
            confidence=item.get("confidence"),
            chunk_index=chunk_index,
            chunk_start=chunk_start,
        )
        if highlight is not None:
            highlights.append(highlight)
    return highlights


_LINE_PATTERNS = [
    # [12s] Title — summary   OR  [0:12] Title - summary
    re.compile(
        r"^\s*(?:\d+[\.\)]\s*)?\[(?P<t>[^\]]+)\]\s*(?P<body>.+?)\s*$",
        re.IGNORECASE,
    ),
    # At 33 seconds, description...
    re.compile(
        r"^\s*(?:\d+[\.\)]\s*)?(?:at\s+)?(?P<t>\d+(?:\.\d+)?)\s*seconds?(?:\s*[,:\-–—]\s*|\s+)(?P<body>.+?)\s*$",
        re.IGNORECASE,
    ),
    # 1:05 - Field goal
    re.compile(
        r"^\s*(?:\d+[\.\)]\s*)?(?P<t>\d{1,2}:\d{2}(?:\.\d+)?)\s*[,:\-–—]\s*(?P<body>.+?)\s*$",
        re.IGNORECASE,
    ),
]


def _parse_freeform_highlights(
    content: str,
    *,
    chunk_index: int,
    chunk_start: float,
) -> list[Highlight]:
    highlights: list[Highlight] = []
    for raw_line in content.splitlines():
        line = raw_line.strip().lstrip("-•*").strip()
        if not line or line.upper() == "NONE":
            continue
        matched = None
        for pattern in _LINE_PATTERNS:
            matched = pattern.match(line)
            if matched:
                break
        if not matched:
            continue
        relative = _parse_time_token(matched.group("t"))
        if relative is None:
            continue
        body = matched.group("body").strip()
        title, summary = _split_title_summary(body)
        highlight = _highlight_from_fields(
            title=title,
            summary=summary,
            relative=relative,
            end_raw=None,
            confidence=0.55,
            chunk_index=chunk_index,
            chunk_start=chunk_start,
        )
        if highlight is not None:
            highlights.append(highlight)
    return highlights


def _split_title_summary(body: str) -> tuple[str, str]:
    for sep in (" — ", " – ", " - ", ": ", " —", " –"):
        if sep in body:
            left, right = body.split(sep, 1)
            title = left.strip() or "Moment"
            summary = right.strip() or title
            return title[:120], summary
    title = body.strip() or "Moment"
    return title[:120], title


def _parse_time_token(token: str) -> float | None:
    token = token.strip().lower().replace("seconds", "").replace("second", "").replace("sec", "")
    token = token.replace("s", "").strip()
    if re.fullmatch(r"\d{1,2}:\d{2}(?:\.\d+)?", token):
        minutes, seconds = token.split(":", 1)
        return int(minutes) * 60 + float(seconds)
    try:
        return float(token)
    except ValueError:
        return None


def _highlight_from_fields(
    *,
    title: str,
    summary: str,
    relative: Any,
    end_raw: Any,
    confidence: Any,
    chunk_index: int,
    chunk_start: float,
) -> Highlight | None:
    try:
        relative_f = float(relative)
    except (TypeError, ValueError):
        return None
    if relative_f < 0:
        return None
    end_sec = None
    if end_raw is not None:
        try:
            end_sec = absolute_start(chunk_start, float(end_raw))
        except (TypeError, ValueError):
            end_sec = None
    try:
        confidence_f = float(confidence) if confidence is not None else None
    except (TypeError, ValueError):
        confidence_f = None
    return Highlight(
        id=str(uuid.uuid4()),
        title=title or "Moment",
        summary=summary or title or "Moment",
        startSec=absolute_start(chunk_start, relative_f),
        endSec=end_sec,
        confidence=confidence_f,
        sourceChunk=chunk_index,
    )


def _extract_json(content: str) -> Any:
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}|\[[\s\S]*\]", content)
        if not match:
            return {"highlights": []}
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return {"highlights": []}
