"""Local speech-to-text with faster-whisper (CTranslate2, int8, batched) on CPU."""

from __future__ import annotations

import logging
import threading
from functools import lru_cache
from typing import Any, ClassVar

from pydantic import BaseModel

from content_metadata import progress
from content_metadata.domain import Content
from content_metadata.extractors.base import ExtractionContext, ExtractionResult, LocalExtractor
from content_metadata.extractors.registry import register
from content_metadata.media.audio import load_audio
from content_metadata.storage.tables import TableRow

log = logging.getLogger(__name__)


class Segment(BaseModel):
    start_s: float
    end_s: float
    text: str


class Transcript(BaseModel):
    model: str
    language: str | None
    language_probability: float | None
    segments: list[Segment]

    @property
    def text(self) -> str:
        return " ".join(s.text for s in self.segments)


class TranscriptRow(TableRow):
    table_name: ClassVar[str] = "transcripts"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id",)

    content_id: str
    run_id: str
    model: str
    language: str | None
    language_probability: float | None
    segment_count: int


class TranscriptSegmentRow(TableRow):
    table_name: ClassVar[str] = "transcript_segments"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    start_s: float
    end_s: float
    text: str


_model_lock = threading.Lock()


@lru_cache(maxsize=2)
def _load_model(name: str, device: str, compute_type: str, cpu_threads: int) -> Any:
    from faster_whisper import WhisperModel

    log.debug("Loading Whisper %s on %s (%s, %d threads)", name, device, compute_type, cpu_threads)
    return WhisperModel(name, device=device, compute_type=compute_type, cpu_threads=cpu_threads)


@register
class TranscriptExtractor(LocalExtractor[Transcript]):
    name = "transcript"
    version = "1"
    description = "Speech-to-text with local faster-whisper"
    output_model = Transcript
    tables = (TranscriptRow, TranscriptSegmentRow)

    def is_applicable(self, content: Content) -> bool:
        return content.media.has_audio

    def fingerprint(self) -> dict[str, Any]:
        s = self.settings
        return {
            "model": s.whisper_model,
            "compute_type": s.whisper_compute_type,
            "language": s.whisper_language,
            "beam_size": s.whisper_beam_size,
            "segment_timestamps": s.whisper_segment_timestamps,
        }

    def run_sync(self, ctx: ExtractionContext) -> ExtractionResult[Transcript]:
        from faster_whisper import BatchedInferencePipeline

        s = self.settings
        task = progress.current()
        task.update(detail=f"loading whisper {s.whisper_model}")
        with _model_lock:
            model = _load_model(
                s.whisper_model, s.whisper_device, s.whisper_compute_type, s.whisper_cpu_threads
            )
        task.update(detail="decoding audio")
        audio = load_audio(ctx.content.path)
        pipeline = BatchedInferencePipeline(model)
        segments_iter, info = pipeline.transcribe(
            audio,
            language=s.whisper_language,
            batch_size=s.whisper_batch_size,
            beam_size=s.whisper_beam_size,
            without_timestamps=not s.whisper_segment_timestamps,
            vad_filter=True,
        )

        # Segments arrive in order, so the end of the latest one is how much audio is done.
        # The iterator is lazy: the real work happens inside this loop.
        task.reset(total=info.duration or None, detail="transcribing")
        task.update(unit="seconds")
        segments: list[Segment] = []
        for seg in segments_iter:
            if text := seg.text.strip():
                segments.append(
                    Segment(start_s=round(seg.start, 3), end_s=round(seg.end, 3), text=text)
                )
            task.update(completed=min(seg.end, info.duration or seg.end))
        if info.duration:
            task.update(completed=info.duration)  # trailing silence is skipped by VAD

        return ExtractionResult(
            output=Transcript(
                model=s.whisper_model,
                language=info.language,
                language_probability=info.language_probability,
                segments=segments,
            ),
            model=f"faster-whisper/{s.whisper_model}",
        )

    def to_rows(self, output: Transcript, content_id: str, run_id: str) -> list[TableRow]:
        rows: list[TableRow] = [
            TranscriptRow(
                content_id=content_id,
                run_id=run_id,
                model=output.model,
                language=output.language,
                language_probability=output.language_probability,
                segment_count=len(output.segments),
            )
        ]
        rows += [
            TranscriptSegmentRow(content_id=content_id, run_id=run_id, idx=i, **seg.model_dump())
            for i, seg in enumerate(output.segments)
        ]
        return rows
