"""Fetchers turn a URI into a local media file plus source metadata."""

from content_metadata.sources.base import Fetcher, FetchError
from content_metadata.sources.registry import default_fetchers, fetch

__all__ = ["FetchError", "Fetcher", "default_fetchers", "fetch"]
