from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from content_metadata.storage.tables import ContentRow, RunRow, TableRow


class Repository(Protocol):
    def upsert_content(self, row: ContentRow) -> None:
        """Insert the content row if its ``content_id`` is not stored yet."""
        ...

    def has_run(self, run_id: str) -> bool: ...

    def save_run(self, run: RunRow, rows: Sequence[TableRow]) -> None:
        """Persist the data rows, then the run row (the run row acts as a commit marker)."""
        ...
