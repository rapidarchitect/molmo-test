from app.molmo import parse_highlights_response


def test_parse_json_highlights():
    content = '{"highlights":[{"title":"TD","summary":"score","start_sec":10}]}'
    hs = parse_highlights_response(content, chunk_index=0, chunk_start=100)
    assert len(hs) == 1
    assert hs[0].startSec == 110
    assert hs[0].title == "TD"


def test_parse_bracket_seconds():
    content = """
Here is what I saw:
[12s] Touchdown catch — Receiver scores in the end zone.
[45s] Interception — Defender picks off the pass.
"""
    hs = parse_highlights_response(content, chunk_index=1, chunk_start=180)
    assert len(hs) == 2
    assert hs[0].startSec == 192
    assert "Touchdown" in hs[0].title
    assert hs[1].startSec == 225


def test_parse_mmss_and_at_seconds():
    content = """
1. [0:08] Kickoff return
2. At 33 seconds, a sack near midfield.
3. 1:05 - Field goal is good
"""
    hs = parse_highlights_response(content, chunk_index=0, chunk_start=0)
    assert len(hs) >= 3
    assert hs[0].startSec == 8
    assert any(abs(h.startSec - 33) < 0.1 for h in hs)
    assert any(abs(h.startSec - 65) < 0.1 for h in hs)


def test_parse_empty_when_no_times():
    assert parse_highlights_response("Nothing interesting.", chunk_index=0, chunk_start=0) == []
