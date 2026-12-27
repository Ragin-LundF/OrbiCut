"""Checks of the source video."""

import math
from pathlib import Path

import cv2

from orbicut.i18n import tr
from orbicut.project.model import Project


def probe(path: str | Path) -> tuple[float, float]:
    if not Path(path).is_file():
        raise ValueError(tr("The video cannot be read: there is no such local file"))
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        width, height = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if not cap.isOpened() or not all(
            math.isfinite(v) and v > 0 for v in (fps, count, width, height)
        ):
            raise ValueError(tr("The video cannot be read"))
        if abs(width / height - 2) > 0.1:
            raise ValueError(tr("Only stitched 2:1 equirectangular videos are supported"))
        return count / fps, fps
    finally:
        cap.release()


def check_source(project: Project) -> None:
    """Reject a missing source or one whose length or frame rate contradicts the project."""
    duration, fps = probe(project.source)
    if abs(fps - project.fps) > 0.01 or abs(duration - project.duration) > 1 / project.fps:
        raise ValueError(
            tr(
                "The video does not match the project: {duration:.2f} s at {fps:.2f} fps "
                "instead of {expected_duration:.2f} s at {expected_fps:.2f} fps",
                duration=duration,
                fps=fps,
                expected_duration=project.duration,
                expected_fps=project.fps,
            )
        )
