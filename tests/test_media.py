from content_metadata.domain import Content, SourceMetadata
from content_metadata.extractors.base import ExtractionContext
from content_metadata.extractors.shots import ShotsExtractor
from content_metadata.media.frames import extract_keyframes
from content_metadata.media.probe import probe, sha256_file


def test_probe(video):
    info = probe(video)
    assert info.has_audio and info.has_video
    assert info.width == 160 and info.fps == 25
    assert 3.9 < (info.duration_s or 0) < 4.2


def test_shots_and_keyframes(video, settings):
    content = Content(
        content_id=sha256_file(video),
        source_uri=video.as_uri(),
        path=video,
        media=probe(video),
        source=SourceMetadata(fetcher="file"),
    )
    ctx = ExtractionContext(content=content, settings=settings, llm=None)  # type: ignore[arg-type]
    shots = ShotsExtractor(settings).run_sync(ctx).output.shots
    assert len(shots) == 2
    assert abs(shots[1].start_s - 2.0) < 0.1

    frames = extract_keyframes(video, [1.0, 3.0], width=80)
    assert all(f is not None and f[:2] == b"\xff\xd8" for f in frames)  # JPEG magic


def test_load_audio(video):
    from content_metadata.media.audio import load_audio

    pcm = load_audio(video)
    assert pcm.dtype.name == "float32" and pcm.ndim == 1
    assert abs(len(pcm) / 16000 - 4.0) < 0.1
