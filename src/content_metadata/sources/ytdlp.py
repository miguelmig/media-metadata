from __future__ import annotations

import logging
from functools import cached_property
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse

from content_metadata import progress
from content_metadata.domain import FetchedMedia, SourceMetadata
from content_metadata.sources.base import FetchError

log = logging.getLogger(__name__)


class YtDlpFetcher:
    """Any page yt-dlp has a dedicated extractor for (YouTube, Vimeo, ...)."""

    name = "yt-dlp"

    def __init__(self, format: str, js_runtimes: list[str] | None = None) -> None:
        self._format = format
        self._js_runtimes = js_runtimes or ["deno"]

    @cached_property
    def _extractors(self) -> list[Any]:
        from yt_dlp.extractor import gen_extractor_classes

        # The generic extractor matches every URL; leave direct links to HttpFetcher.
        return [ie for ie in gen_extractor_classes() if ie.IE_NAME != "generic"]

    def can_handle(self, uri: str) -> bool:
        if urlparse(uri).scheme not in ("http", "https"):
            return False
        return any(ie.suitable(uri) and ie.working() for ie in self._extractors)

    def fetch(self, uri: str, dest_dir: Path) -> FetchedMedia:
        import yt_dlp
        from yt_dlp.utils import DownloadError

        out_dir = dest_dir / "ytdlp"
        opts: dict[str, Any] = {
            "format": self._format,
            "merge_output_format": "mp4",
            "outtmpl": str(out_dir / "%(extractor_key)s" / "%(id)s.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "js_runtimes": {name: {} for name in self._js_runtimes},
            "logger": log,
            **_progress_hooks(progress.current()),
        }
        try:
            with yt_dlp.YoutubeDL(cast(Any, opts)) as ydl:
                info = ydl.sanitize_info(ydl.extract_info(uri, download=True))
        except DownloadError as exc:
            raise FetchError(f"yt-dlp failed for {uri}: {exc}") from exc

        if not isinstance(info, dict):
            raise FetchError(f"yt-dlp returned no info for {uri}")
        if info.get("_type") == "playlist":
            raise FetchError("Playlists are not supported; pass individual video URLs")
        downloads = info.get("requested_downloads") or []
        filepath = downloads[0].get("filepath") if downloads else info.get("filepath")
        if not filepath or not Path(filepath).is_file():
            raise FetchError(f"yt-dlp did not produce a file for {uri}")

        return FetchedMedia(
            source_uri=uri,
            path=Path(filepath),
            source=SourceMetadata(
                fetcher=f"{self.name}:{info.get('extractor_key', '').lower()}",
                title=info.get("title"),
                description=info.get("description"),
                uploader=info.get("uploader") or info.get("channel"),
                upload_date=info.get("upload_date"),
                webpage_url=info.get("webpage_url") or uri,
                external_id=info.get("id"),
            ),
        )


def _progress_hooks(task: progress.Task) -> dict[str, Any]:
    """yt-dlp hooks driving ``task``: one byte bar per downloaded file, then post-processing.

    With split formats (``bv+ba``) yt-dlp downloads video and audio separately, so the bar
    restarts for each file rather than pretending to know the combined size up front.
    """
    current_file: list[str | None] = [None]

    def on_download(d: dict[str, Any]) -> None:
        if d.get("status") not in ("downloading", "finished"):
            return
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d.get("filename") != current_file[0]:
            current_file[0] = d.get("filename")
            task.reset(total=total, detail=f"downloading {_stream_kind(d.get('info_dict') or {})}")
            task.update(unit="bytes")
        done = d.get("downloaded_bytes") or 0
        if d.get("status") == "finished":
            total = total or done
            done = total
        task.update(completed=done, total=total)

    def on_postprocess(d: dict[str, Any]) -> None:
        if d.get("status") == "started":
            name = d.get("postprocessor") or "post-processing"
            task.reset(total=None, detail="merging streams" if name == "Merger" else name)
            task.update(unit="items")

    return {"progress_hooks": [on_download], "postprocessor_hooks": [on_postprocess]}


def _stream_kind(info: dict[str, Any]) -> str:
    has_video = info.get("vcodec") not in (None, "none")
    has_audio = info.get("acodec") not in (None, "none")
    if has_video and not has_audio:
        return "video stream"
    if has_audio and not has_video:
        return "audio stream"
    return "media"
