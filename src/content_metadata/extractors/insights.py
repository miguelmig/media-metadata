"""What a learner should take away: key lessons, corrected misconceptions, demonstrations, ..."""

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

InsightKind = Literal[
    "takeaway",  # a lesson the content wants you to leave with
    "misconception",  # a common belief the content corrects
    "demonstration",  # an experiment, demo or worked example that shows something
    "surprising_fact",  # counter-intuitive or memorable fact
    "open_question",  # something the content leaves unresolved or invites you to explore
]


class InsightDraft(BaseModel):
    kind: InsightKind
    statement: str = Field(description="One self-contained sentence")
    detail: str = Field(description="1-3 sentences of supporting explanation or evidence")
    start_s: float = Field(ge=0)
    importance: float = Field(ge=0, le=1)


class InsightsResponse(BaseModel):
    insights: list[InsightDraft]


class Insight(BaseModel):
    kind: InsightKind
    statement: str
    detail: str
    start_s: float
    importance: float


class InsightList(BaseModel):
    insights: list[Insight]


class InsightRow(TableRow):
    table_name: ClassVar[str] = "insights"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    kind: str
    statement: str
    detail: str
    start_s: float
    importance: float


@register
class InsightsExtractor(LLMExtractor[InsightsResponse, InsightList]):
    name = "insights"
    version = "1"
    description = "Key takeaways, corrected misconceptions, demonstrations and open questions"
    output_model = InsightList
    response_model = InsightsResponse
    prompt_file = "insights.md"
    tables = (InsightRow,)
    requires = ("transcript",)

    def prompt_vars(self, ctx: ExtractionContext) -> dict[str, str]:
        transcript = ctx.get("transcript", Transcript)
        return {
            "source": source_context(ctx.content),
            "language": transcript_language(transcript),
            "transcript": transcript_lines(transcript),
        }

    def postprocess(self, response: InsightsResponse, ctx: ExtractionContext) -> InsightList:
        transcript = ctx.get("transcript", Transcript)
        seg_starts = sorted({s.start_s for s in transcript.segments})
        seen: set[str] = set()
        insights: list[Insight] = []
        for d in response.insights:
            statement = d.statement.strip()
            if not statement or statement.casefold() in seen:
                continue
            seen.add(statement.casefold())
            insights.append(
                Insight(
                    kind=d.kind,
                    statement=statement,
                    detail=d.detail.strip(),
                    start_s=snap(d.start_s, seg_starts),
                    importance=round(d.importance, 3),
                )
            )
        insights.sort(key=lambda i: i.start_s)
        return InsightList(insights=insights)

    def to_rows(self, output: InsightList, content_id: str, run_id: str) -> list[TableRow]:
        return [
            InsightRow(content_id=content_id, run_id=run_id, idx=i, **ins.model_dump())
            for i, ins in enumerate(output.insights)
        ]
