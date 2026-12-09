from __future__ import annotations

import logging
import threading
from pathlib import Path

from app.config import settings
from app.models import Highlight
from app.molmo import SYSTEM_INSTRUCTION, parse_highlights_response

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_model = None
_processor = None
_loaded_id: str | None = None


def _load_mlx(model_id: str):
    global _model, _processor, _loaded_id
    with _lock:
        if _model is not None and _loaded_id == model_id:
            return _model, _processor
        try:
            from mlx_vlm import load  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "mlx-vlm is not installed. On Apple Silicon run: ./scripts/install-molmo-mlx.sh"
            ) from exc
        logger.info("Loading MLX Molmo model %s (first call may download weights)", model_id)
        _model, _processor = load(model_id, trust_remote_code=False)
        _loaded_id = model_id
        return _model, _processor


class MlxMolmoClient:
    """In-process Molmo3 inference via mlx-vlm on Apple Silicon."""

    def __init__(self, model_id: str | None = None) -> None:
        self.model_id = model_id or settings.mlx_model_id

    def analyze_chunk(
        self,
        video_path: Path,
        prompt: str,
        chunk_index: int,
        chunk_start: float,
    ) -> list[Highlight]:
        from mlx_vlm import generate  # type: ignore
        from mlx_vlm.prompt_utils import apply_chat_template  # type: ignore

        model, processor = _load_mlx(self.model_id)
        user_text = (
            f"{SYSTEM_INSTRUCTION}\n"
            f"User request: {prompt}\n"
            "List matching moments in this clip with timestamps relative to this clip."
        )
        # Molmo3 video path uses the shared video loader (--video / video=).
        try:
            chat_prompt = apply_chat_template(
                processor,
                model.config,
                user_text,
                num_videos=1,
            )
        except TypeError:
            # Older prompt_utils may only accept num_images; video still passed to generate.
            chat_prompt = apply_chat_template(
                processor,
                model.config,
                user_text,
                num_images=0,
            )

        result = generate(
            model,
            processor,
            chat_prompt,
            video=str(video_path.resolve()),
            max_tokens=1024,
            temperature=0.0,
            verbose=False,
        )
        content = getattr(result, "text", None) or str(result)
        return parse_highlights_response(
            content,
            chunk_index=chunk_index,
            chunk_start=chunk_start,
        )
