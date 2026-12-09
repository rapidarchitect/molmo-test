from app.prompt_enhance import enhance_prompt, fallback_prompt


def test_enhance_includes_user_intent_and_timed_format():
    out = enhance_prompt("touchdowns and interceptions")
    assert "touchdowns and interceptions" in out
    assert "[seconds]" in out or "[12s]" in out or "[8s]" in out


def test_enhance_asks_for_visible_moments():
    out = enhance_prompt("key plays")
    lower = out.lower()
    assert "on-screen" in lower or "visible" in lower
    assert "none" in lower


def test_fallback_is_simpler():
    out = fallback_prompt("goals")
    assert "goals" in out
    assert "[seconds]" in out or "[5s]" in out
