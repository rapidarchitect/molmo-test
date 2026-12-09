from __future__ import annotations

ENHANCED_TEMPLATE = """You are reviewing a short video CLIP cut from a longer video.
Your job is to find EVERY on-screen moment that matches the user's request and return timestamps relative to THIS clip (0 = start of this clip).

User request:
{user_prompt}

Rules:
1. Focus on VISIBLE events you can see in the frames (actions, scores, celebrations, key object motions, scene changes). Do not invent off-screen events.
2. Be thorough: list every matching moment in this clip. Prefer recall over being overly strict.
3. If several related actions happen close together, include each distinct beat as its own highlight.
4. Timestamps must be seconds from the START of THIS clip (floats OK). Keep start_sec <= end_sec when end_sec is set.
5. Titles should be short and specific (e.g. "Touchdown catch", "Interception returned"). Summaries: one concrete sentence about what is visible.
6. If truly nothing in this clip matches, return {{"highlights": []}} — but only after carefully checking the whole clip.

Return ONLY valid JSON (no markdown fences, no commentary) in this exact shape:
{{
  "highlights": [
    {{
      "title": "short label",
      "summary": "one sentence of what is visible",
      "start_sec": 12.5,
      "end_sec": 18.0,
      "confidence": 0.8
    }}
  ]
}}

Example for a sports clip when the user asked for scoring plays:
{{
  "highlights": [
    {{
      "title": "Touchdown run",
      "summary": "Ball carrier crosses the goal line and the referee signals score.",
      "start_sec": 41.0,
      "end_sec": 48.0,
      "confidence": 0.86
    }}
  ]
}}
"""


def enhance_prompt(user_prompt: str) -> str:
    """Expand a short user prompt into a stronger Molmo analysis instruction."""
    cleaned = " ".join((user_prompt or "").strip().split())
    if not cleaned:
        cleaned = "List the key visual highlights and important moments."
    return ENHANCED_TEMPLATE.format(user_prompt=cleaned)
