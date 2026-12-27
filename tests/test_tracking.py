import subprocess
from threading import Event

import cv2
import numpy as np
import pytest

from orbicut.analysis.tracking import follow
from orbicut.media.ffmpeg import JobCancelled

SIZE, FPS, SECONDS, SPEED = (1440, 720), 12, 4, 15


@pytest.fixture(scope="module")
def walker(tmp_path_factory):
    """A textured figure crossing the panorama seam at 15 degrees/s before a still wall."""
    source = tmp_path_factory.mktemp("walker") / "walker.mp4"
    random = np.random.default_rng(1)
    wall = cv2.resize(random.integers(90, 130, (90, 180, 3), np.uint8), SIZE)
    figure = cv2.resize(random.integers(0, 255, (30, 14, 3), np.uint8), (112, 240))
    size = f"{SIZE[0]}x{SIZE[1]}"
    args = ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", size, "-r", str(FPS), "-i", "pipe:0"]
    frames = []
    for number in range(FPS * SECONDS):
        left = round((160 + SPEED * number / FPS + 180) / 360 * SIZE[0]) - 56
        frame = wall.copy()
        frame[290:530, np.arange(left, left + 112) % SIZE[0]] = figure
        frames.append(frame.tobytes())
    subprocess.run(
        ["ffmpeg", "-v", "error", *args, "-pix_fmt", "yuv420p", str(source)],
        input=b"".join(frames),
        check=True,
    )
    return str(source)


def test_camera_follows_a_figure_across_the_seam(walker):
    seen = []
    watch = lambda time, view, points: seen.append((time, len(points)))  # noqa: E731
    keys = follow(walker, FPS, SIZE, 0, 3.5, 160, watch=watch)
    assert len(seen) == 42 and seen[-1][0] == 3.5 and all(points for _, points in seen)
    assert (keys[0].time, keys[-1].time) == (0, 3.5)
    for key in keys:
        assert abs(key.yaw - (160 + SPEED * key.time)) < 4


def test_following_can_be_cancelled(walker):
    cancel = Event()
    cancel.set()
    with pytest.raises(JobCancelled):
        follow(walker, FPS, SIZE, 0, 3, 160, cancel=cancel)
