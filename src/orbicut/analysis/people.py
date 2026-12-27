"""Local person detection (HOG), the measured baseline of ``orbicut evaluate``."""

import math
from typing import Protocol

import cv2
import numpy as np

from orbicut.camera.projection import perspective
from orbicut.project.model import angle_delta


class Detector(Protocol):
    def detect(self, frame: np.ndarray) -> list[float]: ...


def group_angles(angles: list[float], gap: float) -> list[list[float]]:
    """Connected components on a circle, including the panorama seam."""
    groups = []
    for angle in angles:
        touching = [g for g in groups if any(abs(angle_delta(angle, a)) <= gap for a in g)]
        merged = [angle]
        for group in touching:
            merged.extend(group)
            groups.remove(group)
        groups.append(merged)
    return groups


def mean_angle(angles: list[float]) -> float:
    return math.degrees(
        math.atan2(
            sum(math.sin(math.radians(a)) for a in angles),
            sum(math.cos(math.radians(a)) for a in angles),
        )
    )


class PeopleDetector:
    def __init__(self):
        self.hog = cv2.HOGDescriptor()
        self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def detect(self, frame: np.ndarray) -> list[float]:
        angles = []
        # Four overlapping rectilinear views avoid direct HOG on distorted panorama.
        for yaw in (-180, -90, 0, 90):
            view = perspective(frame, yaw, 100, 640, 480)
            boxes, _ = self.hog.detectMultiScale(view, winStride=(8, 8), padding=(8, 8), scale=1.08)
            for x, _y, w, _h in boxes:
                offset = math.degrees(
                    math.atan((2 * (x + w / 2) / 640 - 1) * math.tan(math.radians(50)))
                )
                angle = (yaw + offset + 180) % 360 - 180
                if all(abs(angle_delta(angle, a)) > 5 for a in angles):
                    angles.append(angle)
        return angles
