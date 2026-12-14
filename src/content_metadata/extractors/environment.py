"""Environment: what kind of physical space each scene was recorded in (fixed vocabulary)."""

from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import BaseModel, Field

from content_metadata.extractors.base import ExtractionContext
from content_metadata.extractors.per_scene import PerSceneExtractor, align_to_scenes
from content_metadata.extractors.registry import register
from content_metadata.extractors.scenes import Scene, SceneList
from content_metadata.storage.tables import TableRow

# Keep in sync with prompts/environment.md. Adding a value is safe; renaming needs a version bump.
EnvironmentType = Literal[
    "studio",
    "office",
    "home",
    "classroom",
    "stage",
    "warehouse",
    "factory",
    "retail",
    "restaurant",
    "hospital",
    "vehicle",
    "transit",
    "street",
    "urban_outdoor",
    "nature",
    "sports_venue",
    "screen",
    "other",
    "unknown",
]
Space = Literal["indoor", "outdoor", "mixed", "unknown"]


class EnvironmentDraft(BaseModel):
    scene: int
    environment: EnvironmentType
    space: Space
    confidence: float = Field(ge=0, le=1)


class EnvironmentResponse(BaseModel):
    scenes: list[EnvironmentDraft]


class SceneEnvironment(BaseModel):
    scene_idx: int
    start_s: float
    end_s: float
    environment: EnvironmentType
    space: Space
    confidence: float


class EnvironmentList(BaseModel):
    scenes: list[SceneEnvironment]


class SceneEnvironmentRow(TableRow):
    table_name: ClassVar[str] = "scene_environments"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int  # == scene_idx in the scenes run this was computed from
    start_s: float
    end_s: float
    environment: str
    space: str
    confidence: float


@register
class EnvironmentExtractor(PerSceneExtractor[EnvironmentResponse, EnvironmentList]):
    name = "environment"
    version = "1"
    description = "Recording environment per scene (studio, street, warehouse, ...)"
    output_model = EnvironmentList
    response_model = EnvironmentResponse
    prompt_file = "environment.md"
    tables = (SceneEnvironmentRow,)

    def describe_scene(self, i: int, scene: Scene, ctx: ExtractionContext) -> str:
        return (
            f"Scene {i} [{scene.start_s:.1f}-{scene.end_s:.1f}] {scene.title}\n"
            f"  Setting: {scene.setting or '(none)'}\n"
            f"  Description: {scene.description or '(none)'}"
        )

    def postprocess(self, response: EnvironmentResponse, ctx: ExtractionContext) -> EnvironmentList:
        scenes = ctx.get("scenes", SceneList).scenes
        drafts = align_to_scenes(
            response.scenes,
            len(scenes),
            lambda i: EnvironmentDraft(
                scene=i, environment="unknown", space="unknown", confidence=0.0
            ),
        )
        return EnvironmentList(
            scenes=[
                SceneEnvironment(
                    scene_idx=i,
                    start_s=s.start_s,
                    end_s=s.end_s,
                    environment=d.environment,
                    space=d.space,
                    confidence=round(d.confidence, 3),
                )
                for i, (s, d) in enumerate(zip(scenes, drafts, strict=True))
            ]
        )

    def to_rows(self, output: EnvironmentList, content_id: str, run_id: str) -> list[TableRow]:
        return [
            SceneEnvironmentRow(
                content_id=content_id,
                run_id=run_id,
                idx=e.scene_idx,
                start_s=e.start_s,
                end_s=e.end_s,
                environment=e.environment,
                space=e.space,
                confidence=e.confidence,
            )
            for e in output.scenes
        ]
