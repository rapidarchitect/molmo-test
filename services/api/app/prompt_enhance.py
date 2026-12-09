from __future__ import annotations

# Molmo responds more reliably to natural video QA than to "JSON only" instructions.
PRIMARY_TEMPLATE = """Watch this video clip carefully.

The viewer asked: {user_prompt}

List every on-screen moment that matches that request.
Use this exact line format (one event per line):

[seconds] Short title — one sentence of what is visible

Rules:
- seconds = time from the START of THIS clip (example: [12s] or [0:12])
- Be generous: include likely matches, not only perfect ones
- Include celebrations, scoreboard changes, and clear action if they relate to the request
- If you see multiple events, list them all in time order
- Do not invent events you cannot see
- If nothing matches, reply with exactly: NONE

Examples:
[8s] Touchdown run — Ball carrier crosses the goal line.
[41s] Interception — Defender catches a tipped pass.
"""

FALLBACK_TEMPLATE = """Describe this clip in time order for someone looking for: {user_prompt}

For each notable moment write one line:
[seconds] what happens

Use times from the start of THIS clip like [5s] or [0:05].
If you are unsure, still list the most relevant visible actions.
If truly nothing relevant, reply NONE.
"""


def enhance_prompt(user_prompt: str) -> str:
    """Expand a short user prompt into a Molmo-friendly timed-list instruction."""
    cleaned = _clean(user_prompt)
    return PRIMARY_TEMPLATE.format(user_prompt=cleaned)


def fallback_prompt(user_prompt: str) -> str:
    """Simpler second-pass prompt when the first pass finds nothing."""
    cleaned = _clean(user_prompt)
    return FALLBACK_TEMPLATE.format(user_prompt=cleaned)


def _clean(user_prompt: str) -> str:
    cleaned = " ".join((user_prompt or "").strip().split())
    if not cleaned:
        return "key highlights and important plays"
    return cleaned
