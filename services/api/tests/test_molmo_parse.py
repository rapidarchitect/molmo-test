from app.molmo import parse_highlights_response


def test_parse_highlights_json_object():
    content = """
    {
      "highlights": [
        {"title": "TD", "summary": "Score", "start_sec": 12.5, "end_sec": 20, "confidence": 0.8}
      ]
    }
    """
    highlights = parse_highlights_response(content, chunk_index=2, chunk_start=180.0)
    assert len(highlights) == 1
    assert highlights[0].title == "TD"
    assert highlights[0].startSec == 192.5
    assert highlights[0].endSec == 200.0
    assert highlights[0].sourceChunk == 2


def test_parse_highlights_from_markdown_fence():
    content = """```json
    {"highlights": [{"title": "Kick", "summary": "x", "start_sec": 3}]}
    ```"""
    highlights = parse_highlights_response(content, chunk_index=0, chunk_start=0.0)
    assert len(highlights) == 1
    assert highlights[0].startSec == 3.0


def test_parse_empty_on_garbage():
    assert parse_highlights_response("nope", chunk_index=0, chunk_start=0.0) == []
