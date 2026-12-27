"""Measure group proposals and camera visibility against manual annotations.

Format and metric definitions: docs/ANNOTATION.md. Results describe only the annotated interval.
"""

import json
import math
from dataclasses import asdict, dataclass
from itertools import pairwise
from pathlib import Path

import cv2

from orbicut.analysis.people import Detector, group_angles, mean_angle
from orbicut.i18n import tr
from orbicut.project.model import Project, Rules, angle_delta
from orbicut.project.storage import build_from_json

KINDS = ("costume", "float", "music", "other")
SPLITS = ("tuning", "evaluation")


@dataclass
class GroupPoint:
    time: float
    yaw: float
    half_width: float


@dataclass
class AnnotatedGroup:
    id: str
    kind: str
    points: list[GroupPoint]

    def at(self, time: float) -> tuple[float, float] | None:
        """Interpolated (yaw, half width), or None while the group is absent."""
        for a, b in pairwise(self.points):
            if a.time <= time <= b.time:
                fraction = (time - a.time) / (b.time - a.time)
                yaw = a.yaw + angle_delta(b.yaw, a.yaw) * fraction
                return yaw, a.half_width + (b.half_width - a.half_width) * fraction
        return None


@dataclass
class Annotation:
    source: str
    split: str
    start: float
    end: float
    groups: list[AnnotatedGroup]
    annotation_version: int = 1

    @classmethod
    def load(cls, path: str | Path) -> "Annotation":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("annotation_version") != 1:
            raise ValueError(tr("Unknown annotation version"))
        groups = []
        for number, group in enumerate(_list(data, "groups"), 1):
            where = tr("Group {number}", number=number)
            points = [build_from_json(GroupPoint, p, where) for p in _list(group, "points")]
            groups.append(build_from_json(AnnotatedGroup, group | {"points": points}, where))
        annotation = build_from_json(cls, data | {"groups": groups}, tr("Annotation"))
        annotation.validate()
        return annotation

    def validate(self) -> None:
        numbers = [self.start, self.end]
        numbers += [v for g in self.groups for p in g.points for v in asdict(p).values()]
        if not all(math.isfinite(v) for v in numbers) or not 0 <= self.start < self.end:
            raise ValueError(tr("Annotation: invalid time range or number"))
        if self.split not in SPLITS:
            raise ValueError(tr("Annotation: split must be one of {options}", options=SPLITS))
        if len({g.id for g in self.groups}) != len(self.groups):
            raise ValueError(tr("Annotation: group IDs must be unique"))
        for group in self.groups:
            if group.kind not in KINDS:
                raise ValueError(
                    tr("{group}: kind must be one of {options}", group=group.id, options=KINDS)
                )
            times = [p.time for p in group.points]
            if len(times) < 2 or any(b <= a for a, b in pairwise(times)):
                raise ValueError(
                    tr(
                        "{group}: at least two points in ascending time order are needed",
                        group=group.id,
                    )
                )
            if times[0] < self.start or times[-1] > self.end:
                raise ValueError(tr("{group}: points lie outside the time range", group=group.id))
            if not all(0 < p.half_width <= 180 for p in group.points):
                raise ValueError(tr("{group}: half_width must be in (0, 180]", group=group.id))

    def present(self, time: float) -> list[tuple[float, float]]:
        return [state for g in self.groups if (state := g.at(time))]

    def times(self, step: float) -> list[float]:
        return [self.start + n * step for n in range(math.ceil((self.end - self.start) / step))]


def _list(data: object, name: str) -> list:
    if not isinstance(data, dict) or not isinstance(data.get(name), list):
        raise ValueError(
            tr(
                '{where}: field "{name}" is missing or not a list',
                where=tr("Annotation"),
                name=name,
            )
        )
    return data[name]


def match_count(proposed: list[float], truth: list[tuple[float, float]]) -> int:
    """One-to-one matches, closest pairs first; a match lies within the group's half width."""
    pairs = sorted(
        (abs(angle_delta(yaw, center)), p, t)
        for p, yaw in enumerate(proposed)
        for t, (center, half_width) in enumerate(truth)
        if abs(angle_delta(yaw, center)) <= half_width
    )
    used_proposals, used_truth = set(), set()
    for _, p, t in pairs:
        if p not in used_proposals and t not in used_truth:
            used_proposals.add(p)
            used_truth.add(t)
    return len(used_truth)


def evaluate_groups(annotation: Annotation, source: str, detector: Detector, rules: Rules) -> dict:
    """Per-frame precision, recall and F1 of angular group proposals."""
    matched = proposed = expected = 0
    cap = cv2.VideoCapture(source)
    try:
        times = annotation.times(rules.sample_seconds)
        for time in times:
            cap.set(cv2.CAP_PROP_POS_MSEC, time * 1000)
            ok, frame = cap.read()
            if not ok:
                raise ValueError(tr("The frame at {time:.2f} s cannot be read", time=time))
            groups = group_angles(detector.detect(frame), rules.group_gap_degrees)
            truth = annotation.present(time)
            matched += match_count([mean_angle(g) for g in groups], truth)
            proposed += len(groups)
            expected += len(truth)
    finally:
        cap.release()
    return {
        "frames": len(times),
        "matched": matched,
        "proposed": proposed,
        "expected": expected,
        "precision": _ratio(matched, proposed),
        "recall": _ratio(matched, expected),
        "f1": _ratio(2 * matched, proposed + expected),
    }


def evaluate_camera(annotation: Annotation, project: Project, step: float = 0.1) -> dict:
    """Share of exported time with a group present in which any group center is in view."""
    relevant = visible = 0
    for time in annotation.times(step):
        clip = next((c for c in project.clips if c.enabled and c.start <= time < c.end), None)
        truth = annotation.present(time)
        # Planets and overviews show nearly every direction and would only flatter the result.
        if clip and truth and clip.view == "normal":
            relevant += 1
            yaw = clip.yaw_at(time)
            tangent = math.tan(math.radians(project.rules.fov / 2)) / clip.zoom
            half = math.degrees(math.atan(tangent))
            visible += any(abs(angle_delta(c, yaw)) <= half for c, _ in truth)
    return {"relevant_samples": relevant, "any_group_visible": _ratio(visible, relevant)}


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def evaluate(project: Project, annotation: Annotation, detector: Detector) -> dict:
    if Path(project.source).name != annotation.source:
        raise ValueError(tr("The annotation belongs to a different source video"))
    if annotation.end > project.duration:
        raise ValueError(tr("The annotation extends beyond the end of the video"))
    return {
        "source": annotation.source,
        "interval": [annotation.start, annotation.end],
        "split": annotation.split,
        "detector": type(detector).__name__,
        "opencv": cv2.__version__,
        "rules": asdict(project.rules),
        "groups": evaluate_groups(annotation, project.source, detector, project.rules),
        "camera": evaluate_camera(annotation, project),
    }
