from __future__ import annotations

from collections.abc import Sequence

from content_metadata import progress
from content_metadata.config import Settings
from content_metadata.domain import FetchedMedia
from content_metadata.sources.base import Fetcher, FetchError
from content_metadata.sources.file import FileFetcher
from content_metadata.sources.http import HttpFetcher
from content_metadata.sources.ytdlp import YtDlpFetcher


def default_fetchers(settings: Settings) -> list[Fetcher]:
    """Order matters: first fetcher whose ``can_handle`` returns True wins."""
    return [
        FileFetcher(),
        YtDlpFetcher(settings.ytdlp_format, settings.ytdlp_js_runtimes),
        HttpFetcher(),
    ]


def fetch(uri: str, settings: Settings, fetchers: Sequence[Fetcher] | None = None) -> FetchedMedia:
    for fetcher in fetchers if fetchers is not None else default_fetchers(settings):
        if fetcher.can_handle(uri):
            progress.current().update(detail=f"{fetcher.name}: {uri}")
            return fetcher.fetch(uri, settings.downloads_dir)
    raise FetchError(f"No fetcher can handle {uri!r}")
