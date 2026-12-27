"""Geometry between the equirectangular panorama and flat pictures."""

import math
from functools import lru_cache

import cv2
import numpy as np


@lru_cache(maxsize=8)
def _rays(
    scale: float, lens: float, pitch: float, width: int, height: int
) -> tuple[np.ndarray, np.ndarray]:
    """Panorama position (in turns, 0 is the center) per output pixel for a camera at yaw 0."""
    # Pixel centers, camera looks along +Z; positive pitch looks up.
    x = (2 * (np.arange(width, dtype="float32") + 0.5) / width - 1) * scale
    y = (2 * (np.arange(height, dtype="float32") + 0.5) / height - 1) * scale * height / width
    xx, yy = np.meshgrid(x, y)
    # Rays start ``lens`` behind the center of the unit sphere: 0 is rectilinear, 1 stereographic.
    depth = lens + 1
    square = xx * xx + yy * yy + depth * depth
    reach = (lens * depth + np.sqrt((lens * depth) ** 2 - square * (lens**2 - 1))) / square
    xx, yy, zz = xx * reach, yy * reach, depth * reach - lens
    tilt = math.radians(pitch)
    down = yy * math.cos(tilt) - zz * math.sin(tilt)
    forward = zz * math.cos(tilt) + yy * math.sin(tilt)
    longitude = np.arctan2(xx, forward) / (2 * math.pi)
    latitude = np.arctan2(down, np.hypot(xx, forward)) / math.pi
    return longitude.astype("float32"), latitude.astype("float32")


def viewing_angle(pitch: float, scale: float, lens: float, x: float, y: float) -> float:
    """Degrees right of the camera direction at a position in a 16:9 picture, 0 to 1."""
    longitude = _rays(scale, lens, pitch, 640, 360)[0]
    return 360 * float(longitude[min(359, int(y * 360)), min(639, int(x * 640))])


def project_view(
    frame: np.ndarray,
    yaw: float,
    pitch: float,
    scale: float,
    lens: float,
    width: int,
    height: int,
) -> np.ndarray:
    # Positive yaw looks right. Within a shot only yaw changes, so the rest is cached.
    longitude, latitude = _rays(scale, lens, pitch, width, height)
    map_x = ((longitude + np.float32(yaw / 360 % 1 + 0.5)) % 1) * frame.shape[1]
    map_y = np.clip((latitude + 0.5) * frame.shape[0], 0, frame.shape[0] - 1)
    return cv2.remap(frame, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)


def perspective(
    frame: np.ndarray,
    yaw: float = 0.0,
    fov: float = 90.0,
    width: int = 640,
    height: int = 360,
    pitch: float = 0.0,
) -> np.ndarray:
    scale = math.tan(math.radians(fov / 2))
    return project_view(frame, yaw, pitch, scale, 0.0, width, height)
