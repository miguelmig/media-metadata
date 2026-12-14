"""Core domain models shared across stages."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel


class SourceMetadata(BaseModel):
    """What the source told us about the media (titles, uploader, ...)."""

    fetcher: str
    title: str | None = None
    description: str | None = None
    uploader: str | None = None
    upload_date: str | None = None
    webpage_url: str | None = None
    external_id: str | None = None


class FetchedMedia(BaseModel):
    source_uri: str
    path: Path
    source: SourceMetadata


class MediaInfo(BaseModel):
    mime_type: str | None
    size_bytes: int
    duration_s: float | None
    has_audio: bool
    has_video: bool
    width: int | None = None
    height: int | None = None
    fps: float | None = None


class Content(BaseModel):
    """A unique piece of media, identified by the sha256 of its bytes."""

    content_id: str
    source_uri: str
    path: Path
    media: MediaInfo
    source: SourceMetadata

    @property
    def duration_s(self) -> float | None:
        return self.media.duration_s
