from __future__ import annotations

import csv
import json
from collections import defaultdict
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from content_metadata.storage.tables import ContentRow, RunRow, TableRow


class SchemaMismatchError(RuntimeError):
    pass


class CsvRepository:
    """Append-only CSV store: one file per table under ``root``. Dedupes on primary key."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._keys: dict[str, set[tuple[str, ...]]] = {}

    # -- Repository protocol -------------------------------------------------
    def upsert_content(self, row: ContentRow) -> None:
        self._append([row])

    def has_run(self, run_id: str) -> bool:
        return (run_id,) in self._known_keys(RunRow)

    def save_run(self, run: RunRow, rows: Sequence[TableRow]) -> None:
        self._append(rows)
        self._append([run])

    # -- reading -------------------------------------------------------------
    def read(self, table: type[TableRow]) -> Iterator[dict[str, str]]:
        path = self._path(table)
        if not path.exists():
            return
        with path.open(newline="", encoding="utf-8") as fh:
            yield from csv.DictReader(fh)

    # -- internals -----------------------------------------------------------
    def _path(self, table: type[TableRow]) -> Path:
        return self.root / f"{table.table_name}.csv"

    def _known_keys(self, table: type[TableRow]) -> set[tuple[str, ...]]:
        if table.table_name not in self._keys:
            self._keys[table.table_name] = {
                tuple(r[k] for k in table.primary_key) for r in self.read(table)
            }
        return self._keys[table.table_name]

    def _append(self, rows: Sequence[TableRow]) -> None:
        by_table: dict[type[TableRow], list[TableRow]] = defaultdict(list)
        for row in rows:
            by_table[type(row)].append(row)

        for table, items in by_table.items():
            known = self._known_keys(table)
            fresh = []
            for row in items:
                if (k := row.key()) not in known:
                    known.add(k)
                    fresh.append(row)
            if not fresh:
                continue

            path = self._path(table)
            columns = list(table.model_fields)
            new_file = not path.exists() or path.stat().st_size == 0
            if not new_file:
                with path.open(newline="", encoding="utf-8") as fh:
                    header = next(csv.reader(fh), [])
                if header != columns:
                    raise SchemaMismatchError(
                        f"{path} has columns {header}, expected {columns}. "
                        "Migrate or move the old file before writing."
                    )
            with path.open("a", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=columns)
                if new_file:
                    writer.writeheader()
                writer.writerows(_serialize(r) for r in fresh)


def _serialize(row: TableRow) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in row.model_dump(mode="json").items():
        if value is None:
            out[key] = ""
        elif isinstance(value, bool):
            out[key] = "true" if value else "false"
        elif isinstance(value, (list, dict)):
            out[key] = json.dumps(value, ensure_ascii=False)
        else:
            out[key] = value
    return out
