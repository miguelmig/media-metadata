"""Concepts the content teaches or relies on, with difficulty level and prerequisite links.

Aimed at educational use: each concept is an idea (principle, phenomenon, method, ...), not a
named entity. Prerequisites may point at concepts the content never covers: those are the
"assumed knowledge" edges of a learning path.
"""

from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import BaseModel, Field

from content_metadata.extractors.base import ExtractionContext, LLMExtractor
from content_metadata.extractors.formatting import (
    snap,
    source_context,
    transcript_language,
    transcript_lines,
)
from content_metadata.extractors.registry import register
from content_metadata.extractors.transcript import Transcript
from content_metadata.storage.tables import TableRow

ConceptKind = Literal["principle", "phenomenon", "method", "model", "technology", "term"]
ConceptLevel = Literal["foundational", "intermediate", "advanced"]
ConceptRole = Literal["core", "supporting", "mentioned"]

_ROLE_ORDER = {"core": 0, "supporting": 1, "mentioned": 2}


class ConceptDraft(BaseModel):
    name: str
    kind: ConceptKind
    level: ConceptLevel
    role: ConceptRole
    first_s: float = Field(ge=0, description="Time (seconds) the concept is first explained")
    definition: str = Field(description="1-2 sentences, as the content explains it")
    wikipedia_title: str = Field(description='Exact English Wikipedia article title, or ""')
    prerequisites: list[str] = Field(description="Concept names needed to understand this one")


class ConceptsResponse(BaseModel):
    concepts: list[ConceptDraft]


class Prerequisite(BaseModel):
    name: str
    concept_idx: int | None  # index into ConceptList.concepts when the content covers it


class Concept(BaseModel):
    name: str
    kind: ConceptKind
    level: ConceptLevel
    role: ConceptRole
    first_s: float
    definition: str
    wikipedia_title: str | None
    prerequisites: list[Prerequisite]


class ConceptList(BaseModel):
    concepts: list[Concept]


class ConceptRow(TableRow):
    table_name: ClassVar[str] = "concepts"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    name: str
    kind: str
    level: str
    role: str
    first_s: float
    definition: str
    wikipedia_title: str | None


class ConceptPrerequisiteRow(TableRow):
    """One edge ``concept -> prerequisite``. ``prerequisite_idx`` is empty if not covered."""

    table_name: ClassVar[str] = "concept_prerequisites"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    concept_idx: int
    prerequisite: str
    prerequisite_idx: int | None


@register
class ConceptsExtractor(LLMExtractor[ConceptsResponse, ConceptList]):
    name = "concepts"
    version = "1"
    description = "Concepts taught, with level, role, definition and prerequisite links"
    output_model = ConceptList
    response_model = ConceptsResponse
    prompt_file = "concepts.md"
    tables = (ConceptRow, ConceptPrerequisiteRow)
    requires = ("transcript",)

    def prompt_vars(self, ctx: ExtractionContext) -> dict[str, str]:
        transcript = ctx.get("transcript", Transcript)
        return {
            "source": source_context(ctx.content),
            "language": transcript_language(transcript),
            "transcript": transcript_lines(transcript),
        }

    def postprocess(self, response: ConceptsResponse, ctx: ExtractionContext) -> ConceptList:
        transcript = ctx.get("transcript", Transcript)
        seg_starts = sorted({s.start_s for s in transcript.segments})

        # Dedupe by name: keep the most central role and the earliest time, union prerequisites.
        merged: dict[str, ConceptDraft] = {}
        for d in response.concepts:
            name = d.name.strip()
            if not name:
                continue
            key = name.casefold()
            if (prev := merged.get(key)) is None:
                merged[key] = d.model_copy(update={"name": name})
                continue
            merged[key] = prev.model_copy(
                update={
                    "role": min(prev.role, d.role, key=_ROLE_ORDER.__getitem__),
                    "first_s": min(prev.first_s, d.first_s),
                    "prerequisites": [*prev.prerequisites, *d.prerequisites],
                }
            )

        drafts = sorted(
            merged.values(), key=lambda d: (snap(d.first_s, seg_starts), _ROLE_ORDER[d.role])
        )
        index = {d.name.casefold(): i for i, d in enumerate(drafts)}

        concepts: list[Concept] = []
        for i, d in enumerate(drafts):
            prereqs: list[Prerequisite] = []
            seen: set[str] = set()
            for p in d.prerequisites:
                p = p.strip()
                key = p.casefold()
                if not p or key in seen or index.get(key) == i:
                    continue
                seen.add(key)
                prereqs.append(Prerequisite(name=p, concept_idx=index.get(key)))
            concepts.append(
                Concept(
                    name=d.name,
                    kind=d.kind,
                    level=d.level,
                    role=d.role,
                    first_s=snap(d.first_s, seg_starts),
                    definition=d.definition.strip(),
                    wikipedia_title=d.wikipedia_title.strip() or None,
                    prerequisites=prereqs,
                )
            )
        return ConceptList(concepts=concepts)

    def to_rows(self, output: ConceptList, content_id: str, run_id: str) -> list[TableRow]:
        rows: list[TableRow] = []
        edge = 0
        for i, c in enumerate(output.concepts):
            rows.append(
                ConceptRow(
                    content_id=content_id,
                    run_id=run_id,
                    idx=i,
                    **c.model_dump(exclude={"prerequisites"}),
                )
            )
            for p in c.prerequisites:
                rows.append(
                    ConceptPrerequisiteRow(
                        content_id=content_id,
                        run_id=run_id,
                        idx=edge,
                        concept_idx=i,
                        prerequisite=p.name,
                        prerequisite_idx=p.concept_idx,
                    )
                )
                edge += 1
        return rows
