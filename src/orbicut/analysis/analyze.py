"""Analysis of a source video into an editable project."""

import math
import shutil
from collections.abc import Callable
from pathlib import Path
from threading import Event

from orbicut.analysis.motion import measure
from orbicut.analysis.planner import plan, quiet_start
from orbicut.analysis.walking import find_front
from orbicut.i18n import tr
from orbicut.media.ffmpeg import check_cancelled
from orbicut.media.source import probe
from orbicut.project.model import Project, Rules


def analyze(
    source: str | Path,
    rules: Rules | None = None,
    progress: Callable[[int], None] = lambda value: None,
    cancel: Event | None = None,
    suggest_start: Callable[[float], None] = lambda time: None,
) -> Project:
    """Plan the whole film; ``suggest_start`` is told where a quiet beginning ends, if any."""
    cancel = cancel or Event()
    rules = rules or Rules()
    rules.validate()
    source = str(Path(source).resolve())
    duration, fps = probe(source)
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError(tr("FFmpeg or ffprobe was not found in the PATH"))
    check_cancelled(cancel)
    measuring = 75 if rules.prefer_front else 99  # percent of the time
    motion = measure(
        source,
        math.ceil(duration / rules.sample_seconds),
        rules.sample_seconds,
        lambda share: progress(round(measuring * share)),
        cancel,
    )
    if rules.prefer_front:
        motion.front = find_front(
            source,
            duration,
            motion.heading,
            motion.interval,
            lambda share: progress(round(measuring + (99 - measuring) * share)),
            cancel,
        )
    if (start := quiet_start(motion, rules)) is not None:
        suggest_start(start)
    progress(100)
    return Project(source, duration, fps, rules, plan(motion, duration, rules))
