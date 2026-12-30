"""Opening, saving and exporting: everything that asks the user for a file."""

import copy
from pathlib import Path

import cv2
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QFileDialog, QMessageBox

from orbicut.gui.analysis_dialog import default_rules
from orbicut.gui.export_dialog import ExportDialog
from orbicut.gui.jobs import EXPECTED_ERRORS
from orbicut.gui.start_page import VIDEO_SUFFIXES
from orbicut.i18n import tr
from orbicut.media.export import export
from orbicut.media.source import check_source, probe
from orbicut.project.editing import film_duration
from orbicut.project.model import UNPLANNED, Clip, Keyframe, Project, needs_check
from orbicut.project.storage import load_project, save_project

VIDEO_FILES = f"Video ({' '.join(f'*{suffix}' for suffix in VIDEO_SUFFIXES)})"


class ProjectFiles(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        # Where the last project was saved or opened.
        self.folder = window.settings.value("project/folder", "") if window.settings else ""
        self.name = None  # of the open project; a new one is named after its video

    def guard_discard(self):
        return (
            not self.window.dirty
            or QMessageBox.question(
                self.window, tr("Unsaved changes"), tr("Discard the unsaved changes?")
            )
            == QMessageBox.StandardButton.Yes
        )

    def open_video(self):
        if not self.guard_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self.window, tr("Open 360° video"), "", VIDEO_FILES)
        if path:
            self.begin_project(path)

    def begin_project(self, video):
        try:
            duration, fps = probe(video)
            clips = [Clip(0, duration, UNPLANNED, [Keyframe(0, 0)])]
            rules = default_rules(self.window.settings) or self.window.rules()
            self.window.set_project(Project(video, duration, fps, rules, clips))
            self.window.dirty = True
            self.name = None
        except EXPECTED_ERRORS as exc:
            self.window.error(str(exc))

    def load(self):
        if not self.guard_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self.window, tr("Open project"), "", tr("Project") + " (*.json *.json.bak)"
        )
        if path:
            self.open_and_remember(path)

    def open_file(self, path):
        """Open a dropped video or project, or a recent project."""
        if not self.guard_discard():
            return
        if Path(path).suffix.lower() in VIDEO_SUFFIXES:
            self.begin_project(path)
        else:
            self.open_and_remember(path)

    def open_and_remember(self, path):
        if self.open_project(path):
            self.remember(path)

    def remember(self, path):
        """Show the open project on the start page; its next copy goes to the same folder."""
        window = self.window
        self.folder = str(Path(path).parent)
        self.name = Path(path).name.removesuffix(".bak")
        if window.settings:
            window.settings.setValue("project/folder", self.folder)
        window.recent.remember(path, film_duration(window.project.clips), window.viewer.view)

    def suggested_path(self):
        video = Path(self.window.project.source)
        used = self.folder and Path(self.folder).is_dir()
        return Path(self.folder if used else video.parent) / (
            self.name or f"{video.stem}.orbicut.json"
        )

    def open_project(self, path):
        try:
            project = load_project(path)
            original = project.source
            if not self.locate_source(project):
                self.window.status.setText(tr("Nothing opened · your current work is unchanged"))
                return False
            self.window.set_project(project)
            self.window.dirty = project.source != original
            return True
        except EXPECTED_ERRORS as exc:
            self.window.error(str(exc))
            return False

    def locate_source(self, project):
        """Offer relinking until the source fits the project; False if the user gives up."""
        while True:
            try:
                check_source(project)
                return True
            except (ValueError, cv2.error) as exc:
                answer = QMessageBox.question(
                    self.window,
                    tr("Find the source video"),
                    f"{exc}\n\n{project.source}\n\n" + tr("Choose another video?"),
                )
            if answer != QMessageBox.StandardButton.Yes:
                return False
            path, _ = QFileDialog.getOpenFileName(
                self.window, tr("Choose the source video"), "", VIDEO_FILES
            )
            if not path:
                return False
            project.source = path

    def save(self):
        window = self.window
        if window.project:
            path, _ = QFileDialog.getSaveFileName(
                window,
                tr("Save project"),
                str(self.suggested_path()),
                tr("Project") + " (*.json)",
            )
            if path:
                try:
                    window.project.rules = window.rules()
                    save_project(window.project, path)
                    window.dirty = False
                    self.remember(path)
                    window.status.setText(tr("Saved: {path}", path=path))
                except EXPECTED_ERRORS as exc:
                    window.error(str(exc))

    def export_film(self):
        window = self.window
        if not window.project:
            return
        length = film_duration(window.project.clips)
        name = f"{Path(window.project.source).stem}-{tr('film')}"
        film = [clip for clip in window.project.clips if clip.enabled]
        unchecked = sum(map(needs_check, film))
        dialog = ExportDialog(
            window, name, length, window.settings, bool(film), unchecked, window.project.fps
        )
        if dialog.exec() != ExportDialog.DialogCode.Accepted:
            return
        path, ((width, height), codec, bitrate) = dialog.target(), dialog.options()
        try:
            project = copy.deepcopy(window.project)
            project.rules = window.rules()
            window.jobs.run(
                tr("Export"),
                lambda progress, cancel: export(
                    project, path, width, height, progress, cancel, codec, bitrate=bitrate
                ),
                lambda _: window.header.strip.show_done(
                    tr("Export finished: {path}", path=path.name), path
                ),
                again=self.export_film,
            )
        except EXPECTED_ERRORS as exc:
            window.error(str(exc))
