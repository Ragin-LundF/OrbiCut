"""CPU local inference and equirectangular camera geometry. No network access."""

import math

import cv2
import numpy as np

from faschingcut.domain import angle_delta


def perspective(
    frame: np.ndarray,
    yaw: float = 0.0,
    fov: float = 90.0,
    width: int = 640,
    height: int = 360,
) -> np.ndarray:
    # Pixel centers, camera looks along +Z; positive yaw looks right.
    x = (2 * (np.arange(width) + 0.5) / width - 1) * math.tan(math.radians(fov / 2))
    y = (
        (2 * (np.arange(height) + 0.5) / height - 1)
        * math.tan(math.radians(fov / 2))
        * height
        / width
    )
    xx, yy = np.meshgrid(x, y)
    theta = np.arctan2(xx, 1) + math.radians(yaw)
    phi = np.arctan2(yy, np.sqrt(xx * xx + 1))
    map_x = ((theta / (2 * math.pi) + 0.5) % 1) * frame.shape[1]
    map_y = np.clip((phi / math.pi + 0.5) * frame.shape[0], 0, frame.shape[0] - 1)
    return cv2.remap(
        frame,
        map_x.astype("float32"),
        map_y.astype("float32"),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_WRAP,
    )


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
