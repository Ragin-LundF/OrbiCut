"""Analysis of the open video: options, the job and what becomes of its suggestions."""

import copy
from contextlib import nullcontext

from PySide6.QtCore import QObject, QTimer

from orbicut.analysis.analyze import analyze
from orbicut.gui.analysis_dialog import AnalysisDialog
from orbicut.gui.history import LIMIT
from orbicut.gui.jobs import EXPECTED_ERRORS
from orbicut.i18n import tr
from orbicut.project.editing import insert
from orbicut.project.model import UNPLANNED


def planned(project):
    """Whether there are clips to work on: from an analysis or made by the user."""
    return project is not None and any(c.label != UNPLANNED or c.pinned for c in project.clips)


class AnalysisJob(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.quiet_start = None  # where the last analysis would begin the film

    def start(self):
        project = self.window.project
        if not project:
            return
        try:
            dialog = AnalysisDialog(self.window, self.window.rules(), planned(project))
            if not dialog.exec():
                return
            source, rules = project.source, dialog.rules()
            self.quiet_start = None

            def suggest(time):
                self.quiet_start = time

            cache = self.window.cache

            def work(progress, cancel):
                recording = cache.recording(source, rules.sample_seconds) if cache else None
                with recording or nullcontext() as frames:
                    return analyze(
                        source,
                        rules,
                        progress,
                        cancel,
                        suggest_start=suggest,
                        frames_dir=frames,
                    )

            self.window.jobs.run(
                tr("Analysis"),
                work,
                self.done,
                again=self.start,
            )
        except EXPECTED_ERRORS as exc:
            self.window.error(str(exc))

    def done(self, project):
        """Take over the new plan, but keep every decision the user has made."""
        window = self.window
        # Before the first analysis one clip covers the film; it must not replace the whole plan.
        clips = window.project.clips
        history = [*window.history.done, clips]
        wishes = copy.deepcopy([c for c in clips if c.pinned]) if len(clips) > 1 else []
        for wish in wishes:
            insert(project.clips, wish)
        window.set_project(project)
        window.history.done = history[-LIMIT:]
        window.dirty = True
        window.update_controls()
        if wishes:
            kept = tr("{count} of your own edits kept", count=len(wishes))
            window.status.setText(f"{window.status.text()} · {kept}")
        if not window.jobs.closing:
            QTimer.singleShot(0, self.show_result)  # once the job has ended

    def show_result(self):
        """Offer to leave out a quiet beginning, unless the user has already worked on it."""
        time, self.quiet_start = self.quiet_start, None
        if time and any(c.pinned and c.start < time for c in self.window.project.clips):
            time = None
        self.window.result.open(time)

    def begin_at(self, time):
        window = self.window
        window.editing.remove_part(0, time)
        window.viewer.jump_start()
