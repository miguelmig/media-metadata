from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from content_metadata.domain import FetchedMedia, SourceMetadata
from content_metadata.sources.base import FetchError


class FileFetcher:
    """``file://`` URIs (bare local paths are accepted too, for convenience)."""

    name = "file"

    def can_handle(self, uri: str) -> bool:
        scheme = urlparse(uri).scheme
        return scheme == "file" or scheme == "" or (len(scheme) == 1 and uri[1:3] == ":\\")

    def fetch(self, uri: str, dest_dir: Path) -> FetchedMedia:
        parsed = urlparse(uri)
        if parsed.scheme == "file":
            if parsed.netloc not in ("", "localhost"):
                raise FetchError(f"Remote file hosts are not supported: {uri}")
            path = Path(url2pathname(unquote(parsed.path)))
        else:
            path = Path(uri).expanduser()
        path = path.resolve()
        if not path.is_file():
            raise FetchError(f"File not found: {path}")
        return FetchedMedia(
            source_uri=path.as_uri(),
            path=path,
            source=SourceMetadata(fetcher=self.name, title=path.stem),
        )
