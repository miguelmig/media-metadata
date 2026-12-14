"""Shared base for extractors that label each scene (environment, mood, ...).

One LLM call per content: the prompt lists every scene (time range, title, description, setting,
optionally speech) followed by a few keyframes per scene. The response carries one label per
scene, keyed by ``scene`` index; ``align_to_scenes`` makes that a clean 1:1 mapping.
"""

from __future__ import annotations

import base64
from abc import abstractmethod
from collections.abc import Callable, Sequence
from string import Template
from typing import Any, ClassVar, Protocol

from pydantic import BaseModel

from content_metadata import progress
from content_metadata.domain import Content
from content_metadata.extractors.base import ExtractionContext, LLMExtractor, load_prompt
from content_metadata.extractors.formatting import source_context
from content_metadata.extractors.scenes import Scene, SceneList, sample_indices
from content_metadata.extractors.shots import ShotList
from content_metadata.extractors.transcript import Transcript
from content_metadata.llm.client import Message


class SceneLabel(Protocol):
    scene: int


def scene_speech(scene: Scene, transcript: Transcript | None, max_chars: int) -> str:
    """Speech overlapping ``scene``, truncated at a word boundary."""
    if transcript is None:
        return ""
    text = " ".join(
        s.text.strip()
        for s in transcript.segments
        if s.start_s < scene.end_s and s.end_s > scene.start_s
    )
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + " ..."
    return text


def keyframe_times(
    scenes: Sequence[Scene], shots: ShotList, per_scene: int, budget: int
) -> list[tuple[int, float]]:
    """``(scene_idx, t)`` pairs: up to ``per_scene`` shot midpoints per scene, ``budget`` in all.

    When the budget is tight every scene still gets one frame first (if possible), so long videos
    lose depth per scene rather than whole scenes.
    """
    if not scenes or per_scene <= 0 or budget <= 0:
        return []
    per = max(1, min(per_scene, budget // len(scenes)))
    picked_scenes = sample_indices(len(scenes), budget) if len(scenes) > budget else None
    out: list[tuple[int, float]] = []
    for i, scene in enumerate(scenes):
        if picked_scenes is not None and i not in picked_scenes:
            continue
        shot_ids = list(range(scene.first_shot, scene.last_shot + 1))
        for j in sample_indices(len(shot_ids), per):
            shot = shots.shots[shot_ids[j]]
            out.append((i, (shot.start_s + shot.end_s) / 2))
    return out


def align_to_scenes[L: SceneLabel](
    labels: Sequence[L], n_scenes: int, default: Callable[[int], L]
) -> list[L]:
    """Exactly one label per scene: drop out-of-range and duplicate indices, fill gaps."""
    by_scene: dict[int, L] = {}
    for label in labels:
        if 0 <= label.scene < n_scenes:
            by_scene.setdefault(label.scene, label)
    return [by_scene.get(i) or default(i) for i in range(n_scenes)]


def audio_windows(
    scenes: Sequence[Scene], per_scene_s: float, window_s: float, total_s: float
) -> list[tuple[int, float, float]]:
    """``(scene_idx, start, end)`` audio excerpts: at most ``per_scene_s`` seconds per scene.

    A scene that fits the budget is sent whole. A longer one is sampled as evenly spaced windows
    of ``window_s`` covering its start, middle and end. If all scenes together would exceed
    ``total_s``, the per-scene budget shrinks evenly (never below one 5-second window).
    """
    if not scenes or per_scene_s <= 0 or window_s <= 0 or total_s <= 0:
        return []
    needed = sum(min(s.end_s - s.start_s, per_scene_s) for s in scenes)
    if needed > total_s:
        per_scene_s = max(5.0, per_scene_s * total_s / needed)
    out: list[tuple[int, float, float]] = []
    for i, scene in enumerate(scenes):
        length = scene.end_s - scene.start_s
        if length <= 0:
            continue
        if length <= per_scene_s:
            out.append((i, scene.start_s, scene.end_s))
            continue
        win = min(window_s, per_scene_s)
        n = max(1, int(per_scene_s // win))
        step = (length - win) / (n - 1) if n > 1 else 0.0
        offset = 0.0 if n > 1 else (length - win) / 2
        for k in range(n):
            start = scene.start_s + offset + k * step
            out.append((i, start, start + win))
    return out


class PerSceneExtractor[RespT: BaseModel, OutT: BaseModel](LLMExtractor[RespT, OutT]):
    """Scene-level LLM labelling. Subclasses describe each scene and post-process labels.

    Each scene gets its keyframes and, when ``use_audio`` is set, its audio excerpts (so the
    model can hear tone of voice, music and ambience), grouped under a "Scene i" header.
    """

    requires = ("shots", "scenes")
    use_audio: ClassVar[bool] = False

    def is_applicable(self, content: Content) -> bool:
        return content.media.has_video

    def fingerprint(self) -> dict[str, Any]:
        return {
            **super().fingerprint(),
            "frames_per_scene": self.settings.scene_label_frames_per_scene,
            "max_keyframes": self.settings.scene_max_keyframes,
            "keyframe_width": self.settings.keyframe_width,
            **(
                {
                    "audio_s_per_scene": self.settings.scene_audio_s_per_scene,
                    "audio_window_s": self.settings.scene_audio_window_s,
                    "audio_max_total_s": self.settings.scene_audio_max_total_s,
                }
                if self.use_audio
                else {}
            ),
        }

    @abstractmethod
    def describe_scene(self, i: int, scene: Scene, ctx: ExtractionContext) -> str:
        """One block of prompt text for scene ``i``."""

    def prompt_vars(self, ctx: ExtractionContext) -> dict[str, str]:
        scenes = ctx.get("scenes", SceneList).scenes
        return {
            "source": source_context(ctx.content),
            "scene_count": str(len(scenes)),
            "scenes": "\n\n".join(self.describe_scene(i, s, ctx) for i, s in enumerate(scenes)),
        }

    def build_messages(self, ctx: ExtractionContext) -> list[Message]:
        from content_metadata.media.audio import WHISPER_SAMPLE_RATE, encode_mp3, load_audio
        from content_metadata.media.frames import extract_keyframes

        s = self.settings
        scenes = ctx.get("scenes", SceneList).scenes
        shots = ctx.get("shots", ShotList)
        text = Template(load_prompt(self.prompt_file)).substitute(self.prompt_vars(ctx))
        per_scene: dict[int, list[dict[str, Any]]] = {i: [] for i in range(len(scenes))}

        picks = keyframe_times(scenes, shots, s.scene_label_frames_per_scene, s.scene_max_keyframes)
        task = progress.current()
        task.reset(total=len(picks), detail="extracting keyframes")
        frames = extract_keyframes(
            ctx.content.path,
            [t for _, t in picks],
            width=s.keyframe_width,
            on_frame=lambda: task.update(advance=1),
        )
        for (i, t), jpeg in zip(picks, frames, strict=True):
            if jpeg is None:
                continue
            url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
            per_scene[i].append({"type": "text", "text": f"Keyframe (t={t:.1f}s):"})
            per_scene[i].append({"type": "image_url", "image_url": {"url": url}})

        if self.use_audio and ctx.content.media.has_audio:
            task.reset(total=None, detail="preparing audio excerpts")
            pcm = load_audio(ctx.content.path)
            sr = WHISPER_SAMPLE_RATE
            windows = audio_windows(
                scenes, s.scene_audio_s_per_scene, s.scene_audio_window_s, s.scene_audio_max_total_s
            )
            for i, start, end in windows:
                clip = pcm[int(start * sr) : int(end * sr)]
                if clip.size < sr // 2:  # under half a second: nothing to hear
                    continue
                data = base64.b64encode(encode_mp3(clip, sr)).decode()
                per_scene[i].append({"type": "text", "text": f"Audio ({start:.1f}-{end:.1f}s):"})
                per_scene[i].append(
                    {"type": "input_audio", "input_audio": {"data": data, "format": "mp3"}}
                )

        parts: list[dict[str, Any]] = [{"type": "text", "text": text}]
        for i, media in per_scene.items():
            if media:
                parts.append({"type": "text", "text": f"## Scene {i}"})
                parts.extend(media)

        return [
            {"role": "system", "content": load_prompt("system.md")},
            {"role": "user", "content": parts},
        ]
