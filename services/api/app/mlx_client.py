from __future__ import annotations

import logging
import threading
from pathlib import Path

from app.config import settings
from app.models import Highlight
from app.molmo import SYSTEM_INSTRUCTION, parse_highlights_response
from app.prompt_enhance import enhance_prompt, fallback_prompt

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_model = None
_processor = None
_loaded_id: str | None = None

DEFAULT_FPS = 2.0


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

    def __init__(self, model_id: str | None = None, fps: float = DEFAULT_FPS) -> None:
        self.model_id = model_id or settings.mlx_model_id
        self.fps = fps

    def analyze_chunk(
        self,
        video_path: Path,
        prompt: str,
        chunk_index: int,
        chunk_start: float,
    ) -> list[Highlight]:
        # Worker may pass raw user prompt; enhance here for natural timed lists.
        primary = enhance_prompt(prompt) if "Watch this video clip" not in prompt else prompt
        highlights = self._run_once(
            video_path,
            primary,
            chunk_index=chunk_index,
            chunk_start=chunk_start,
            temperature=0.2,
        )
        if highlights:
            return highlights

        logger.info("Chunk %s empty on primary pass; trying fallback prompt", chunk_index)
        user = prompt
        if "viewer asked:" in prompt.lower():
            # already enhanced; recover original line if present
            for line in prompt.splitlines():
                if line.lower().startswith("the viewer asked:"):
                    user = line.split(":", 1)[-1].strip()
                    break
        return self._run_once(
            video_path,
            fallback_prompt(user),
            chunk_index=chunk_index,
            chunk_start=chunk_start,
            temperature=0.4,
        )

    def _run_once(
        self,
        video_path: Path,
        prompt_text: str,
        *,
        chunk_index: int,
        chunk_start: float,
        temperature: float,
    ) -> list[Highlight]:
        from mlx_vlm import generate  # type: ignore
        from mlx_vlm.prompt_utils import apply_chat_template  # type: ignore

        model, processor = _load_mlx(self.model_id)
        video = str(video_path.resolve())
        user_text = f"{prompt_text}\n\n{SYSTEM_INSTRUCTION}"
        with _lock:
            chat_prompt = apply_chat_template(
                processor,
                model.config,
                user_text,
                video=video,
                fps=self.fps,
            )
            # Fresh cache per multimodal prompt (Molmo3 requirement).
            cache = None
            try:
                cache = model.make_cache()
            except Exception:  # noqa: BLE001
                cache = None
            gen_kwargs = {
                "video": video,
                "fps": self.fps,
                "max_tokens": 768,
                "temperature": temperature,
                "verbose": False,
            }
            if cache is not None:
                gen_kwargs["prompt_cache"] = cache
            result = generate(model, processor, chat_prompt, **gen_kwargs)
        content = getattr(result, "text", None) or str(result)
        logger.info(
            "MLX chunk %s raw (%s chars): %s",
            chunk_index,
            len(content),
            content[:800].replace("\n", " | "),
        )
        # Persist raw model text next to the chunk for debugging empty results.
        try:
            debug_path = video_path.with_suffix(f".chunk{chunk_index}.txt")
            debug_path.write_text(content, encoding="utf-8")
        except OSError:
            pass
        return parse_highlights_response(
            content,
            chunk_index=chunk_index,
            chunk_start=chunk_start,
        )
