from __future__ import annotations

from typing import ClassVar

from pydantic import BaseModel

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


class ChapterDraft(BaseModel):
    start_s: float
    title: str
    summary: str


class ChaptersResponse(BaseModel):
    chapters: list[ChapterDraft]


class Chapter(BaseModel):
    start_s: float
    end_s: float
    title: str
    summary: str


class ChapterList(BaseModel):
    chapters: list[Chapter]


class ChapterRow(TableRow):
    table_name: ClassVar[str] = "chapters"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    start_s: float
    end_s: float
    title: str
    summary: str


@register
class ChaptersExtractor(LLMExtractor[ChaptersResponse, ChapterList]):
    name = "chapters"
    version = "1"
    description = "Timestamped chapters with titles and summaries"
    output_model = ChapterList
    response_model = ChaptersResponse
    prompt_file = "chapters.md"
    tables = (ChapterRow,)
    requires = ("transcript",)

    def prompt_vars(self, ctx: ExtractionContext) -> dict[str, str]:
        transcript = ctx.get("transcript", Transcript)
        return {
            "source": source_context(ctx.content),
            "language": transcript_language(transcript),
            "transcript": transcript_lines(transcript),
        }

    def postprocess(self, response: ChaptersResponse, ctx: ExtractionContext) -> ChapterList:
        transcript = ctx.get("transcript", Transcript)
        seg_starts = sorted({s.start_s for s in transcript.segments})
        duration = ctx.content.duration_s or (
            transcript.segments[-1].end_s if transcript.segments else 0.0
        )

        drafts: dict[float, ChapterDraft] = {}
        for d in sorted(response.chapters, key=lambda d: d.start_s):
            start = snap(d.start_s, seg_starts) if seg_starts else d.start_s
            drafts.setdefault(start, d)  # two chapters snapping to one point: keep the first
        if not drafts:
            return ChapterList(chapters=[])

        starts = sorted(drafts)
        starts_fixed = [0.0, *starts[1:]]
        chapters = []
        for i, (orig, start) in enumerate(zip(starts, starts_fixed, strict=True)):
            end = starts_fixed[i + 1] if i + 1 < len(starts_fixed) else max(duration, start)
            d = drafts[orig]
            chapters.append(
                Chapter(start_s=start, end_s=end, title=d.title.strip(), summary=d.summary.strip())
            )
        return ChapterList(chapters=chapters)

    def to_rows(self, output: ChapterList, content_id: str, run_id: str) -> list[TableRow]:
        return [
            ChapterRow(content_id=content_id, run_id=run_id, idx=i, **c.model_dump())
            for i, c in enumerate(output.chapters)
        ]
