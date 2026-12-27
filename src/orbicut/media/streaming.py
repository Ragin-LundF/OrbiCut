"""Continuous decoding for the preview; seeking per frame is far too slow for long GOPs."""

import subprocess
from queue import Full, Queue
from threading import Event

import numpy as np

from orbicut.i18n import tr
from orbicut.media.ffmpeg import check_cancelled, ffmpeg

# Half of 8K: sharp enough for a moving preview and well above real time to decode.
MAX_WIDTH = 3840
# Sound for the preview: 16-bit samples, two channels.
SOUND_RATE = 48000
SOUND_BYTES = SOUND_RATE * 4


def _put(queue: Queue, item: object, cancel: Event) -> None:
    while True:
        check_cancelled(cancel)
        try:
            return queue.put(item, timeout=0.05)
        except Full:
            continue


def stream(
    source: str, first: int, fps: float, size: tuple[int, int], frames: Queue, cancel: Event
) -> None:
    """Put every frame from number ``first`` on into ``frames``, then None at the end."""
    width = min(MAX_WIDTH, size[0]) // 2 * 2
    height = round(width * size[1] / size[0]) // 2 * 2

    # Half a frame early, so that rounding cannot skip the requested frame.
    args = ["-ss", str(max(0, (first - 0.5) / fps)), "-hwaccel", "auto", "-i", source]
    args += ["-map", "0:v:0", "-vf", f"scale={width}:{height}:flags=fast_bilinear"]
    args += ["-fps_mode", "passthrough", "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
    length = width * height * 3
    with ffmpeg(args, cancel, read=True) as process:
        while len(data := process.stdout.read(length)) == length:
            _put(frames, np.frombuffer(data, np.uint8).reshape(height, width, 3), cancel)
    _put(frames, None, cancel)


def has_sound(source: str) -> bool:
    query = ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries"]
    query += ["stream=index", "-of", "csv=p=0", source]
    result = subprocess.run(query, capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or tr("The audio track cannot be read"))
    return bool(result.stdout.strip())


def sound_args(source: str, start: float) -> list[str]:
    args = ["-ss", str(start), "-i", source, "-map", "0:a:0"]
    # Fill gaps, also one before the first sample, so that bytes always equal time.
    args += ["-af", "aresample=async=1:first_pts=0", "-ac", "2", "-ar", str(SOUND_RATE)]
    return [*args, "-f", "s16le", "pipe:1"]


def stream_sound(source: str, start: float, sounds: Queue, cancel: Event) -> None:
    """Put the first audio track from ``start`` on in 0.1 s pieces, then None at the end."""
    if has_sound(source):
        with ffmpeg(sound_args(source, start), cancel, read=True) as process:
            while data := process.stdout.read(SOUND_BYTES // 10):
                _put(sounds, data, cancel)
    _put(sounds, None, cancel)
