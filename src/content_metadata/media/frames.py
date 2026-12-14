from __future__ import annotations

import io
from collections.abc import Callable, Sequence
from pathlib import Path

import av
from av.error import FFmpegError
from PIL import Image


def extract_keyframes(
    path: Path,
    timestamps_s: Sequence[float],
    width: int = 384,
    quality: int = 80,
    on_frame: Callable[[], None] | None = None,
) -> list[bytes | None]:
    """One JPEG per timestamp (first frame at or after it); ``None`` if it can't be decoded."""
    frames: list[bytes | None] = []
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        start = float(stream.start_time * stream.time_base) if stream.start_time else 0.0
        for ts in timestamps_s:
            target = start + max(ts, 0.0)
            container.seek(int(target / stream.time_base), stream=stream, backward=True)
            chosen: av.VideoFrame | None = None
            try:
                for frame in container.decode(stream):
                    chosen = frame
                    if frame.time is None or frame.time >= target - 1e-3:
                        break
            except FFmpegError:
                pass  # corrupt data near this point: use the last good frame, if any
            frames.append(None if chosen is None else _to_jpeg(chosen.to_image(), width, quality))
            if on_frame is not None:
                on_frame()
    return frames


def _to_jpeg(img: Image.Image, width: int, quality: int) -> bytes:
    if img.width > width:
        img = img.resize((width, max(1, round(img.height * width / img.width))))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=quality)
    return buf.getvalue()
