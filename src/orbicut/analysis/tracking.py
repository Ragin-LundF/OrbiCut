"""Keep the camera on a group the user pointed at, by following its texture."""

import math
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue
from threading import Event

import cv2
import numpy as np

from orbicut.camera.projection import perspective
from orbicut.i18n import tr
from orbicut.media.ffmpeg import check_cancelled
from orbicut.media.streaming import stream
from orbicut.project.model import Keyframe

WIDTH, HEIGHT, FOV, PITCH = 960, 540, 75, -12
# Only the middle of the picture counts, so that street and spectators do not hold the camera.
MIDDLE = np.zeros((HEIGHT, WIDTH), np.uint8)
TOP, BOTTOM, LEFT, RIGHT = 150, 400, 370, 590
MIDDLE[TOP:BOTTOM, LEFT:RIGHT] = 255
FOCAL = WIDTH / 2 / math.tan(math.radians(FOV / 2))
RATE = 12  # measurements per second
SMOOTH_SECONDS = 0.5


def _shift(before: np.ndarray, after: np.ndarray) -> tuple[float, np.ndarray]:
    """Pixels by which most texture in the middle moved to the right, and where it is now."""
    points = cv2.goodFeaturesToTrack(before, 150, 0.01, 6, mask=MIDDLE)
    lost = 0.0, np.empty((0, 2))
    if points is None:
        return lost
    moved, found, _ = cv2.calcOpticalFlowPyrLK(before, after, points, None)
    back, returned, _ = cv2.calcOpticalFlowPyrLK(after, before, moved, None)
    # Points that do not find their way back were covered or confused.
    good = (found & returned)[:, 0].astype(bool) & (np.abs(back - points).max(axis=(1, 2)) < 1)
    if good.sum() < 8:
        return lost
    shift = float(np.median((moved - points)[good, 0, 0]))
    return shift, moved[good, 0] - (shift, 0)


def follow(
    source: str,
    fps: float,
    size: tuple[int, int],
    start: float,
    end: float,
    yaw: float,
    progress: Callable[[int], None] = lambda value: None,
    cancel: Event | None = None,
    watch: Callable[[float, np.ndarray, np.ndarray], None] = lambda time, view, points: None,
) -> list[Keyframe]:
    """Smooth camera path from ``start`` to ``end`` that keeps what is at ``yaw`` centered.

    ``watch`` gets every measured time and picture with the points found, none if it lost them.
    """
    cancel, stop, frames = cancel or Event(), Event(), Queue(8)
    first, step = round(start * fps), max(1, round(fps / RATE))
    count = max(1, math.floor((end - start) * fps))

    def picture(frame: np.ndarray) -> np.ndarray:
        return perspective(frame, yaw, FOV, WIDTH, HEIGHT, PITCH)

    yaws, before, number = [], None, 0
    with ThreadPoolExecutor(1) as pool:
        decoder = pool.submit(stream, source, first, fps, size, frames, stop)
        try:
            while number <= count:
                check_cancelled(cancel)
                try:
                    frame = frames.get(timeout=0.05)
                except Empty:
                    if decoder.done() and frames.empty():
                        decoder.result()  # raises what went wrong
                    continue
                if frame is None:
                    break
                if number % step == 0:
                    if before is not None:
                        gray = cv2.cvtColor(picture(frame), cv2.COLOR_BGR2GRAY)
                        shift, points = _shift(before, gray)
                        yaw += math.degrees(shift / FOCAL)
                    view = picture(frame)
                    if before is not None:
                        watch(start + number / fps, view, points)
                    before = cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
                    yaws.append(yaw)
                    progress(100 * number // count)
                number += 1
        finally:
            stop.set()
    if not yaws:
        raise ValueError(tr("No picture can be read at this position"))
    times = np.arange(len(yaws)) * step / fps
    # A weighted line through the neighborhood smooths without lagging at either end.
    keys = []
    for time in np.append(np.arange(0, end - start - 0.1, 0.25), end - start):
        weight = np.exp(-(((times - time) / SMOOTH_SECONDS) ** 2) / 2) + 1e-9
        degree = min(1, len(yaws) - 1)
        value = np.polyval(np.polyfit(times - time, yaws, degree, w=np.sqrt(weight)), 0)
        keys.append(Keyframe(start + float(time), float(value)))
    return keys
