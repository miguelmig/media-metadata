"""Shot boundary detection with PySceneDetect (local, CPU)."""

from __future__ import annotations

import logging
from typing import Any, ClassVar

from pydantic import BaseModel

from content_metadata import progress
from content_metadata.domain import Content
from content_metadata.extractors.base import ExtractionContext, ExtractionResult, LocalExtractor
from content_metadata.extractors.registry import register
from content_metadata.storage.tables import TableRow

log = logging.getLogger(__name__)


class Shot(BaseModel):
    start_s: float
    end_s: float
    start_frame: int
    end_frame: int  # exclusive


class ShotList(BaseModel):
    detector: str
    fps: float
    shots: list[Shot]


class ShotRow(TableRow):
    table_name: ClassVar[str] = "shots"
    primary_key: ClassVar[tuple[str, ...]] = ("run_id", "idx")

    content_id: str
    run_id: str
    idx: int
    start_s: float
    end_s: float
    start_frame: int
    end_frame: int


@register
class ShotsExtractor(LocalExtractor[ShotList]):
    name = "shots"
    version = "1"
    description = "Shot boundaries (hard cuts / fades) via PySceneDetect"
    output_model = ShotList
    tables = (ShotRow,)

    def is_applicable(self, content: Content) -> bool:
        return content.media.has_video

    def fingerprint(self) -> dict[str, Any]:
        s = self.settings
        return {
            "detector": s.shot_detector,
            "threshold": s.shot_threshold,
            "min_len_s": s.shot_min_len_s,
        }

    def run_sync(self, ctx: ExtractionContext) -> ExtractionResult[ShotList]:
        from scenedetect import AdaptiveDetector, ContentDetector, SceneManager, open_video

        s = self.settings
        video = open_video(str(ctx.content.path), backend="pyav")
        fps = float(video.frame_rate)
        min_len = max(1, round(s.shot_min_len_s * fps))
        if s.shot_detector == "adaptive":
            detector: Any = (
                AdaptiveDetector(adaptive_threshold=s.shot_threshold, min_scene_len=min_len)
                if s.shot_threshold is not None
                else AdaptiveDetector(min_scene_len=min_len)
            )
        else:
            detector = (
                ContentDetector(threshold=s.shot_threshold, min_scene_len=min_len)
                if s.shot_threshold is not None
                else ContentDetector(min_scene_len=min_len)
            )

        manager = SceneManager()
        manager.auto_downscale = True
        manager.add_detector(detector)
        _report_frames(video, progress.current())
        manager.detect_scenes(video, show_progress=False)
        scenes = manager.get_scene_list(start_in_scene=True)

        shots = [
            Shot(
                start_s=round(start.seconds, 3),
                end_s=round(end.seconds, 3),
                start_frame=start.frame_num,
                end_frame=end.frame_num,
            )
            for start, end in scenes
        ]
        log.info("Detected %d shots", len(shots))
        return ExtractionResult(
            output=ShotList(detector=s.shot_detector, fps=fps, shots=shots),
            model=f"pyscenedetect/{s.shot_detector}",
        )

    def to_rows(self, output: ShotList, content_id: str, run_id: str) -> list[TableRow]:
        return [
            ShotRow(content_id=content_id, run_id=run_id, idx=i, **shot.model_dump())
            for i, shot in enumerate(output.shots)
        ]


def _report_frames(video: Any, task: progress.Task) -> None:
    """Advance ``task`` as frames are decoded, by wrapping this stream's ``read``.

    The scene manager reads on a decode thread a few frames ahead of detection, which is close
    enough. The total comes from the container's duration, so it is approximate for VFR video.
    """
    total = video.duration.frame_num if video.duration is not None else None
    task.reset(total=total or None, detail="detecting shots")
    task.update(unit="frames")
    read = video.read

    def tracked_read(decode: bool = True) -> Any:
        frame = read(decode)
        if frame is not False:
            task.update(completed=min(video.frame_number, total) if total else video.frame_number)
        elif total:
            task.update(completed=total)
        return frame

    video.read = tracked_read
