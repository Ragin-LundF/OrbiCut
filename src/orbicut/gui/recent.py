"""Recently used projects: a short list in the settings, with one small picture each."""

import hashlib
import json
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2

from orbicut.project.storage import build_from_json

KEY = "recent/projects"
MOST = 8
THUMB_WIDTH, THUMB_HEIGHT = 112, 63


@dataclass(frozen=True)
class RecentProject:
    path: str
    seconds: float  # length of the film
    opened: float  # seconds since 1970

    @property
    def name(self) -> str:
        return Path(self.path).name.removesuffix(".json").removesuffix(".orbicut")


class RecentProjects:
    """Newest first. The pictures lie beside the settings file; without settings nothing is kept."""

    def __init__(self, settings=None):
        self.settings = settings

    def shown(self) -> list[RecentProject]:
        """Those that can be opened now; the others may be on a drive that comes back."""
        # shortcut: looks at the files in the UI thread, use a worker if network drives stall it.
        return [entry for entry in self.stored() if os.path.isfile(entry.path)]

    def remember(self, path, seconds, picture=None):
        """Put a project first; ``picture`` is a BGR image, without one the old picture stays."""
        if not self.settings:
            return
        entry = RecentProject(os.path.abspath(path), float(seconds), time.time())
        before = self.stored()
        others = [old for old in before if not _same_file(old.path, entry.path)]
        kept = [entry, *others][:MOST]
        self.settings.setValue(KEY, json.dumps([asdict(item) for item in kept]))
        try:
            for old in {item.path for item in before} - {item.path for item in kept}:
                self.thumbnail(old).unlink(missing_ok=True)
            if picture is not None:
                self.save_thumbnail(entry.path, picture)
        except OSError:
            pass  # only the picture is missing; the project itself is safe

    def stored(self) -> list[RecentProject]:
        """What the settings hold; anything unusable in there is left out."""
        try:
            data = json.loads(self.settings.value(KEY, "[]")) if self.settings else []
        except (TypeError, ValueError, RecursionError):
            return []
        entries = []
        for item in data if isinstance(data, list) else []:
            try:
                entry = build_from_json(RecentProject, item, KEY)
            except ValueError:
                continue
            # The comparisons also refuse NaN and times no calendar can show.
            if os.path.isabs(entry.path) and 0 <= entry.seconds < 1e9 and 0 <= entry.opened < 1e10:
                entries.append(entry)
        return entries[:MOST]

    def thumbnail(self, path: str) -> Path:
        """Where the picture of a project is, if there is one."""
        name = hashlib.sha256(os.fsencode(path)).hexdigest()
        return Path(self.settings.fileName()).parent / "recent" / f"{name}.jpg"

    def save_thumbnail(self, path, picture):
        # Twice the size on screen, for screens with a higher resolution.
        small = cv2.resize(
            picture, (2 * THUMB_WIDTH, 2 * THUMB_HEIGHT), interpolation=cv2.INTER_AREA
        )
        target = self.thumbnail(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Not cv2.imwrite: it cannot write to every path on Windows.
        target.write_bytes(cv2.imencode(".jpg", small)[1].tobytes())


def _same_file(a, b):
    try:
        return os.path.samefile(a, b)  # also spellings that differ in case or Unicode form
    except OSError:
        return a == b
