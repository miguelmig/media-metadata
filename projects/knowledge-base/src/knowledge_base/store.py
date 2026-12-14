"""Read the core's tables: the latest ``ok`` run of each extractor, per content.

Rows are parsed back into the core's own ``TableRow`` models, so column names live in one
place (``content_metadata``) and a schema change there surfaces here as a validation error.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import get_args

from content_metadata.extractors.chapters import ChapterRow
from content_metadata.extractors.concepts import ConceptPrerequisiteRow, ConceptRow
from content_metadata.extractors.entities import EntityRow
from content_metadata.extractors.insights import InsightRow
from content_metadata.extractors.topics import TopicRow
from content_metadata.storage import CsvRepository
from content_metadata.storage.tables import ContentRow, RunRow, TableRow

# extractor name -> (table it writes, SourceBundle attribute)
_TABLES: dict[str, tuple[tuple[type[TableRow], str], ...]] = {
    "chapters": ((ChapterRow, "chapters"),),
    "topics": ((TopicRow, "topics"),),
    "entities": ((EntityRow, "entities"),),
    "concepts": ((ConceptRow, "concepts"), (ConceptPrerequisiteRow, "prerequisites")),
    "insights": ((InsightRow, "insights"),),
}


@dataclass
class SourceBundle:
    """Everything the knowledge base needs about one piece of content."""

    content: ContentRow
    chapters: list[ChapterRow] = field(default_factory=list)
    topics: list[TopicRow] = field(default_factory=list)
    entities: list[EntityRow] = field(default_factory=list)
    concepts: list[ConceptRow] = field(default_factory=list)
    prerequisites: list[ConceptPrerequisiteRow] = field(default_factory=list)
    insights: list[InsightRow] = field(default_factory=list)

    @property
    def content_id(self) -> str:
        return self.content.content_id

    @property
    def title(self) -> str:
        return self.content.title or self.content.content_id[:12]

    @property
    def url(self) -> str | None:
        return self.content.webpage_url or self.content.source_uri


def _parse[T: TableRow](table: type[T], raw: dict[str, str]) -> T:
    # CSV stores None as "": undo that for optional columns only ("" is a valid str).
    optional = _optional_columns(table)
    return table.model_validate(
        {k: (None if v == "" and k in optional else v) for k, v in raw.items()}
    )


@cache
def _optional_columns(table: type[TableRow]) -> frozenset[str]:
    return frozenset(
        name for name, info in table.model_fields.items() if type(None) in get_args(info.annotation)
    )


class MetadataStore:
    def __init__(self, data_dir: Path) -> None:
        if not data_dir.is_dir():
            raise FileNotFoundError(f"No metadata directory at {data_dir}")
        self.repo = CsvRepository(data_dir)
        self._contents = {
            c.content_id: c for c in (_parse(ContentRow, r) for r in self.repo.read(ContentRow))
        }
        # Latest ok run per (content_id, extractor).
        latest: dict[tuple[str, str], RunRow] = {}
        for run in (_parse(RunRow, r) for r in self.repo.read(RunRow)):
            if run.status != "ok":
                continue
            key = (run.content_id, run.extractor)
            if (prev := latest.get(key)) is None or run.finished_at > prev.finished_at:
                latest[key] = run
        self._latest = latest
        self._rows: dict[type[TableRow], dict[str, list[TableRow]]] = {}

    def contents(self) -> list[ContentRow]:
        return sorted(self._contents.values(), key=lambda c: c.first_seen_at)

    def has(self, content_id: str, extractor: str) -> bool:
        return (content_id, extractor) in self._latest

    def find(self, query: str) -> list[ContentRow]:
        """Contents matching a content_id prefix, a source URL or a title substring."""
        q = query.strip()
        exact = [
            c
            for c in self._contents.values()
            if c.content_id.startswith(q) or q in (c.source_uri, c.webpage_url)
        ]
        if exact:
            return exact
        return [c for c in self._contents.values() if q.casefold() in (c.title or "").casefold()]

    def bundle(self, content_id: str) -> SourceBundle:
        bundle = SourceBundle(content=self._contents[content_id])
        for extractor, tables in _TABLES.items():
            run = self._latest.get((content_id, extractor))
            if run is None:
                continue
            for table, attr in tables:
                setattr(bundle, attr, sorted(self._by_run(table).get(run.run_id, []), key=_idx))
        return bundle

    def _by_run(self, table: type[TableRow]) -> dict[str, list[TableRow]]:
        if table not in self._rows:
            grouped: dict[str, list[TableRow]] = defaultdict(list)
            for raw in self.repo.read(table):
                grouped[raw["run_id"]].append(_parse(table, raw))
            self._rows[table] = grouped
        return self._rows[table]


def _idx(row: TableRow) -> int:
    return int(getattr(row, "idx", 0))
