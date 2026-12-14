from __future__ import annotations

import hashlib
import mimetypes
from collections.abc import Callable
from pathlib import Path

import av
from av.error import FFmpegError
from av.stream import Disposition

from content_metadata.domain import MediaInfo


class UnsupportedMediaError(ValueError):
    pass


def sha256_file(
    path: Path, chunk_size: int = 1 << 20, on_bytes: Callable[[int], None] | None = None
) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
            if on_bytes is not None:
                on_bytes(len(chunk))
    return h.hexdigest()


def probe(path: Path) -> MediaInfo:
    try:
        container = av.open(str(path))
    except FFmpegError as exc:
        raise UnsupportedMediaError(f"Cannot decode {path}: {exc}") from exc
    with container:
        audio = container.streams.audio[0] if container.streams.audio else None
        # Ignore attached pictures (album art) — they are not real video.
        videos = [
            s for s in container.streams.video if not (s.disposition & Disposition.attached_pic)
        ]
        video = videos[0] if videos else None
        if audio is None and video is None:
            raise UnsupportedMediaError(f"No audio or video stream in {path}")

        duration = container.duration / av.time_base if container.duration else None
        if duration is None and video is not None and video.duration and video.time_base:
            duration = float(video.duration * video.time_base)
        fps = float(video.average_rate) if video is not None and video.average_rate else None

        return MediaInfo(
            mime_type=mimetypes.guess_type(path.name)[0],
            size_bytes=path.stat().st_size,
            duration_s=duration,
            has_audio=audio is not None,
            has_video=video is not None,
            width=video.codec_context.width if video is not None else None,
            height=video.codec_context.height if video is not None else None,
            fps=fps,
        )
