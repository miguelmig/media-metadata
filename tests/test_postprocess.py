from pathlib import Path

from content_metadata.domain import Content, MediaInfo, SourceMetadata
from content_metadata.extractors.base import ExtractionContext
from content_metadata.extractors.chapters import ChaptersExtractor, ChaptersResponse
from content_metadata.extractors.concepts import ConceptsExtractor, ConceptsResponse
from content_metadata.extractors.environment import EnvironmentExtractor, EnvironmentResponse
from content_metadata.extractors.insights import InsightsExtractor, InsightsResponse
from content_metadata.extractors.mood import MoodExtractor, MoodResponse
from content_metadata.extractors.per_scene import audio_windows, keyframe_times
from content_metadata.extractors.scenes import (
    Scene,
    SceneList,
    ScenesExtractor,
    ScenesResponse,
    sample_indices,
)
from content_metadata.extractors.shots import Shot, ShotList
from content_metadata.extractors.transcript import Segment, Transcript


def _ctx(settings, **results) -> ExtractionContext:
    content = Content(
        content_id="c",
        source_uri="file:///x.mp4",
        path=Path("/x.mp4"),
        media=MediaInfo(
            mime_type="video/mp4", size_bytes=1, duration_s=100.0, has_audio=True, has_video=True
        ),
        source=SourceMetadata(fetcher="file"),
    )
    return ExtractionContext(content=content, settings=settings, llm=None, results=results)  # type: ignore[arg-type]


def test_chapters_snap_and_cover(settings):
    transcript = Transcript(
        model="m",
        language="en",
        language_probability=1.0,
        segments=[Segment(start_s=s, end_s=s + 10, text="x") for s in (0.0, 12.0, 31.5, 60.0)],
    )
    resp = ChaptersResponse.model_validate(
        {
            "chapters": [
                {"start_s": 32, "title": "B", "summary": "b"},
                {"start_s": 3, "title": "A", "summary": "a"},
                {"start_s": 33, "title": "dup", "summary": "snaps onto B, later: dropped"},
            ]
        }
    )
    out = ChaptersExtractor(settings).postprocess(resp, _ctx(settings, transcript=transcript))
    assert [(c.title, c.start_s, c.end_s) for c in out.chapters] == [
        ("A", 0.0, 31.5),
        ("B", 31.5, 100.0),
    ]


def test_scenes_partition_shots(settings):
    shots = ShotList(
        detector="adaptive",
        fps=25,
        shots=[
            Shot(
                start_s=i * 10.0, end_s=(i + 1) * 10.0, start_frame=i * 250, end_frame=(i + 1) * 250
            )
            for i in range(5)
        ],
    )
    resp = ScenesResponse.model_validate(
        {
            "scenes": [
                {"first_shot": 3, "title": "Two", "description": "", "setting": ""},
                {"first_shot": 1, "title": "One", "description": "", "setting": ""},
                {"first_shot": 99, "title": "Clamped", "description": "", "setting": ""},
            ]
        }
    )
    out = ScenesExtractor(settings).postprocess(resp, _ctx(settings, shots=shots))
    assert [(s.title, s.first_shot, s.last_shot) for s in out.scenes] == [
        ("One", 0, 2),
        ("Two", 3, 3),
        ("Clamped", 4, 4),
    ]
    assert out.scenes[0].start_s == 0.0 and out.scenes[-1].end_s == 50.0


def test_sample_indices():
    assert sample_indices(3, 10) == [0, 1, 2]
    picked = sample_indices(1000, 5)
    assert picked[0] == 0 and picked[-1] == 999 and len(picked) == 5


def _shots(n: int) -> ShotList:
    return ShotList(
        detector="adaptive",
        fps=25,
        shots=[
            Shot(
                start_s=i * 10.0, end_s=(i + 1) * 10.0, start_frame=i * 250, end_frame=(i + 1) * 250
            )
            for i in range(n)
        ],
    )


def _scenes(*spans: tuple[int, int]) -> SceneList:
    return SceneList(
        scenes=[
            Scene(
                first_shot=a,
                last_shot=b,
                start_s=a * 10.0,
                end_s=(b + 1) * 10.0,
                title=f"S{i}",
                description="",
                setting="",
            )
            for i, (a, b) in enumerate(spans)
        ]
    )


def test_environment_one_row_per_scene(settings):
    scenes = _scenes((0, 1), (2, 2), (3, 4))
    resp = EnvironmentResponse.model_validate(
        {
            "scenes": [
                {"scene": 2, "environment": "street", "space": "outdoor", "confidence": 0.9},
                {"scene": 0, "environment": "studio", "space": "indoor", "confidence": 0.7},
                {"scene": 0, "environment": "office", "space": "indoor", "confidence": 0.1},
                {"scene": 7, "environment": "nature", "space": "outdoor", "confidence": 0.9},
            ]
        }
    )
    out = EnvironmentExtractor(settings).postprocess(resp, _ctx(settings, scenes=scenes))
    assert [(e.scene_idx, e.environment, e.end_s) for e in out.scenes] == [
        (0, "studio", 20.0),  # duplicate for scene 0 dropped
        (1, "unknown", 30.0),  # missing scene filled
        (2, "street", 50.0),  # out-of-range scene 7 dropped
    ]


def test_mood_primary_and_secondary(settings):
    scenes = _scenes((0, 0), (1, 1))
    resp = MoodResponse.model_validate(
        {
            "scenes": [
                {
                    "scene": 0,
                    "sentiment": "mixed",
                    "valence": 0.12345,
                    "energy": "high",
                    "moods": ["tense", "tense", "humorous", "excited"],
                    "basis": "audio",
                    "evidence": " raised voices, nervous laughter ",
                },
            ]
        }
    )
    out = MoodExtractor(settings).postprocess(resp, _ctx(settings, scenes=scenes))
    assert [(m.mood, m.secondary_mood, m.valence, m.evidence) for m in out.scenes] == [
        ("tense", "humorous", 0.123, "raised voices, nervous laughter"),
        ("neutral", None, 0.0, "(not returned by the model)"),  # scene 1 missing: filled
    ]


def test_keyframe_times_budget():
    shots = _shots(10)
    scenes = _scenes((0, 5), (6, 6), (7, 9)).scenes
    picks = keyframe_times(scenes, shots, per_scene=3, budget=100)
    assert [i for i, _ in picks] == [0, 0, 0, 1, 2, 2, 2]
    assert picks[0][1] == 5.0 and picks[2][1] == 55.0  # first and last shot midpoints
    # Tight budget: one frame per scene first, then scenes are sampled.
    assert [i for i, _ in keyframe_times(scenes, shots, per_scene=3, budget=3)] == [0, 1, 2]
    assert [i for i, _ in keyframe_times(scenes, shots, per_scene=3, budget=2)] == [0, 2]


def test_audio_windows():
    scenes = _scenes((0, 0), (1, 9)).scenes  # 10 s and 90 s
    # Short scene whole; long scene as 3 x 20 s windows covering start, middle and end.
    assert audio_windows(scenes, per_scene_s=60, window_s=20, total_s=1000) == [
        (0, 0.0, 10.0),
        (1, 10.0, 30.0),
        (1, 45.0, 65.0),
        (1, 80.0, 100.0),
    ]
    # Over the total budget: per-scene budget shrinks to fit.
    tight = audio_windows(scenes, per_scene_s=60, window_s=20, total_s=35)
    assert sum(e - s for _, s, e in tight) <= 35
    assert {i for i, _, _ in tight} == {0, 1}


def _transcript(*starts: float) -> Transcript:
    return Transcript(
        model="m",
        language="en",
        language_probability=1.0,
        segments=[Segment(start_s=s, end_s=s + 5, text="x") for s in starts],
    )


def _concept(name: str, first_s: float, role: str = "core", prereqs: list[str] | None = None):
    return {
        "name": name,
        "kind": "principle",
        "level": "intermediate",
        "role": role,
        "first_s": first_s,
        "definition": f" {name} defined. ",
        "wikipedia_title": "",
        "prerequisites": prereqs or [],
    }


def test_concepts_merge_order_and_link(settings):
    resp = ConceptsResponse.model_validate(
        {
            "concepts": [
                _concept("Radar Cross-Section", 41, prereqs=["Wave Interference", "Decibel"]),
                _concept("Wave Interference", 21, role="mentioned"),
                _concept("wave interference", 9, role="supporting", prereqs=["Waves"]),
                _concept("  ", 0),
            ]
        }
    )
    ctx = _ctx(settings, transcript=_transcript(0.0, 10.0, 20.0, 40.0))
    out = ConceptsExtractor(settings).postprocess(resp, ctx)
    assert [(c.name, c.role, c.first_s) for c in out.concepts] == [
        ("Wave Interference", "supporting", 10.0),  # merged: earliest time, most central role
        ("Radar Cross-Section", "core", 40.0),
    ]
    assert out.concepts[0].definition == "Wave Interference defined."
    assert out.concepts[0].wikipedia_title is None
    assert [(p.name, p.concept_idx) for p in out.concepts[1].prerequisites] == [
        ("Wave Interference", 0),
        ("Decibel", None),
    ]
    rows = ConceptsExtractor(settings).to_rows(out, "c", "r")
    assert [type(r).__name__ for r in rows] == [
        "ConceptRow",
        "ConceptPrerequisiteRow",
        "ConceptRow",
        "ConceptPrerequisiteRow",
        "ConceptPrerequisiteRow",
    ]


def test_insights_dedupe_and_sort(settings):
    def ins(statement: str, start_s: float) -> dict:
        return {
            "kind": "takeaway",
            "statement": statement,
            "detail": "",
            "start_s": start_s,
            "importance": 0.55555,
        }

    resp = InsightsResponse.model_validate(
        {
            "insights": [
                ins("Shape beats coatings.", 33),
                ins("Edges matter.", 8),
                ins("shape beats coatings.", 1),
            ]
        }
    )
    out = InsightsExtractor(settings).postprocess(
        resp, _ctx(settings, transcript=_transcript(0.0, 10.0, 30.0))
    )
    assert [(i.statement, i.start_s, i.importance) for i in out.insights] == [
        ("Edges matter.", 10.0, 0.556),
        ("Shape beats coatings.", 30.0, 0.556),
    ]
