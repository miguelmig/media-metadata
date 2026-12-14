from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse

import httpx

from content_metadata import progress
from content_metadata.domain import FetchedMedia, SourceMetadata
from content_metadata.sources.base import FetchError

log = logging.getLogger(__name__)

_ALLOWED_TYPES = (
    "audio/",
    "video/",
    "application/octet-stream",
    "application/mp4",
    "application/ogg",
    "application/x-matroska",
)
_USER_AGENT = "content-metadata/0.1 (media metadata pipeline; python-httpx)"
_FILENAME_RE = re.compile(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)\"?", re.IGNORECASE)


class HttpFetcher:
    """Direct download of a media file over http(s). Fallback after yt-dlp."""

    name = "http"

    def __init__(self, client: httpx.Client | None = None, timeout_s: float = 60.0) -> None:
        self._client = client
        self._timeout = timeout_s

    def can_handle(self, uri: str) -> bool:
        return urlparse(uri).scheme in ("http", "https")

    def fetch(self, uri: str, dest_dir: Path) -> FetchedMedia:
        target_dir = dest_dir / self.name / hashlib.sha256(uri.encode()).hexdigest()[:16]
        existing = [p for p in target_dir.glob("*") if p.is_file() and p.suffix != ".part"]
        if existing:
            log.info("Using cached download %s", existing[0])
            return self._result(uri, existing[0])

        target_dir.mkdir(parents=True, exist_ok=True)
        client = self._client or httpx.Client(
            follow_redirects=True, timeout=self._timeout, headers={"User-Agent": _USER_AGENT}
        )
        try:
            with client.stream("GET", uri) as resp:
                if resp.status_code >= 400:
                    raise FetchError(f"HTTP {resp.status_code} for {uri}")
                ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype and not ctype.startswith(_ALLOWED_TYPES):
                    raise FetchError(f"Not an audio/video resource ({ctype}): {uri}")
                path = target_dir / _filename(uri, resp.headers.get("content-disposition"))
                part = path.with_name(path.name + ".part")
                log.info("Downloading %s", uri)
                task = progress.current()
                size = resp.headers.get("content-length")
                # Content-Length counts encoded bytes; only trust it for identity encoding.
                if size and size.isdigit() and not resp.headers.get("content-encoding"):
                    task.update(total=int(size), unit="bytes", detail=f"downloading {path.name}")
                else:
                    task.update(unit="bytes", detail=f"downloading {path.name}")
                with part.open("wb") as fh:
                    for chunk in resp.iter_bytes(1 << 20):
                        fh.write(chunk)
                        task.update(advance=len(chunk))
                part.replace(path)
        except httpx.HTTPError as exc:
            raise FetchError(f"Download failed for {uri}: {exc}") from exc
        finally:
            if self._client is None:
                client.close()
        return self._result(uri, path)

    def _result(self, uri: str, path: Path) -> FetchedMedia:
        return FetchedMedia(
            source_uri=uri,
            path=path,
            source=SourceMetadata(fetcher=self.name, title=path.stem, webpage_url=uri),
        )


def _filename(uri: str, disposition: str | None) -> str:
    name = None
    if disposition and (m := _FILENAME_RE.search(disposition)):
        name = unquote(m.group(1))
    name = name or unquote(PurePosixPath(urlparse(uri).path).name) or "media"
    name = re.sub(r"[^\w.\-]+", "_", name).strip("._") or "media"
    return name[:200]
