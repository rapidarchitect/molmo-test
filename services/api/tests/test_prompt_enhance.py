from app.prompt_enhance import enhance_prompt


def test_enhance_includes_user_intent_and_json_contract():
    out = enhance_prompt("touchdowns and interceptions")
    assert "touchdowns and interceptions" in out
    assert "start_sec" in out
    assert "highlights" in out
    assert "JSON" in out or "json" in out


def test_enhance_asks_for_concrete_visual_moments():
    out = enhance_prompt("key plays")
    lower = out.lower()
    assert "visual" in lower or "on-screen" in lower or "visible" in lower
    assert "empty" in lower or "[]" in out


def test_enhance_preserves_short_prompt_text():
    user = "list every goal"
    assert user in enhance_prompt(user)
