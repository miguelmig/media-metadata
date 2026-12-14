from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

import pytest
from knowledge_base.openalex import OpenAlexTopic, Work
from knowledge_base.wikidata import WikidataItem

from content_metadata.extractors.chapters import ChapterRow
from content_metadata.extractors.concepts import ConceptPrerequisiteRow, ConceptRow
from content_metadata.extractors.insights import InsightRow
from content_metadata.extractors.topics import TopicRow
from content_metadata.storage import CsvRepository
from content_metadata.storage.tables import ContentRow, RunRow, TableRow

T0 = datetime(2026, 1, 1, tzinfo=UTC)

WAVES = OpenAlexTopic("T1", "Wave Physics", "Optics", "Physics and Astronomy", "Physical Sciences")
RADAR = OpenAlexTopic(
    "T2", "Radar Systems", "Aerospace Engineering", "Engineering", "Physical Sciences"
)


def concept(
    idx: int,
    name: str,
    level: str,
    role: str = "core",
    first_s: float = 0.0,
    wiki: str | None = None,
) -> dict:
    return {
        "idx": idx,
        "name": name,
        "kind": "phenomenon",
        "level": level,
        "role": role,
        "first_s": first_s,
        "definition": f"{name}, explained.",
        "wikipedia_title": wiki,
    }


def add_content(
    repo: CsvRepository,
    cid: str,
    title: str,
    url: str,
    concepts: list[dict],
    edges: list[tuple[int, str, int | None]],
    *,
    insights: list[dict] | None = None,
    finished: datetime = T0,
) -> None:
    repo.upsert_content(
        ContentRow(
            content_id=cid,
            source_uri=url,
            fetcher="yt-dlp:youtube",
            title=title,
            uploader="Channel",
            upload_date="20261207",
            webpage_url=url,
            external_id=None,
            mime_type="video/mp4",
            size_bytes=1,
            duration_s=600.0,
            has_audio=True,
            has_video=True,
            width=None,
            height=None,
            fps=None,
            first_seen_at=T0,
        )
    )

    def save(extractor: str, rows: list[TableRow], run_id: str) -> None:
        repo.save_run(
            RunRow(
                run_id=run_id,
                content_id=cid,
                extractor=extractor,
                extractor_version="1",
                cache_key="k",
                status="ok",
                started_at=finished,
                finished_at=finished,
            ),
            rows,
        )

    run = f"{cid}-concepts-{finished.timestamp()}"
    rows: list[TableRow] = [ConceptRow(content_id=cid, run_id=run, **c) for c in concepts]
    rows += [
        ConceptPrerequisiteRow(
            content_id=cid, run_id=run, idx=i, concept_idx=a, prerequisite=p, prerequisite_idx=b
        )
        for i, (a, p, b) in enumerate(edges)
    ]
    save("concepts", rows, run)
    run = f"{cid}-insights"
    save(
        "insights",
        [
            InsightRow(content_id=cid, run_id=run, idx=i, **ins)
            for i, ins in enumerate(insights or [])
        ],
        run,
    )
    run = f"{cid}-topics"
    save(
        "topics",
        [TopicRow(content_id=cid, run_id=run, idx=0, label="Waves", relevance=1.0, parent=None)],
        run,
    )
    run = f"{cid}-chapters"
    save(
        "chapters",
        [
            ChapterRow(
                content_id=cid,
                run_id=run,
                idx=0,
                start_s=0,
                end_s=600,
                title="Intro",
                summary="Hi.",
            )
        ],
        run,
    )


class FakeResolver:
    """Exact matches for known names; Wikipedia titles naming something else are broader."""

    ITEMS: ClassVar[dict[str, tuple[str, str]]] = {
        "wave interference": ("Q1", "Wave interference"),
        "interference": ("Q1", "Wave interference"),
        "radar cross-section": ("Q2", "Radar cross section"),
        "radar cross section": ("Q2", "Radar cross section"),
        "logarithm": ("Q3", "Logarithm"),
        "diffraction": ("Q4", "Diffraction"),
    }

    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None]] = []

    def prefetch(self, pairs: list[tuple[str, str | None]]) -> None:
        pass

    def resolve(self, name: str, wikipedia_title: str | None) -> WikidataItem | None:
        self.calls.append((name, wikipedia_title))
        if hit := self.ITEMS.get(name.casefold()):
            return _item(*hit, "exact")
        if wikipedia_title and (hit := self.ITEMS.get(wikipedia_title.casefold())):
            return _item(*hit, "broader")
        return None


def _item(qid: str, title: str, match) -> WikidataItem:
    return WikidataItem(
        qid=qid,
        label=title.lower(),
        description=f"about {title.lower()}",
        wikipedia_title=title,
        wikipedia_url=f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
        match=match,
    )


class FakeLibrary:
    def classify(self, queries: list[tuple[str, float]], k: int = 3) -> list[OpenAlexTopic]:
        texts = " ".join(q for q, _ in queries).casefold()
        return [RADAR, WAVES] if "radar" in texts else [WAVES]

    def reviews(self, topic_id: str, n: int = 3) -> list[Work]:
        return [Work(f"Review of {topic_id}", 2020, 100, f"https://doi.org/{topic_id}", "review")]

    def works_about(self, phrase: str, topic_ids: list[str], n: int = 3) -> list[Work]:
        return [
            Work(f"On {phrase}", 2001, 50, f"https://doi.org/{phrase}-1", "article"),
            Work(f"on  {phrase}", 2011, 40, f"https://doi.org/{phrase}-2", "book"),  # edition
        ]


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """Two videos: one on waves, one on radar that builds on it."""
    repo = CsvRepository(tmp_path / "data")
    add_content(
        repo,
        "aaaa1111",
        "Waves 101",
        "https://www.youtube.com/watch?v=AAA",
        [
            concept(0, "Wave Interference", "foundational", first_s=30, wiki="Wave interference"),
            concept(1, "Edge Diffraction", "intermediate", first_s=90, wiki="Diffraction"),
        ],
        [(1, "Wave Interference", 0)],
        insights=[
            {
                "kind": "takeaway",
                "statement": "Waves add up.",
                "detail": "",
                "start_s": 31,
                "importance": 0.9,
            },
            {
                "kind": "open_question",
                "statement": "What about curves?",
                "detail": "",
                "start_s": 500,
                "importance": 0.4,
            },
        ],
    )
    add_content(
        repo,
        "bbbb2222",
        "Radar: how it sees",
        "https://youtu.be/BBB",
        [
            concept(
                0, "Radar Cross-Section", "foundational", first_s=10, wiki="Radar cross section"
            ),
            concept(1, "Interference", "foundational", role="mentioned", first_s=5),
            concept(2, "Keller Cone", "advanced", first_s=200),
        ],
        [(0, "Interference", 1), (0, "Logarithm", None), (2, "Edge Diffraction", None)],
    )
    return tmp_path / "data"
