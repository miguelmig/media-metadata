"""Persistence of metadata primitives. CSV today; the Repository protocol allows SQL later."""

from content_metadata.storage.base import Repository
from content_metadata.storage.csv_repo import CsvRepository
from content_metadata.storage.tables import ContentRow, RunRow, TableRow

__all__ = ["ContentRow", "CsvRepository", "Repository", "RunRow", "TableRow"]
