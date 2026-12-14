from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import BaseModel, Field

from content_metadata.extractors.base import ExtractionContext, LLMExtractor
from content_metadata.extractors.formatting import (
    source_context,
    transcript_language,
    transcript_lines,
)
from content_metadata.extractors.registry import register
from content_metadata.extractors.transcript import Transcript
from content_metadata.storage.tables import TableRow

EntityType = Literal["PERSON", "ORGANIZATION", "LOCATION", "PRODUCT", "WORK", "EVENT", "OTHER"]


class Entity(BaseModel):
    name: str
    entity_type: EntityType
    mention_count: int = Field(ge=1)
    first_mention_s: float = Field(ge=0)
    description: str


class EntityList(BaseModel):
    entities: list[Entity]


class EntityRow(TableRow):
    table_name: ClassVar[str] = "entities"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    name: str
    entity_type: str
    mention_count: int
    first_mention_s: float
    description: str


@register
class EntitiesExtractor(LLMExtractor[EntityList, EntityList]):
    name = "entities"
    version = "1"
    description = "Named entities (people, organizations, places, products, works, events)"
    output_model = EntityList
    response_model = EntityList
    prompt_file = "entities.md"
    tables = (EntityRow,)
    requires = ("transcript",)

    def prompt_vars(self, ctx: ExtractionContext) -> dict[str, str]:
        transcript = ctx.get("transcript", Transcript)
        return {
            "source": source_context(ctx.content),
            "language": transcript_language(transcript),
            "transcript": transcript_lines(transcript),
        }

    def postprocess(self, response: EntityList, ctx: ExtractionContext) -> EntityList:
        merged: dict[tuple[str, str], Entity] = {}
        for e in response.entities:
            name = e.name.strip()
            if not name:
                continue
            key = (name.casefold(), e.entity_type)
            if (prev := merged.get(key)) is None:
                merged[key] = e.model_copy(update={"name": name})
            else:
                merged[key] = prev.model_copy(
                    update={
                        "mention_count": prev.mention_count + e.mention_count,
                        "first_mention_s": min(prev.first_mention_s, e.first_mention_s),
                    }
                )
        return EntityList(entities=sorted(merged.values(), key=lambda e: e.first_mention_s))

    def to_rows(self, output: EntityList, content_id: str, run_id: str) -> list[TableRow]:
        return [
            EntityRow(content_id=content_id, run_id=run_id, idx=i, **e.model_dump())
            for i, e in enumerate(output.entities)
        ]
