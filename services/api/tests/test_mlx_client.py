import sys
from types import SimpleNamespace

from app.mlx_client import MlxMolmoClient


def test_analyze_chunk_passes_video_to_chat_template(monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake")
    calls: dict = {}

    def fake_apply_chat_template(processor, config, prompt, **kwargs):
        calls["apply"] = kwargs
        assert "num_videos" not in kwargs
        return "PROMPT_WITH_VIDEO_PLACEHOLDER"

    def fake_generate(model, processor, prompt, **kwargs):
        calls["generate"] = kwargs
        return SimpleNamespace(
            text='{"highlights":[{"title":"Play","summary":"A play","start_sec":3}]}'
        )

    monkeypatch.setattr(
        "app.mlx_client._load_mlx",
        lambda _model_id: (SimpleNamespace(config={"model_type": "molmo3"}), object()),
    )
    sys.modules["mlx_vlm"] = SimpleNamespace(generate=fake_generate)
    sys.modules["mlx_vlm.prompt_utils"] = SimpleNamespace(
        apply_chat_template=fake_apply_chat_template
    )

    client = MlxMolmoClient(model_id="test-model", fps=2.0)
    highlights = client.analyze_chunk(video, "find plays", chunk_index=0, chunk_start=10.0)

    assert calls["apply"]["video"] == str(video.resolve())
    assert calls["apply"]["fps"] == 2.0
    assert calls["generate"]["video"] == str(video.resolve())
    assert calls["generate"]["fps"] == 2.0
    assert len(highlights) == 1
    assert highlights[0].startSec == 13.0
    assert highlights[0].title == "Play"
