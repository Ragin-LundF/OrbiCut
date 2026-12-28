"""Find out where groups come from, so that the planner can show faces instead of backs.

Past a standing camera everyone walks the same way: towards it, by, and away again. The street
is therefore one range of directions with movement to the same side; its first half shows people
from the front. Onlookers move to both sides and do not count.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import cv2
import numpy as np

from orbicut.analysis.motion import BINS, BOTTOM, HEIGHT, SKYLINE, TOP
from orbicut.media.ffmpeg import ffmpeg

WIDTH, SCALE = 1440, 1.5  # finer than the movement analysis; SCALE is the ratio of the heights
DIRECTIONS = 72
DEGREES = 360 / DIRECTIONS
PAIRS_PER_SECOND = 8  # one over the time between the two pictures of a sample
MOST_SAMPLES, FEWEST_SAMPLES, SAMPLE_DISTANCE = 90, 8, 5
# Degrees per second below which movement is noise, and the share of moving pixels that counts.
WALKING, ACTIVE = 3.0, 0.08
# How much more often people go one way than the other, and how wide the street may look.
ONE_WAY, NARROWEST, WIDEST = 0.2, 60, 240
# Weight of people seen from behind and of everything beside the street, such as the pavement behind
# the camera. More than this made the camera leave the arriving street of a real parade too often.
ELSEWHERE = 0.1


def _pair(source: str, time: float, cancel: Event) -> np.ndarray | None:
    """Signed speed and share of moving pixels per direction at one moment."""
    height = round(HEIGHT * SCALE)
    args = ["-ss", str(time), "-hwaccel", "auto", "-i", source, "-map", "0:v:0"]
    args += ["-vf", f"fps={PAIRS_PER_SECOND},scale={WIDTH}:{height}:flags=area,format=gray"]
    args += ["-frames:v", "2", "-f", "rawvideo", "pipe:1"]
    size = 2 * WIDTH * height
    with ffmpeg(args, cancel, read=True) as process:
        data = process.stdout.read(size)
    if len(data) < size:
        return None  # behind the last picture
    top, bottom = round(SKYLINE.start * SCALE), round(BOTTOM * SCALE)
    pictures = np.frombuffer(data, np.uint8).reshape(2, height, WIDTH)[:, top:bottom]
    # Let the picture go on beyond the seam.
    first, second = (np.hstack([p[:, -80:], p, p[:, :80]]) for p in pictures)
    flow = cv2.calcOpticalFlowFarneback(first, second, None, 0.5, 4, 21, 3, 7, 1.5, 0)[:, 80:-80, 0]
    horizon = round(TOP * SCALE) - top
    # The buildings show how much of the movement is the camera's own.
    speed = (flow[horizon:] - np.median(flow[:horizon])) * 360 / WIDTH * PAIRS_PER_SECOND
    moving = np.abs(speed) > WALKING / 2
    shape = (-1, DIRECTIONS, WIDTH // DIRECTIONS)
    speed, moving = (speed * moving).reshape(shape), moving.reshape(shape)
    count = moving.sum(axis=(0, 2))
    return np.stack([speed.sum(axis=(0, 2)) / np.maximum(count, 1), moving.mean(axis=(0, 2))])


def front_weight(speed: np.ndarray, moving: np.ndarray) -> np.ndarray | None:
    """Weight per direction for samples x DIRECTIONS; None if there is no common way."""
    active = moving > ACTIVE
    count = active.sum(axis=0)
    lean = ((speed > WALKING) & active).sum(axis=0) - ((speed < -WALKING) & active).sum(axis=0)
    lean = np.where(count >= max(4, len(speed) / 10), lean / np.maximum(count, 1), 0)
    lean = np.convolve(np.pad(lean, 2, "wrap"), np.full(5, 0.2), "valid")

    def street(way: int) -> tuple[int, int]:
        """Length and first direction of the widest range in which people go this way."""
        best, run = (0, 0), 0
        for n in range(2 * DIRECTIONS):  # twice around, because it may lie across the seam
            run = min(run + 1, DIRECTIONS) if way * lean[n % DIRECTIONS] > ONE_WAY else 0
            best = max(best, (run, (n - run + 1) % DIRECTIONS))
        return best

    (right, right_start), (left, left_start) = street(1), street(-1)
    way, length, start = (1, right, right_start) if right >= left else (-1, left, left_start)
    other = min(right, left)
    if not NARROWEST <= length * DEGREES <= WIDEST or other > length / 2:
        return None
    middle = (start + length / 2) * DEGREES - 180
    directions = (np.arange(BINS) + 0.5) * 360 / BINS - 180
    # Degrees behind the middle of the street, in walking direction.
    behind = way * ((directions - middle + 180) % 360 - 180)
    begin = -length * DEGREES / 2 - 15
    # People turn their backs already while they pass, so it ends soon after the middle.
    return np.interp(behind, [begin - 15, begin, -30, 10], [ELSEWHERE, 1, 1, ELSEWHERE])


def find_front(
    source: str,
    duration: float,
    heading: np.ndarray,
    interval: float,
    progress: Callable[[float], None],
    cancel: Event,
) -> np.ndarray | None:
    """Compare pairs of pictures from the whole film; None if no common way can be seen."""
    count = min(MOST_SAMPLES, int(duration / SAMPLE_DISTANCE))
    if count < FEWEST_SAMPLES:
        return None
    times = (np.arange(count) + 0.5) * duration / count
    samples = []
    with ThreadPoolExecutor(4) as readers:
        pairs = readers.map(lambda time: _pair(source, float(time), cancel), times)
        for number, (time, pair) in enumerate(zip(times, pairs, strict=True), 1):
            if pair is not None:
                turned = heading[min(round(time / interval), len(heading) - 1)]
                samples.append(np.roll(pair, -round(turned / DEGREES), axis=1))
            progress(number / count)
    if len(samples) < FEWEST_SAMPLES:
        return None
    speed, moving = np.stack(samples, axis=1)
    return front_weight(speed, moving)
