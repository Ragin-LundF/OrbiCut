"""Small panoramas kept from the analysis, and the thumbnails of clips made from them."""

import hashlib
import os
import re
import shutil
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from orbicut.camera.projection import project_view
from orbicut.camera.shots import Camera, shot
from orbicut.project.model import Clip, Rules

WIDTH, HEIGHT = 192, 108
MOST_ALBUMS, MOST_BYTES = 5, 500_000_000
# A finished album is named by its hash alone; one still being written has a suffix.
ALBUM = re.compile(r"[0-9a-f]{64}")
UNFINISHED = re.compile(r"[0-9a-f]{64}\.\w+")
ABANDONED_SECONDS = 86_400


@dataclass(frozen=True, eq=False)
class Album:
    """The panoramas of one analysis, one per sample; the files count from 1."""

    folder: Path
    interval: float
    count: int

    def view(self, clip: Clip, rules: Rules) -> tuple[int, Camera]:
        """Which panorama shows the middle of a clip, and the camera there."""
        middle = (clip.start + clip.end) / 2
        # The last samples can lie behind the last keyframe and then have no picture.
        return min(round(middle / self.interval) + 1, self.count), shot(clip, rules, middle)

    def thumbnail(self, number: int, camera: Camera) -> np.ndarray | None:
        """BGR picture; None if the panorama is missing or broken."""
        try:
            data = np.fromfile(self.folder / f"{number:06d}.jpg", np.uint8)
            panorama = cv2.imdecode(data, cv2.IMREAD_COLOR)
            if panorama is None:
                return None
            view = camera.yaw, camera.pitch, camera.scale, camera.lens
            return project_view(panorama, *view, WIDTH, HEIGHT)
        except (OSError, cv2.error):
            return None


class PanoramaCache:
    """Albums below one folder; whatever else lies there is never touched."""

    def __init__(self, root: Path):
        self.root = root

    def find(self, source: str, interval: float) -> Album | None:
        """The finished album of a source as it is now; this counts as using it."""
        with suppress(OSError):
            folder = self.root / _name(source, interval)
            count = sum(1 for _ in folder.glob("*.jpg"))
            if count:
                os.utime(folder)
                return Album(folder, interval, count)
        return None

    @contextmanager
    def recording(self, source: str, interval: float) -> Iterator[Path | None]:
        """Give an analysis a folder for its panoramas; an exception discards them.

        Thumbnails are optional: without a usable cache folder it is None.
        """
        folder = None
        with suppress(OSError):
            name = _name(source, interval)
            self.root.mkdir(parents=True, exist_ok=True)
            # A full disk would make FFmpeg, and with it the analysis, fail.
            if shutil.disk_usage(self.root).free > 2 * MOST_BYTES:
                folder = Path(tempfile.mkdtemp(prefix=f"{name}.", dir=self.root))
        try:
            yield folder
            if folder:
                with suppress(OSError):
                    self._publish(folder)
        finally:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)

    def _publish(self, folder: Path) -> None:
        finished = folder.with_suffix("")
        if finished.exists():
            shutil.rmtree(finished)
        folder.rename(finished)
        os.utime(finished)
        self._trim()

    def _trim(self) -> None:
        with os.scandir(self.root) as entries:
            own = [e for e in entries if e.is_dir(follow_symlinks=False)]
        used = {e.path: e.stat().st_mtime for e in own}
        abandoned = time.time() - ABANDONED_SECONDS
        for entry in own:  # left behind by a crash
            if UNFINISHED.fullmatch(entry.name) and used[entry.path] < abandoned:
                shutil.rmtree(entry.path)
        albums = [e.path for e in own if ALBUM.fullmatch(e.name)]
        total = 0
        for place, path in enumerate(sorted(albums, key=used.get, reverse=True)):
            total += sum(file.stat().st_size for file in Path(path).iterdir())
            # The newest one stays even if a very long film exceeds the limit alone.
            if place >= MOST_ALBUMS or (place and total > MOST_BYTES):
                shutil.rmtree(path)


def _name(source: str, interval: float) -> str:
    path = Path(source).resolve()
    stat = path.stat()
    key = f"{path}\n{stat.st_size}\n{stat.st_mtime_ns}\n{float(interval)}"
    return hashlib.sha256(key.encode("utf-8", "surrogateescape")).hexdigest()
