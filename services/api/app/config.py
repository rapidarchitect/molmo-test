from __future__ import annotations

import platform
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[3]


def _default_backend() -> str:
    # Prefer MLX on Apple Silicon; CUDA vLLM elsewhere.
    if platform.system() == "Darwin" and platform.machine() in {"arm64", "aarch64"}:
        return "mlx"
    return "vllm"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = ROOT / "data"
    # mlx | vllm | fake — default mlx on Apple Silicon
    molmo_backend: str = Field(default_factory=_default_backend)
    vllm_base_url: str = "http://127.0.0.1:8000/v1"
    molmo_model_id: str = "molmo3"
    molmo_hf_id: str = "allenai/Molmo3-8B"
    # Prebuilt 4-bit MLX checkpoint validated for Mac (8GB+); override for 8B convert
    mlx_model_id: str = "VisualInference/Molmo3-4B-MLX-4bit"
    max_duration_sec: float = 3600.0
    # Shorter clips help 4B models notice discrete plays
    chunk_sec: float = 90.0
    chunk_overlap_sec: float = 8.0
    # Parallelism
    slice_workers: int = 4
    analyze_workers: int = 2
    yt_concurrent_fragments: int = 8
    yt_max_height: int = 720
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    api_host: str = "0.0.0.0"
    api_port: int = 8080

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    @property
    def origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
