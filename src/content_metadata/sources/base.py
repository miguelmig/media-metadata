from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from content_metadata.domain import FetchedMedia


class FetchError(RuntimeError):
    pass


@runtime_checkable
class Fetcher(Protocol):
    """Resolves a URI to a local file. Implementations must be idempotent (cache downloads)."""

    name: str

    def can_handle(self, uri: str) -> bool: ...

    def fetch(self, uri: str, dest_dir: Path) -> FetchedMedia: ...
