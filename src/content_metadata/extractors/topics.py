from __future__ import annotations

from typing import ClassVar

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


class TopicDraft(BaseModel):
    label: str
    relevance: float = Field(ge=0, le=1)
    parent: str = Field(description='Broader topic, or "" if none')


class TopicsResponse(BaseModel):
    topics: list[TopicDraft]


class Topic(BaseModel):
    label: str
    relevance: float
    parent: str | None


class TopicList(BaseModel):
    topics: list[Topic]


class TopicRow(TableRow):
    table_name: ClassVar[str] = "topics"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    label: str
    relevance: float
    parent: str | None


@register
class TopicsExtractor(LLMExtractor[TopicsResponse, TopicList]):
    name = "topics"
    version = "1"
    description = "Topics with relevance and optional parent topic"
    output_model = TopicList
    response_model = TopicsResponse
    prompt_file = "topics.md"
    tables = (TopicRow,)
    requires = ("transcript",)

    def prompt_vars(self, ctx: ExtractionContext) -> dict[str, str]:
        transcript = ctx.get("transcript", Transcript)
        return {
            "source": source_context(ctx.content),
            "language": transcript_language(transcript),
            "transcript": transcript_lines(transcript),
        }

    def postprocess(self, response: TopicsResponse, ctx: ExtractionContext) -> TopicList:
        seen: set[str] = set()
        topics: list[Topic] = []
        for t in sorted(response.topics, key=lambda t: t.relevance, reverse=True):
            label = t.label.strip()
            if not label or label.casefold() in seen:
                continue
            seen.add(label.casefold())
            parent = t.parent.strip() or None
            if parent and parent.casefold() == label.casefold():
                parent = None
            topics.append(Topic(label=label, relevance=round(t.relevance, 3), parent=parent))
        return TopicList(topics=topics)

    def to_rows(self, output: TopicList, content_id: str, run_id: str) -> list[TableRow]:
        return [
            TopicRow(content_id=content_id, run_id=run_id, idx=i, **t.model_dump())
            for i, t in enumerate(output.topics)
        ]
