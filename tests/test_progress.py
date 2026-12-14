from content_metadata import progress
from content_metadata.extractors.transcript import TranscriptExtractor
from content_metadata.pipeline import Pipeline
from content_metadata.storage import CsvRepository
from content_metadata.ui import RichReporter, console

from .conftest import FakeLLM
from .test_pipeline import PAYLOADS, _fake_transcribe


class RecordingTask:
    def __init__(self, label: str, total: float | None) -> None:
        self.label = label
        self.total = total
        self.completed = 0.0
        self.details: list[str] = []
        self.closed = False

    def update(self, *, completed=None, total=None, advance=None, detail=None, unit=None):
        if total is not None:
            self.total = total
        if completed is not None:
            self.completed = completed
        if advance is not None:
            self.completed += advance
        if detail is not None:
            self.details.append(detail)

    def reset(self, *, total=None, detail=None):
        self.total, self.completed = total, 0.0
        if detail is not None:
            self.details.append(detail)

    def close(self):
        self.closed = True


class RecordingReporter:
    def __init__(self) -> None:
        self.tasks: list[RecordingTask] = []

    def add(self, label, *, total, unit, detail):
        self.tasks.append(RecordingTask(label, total))
        return self.tasks[-1]


def test_no_reporter_is_a_noop():
    with progress.task("x", total=3) as t:
        t.update(advance=1)
        assert progress.current() is t
    progress.current().update(detail="ignored")


async def test_pipeline_reports_progress(video, settings, monkeypatch):
    monkeypatch.setattr(TranscriptExtractor, "run_sync", _fake_transcribe)
    pipeline = Pipeline(settings, CsvRepository(settings.data_dir), llm=FakeLLM(PAYLOADS))
    reporter = RecordingReporter()
    with progress.use(reporter):
        await pipeline.run(video.as_uri())

    by_label = {t.label: t for t in reporter.tasks}
    assert all(t.closed for t in reporter.tasks)
    assert by_label["hash"].completed == by_label["hash"].total == video.stat().st_size
    assert by_label["extractors"].completed == by_label["extractors"].total == 10
    shots = by_label["shots"]
    assert shots.total and shots.completed == shots.total
    assert "extracting keyframes" in by_label["scenes"].details
    assert "waiting for model" in by_label["mood"].details


async def test_rich_reporter_renders(video, settings, monkeypatch):
    monkeypatch.setattr(TranscriptExtractor, "run_sync", _fake_transcribe)
    pipeline = Pipeline(settings, CsvRepository(settings.data_dir), llm=FakeLLM(PAYLOADS))
    with console.capture(), RichReporter() as reporter, progress.use(reporter):
        report = await pipeline.run(video.as_uri())
    assert report.ok
    assert not reporter.progress.tasks
