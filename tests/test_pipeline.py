import csv
import shutil

from content_metadata.extractors.base import ExtractionResult
from content_metadata.extractors.transcript import Segment, Transcript, TranscriptExtractor
from content_metadata.pipeline import Pipeline
from content_metadata.storage import CsvRepository

from .conftest import FakeLLM

PAYLOADS = {
    "TopicsResponse": {
        "topics": [
            {"label": "Colors", "relevance": 0.9, "parent": "Art"},
            {"label": "colors", "relevance": 0.5, "parent": ""},
        ]
    },
    "EntityList": {
        "entities": [
            {
                "name": "ACME",
                "entity_type": "ORGANIZATION",
                "mention_count": 1,
                "first_mention_s": 2.0,
                "description": "A company.",
            },
        ]
    },
    "ConceptsResponse": {
        "concepts": [
            {
                "name": "Color Mixing",
                "kind": "principle",
                "level": "foundational",
                "role": "core",
                "first_s": 2.1,
                "definition": "Combining colors.",
                "wikipedia_title": "Color mixing",
                "prerequisites": ["Light", "Color Mixing"],
            },
        ]
    },
    "InsightsResponse": {
        "insights": [
            {
                "kind": "takeaway",
                "statement": "ACME makes blue.",
                "detail": "Said at the end.",
                "start_s": 2.5,
                "importance": 0.8,
            },
        ]
    },
    "ChaptersResponse": {"chapters": [{"start_s": 0, "title": "Intro", "summary": "Hi."}]},
    "ScenesResponse": {
        "scenes": [
            {"first_shot": 0, "title": "Red", "description": "", "setting": "studio"},
            {"first_shot": 1, "title": "Blue", "description": "", "setting": "studio"},
        ]
    },
    "EnvironmentResponse": {
        "scenes": [
            {"scene": 0, "environment": "studio", "space": "indoor", "confidence": 0.8},
            {"scene": 1, "environment": "screen", "space": "unknown", "confidence": 0.6},
        ]
    },
    "MoodResponse": {
        "scenes": [
            {
                "scene": 0,
                "sentiment": "positive",
                "valence": 0.4,
                "energy": "medium",
                "moods": ["cheerful", "calm"],
                "basis": "audio",
                "evidence": "steady tone",
            },
            {
                "scene": 1,
                "sentiment": "neutral",
                "valence": 0,
                "energy": "low",
                "moods": [],
                "basis": "visual",
                "evidence": "",
            },
        ]
    },
}


def _fake_transcribe(self, ctx):
    return ExtractionResult(
        output=Transcript(
            model="fake",
            language="en",
            language_probability=0.99,
            segments=[
                Segment(start_s=0.0, end_s=1.8, text="This is red."),
                Segment(start_s=2.0, end_s=3.8, text="ACME makes blue."),
            ],
        ),
        model="fake-whisper",
    )


def _rows(settings, table):
    with (settings.data_dir / f"{table}.csv").open() as fh:
        return list(csv.DictReader(fh))


async def test_end_to_end(video, settings, monkeypatch):
    monkeypatch.setattr(TranscriptExtractor, "run_sync", _fake_transcribe)
    llm = FakeLLM(PAYLOADS)
    pipeline = Pipeline(settings, CsvRepository(settings.data_dir), llm=llm)

    report = await pipeline.run(video.as_uri())
    statuses = {r.name: r.status for r in report.extractors}
    assert statuses == dict.fromkeys(
        [
            "transcript",
            "shots",
            "topics",
            "entities",
            "chapters",
            "scenes",
            "environment",
            "mood",
            "concepts",
            "insights",
        ],
        "ok",
    ), report.extractors

    assert [r["label"] for r in _rows(settings, "topics")] == ["Colors"]
    assert [r["title"] for r in _rows(settings, "scenes")] == ["Red", "Blue"]
    assert len(_rows(settings, "shots")) == 2
    assert len(_rows(settings, "runs")) == 10
    assert [r["environment"] for r in _rows(settings, "scene_environments")] == [
        "studio",
        "screen",
    ]
    moods = _rows(settings, "scene_moods")
    assert [(r["mood"], r["secondary_mood"]) for r in moods] == [
        ("cheerful", "calm"),
        ("neutral", ""),
    ]
    assert moods[1]["start_s"] == _rows(settings, "scenes")[1]["start_s"]
    assert _rows(settings, "contents")[0]["has_video"] == "true"
    concept = _rows(settings, "concepts")[0]
    assert (concept["name"], concept["first_s"]) == ("Color Mixing", "2.0")  # snapped
    # Self-reference dropped; uncovered prerequisite kept with an empty index.
    edges = _rows(settings, "concept_prerequisites")
    assert [(e["prerequisite"], e["prerequisite_idx"]) for e in edges] == [("Light", "")]
    assert [r["kind"] for r in _rows(settings, "insights")] == ["takeaway"]

    # Scenes prompt carries one keyframe image per shot.
    scene_msgs = next(m for name, m in llm.calls if name == "ScenesResponse")
    assert sum(p["type"] == "image_url" for p in scene_msgs[1]["content"]) == 2
    # Mood prompt carries the scene's speech, one keyframe and one audio clip per scene.
    mood_parts = next(m for name, m in llm.calls if name == "MoodResponse")[1]["content"]
    assert "ACME makes blue." in mood_parts[0]["text"]
    assert sum(p["type"] == "image_url" for p in mood_parts) == 2
    audio = [p["input_audio"] for p in mood_parts if p["type"] == "input_audio"]
    assert len(audio) == 2 and all(a["format"] == "mp3" and a["data"] for a in audio)
    # Environment is visual only.
    env_parts = next(m for name, m in llm.calls if name == "EnvironmentResponse")[1]["content"]
    assert not any(p["type"] == "input_audio" for p in env_parts)

    # Second run: everything from cache, no new LLM calls, no duplicate rows.
    n_calls = len(llm.calls)
    report = await pipeline.run(video.as_uri())
    assert {r.status for r in report.extractors} == {"cached"}
    assert len(llm.calls) == n_calls
    assert len(_rows(settings, "runs")) == 10

    # Losing the CSVs re-materializes them from cache.
    shutil.rmtree(settings.data_dir)
    pipeline = Pipeline(settings, CsvRepository(settings.data_dir), llm=llm)
    await pipeline.run(video.as_uri(), ["chapters"])
    assert len(_rows(settings, "chapters")) == 1
    assert len(_rows(settings, "transcript_segments")) == 2


async def test_audio_only_skips_visual_extractors(tmp_path, settings, monkeypatch):
    import av

    from .conftest import make_video

    src = make_video(tmp_path / "v.mp4")
    audio = tmp_path / "a.m4a"
    with av.open(str(src)) as inp, av.open(str(audio), "w") as out:
        stream = out.add_stream_from_template(inp.streams.audio[0])
        for packet in inp.demux(inp.streams.audio[0]):
            if packet.dts is not None:
                packet.stream = stream
                out.mux(packet)

    monkeypatch.setattr(TranscriptExtractor, "run_sync", _fake_transcribe)
    pipeline = Pipeline(settings, CsvRepository(settings.data_dir), llm=FakeLLM(PAYLOADS))
    report = await pipeline.run(str(audio), ["scenes", "topics"])
    statuses = {r.name: r.status for r in report.extractors}
    assert statuses == {"shots": "skipped", "transcript": "ok", "scenes": "skipped", "topics": "ok"}
