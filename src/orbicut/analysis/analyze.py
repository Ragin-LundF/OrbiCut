"""Analysis of a source video into an editable project."""

import math
import shutil
from collections.abc import Callable
from pathlib import Path
from threading import Event

from orbicut.analysis.motion import measure
from orbicut.analysis.planner import plan
from orbicut.i18n import tr
from orbicut.media.ffmpeg import check_cancelled
from orbicut.media.source import probe
from orbicut.project.model import Project, Rules


def analyze(
    source: str | Path,
    rules: Rules | None = None,
    progress: Callable[[int], None] = lambda value: None,
    cancel: Event | None = None,
) -> Project:
    cancel = cancel or Event()
    rules = rules or Rules()
    rules.validate()
    source = str(Path(source).resolve())
    duration, fps = probe(source)
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError(tr("FFmpeg or ffprobe was not found in the PATH"))
    check_cancelled(cancel)
    motion = measure(
        source,
        math.ceil(duration / rules.sample_seconds),
        rules.sample_seconds,
        lambda share: progress(round(100 * share)),
        cancel,
    )
    return Project(source, duration, fps, rules, plan(motion, duration, rules))
