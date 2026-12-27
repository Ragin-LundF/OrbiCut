"""Render dynamic camera via OpenCV; encode, join clips and add their sound via FFmpeg."""

import math
import os
import shutil
import subprocess
import tempfile
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from functools import cache
from pathlib import Path
from threading import Event
from typing import BinaryIO

import cv2
import numpy as np

from orbicut.camera.shots import render
from orbicut.i18n import tr
from orbicut.media.ffmpeg import JobCancelled, check_cancelled, ffmpeg
from orbicut.media.streaming import SOUND_RATE, has_sound, sound_args
from orbicut.project.model import Clip, Project

FADE_SAMPLES = SOUND_RATE // 200  # 5 ms against clicks where the sound jumps


# Offered output sizes by name.
SIZES = {"720p": (1280, 720), "1080p": (1920, 1080), "4k": (3840, 2160)}
FORMATS = (".mp4", ".mkv")
# FFmpeg encoder with its options, and the constant quality for small, standard and high.
CODECS = {
    "h264": (["libx264", "-preset", "fast"], (25, 20, 16)),
    "h265": (["libx265", "-preset", "fast", "-x265-params", "log-level=error"], (28, 23, 18)),
    "av1": (["libsvtav1", "-preset", "8"], (38, 30, 22)),
}
QUALITIES = ("small", "standard", "high")
# Mbit/s that look about like these qualities, up to 30 pictures per second. From samples of a
# real parade and a part of its export, which needed half as much again.
BITRATES = {
    "1080p": {"h264": (6, 12, 18), "h265": (3, 6, 11), "av1": (4, 6, 10)},
    "4k": {"h264": (20, 35, 55), "h265": (8, 14, 24), "av1": (8, 13, 20)},
}
SOUND_BITRATE = 0.192
# Pictures computed at the same time; each one holds a full source frame in memory.
PARALLEL = 4


@cache
def available_codecs() -> frozenset[str]:
    """What the installed FFmpeg can encode; builds differ."""
    command = ["ffmpeg", "-hide_banner", "-encoders"]
    listed = subprocess.run(
        command, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL
    ).stdout.split()
    return frozenset(name for name, (options, _) in CODECS.items() if options[0] in listed)


def usual_bitrate(size: str, codec: str, quality: str, fps: float) -> float:
    """Mbit/s for the pictures; more pictures per second resemble each other more."""
    return BITRATES[size][codec][QUALITIES.index(quality)] * (1.5 if fps > 30 else 1)


def _frame_at(time: float, fps: float) -> int:
    return math.floor(time * fps + 0.5)


def _copy_sound(
    source: str, fps: float, spans: list[tuple[int, int]], output: BinaryIO, cancel: Event
) -> None:
    """Write the sound of all frame ranges, to the sample as long as their pictures."""
    joined: list[list[int]] = []
    for first, last in spans:
        if joined and joined[-1][1] == first:
            joined[-1][1] = last  # continuous: the sound must not notice the clip boundary
        else:
            joined.append([first, last])
    frames = written = 0
    for first, last in joined:
        # Count from the start of the film, so that rounding never adds up.
        frames += last - first
        count, done = round(frames / fps * SOUND_RATE) - written, 0
        written += count
        stop = Event()
        try:
            with ffmpeg(sound_args(source, first / fps), stop, read=True) as process:
                while done < count:
                    check_cancelled(cancel)
                    wanted = min(SOUND_RATE, count - done)
                    data = process.stdout.read(wanted * 4)
                    # The sound may end before the picture does.
                    samples = np.frombuffer(data.ljust(wanted * 4, b"\0"), "<i2").reshape(-1, 2)
                    place = np.arange(done, done + wanted)
                    edge = np.minimum(place + 1, count - place) / FADE_SAMPLES
                    faded = samples * np.minimum(edge, 1)[:, None]
                    output.write(faded.astype("<i2").tobytes())
                    done += wanted
                if len(data) == wanted * 4:
                    stop.set()  # else FFmpeg has ended, and its exit code tells why
        except JobCancelled:
            check_cancelled(cancel)


def export(
    project: Project,
    destination: str | Path,
    width: int = 1280,
    height: int = 720,
    progress: Callable[[int], None] = lambda value: None,
    cancel: Event | None = None,
    codec: str = "h264",
    quality: str = "standard",
    bitrate: float | None = None,
) -> None:
    """Report 0-98 while rendering, 99 while finalizing and 100 only once published.

    The ending of ``destination`` chooses between MP4 and MKV. Every clip gets ``bitrate`` in
    Mbit/s on average; without it ``quality`` is held and the bitrate follows the pictures.
    """
    cancel = cancel or Event()
    project.validate()
    target = Path(destination).resolve()
    container = target.suffix.lower()
    if container not in FORMATS or codec not in CODECS or quality not in QUALITIES:
        raise ValueError(tr("The export must be an MP4 or MKV file with a known encoding"))
    if bitrate is not None and not 0 < bitrate <= 1000:
        raise ValueError(tr("The bitrate must be between 0 and 1000 Mbit/s"))
    if target == Path(project.source).resolve():
        raise ValueError(tr("The source video must not be overwritten"))
    if target.exists():
        raise ValueError(tr("The export file already exists; please choose a new file name"))
    # Snap both boundaries to the source frame grid: adjacent clips neither repeat nor skip
    # frames and the last one cannot run past the end. Clips without a frame drop out.
    spans = [
        (c, _frame_at(c.start, project.fps), _frame_at(c.end, project.fps))
        for c in project.clips
        if c.enabled
    ]
    spans = [(clip, first, last) for clip, first, last in spans if last > first]
    if not spans:
        raise ValueError(tr("No active clips"))
    if not shutil.which("ffmpeg"):
        raise RuntimeError(tr("FFmpeg was not found in the PATH"))
    if codec not in available_codecs():
        raise RuntimeError(tr("The installed FFmpeg cannot encode {codec}", codec=codec.upper()))
    options, levels = CODECS[codec]
    constant = ["-crf", str(levels[QUALITIES.index(quality)])]
    rate = ["-b:v", f"{round(bitrate * 1000)}k"] if bitrate else constant
    # Apple players accept H.265 in MP4 only under this name.
    tag = ["-tag:v", "hvc1"] if codec == "h265" and container == ".mp4" else []
    if width <= 0 or height <= 0 or width % 2 or height % 2:
        raise ValueError(tr("The export size must be positive and even"))
    if not Path(project.source).is_file():
        raise ValueError(tr("The source video is missing or not a local file"))
    total_frames, rendered, reported = sum(last - first for _, first, last in spans), 0, 0
    check_cancelled(cancel)
    progress(0)
    target.parent.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(project.source)
    if not cap.isOpened():
        cap.release()
        raise ValueError(tr("The source video is missing or cannot be read"))
    try:
        with tempfile.TemporaryDirectory(prefix="orbicut-", dir=target.parent) as temp:
            folder = Path(temp)
            for number, (clip, first, last) in enumerate(spans):
                begins = rendered  # frames of the film before this clip
                check_cancelled(cancel)
                cap.set(cv2.CAP_PROP_POS_FRAMES, first)
                args = [
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "bgr24",
                    "-s",
                    f"{width}x{height}",
                    "-r",
                    str(project.fps),
                    "-i",
                    "pipe:0",
                    "-c:v",
                    *options,
                    *rate,
                    "-pix_fmt",
                    "yuv420p",
                    str(folder / f"{number}{container}"),
                ]
                previous = spans[number - 1][0] if number else None
                if previous is None:
                    clip = replace(clip, transition="cut")  # the opening takes its place

                def picture(
                    decoded: Future,
                    index: int,
                    clip: Clip = clip,
                    previous: Clip | None = previous,
                    offset: int = begins - first,
                ) -> bytes:
                    ok, frame = decoded.result()
                    if not ok:
                        raise ValueError(tr("The video ends before the end of the clip"))
                    seconds = 1 / project.fps
                    time = index / project.fps
                    film_time = (index + offset) / project.fps
                    return render(
                        frame,
                        project.rules,
                        clip,
                        previous,
                        time,
                        width,
                        height,
                        seconds,
                        film_time,
                    ).tobytes()

                # Decode in order, compute several pictures at once, encode in order again.
                with (
                    ThreadPoolExecutor(1) as reader,
                    ThreadPoolExecutor(PARALLEL) as painters,
                    ffmpeg(args, cancel) as process,
                ):
                    pictures, upcoming = deque(), iter(range(first, last))
                    for _ in range(first, last):
                        check_cancelled(cancel)
                        while (
                            len(pictures) <= PARALLEL
                            and (index := next(upcoming, None)) is not None
                        ):
                            decoded = reader.submit(cap.read)
                            pictures.append(painters.submit(picture, decoded, index))
                        process.stdin.write(pictures.popleft().result())
                        rendered += 1
                        percent = 98 * rendered // total_frames
                        if percent > reported:
                            reported = percent
                            progress(percent)
            manifest = folder / "concat.txt"
            manifest.write_text("".join(f"file '{n}{container}'\n" for n in range(len(spans))))
            result = folder / f"result{container}"
            progress(99)
            args = ["-f", "concat", "-safe", "0", "-i", str(manifest)]
            sound = has_sound(project.source)
            if sound:
                args += ["-f", "s16le", "-ar", str(SOUND_RATE), "-ac", "2", "-i", "pipe:0"]
                args += ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac"]
                args += ["-b:a", f"{round(SOUND_BITRATE * 1000)}k"]
            args += ["-c:v", "copy", *tag]
            args += ["-movflags", "+faststart"] if container == ".mp4" else []
            args.append(str(result))
            with ffmpeg(args, cancel) as process:
                if sound:
                    ranges = [(first, last) for _, first, last in spans]
                    _copy_sound(project.source, project.fps, ranges, process.stdin, cancel)
            check_cancelled(cancel)
            # Hard link atomically refuses a destination created during rendering.
            os.link(result, target)
            progress(100)
    finally:
        cap.release()
