"""Find out how full the street in front of the camera is.

Movement alone cannot tell an empty street from performers who stand still. They do hide the
street, though, which is known from pictures of the minutes before and after.
"""

import cv2
import numpy as np

from orbicut.analysis.motion import SKYLINE, TOP

WIDTH, HEIGHT = 480, 32
# Rows from -2 to -26 degrees of an aligned band: the ground near the camera, not far away.
NEAR = slice(TOP + 16 - SKYLINE.start, TOP + 80 - SKYLINE.start)
# Seconds compared at once, looked at before and after them, and between background pictures.
BLOCK, AROUND, DISTANCE = 60, 240, 5
# Share of the brightness that counts as a difference, so that dusk does not empty the street.
CONTRAST, LEAST_CONTRAST = 0.2, 4


def ground(band: np.ndarray) -> np.ndarray:
    """Small picture of the ground; small enough to keep one per second for hours."""
    return cv2.resize(band[NEAR], (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)


def fullness(pictures: np.ndarray, interval: float) -> np.ndarray:
    """Share of the street that is hidden, per picture."""
    block, around, distance = (max(1, round(v / interval)) for v in (BLOCK, AROUND, DISTANCE))
    kernel = np.ones((3, 3), np.uint8)
    hidden = []
    for start in range(0, len(pictures), block):
        nearby = pictures[max(0, start - around) : start + block + around : distance]
        background = np.median(nearby, axis=0).astype(np.uint8)
        contrast = max(LEAST_CONTRAST, CONTRAST * float(np.median(background)))
        low = cv2.erode(background, kernel).astype(np.int16) - contrast
        high = cv2.dilate(background, kernel).astype(np.int16) + contrast
        part = pictures[start : start + block]
        hidden.append(((part < low) | (part > high)).mean(axis=1))
    hidden = np.concatenate(hidden)
    # Onlookers stand in the same directions all the time; there the street is never free.
    often = np.quantile(hidden, 0.1, axis=0)
    return hidden[:, often <= np.median(often)].mean(axis=1)
