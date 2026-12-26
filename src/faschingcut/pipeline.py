import math
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

from faschingcut.domain import Clip, Keyframe, Project, Rules, angle_delta
from faschingcut.vision import PeopleDetector, group_angles, mean_angle


class Detector(Protocol):
    def detect(self, frame: np.ndarray) -> list[float]: ...


def probe(path: str | Path) -> tuple[float, float]:
    if not Path(path).is_file():
        raise ValueError("Video kann nicht gelesen werden: lokale Datei fehlt")
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        width, height = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if not cap.isOpened() or not all(
            math.isfinite(v) and v > 0 for v in (fps, count, width, height)
        ):
            raise ValueError("Video kann nicht gelesen werden")
        if abs(width / height - 2) > 0.1:
            raise ValueError("Prototyp erwartet ein gestitchtes 2:1-Equirectangular-Video")
        return count / fps, fps
    finally:
        cap.release()


def plan(samples: list[tuple[float, float, bool]], duration: float, rules: Rules) -> list[Clip]:
    """Bounded segments; retain unrecognized scenes for manual review."""
    rules.validate()
    clips = []
    start = 0.0
    while start < duration - 1e-6:
        end = min(start + rules.max_clip_seconds, duration)
        if 0 < duration - end < rules.min_clip_seconds:
            # Balance the last two clips when possible without exceeding maximum.
            remaining = duration - start
            if remaining <= 2 * rules.max_clip_seconds:
                end = start + remaining / 2
        keys = [Keyframe(t, yaw) for t, yaw, _ in samples if start <= t < end]
        if not keys or keys[0].time > start:
            previous = next((y for t, y, _ in reversed(samples) if t <= start), 0.0)
            keys.insert(0, Keyframe(start, previous))
        recognized = any(found for t, _, found in samples if start <= t < end)
        clips.append(Clip(start, end, "Gruppenvorschlag" if recognized else "Manuell prüfen", keys))
        start = end
    return clips


def analyze(
    source: str | Path,
    rules: Rules | None = None,
    detector: Detector | None = None,
    progress: Callable[[int], None] = lambda value: None,
) -> Project:
    rules = rules or Rules()
    rules.validate()
    source = str(Path(source).resolve())
    duration, fps = probe(source)
    detector = detector or PeopleDetector()
    cap = cv2.VideoCapture(source)
    samples, yaw = [], 0.0
    try:
        for index in range(math.ceil(duration / rules.sample_seconds)):
            time = index * rules.sample_seconds
            cap.set(cv2.CAP_PROP_POS_MSEC, time * 1000)
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"Frame bei {time:.2f}s nicht lesbar")
            groups = group_angles(detector.detect(frame), rules.group_gap_degrees)
            if groups:
                # Prefer larger groups, then continuity. This is not semantic identity tracking.
                group = max(groups, key=lambda g: (len(g), -abs(angle_delta(mean_angle(g), yaw))))
                yaw += rules.smoothing * angle_delta(mean_angle(group), yaw)
            samples.append((time, yaw, bool(groups)))
            progress(round(100 * min(time + rules.sample_seconds, duration) / duration))
    finally:
        cap.release()
    return Project(source, duration, fps, rules, plan(samples, duration, rules))
