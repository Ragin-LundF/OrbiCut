"""Main window: arranges the parts of the editor and keeps them in step with the project."""

from pathlib import Path

from PySide6.QtCore import QEvent, QLibraryInfo, QLocale, QTimer, QTranslator
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from orbicut.gui.analysis_job import AnalysisJob, planned
from orbicut.gui.analyze_card import AnalyzeCard
from orbicut.gui.badge import Badge
from orbicut.gui.camera_tools import CameraTools
from orbicut.gui.clip_editing import ClipEditing
from orbicut.gui.clip_list import ClipList
from orbicut.gui.deck import Deck
from orbicut.gui.full_screen import FullScreen
from orbicut.gui.header import Header
from orbicut.gui.history import History
from orbicut.gui.jobs import Jobs
from orbicut.gui.panel import Panel
from orbicut.gui.player import Player
from orbicut.gui.project_files import ProjectFiles
from orbicut.gui.rail import Rail
from orbicut.gui.recent import RecentProjects
from orbicut.gui.recovery import Recovery
from orbicut.gui.result_card import ResultCard
from orbicut.gui.start_page import StartPage
from orbicut.gui.texts import Texts
from orbicut.gui.thumbnails import Thumbnails
from orbicut.gui.timeline import Timeline
from orbicut.gui.timeline_box import TimelineBox, film_summary
from orbicut.gui.toast import Toast
from orbicut.gui.viewer import Viewer
from orbicut.gui.widgets import Preview
from orbicut.i18n import LANGUAGES, set_language, tr
from orbicut.project.editing import film_duration, source_time
from orbicut.project.model import Rules


class Window(QMainWindow):
    def __init__(self, settings=None, cache=None):
        super().__init__()
        self.settings = settings  # keeps the language; without it nothing is stored
        self.cache = cache  # panoramas for thumbnails; without it there are placeholders
        self.texts = Texts()
        self.qt_texts = QTranslator(self)  # Yes, No and other texts that come from Qt
        self.project = None
        self._dirty = False
        self.recent = RecentProjects(settings)
        self.recovery = Recovery(self)
        self.thumbnails = Thumbnails(self)
        self.player = Player(self)
        self.jobs = Jobs(self)
        self.history = History(self)
        self.viewer = Viewer(self)
        self.camera = CameraTools(self)
        self.editing = ClipEditing(self)
        self.files = ProjectFiles(self)
        self.analysis = AnalysisJob(self)
        self.full_screen = FullScreen(self)
        self.setWindowTitle("Orbicut")
        self.resize(1280, 900)
        self.build_layout()
        self.player.played.connect(self.viewer.show_played)
        self.player.loaded.connect(self.viewer.show_loaded)
        self.player.state_changed.connect(lambda _: self.deck.name_buttons())
        self.player.failed.connect(
            lambda message: self.error(tr("Playback failed: {error}", error=message))
        )
        self.jobs.set_busy(False)
        saved = settings.value("language", "en") if settings else "en"
        self.change_language(saved if saved in LANGUAGES else "en")

    def build_layout(self):
        self.header = Header(self)
        self.preview = self.build_preview()
        self.badge = Badge(self)  # below the cards
        self.card = AnalyzeCard(self)
        self.deck = Deck(self)
        self.clip_list = ClipList(self)
        self.clip_list.picked.connect(self.show_clip)
        self.clip_list.selected.connect(self.highlight_clip)
        self.panel = self.build_panel()
        self.rail = Rail(self)
        self.result = ResultCard(self)
        self.timeline = self.build_timeline()
        self.timeline_box = TimelineBox(self, self.timeline)
        # These need an open project and no running job.
        self.buttons = [*self.header.buttons, *self.deck.buttons, *self.rail.buttons]
        self.buttons += self.timeline_box.buttons

        self.picture = QVBoxLayout()
        self.picture.setSpacing(10)
        self.picture.addWidget(self.preview, 1)
        self.picture.addWidget(self.deck)
        upper = QHBoxLayout()
        upper.setSpacing(12)
        upper.addLayout(self.picture, 1)
        upper.addWidget(self.panel)
        upper.addWidget(self.rail)
        right = QVBoxLayout()
        right.setSpacing(12)
        right.addLayout(upper, 1)
        right.addWidget(self.timeline_box)
        body = QHBoxLayout()
        body.setSpacing(12)
        body.setContentsMargins(12, 0, 12, 12)
        body.addWidget(self.clip_list)
        body.addLayout(right, 1)
        self.editor = QWidget()
        self.editor.setLayout(body)
        self.pages = QStackedWidget()
        self.start = self.build_start()
        self.pages.addWidget(self.start)
        self.pages.addWidget(self.editor)
        self.status = Toast(self)  # where every part of the editor reports
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header)
        layout.addWidget(self.pages, 1)
        self.start.card.video.setFocus()

    def build_start(self):
        start = StartPage(self.texts, self.recent)
        start.layout().setContentsMargins(12, 0, 12, 12)
        start.video_wanted.connect(self.files.open_video)
        start.project_wanted.connect(self.files.load)
        start.recent_chosen.connect(self.files.open_file)
        start.dropped.connect(self.files.open_file)
        return start

    def build_preview(self):
        preview = Preview()
        preview.picked.connect(self.camera.follow)
        preview.dragged.connect(self.camera.drag)
        preview.zoomed.connect(self.camera.zoom)
        # Later, so that a picture is not replaced in the middle of the layout.
        preview.resized.connect(lambda: QTimer.singleShot(0, self.viewer.show_view))
        return preview

    def build_timeline(self):
        timeline = Timeline(self)
        timeline.seek.connect(self.deck.seek)
        timeline.peeked.connect(self.viewer.peek)
        timeline.trimmed.connect(self.editing.trim)
        timeline.installEventFilter(self.deck.slider)
        self.panel.lens_changed.connect(timeline.update)
        self.texts.text(
            timeline.setToolTip, "Click to jump to a position · drag the edge of a clip to trim"
        )
        return timeline

    def build_panel(self):
        panel = Panel(self)
        panel.rules_changed.connect(self.rules_changed)
        panel.lens_changed.connect(self.viewer.show_view)
        panel.lens_changed.connect(self.clip_list.view.viewport().update)
        panel.opening_changed.connect(self.opening_changed)
        panel.analysis_chosen.connect(self.analysis.start)
        panel.clip_changed.connect(self.editing.change)
        panel.trim_chosen.connect(self.editing.trim_here)
        return panel

    def change_language(self, code):
        if self.settings:
            self.settings.setValue("language", code)
        set_language(code)
        self.setLocale(QLocale(code))
        folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        self.qt_texts.load(f"qtbase_{code}", folder)
        QApplication.installTranslator(self.qt_texts)
        self.header.show_language(code)
        self.texts.refresh()
        self.status.hide()  # still in the other language
        self.deck.name_buttons()
        self.panel.name_page()
        self.clip_list.refresh()
        if self.project:
            row = self.clip_list.row
            self.show_clips()
            self.clip_list.select(row)
            self.viewer.show_view()

    def show_summary(self):
        self.status.setText(film_summary(self.project.clips))

    @property
    def dirty(self):
        """Unsaved changes; every change schedules a backup, saving or discarding ends it."""
        return self._dirty

    @dirty.setter
    def dirty(self, value):
        self._dirty = value
        self.header.show_dirty(value)
        if value:
            self.result.dismiss()
            self.recovery.schedule()
        else:
            self.recovery.discard()

    def rules(self):
        rules = self.panel.rules(self.project.rules if self.project else Rules())
        rules.validate()
        return rules

    def rules_changed(self):
        if self.project:
            self.dirty = True
            self.status.setText(tr("Camera changed · analyze again to choose the clips for it"))

    def opening_changed(self):
        if self.project:
            self.dirty = True
            self.viewer.go_to(source_time(self.project.clips, 0) or 0)  # show what was chosen
            self.status.setText(tr("Opening changed · press play to see it"))

    def set_project(self, project):
        self.player.open(project.source, project.fps)
        self.rail.follow_button.setChecked(False)
        self.project = project
        self.pages.setCurrentWidget(self.editor)
        self.header.strip.end()  # belongs to the project before
        self.thumbnails.open(
            self.cache and self.cache.find(project.source, project.rules.sample_seconds)
        )
        self.viewer.frame = self.viewer.view = None
        self.panel.show_rules(project.rules)
        self.history.clear()
        self.timeline.project = project
        self.timeline.show_all()
        self.editing.set_mark(None)
        self.show_clips()
        self.viewer.go_to(source_time(project.clips, 0) or 0)
        self.dirty = False
        self.header.source_label.setText(Path(project.source).name)
        self.header.source_label.setToolTip(project.source)
        self.update_controls()
        if planned(project):
            self.show_summary()
        self.clip_list.view.setFocus()

    def show_clips(self):
        self.timeline.let_go()
        self.clip_list.select(-1)
        self.timeline.selected = -1
        self.show_length()
        self.update_controls()

    def show_length(self):
        """Close up around removed clips, or make room for clips that are back."""
        clips = self.project.clips
        self.timeline_box.show_length(clips)
        self.clip_list.refresh()
        self.deck.show_length(film_duration(clips) - 1 / self.project.fps)
        self.viewer.show_position(self.player.position / 1000)

    def show_clip(self, row):
        self.viewer.go_to(self.project.clips[row].start)

    def highlight_clip(self, row):
        self.timeline.selected = row
        self.timeline.update()
        if self.project and 0 <= row < len(self.project.clips):
            self.panel.show_clip(self.project.clips[row])
        self.update_controls()

    def update_controls(self):
        idle = not self.jobs.busy
        if not idle:
            self.result.dismiss()
        self.badge.refresh()
        ready = idle and self.project is not None
        editable = idle and planned(self.project)
        self.card.setVisible(self.project is not None and not planned(self.project))
        for button in self.buttons:
            button.setEnabled(editable)
        self.header.show_state(idle, self.project is not None, planned(self.project))
        row = self.clip_list.row
        first = self.project and next(
            (n for n, c in enumerate(self.project.clips) if c.enabled), None
        )
        self.panel.set_enabled(idle, editable, row, row >= 0 and row == first)
        self.rail.undo_button.setEnabled(
            ready and (bool(self.history.done) or self.timeline.mark is not None)
        )
        self.rail.redo_button.setEnabled(ready and bool(self.history.undone))
        self.timeline.editable = editable
        self.clip_list.show_controls(idle, editable)
        self.deck.set_enabled(planned(self.project), editable)

    def error(self, message):
        QMessageBox.warning(self, "Orbicut", message)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.clip_list.setFixedWidth(304 if self.width() >= 1500 else 272)

    def changeEvent(self, event):
        super().changeEvent(event)
        # The system can end full screen as well, for example with the green button on a Mac.
        if event.type() == QEvent.Type.WindowStateChange and not self.isFullScreen():
            # Later: the returning parts would enlarge the window before it has its old size.
            QTimer.singleShot(0, lambda: self.isFullScreen() or self.full_screen.uncover())

    def closeEvent(self, event):
        if self.jobs.running():
            event.ignore()
            self.jobs.offer_closing()
        elif not self.files.guard_discard():
            event.ignore()
        else:
            self.player.close()
            self.thumbnails.close()
            self.dirty = False
            event.accept()
