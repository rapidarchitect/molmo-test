from app.chunks import absolute_start, plan_chunks


def test_plan_chunks_single_when_short():
    chunks = plan_chunks(duration_sec=120, chunk_sec=180, overlap_sec=5)
    assert chunks == [(0.0, 120.0)]


def test_plan_chunks_splits_long_video():
    chunks = plan_chunks(duration_sec=600, chunk_sec=180, overlap_sec=10)
    assert chunks[0] == (0.0, 180.0)
    assert chunks[1][0] == 170.0  # 180 - 10 overlap
    assert chunks[-1][1] == 600.0
    assert all(start < end for start, end in chunks)


def test_absolute_start_adds_chunk_offset():
    assert absolute_start(chunk_start=170.0, relative_sec=12.5) == 182.5
