from app.merge import merge_highlights
from app.models import Highlight


def test_merge_sorts_by_start_sec():
    highlights = [
        Highlight(id="b", title="Second", summary="s", startSec=40, sourceChunk=1),
        Highlight(id="a", title="First", summary="f", startSec=10, sourceChunk=0),
    ]
    merged = merge_highlights(highlights)
    assert [h.startSec for h in merged] == [10, 40]


def test_merge_dedupes_near_duplicates():
    highlights = [
        Highlight(id="1", title="Goal!", summary="team scores", startSec=100, sourceChunk=0),
        Highlight(
            id="2",
            title="Goal!",
            summary="team scores again wording",
            startSec=102,
            sourceChunk=1,
        ),
        Highlight(id="3", title="Interception", summary="pick six", startSec=200, sourceChunk=1),
    ]
    merged = merge_highlights(highlights, window_sec=5)
    assert len(merged) == 2
    assert merged[0].title == "Goal!"
    assert merged[0].startSec == 100
    assert merged[1].title == "Interception"


def test_merge_keeps_distinct_titles_even_if_close():
    highlights = [
        Highlight(id="1", title="Touchdown", summary="a", startSec=50, sourceChunk=0),
        Highlight(id="2", title="Extra point", summary="b", startSec=52, sourceChunk=0),
    ]
    merged = merge_highlights(highlights, window_sec=5)
    assert len(merged) == 2
