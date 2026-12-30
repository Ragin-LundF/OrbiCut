"""Find moving parade groups in a roughly stationary panorama.

Person detectors mostly find spectators and miss costumes. A parade differs from its
surroundings by moving, so everything that differs from the standing background counts.
"""

import json
import math
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Event

import cv2
import numpy as np

from orbicut.i18n import tr
from orbicut.media.ffmpeg import ffmpeg

WIDTH, HEIGHT = 960, 480
BINS = 192
# Rows from +4 to -26 degrees: people on the street, without the operator's own group below.
TOP, BOTTOM = round(HEIGHT * 86 / 180), round(HEIGHT * 116 / 180)
# Buildings above the horizon show how the panorama itself turns.
SKYLINE = slice(HEIGHT // 5, TOP)
BACKGROUND_SAMPLES = 60
MAX_TURN_DEGREES = 12
# How much better the skyline must fit farther away to believe that another recording begins. Four
# joins in real films gave 4.2 to 11.5; people in front of a camera that is moved gave up to 3.2.
CLEARLY_BETTER = 3.7


@dataclass
class Motion:
    """Samples at a fixed interval; directions are fixed in the scene, not in the panorama."""

    interval: float
    heading: np.ndarray  # degrees; panorama yaw = fixed direction + heading
    activity: np.ndarray  # samples x BINS, share of moving pixels per fixed direction
    front: np.ndarray | None = None  # weight per fixed direction, less where backs are seen
    ground: np.ndarray | None = None  # small pictures of the street, one per sample
    near: np.ndarray | None = None  # the same of the ground right beside the camera
    joins: Sequence[tuple[float, int]] = ()  # exact time of a join and the first sample behind it


def keyframe_interval(source: str) -> float:
    """Largest gap between keyframes in the first 30 seconds."""
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", "%+30"]
    command += ["-show_entries", "packet=pts_time,flags", "-of", "json", source]
    result = subprocess.run(command, capture_output=True, check=True, stdin=subprocess.DEVNULL)
    packets = json.loads(result.stdout)["packets"]
    times = [float(p["pts_time"]) for p in packets if "pts_time" in p]
    keys = [float(p["pts_time"]) for p in packets if "K" in p["flags"] and "pts_time" in p]
    return float(np.diff([*keys, max(times)]).max()) if keys else math.inf


def salience(activity: np.ndarray, interval: float) -> np.ndarray:
    """Remove what moves everywhere at once or nearly all the time, such as nearby onlookers."""
    local = np.maximum(activity - np.quantile(activity, 0.2, axis=1, keepdims=True), 0)
    if len(local) * interval < 120:
        return local  # Too short to tell a lasting disturbance from a long group.
    result = local.copy()
    block = round(150 / interval)
    for start in range(0, len(local), block):
        nearby = local[max(0, start - block) : start + 2 * block]
        result[start : start + block] -= np.quantile(nearby, 0.3, axis=0)
    return np.maximum(result, 0)


def turn(reference: np.ndarray, current: np.ndarray) -> float:
    """Horizontal rotation in degrees between two skyline edge images."""
    spectrum = np.fft.rfft(current, axis=1) * np.conj(np.fft.rfft(reference, axis=1))
    score = np.fft.irfft(spectrum.sum(axis=0), n=WIDTH)
    reach = round(MAX_TURN_DEGREES * WIDTH / 360)
    shifts = np.arange(-reach, reach + 1)
    best = int(shifts[np.argmax(score[shifts])])
    anywhere = int(np.argmax(score))
    if score[anywhere] > CLEARLY_BETTER * max(score[best], 0):
        best = (anywhere + WIDTH // 2) % WIDTH - WIDTH // 2
    left, middle, right = score[best - 1], score[best], score[(best + 1) % WIDTH]
    curve = left - 2 * middle + right
    offset = 0.5 * (left - right) / curve if curve < 0 else 0.0
    return (best + float(np.clip(offset, -0.5, 0.5))) * 360 / WIDTH


def find_joins(
    source: str, heading: np.ndarray, interval: float, fps: float, cancel: Event
) -> list[tuple[float, int]]:
    """Where the panorama jumps because the file consists of several recordings."""
    joins = []
    for sample in (np.flatnonzero(np.abs(np.diff(heading)) > MAX_TURN_DEGREES + 1) + 1).tolist():
        # The sample may show the last keyframe before its time.
        start, seconds = max(0.0, (sample - 1) * interval - 2), interval + 4
        args = ["-ss", str(start), "-t", str(seconds), "-i", source, "-map", "0:v:0"]
        args += ["-vf", "scale=96:48:flags=area,format=gray", "-f", "rawvideo", "pipe:1"]
        with ffmpeg(args, cancel, read=True) as process:
            data = process.stdout.read()
        pictures = np.frombuffer(data, np.uint8).reshape(-1, 48 * 96).astype(np.float32)
        if len(pictures) > 1:
            change = np.abs(np.diff(pictures, axis=0)).mean(axis=1)
            joins.append((start + (int(np.argmax(change)) + 1) / fps, sample))
    return joins


def activity_of(frames: np.ndarray, background: np.ndarray) -> np.ndarray:
    """Activity per direction for aligned bands from SKYLINE.start to BOTTOM."""
    # The local range tolerates small alignment errors along edges.
    kernel = np.ones((3, 5), np.uint8)
    low = cv2.erode(background, kernel).astype(np.int16) - 14
    high = cv2.dilate(background, kernel).astype(np.int16) + 14
    moving = ((frames < low) | (frames > high)).astype(np.float32)
    street = moving[:, TOP - SKYLINE.start :]
    # Nearby walls shift with every sway of the camera, but also above the horizon.
    sway = moving[:, : TOP - SKYLINE.start].mean(axis=1)
    shape = (len(frames), BINS, WIDTH // BINS)
    amount, sway = (v.reshape(shape).mean(axis=2) for v in (street.mean(axis=1), sway))
    return np.maximum(amount - 2 * (sway + 2 * sway.mean(axis=0)), 0)


def measure(
    source: str,
    count: int,
    interval: float,
    progress: Callable[[float], None],
    cancel: Event,
    shrink: Callable[[np.ndarray], np.ndarray] | None = None,
    frames_dir: Path | None = None,
    shrink_near: Callable[[np.ndarray], np.ndarray] | None = None,
) -> Motion:
    """Analyze ``count`` samples while holding only one background window in memory.

    ``shrink`` makes a small picture of each aligned band, to be kept as ``ground``.
    ``shrink_near`` does the same with the whole aligned panorama, to be kept as ``near``.
    ``frames_dir`` receives one small colour panorama per sample: 000001.jpg, 000002.jpg, ...
    """
    # Reading keyframes only avoids decoding (and even reading) about 95% of 8K footage.
    keyframes = ["-discard", "nokey"] if keyframe_interval(source) <= 2.05 else []
    args = [*keyframes, "-t", str(count * interval), "-i", source, "-map", "0:v:0"]
    args += ["-vf", f"fps={1 / interval},scale={WIDTH}:{HEIGHT}:flags=area,format=gray"]
    args += ["-f", "rawvideo", "pipe:1"]
    if frames_dir:
        # A second output of the same run, so that the source is decoded only once.
        args += ["-map", "0:v:0", "-vf", f"fps={1 / interval},scale=768:384:flags=area"]
        args += ["-q:v", "5", str(frames_dir).replace("%", "%%") + "/%06d.jpg"]
    heading, window, activity, ground, near = [], [], [], [], []
    reference, frame = None, None
    with ffmpeg(args, cancel, read=True) as process:
        for index in range(count):
            data = process.stdout.read(WIDTH * HEIGHT)
            if len(data) == WIDTH * HEIGHT:
                frame = np.frombuffer(data, np.uint8).reshape(HEIGHT, WIDTH)
            elif frame is None or cancel.is_set() or count - index > max(2, 2.05 / interval + 1):
                break
            # else: the last keyframe stands for the final samples behind it.
            edges = np.diff(frame[SKYLINE].astype(np.float32), axis=1, append=frame[SKYLINE][:, :1])
            # A slowly adapting reference keeps small errors from adding up over hours.
            if reference is None:
                reference = edges
                heading.append(0.0)
            else:
                rough = round(heading[-1] * WIDTH / 360)
                aligned = np.roll(edges, -rough, axis=1)
                heading.append(rough * 360 / WIDTH + turn(reference, aligned))
            shift = -round(heading[-1] * WIDTH / 360)
            reference = 0.97 * reference + 0.03 * np.roll(edges, shift, axis=1)
            window.append(np.roll(frame[SKYLINE.start : BOTTOM], shift, axis=1))
            if shrink:
                ground.append(shrink(window[-1]))
            if shrink_near:
                near.append(shrink_near(np.roll(frame, shift, axis=1)))
            pending = len(heading) - sum(map(len, activity))
            if pending == BACKGROUND_SAMPLES or index == count - 1:
                stack = np.stack(window)
                background = np.median(stack, axis=0).astype(np.uint8)
                activity.append(activity_of(stack[-pending:], background))
            window = window[-(BACKGROUND_SAMPLES - 1) :]
            progress((index + 1) / count)
        process.stdout.read()
    if len(heading) < count:
        raise ValueError(
            tr("The video ends unexpectedly at {seconds:.0f} s", seconds=len(heading) * interval)
        )
    pictures = (np.stack(small) if small else None for small in (ground, near))
    return Motion(interval, np.array(heading), np.concatenate(activity), None, *pictures)
