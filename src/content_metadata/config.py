"""Application settings, loaded from environment variables (prefix ``CM_``) and ``.env``."""

from __future__ import annotations

import os
import platform
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_cpu_threads() -> int:
    """Physical performance cores: the sweet spot for CTranslate2 on CPU."""
    if platform.system() == "Darwin":
        for key in ("hw.perflevel0.physicalcpu", "hw.physicalcpu"):
            try:
                out = subprocess.run(
                    ["sysctl", "-n", key], capture_output=True, text=True, check=True
                )
                return max(1, int(out.stdout.strip()))
            except (OSError, ValueError, subprocess.CalledProcessError):
                continue
    return max(1, (os.cpu_count() or 4))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CM_", env_file=".env", extra="ignore", populate_by_name=True
    )

    # Storage
    data_dir: Path = Path("data")
    cache_dir: Path = Path(".cache")

    # LLM (any LiteLLM model string works; Gemini is the default target)
    llm_model: str = "gemini/gemini-4-hydrogen"
    llm_reasoning_effort: Literal["none", "minimal", "low", "medium", "high"] | None = "medium"
    llm_timeout_s: float = 600.0
    llm_num_retries: int = 3
    llm_max_concurrency: int = 4
    gemini_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("GEMINI_API_KEY", "CM_GEMINI_API_KEY")
    )

    # Transcription (faster-whisper, CPU)
    whisper_model: str = "large-v3-turbo"
    whisper_device: str = "auto"  # "auto"/"mps" may be faster on Apple Silicon (experimental)
    whisper_compute_type: str = "int8"
    whisper_cpu_threads: int = Field(default_factory=default_cpu_threads)
    whisper_batch_size: int = 8
    whisper_beam_size: int = 5
    whisper_language: str | None = None  # None = auto-detect
    # Sentence-level segments instead of ~30s chunks; needed for precise chapters/scenes.
    whisper_segment_timestamps: bool = True

    # Shot detection (PySceneDetect)
    shot_detector: Literal["adaptive", "content"] = "adaptive"
    shot_threshold: float | None = None  # None = detector default
    shot_min_len_s: float = 0.5

    # Scene grouping (LLM over shots + keyframes)
    scene_max_keyframes: int = 150
    keyframe_width: int = 384
    # Scene labelling (environment, mood): keyframes per scene, capped by scene_max_keyframes
    scene_label_frames_per_scene: int = 3
    # Audio excerpts sent with each scene (mood): Gemini bills ~32 tokens per second of audio.
    scene_audio_s_per_scene: float = 60.0  # longer scenes are sampled as evenly spaced windows
    scene_audio_window_s: float = 20.0
    scene_audio_max_total_s: float = 1800.0

    # yt-dlp
    ytdlp_format: str = (
        "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=720]+ba/b[height<=720]/bv*+ba/b"
    )
    ytdlp_js_runtimes: list[str] = ["deno", "node", "bun"]

    @property
    def downloads_dir(self) -> Path:
        return self.cache_dir / "downloads"

    @property
    def results_dir(self) -> Path:
        return self.cache_dir / "results"


@lru_cache
def get_settings() -> Settings:
    return Settings()
