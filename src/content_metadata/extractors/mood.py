"""Mood: sentiment, valence, energy and mood labels per scene.

The model hears each scene's audio (tone of voice, music, ambience) and sees its keyframes; the
transcript is included as text so names and wording are reliable.
"""

from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import BaseModel, Field

from content_metadata.extractors.base import ExtractionContext
from content_metadata.extractors.per_scene import (
    PerSceneExtractor,
    align_to_scenes,
    scene_speech,
)
from content_metadata.extractors.registry import register
from content_metadata.extractors.scenes import Scene, SceneList
from content_metadata.extractors.transcript import Transcript
from content_metadata.storage.tables import TableRow

_MAX_SPEECH_CHARS = 1500

# Keep in sync with prompts/mood.md. Adding a value is safe; renaming one needs a version bump.
MoodLabel = Literal[
    "calm",
    "cheerful",
    "humorous",
    "excited",
    "inspiring",
    "tender",
    "nostalgic",
    "reflective",
    "serious",
    "tense",
    "suspenseful",
    "anxious",
    "sad",
    "angry",
    "somber",
    "neutral",
]
Sentiment = Literal["positive", "neutral", "negative", "mixed"]
Energy = Literal["low", "medium", "high"]
Basis = Literal["audio", "visual", "both"]


class MoodDraft(BaseModel):
    scene: int
    sentiment: Sentiment
    valence: float = Field(ge=-1, le=1, description="-1 very negative .. 1 very positive")
    energy: Energy
    moods: list[MoodLabel] = Field(description="1-3 labels, dominant first")
    basis: Basis = Field(description="Which signal mainly decided the labels")
    evidence: str = Field(description="Up to 15 words: the cues heard or seen")


class MoodResponse(BaseModel):
    scenes: list[MoodDraft]


class SceneMood(BaseModel):
    scene_idx: int
    start_s: float
    end_s: float
    sentiment: Sentiment
    valence: float
    energy: Energy
    mood: MoodLabel
    secondary_mood: MoodLabel | None
    basis: Basis
    evidence: str


class MoodList(BaseModel):
    scenes: list[SceneMood]


class SceneMoodRow(TableRow):
    table_name: ClassVar[str] = "scene_moods"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int  # == scene_idx in the scenes run this was computed from
    start_s: float
    end_s: float
    sentiment: str
    valence: float
    energy: str
    mood: str
    secondary_mood: str | None
    basis: str
    evidence: str


@register
class MoodExtractor(PerSceneExtractor[MoodResponse, MoodList]):
    name = "mood"
    version = "2"
    description = "Mood and sentiment per scene, from tone of voice, music, speech and keyframes"
    output_model = MoodList
    response_model = MoodResponse
    prompt_file = "mood.md"
    tables = (SceneMoodRow,)
    uses = ("transcript",)
    use_audio = True

    def describe_scene(self, i: int, scene: Scene, ctx: ExtractionContext) -> str:
        speech = scene_speech(scene, ctx.maybe("transcript", Transcript), _MAX_SPEECH_CHARS)
        return (
            f"Scene {i} [{scene.start_s:.1f}-{scene.end_s:.1f}] {scene.title}\n"
            f"  Description: {scene.description or '(none)'}\n"
            f"  Speech: {speech or '(no speech)'}"
        )

    def postprocess(self, response: MoodResponse, ctx: ExtractionContext) -> MoodList:
        scenes = ctx.get("scenes", SceneList).scenes
        drafts = align_to_scenes(
            response.scenes,
            len(scenes),
            lambda i: MoodDraft(
                scene=i,
                sentiment="neutral",
                valence=0.0,
                energy="low",
                moods=["neutral"],
                basis="both",
                evidence="(not returned by the model)",
            ),
        )
        out = []
        for i, (s, d) in enumerate(zip(scenes, drafts, strict=True)):
            moods = list(dict.fromkeys(d.moods)) or ["neutral"]
            out.append(
                SceneMood(
                    scene_idx=i,
                    start_s=s.start_s,
                    end_s=s.end_s,
                    sentiment=d.sentiment,
                    valence=round(d.valence, 3),
                    energy=d.energy,
                    mood=moods[0],
                    secondary_mood=moods[1] if len(moods) > 1 else None,
                    basis=d.basis,
                    evidence=d.evidence.strip(),
                )
            )
        return MoodList(scenes=out)

    def to_rows(self, output: MoodList, content_id: str, run_id: str) -> list[TableRow]:
        return [
            SceneMoodRow(
                content_id=content_id,
                run_id=run_id,
                idx=m.scene_idx,
                **m.model_dump(exclude={"scene_idx"}),
            )
            for m in output.scenes
        ]
