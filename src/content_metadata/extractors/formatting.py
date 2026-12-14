"""Helpers for rendering content into prompt text."""

from __future__ import annotations

import bisect

from content_metadata.domain import Content
from content_metadata.extractors.transcript import Transcript


def fmt_ts(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"


def source_context(content: Content) -> str:
    src, media = content.source, content.media
    lines = [
        f"Title: {src.title or 'unknown'}",
        f"Uploader: {src.uploader or 'unknown'}",
        f"Duration: {fmt_ts(media.duration_s) if media.duration_s else 'unknown'}",
        f"Kind: {'video' if media.has_video else 'audio only'}",
    ]
    if src.description:
        lines.append(f"Description:\n{src.description.strip()[:4000]}")
    return "\n".join(lines)


def transcript_lines(transcript: Transcript | None) -> str:
    """One line per segment, prefixed with its start time in seconds: ``[t=12.3] text``."""
    if transcript is None or not transcript.segments:
        return "(no speech)"
    return "\n".join(f"[t={seg.start_s:.1f}] {seg.text}" for seg in transcript.segments)


def transcript_language(transcript: Transcript | None) -> str:
    return (transcript.language if transcript else None) or "unknown"


def snap(value: float, candidates: list[float]) -> float:
    """Nearest value in sorted ``candidates`` (``value`` itself if there are none)."""
    i = bisect.bisect_left(candidates, value)
    options = candidates[max(0, i - 1) : i + 1]
    return min(options, key=lambda c: abs(c - value)) if options else value
