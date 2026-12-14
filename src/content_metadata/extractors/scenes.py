"""Scenes: the LLM groups consecutive shots using keyframes and overlapping speech."""

from __future__ import annotations

import base64
from typing import Any, ClassVar

from pydantic import BaseModel

from content_metadata import progress
from content_metadata.domain import Content
from content_metadata.extractors.base import ExtractionContext, LLMExtractor, load_prompt
from content_metadata.extractors.formatting import source_context
from content_metadata.extractors.registry import register
from content_metadata.extractors.shots import ShotList
from content_metadata.extractors.transcript import Transcript
from content_metadata.llm.client import Message
from content_metadata.media.frames import extract_keyframes
from content_metadata.storage.tables import TableRow

_MAX_SPEECH_CHARS = 300


class SceneDraft(BaseModel):
    first_shot: int
    title: str
    description: str
    setting: str


class ScenesResponse(BaseModel):
    scenes: list[SceneDraft]


class Scene(BaseModel):
    first_shot: int
    last_shot: int
    start_s: float
    end_s: float
    title: str
    description: str
    setting: str


class SceneList(BaseModel):
    scenes: list[Scene]


class SceneRow(TableRow):
    table_name: ClassVar[str] = "scenes"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    first_shot: int
    last_shot: int
    start_s: float
    end_s: float
    title: str
    description: str
    setting: str


def sample_indices(n: int, k: int) -> list[int]:
    """``k`` evenly spaced indices from ``range(n)`` (all of them when ``n <= k``)."""
    if n <= k:
        return list(range(n))
    if k <= 1:
        return [0][:k]
    return sorted({round(i * (n - 1) / (k - 1)) for i in range(k)})


@register
class ScenesExtractor(LLMExtractor[ScenesResponse, SceneList]):
    name = "scenes"
    version = "1"
    description = "Narrative scenes built from detected shots, keyframes and speech"
    output_model = SceneList
    response_model = ScenesResponse
    prompt_file = "scenes.md"
    tables = (SceneRow,)
    requires = ("shots",)
    uses = ("transcript",)

    def is_applicable(self, content: Content) -> bool:
        return content.media.has_video

    def fingerprint(self) -> dict[str, Any]:
        return {
            **super().fingerprint(),
            "max_keyframes": self.settings.scene_max_keyframes,
            "keyframe_width": self.settings.keyframe_width,
        }

    def prompt_vars(self, ctx: ExtractionContext) -> dict[str, str]:
        shots = ctx.get("shots", ShotList).shots
        transcript = ctx.maybe("transcript", Transcript)
        segments = transcript.segments if transcript else []
        lines = []
        for i, shot in enumerate(shots):
            speech = " ".join(
                s.text for s in segments if s.start_s < shot.end_s and s.end_s > shot.start_s
            )
            if len(speech) > _MAX_SPEECH_CHARS:
                speech = speech[:_MAX_SPEECH_CHARS].rsplit(" ", 1)[0] + " ..."
            lines.append(
                f"Shot {i} [{shot.start_s:.1f}-{shot.end_s:.1f}] {speech or '(no speech)'}"
            )
        return {
            "source": source_context(ctx.content),
            "shot_count": str(len(shots)),
            "shots": "\n".join(lines),
        }

    def build_messages(self, ctx: ExtractionContext) -> list[Message]:
        from string import Template

        shots = ctx.get("shots", ShotList).shots
        text = Template(load_prompt(self.prompt_file)).substitute(self.prompt_vars(ctx))
        parts: list[dict[str, Any]] = [{"type": "text", "text": text}]

        picked = sample_indices(len(shots), self.settings.scene_max_keyframes)
        mids = [(shots[i].start_s + shots[i].end_s) / 2 for i in picked]
        task = progress.current()
        task.reset(total=len(mids), detail="extracting keyframes")
        frames = extract_keyframes(
            ctx.content.path,
            mids,
            width=self.settings.keyframe_width,
            on_frame=lambda: task.update(advance=1),
        )
        for i, jpeg in zip(picked, frames, strict=True):
            if jpeg is None:
                continue
            parts.append({"type": "text", "text": f"Keyframe of shot {i}:"})
            url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
            parts.append({"type": "image_url", "image_url": {"url": url}})

        return [
            {"role": "system", "content": load_prompt("system.md")},
            {"role": "user", "content": parts},
        ]

    def postprocess(self, response: ScenesResponse, ctx: ExtractionContext) -> SceneList:
        shots = ctx.get("shots", ShotList).shots
        n = len(shots)
        if n == 0:
            return SceneList(scenes=[])

        drafts: dict[int, SceneDraft] = {}
        for d in sorted(response.scenes, key=lambda d: d.first_shot):
            drafts.setdefault(min(max(d.first_shot, 0), n - 1), d)
        if not drafts:
            drafts[0] = SceneDraft(first_shot=0, title="Untitled", description="", setting="")
        firsts = sorted(drafts)
        if firsts[0] != 0:  # the first scene always starts at shot 0
            drafts[0] = drafts.pop(firsts[0])
            firsts[0] = 0

        scenes = []
        for i, first in enumerate(firsts):
            last = firsts[i + 1] - 1 if i + 1 < len(firsts) else n - 1
            d = drafts[first]
            scenes.append(
                Scene(
                    first_shot=first,
                    last_shot=last,
                    start_s=shots[first].start_s,
                    end_s=shots[last].end_s,
                    title=d.title.strip(),
                    description=d.description.strip(),
                    setting=d.setting.strip(),
                )
            )
        return SceneList(scenes=scenes)

    def to_rows(self, output: SceneList, content_id: str, run_id: str) -> list[TableRow]:
        return [
            SceneRow(content_id=content_id, run_id=run_id, idx=i, **s.model_dump())
            for i, s in enumerate(output.scenes)
        ]
