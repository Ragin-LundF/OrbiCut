"""Automatic backup of unsaved work, offered again after a crash."""

from dataclasses import replace
from time import strftime

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox

from orbicut.i18n import tr
from orbicut.project.storage import save_project


class Recovery(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.path = None  # without a path nothing is kept
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.save)

    def schedule(self):
        if self.path and not self.timer.isActive():
            self.timer.start()

    def discard(self):
        self.timer.stop()
        if self.path:
            self.path.unlink(missing_ok=True)
            self.path.with_name(self.path.name + ".bak").unlink(missing_ok=True)

    def save(self):
        project = self.window.project
        try:
            try:
                rules = self.window.rules()
            except ValueError:  # half-way through changing two rules that depend on each other
                rules = project.rules
            self.path.parent.mkdir(parents=True, exist_ok=True)
            save_project(replace(project, rules=rules), self.path)
        except (ValueError, OSError) as exc:
            text = tr("Automatic backup failed: {error}", error=exc)
            self.window.status.setText(text, stay=True)

    def start(self, path):
        """Offer what a crash left behind, then keep unsaved work at ``path``."""
        if path.exists():
            answer = QMessageBox.question(
                self.window,
                tr("Unsaved changes found"),
                tr(
                    "Orbicut was closed unexpectedly.\n\n"
                    "Restore the unsaved changes? “No” discards them for good."
                ),
            )
            if answer != QMessageBox.StandardButton.Yes:
                path.unlink()
            elif not self.window.files.open_project(path):
                # For example the drive with the video is missing: keep the work for later.
                kept = path.with_name(strftime("unsaved-%Y%m%d-%H%M%S.orbicut.json"))
                path.replace(kept)
                self.window.error(tr("Not restored. The backup is kept here:\n{path}", path=kept))
        self.path = path
        if self.window.project:
            self.window.dirty = True
            self.window.status.setText(tr("Changes restored · please save"))
