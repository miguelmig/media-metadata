"""Row models. Each ``TableRow`` subclass maps 1:1 to a CSV file now and a SQL table later.

Conventions (keep these so the move to a relational DB is mechanical):
- flat scalar columns only (str/int/float/bool/None); no nested objects
- ``content_id`` (FK -> contents) and ``run_id`` (FK -> runs) on every metadata row
- list items carry an ``idx`` column; primary key is ``(run_id, idx)``
"""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict

from content_metadata.domain import Content


class TableRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    table_name: ClassVar[str]
    primary_key: ClassVar[tuple[str, ...]]

    def key(self) -> tuple[str, ...]:
        return tuple(str(getattr(self, k)) for k in self.primary_key)


class ContentRow(TableRow):
    table_name: ClassVar[str] = "contents"
    primary_key: ClassVar[tuple[str, ...]] = ("content_id",)

    content_id: str
    source_uri: str
    fetcher: str
    title: str | None
    uploader: str | None
    upload_date: str | None
    webpage_url: str | None
    external_id: str | None
    mime_type: str | None
    size_bytes: int
    duration_s: float | None
    has_audio: bool
    has_video: bool
    width: int | None
    height: int | None
    fps: float | None
    first_seen_at: datetime

    @classmethod
    def from_content(cls, content: Content, seen_at: datetime) -> ContentRow:
        s, m = content.source, content.media
        return cls(
            content_id=content.content_id,
            source_uri=content.source_uri,
            fetcher=s.fetcher,
            title=s.title,
            uploader=s.uploader,
            upload_date=s.upload_date,
            webpage_url=s.webpage_url,
            external_id=s.external_id,
            mime_type=m.mime_type,
            size_bytes=m.size_bytes,
            duration_s=m.duration_s,
            has_audio=m.has_audio,
            has_video=m.has_video,
            width=m.width,
            height=m.height,
            fps=m.fps,
            first_seen_at=seen_at,
        )


RunStatus = Literal["ok", "failed"]


class RunRow(TableRow):
    """One execution of one extractor on one content. Written *after* its data rows."""

    table_name: ClassVar[str] = "runs"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id",)

    run_id: str
    content_id: str
    extractor: str
    extractor_version: str
    cache_key: str
    status: RunStatus
    model: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None
    started_at: datetime
    finished_at: datetime
    error: str | None = None
