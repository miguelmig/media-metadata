from __future__ import annotations

from fractions import Fraction
from pathlib import Path
from typing import Any

import av
import numpy as np
import pytest
from pydantic import BaseModel

from content_metadata.config import Settings
from content_metadata.llm import LLMResponse, Usage


def make_video(
    path: Path,
    colors: tuple[tuple[int, int, int], ...] = ((220, 30, 30), (30, 30, 220)),
    seconds_each: float = 2.0,
    fps: int = 25,
) -> Path:
    """Tiny mp4: one solid-color shot per color, plus a 440 Hz tone."""
    sample_rate = 16000
    with av.open(str(path), "w") as out:
        v = out.add_stream("mpeg4", rate=fps)
        v.width, v.height, v.pix_fmt = 160, 120, "yuv420p"
        a = out.add_stream("aac", rate=sample_rate, layout="mono")

        for color in colors:
            img = np.zeros((120, 160, 3), dtype=np.uint8)
            img[:] = color
            for _ in range(int(seconds_each * fps)):
                frame = av.VideoFrame.from_ndarray(img, format="rgb24")
                out.mux(v.encode(frame))
        out.mux(v.encode())

        total = int(sample_rate * seconds_each * len(colors))
        t = np.arange(total) / sample_rate
        tone = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        for start in range(0, total, 1024):
            chunk = tone[start : start + 1024].reshape(1, -1)
            af = av.AudioFrame.from_ndarray(chunk, format="fltp", layout="mono")
            af.sample_rate = sample_rate
            af.pts = start
            af.time_base = Fraction(1, sample_rate)
            out.mux(a.encode(af))
        out.mux(a.encode())
    return path


@pytest.fixture
def video(tmp_path: Path) -> Path:
    return make_video(tmp_path / "two_shots.mp4")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        data_dir=tmp_path / "data",
        cache_dir=tmp_path / "cache",
        whisper_cpu_threads=2,
    )


class FakeLLM:
    """Returns canned payloads keyed by response model name; records the messages."""

    def __init__(self, payloads: dict[str, dict[str, Any]]) -> None:
        self.payloads = payloads
        self.calls: list[tuple[str, list[dict[str, Any]]]] = []

    async def structured[T: BaseModel](
        self, messages: list[dict[str, Any]], response_model: type[T]
    ) -> LLMResponse[T]:
        self.calls.append((response_model.__name__, messages))
        output = response_model.model_validate(self.payloads[response_model.__name__])
        return LLMResponse(output=output, model="fake/model", usage=Usage(10, 5, 0.0))
