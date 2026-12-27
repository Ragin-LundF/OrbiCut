"""Main window: ties preview, timeline, settings and background jobs together."""

import copy
import math
from dataclasses import replace
from pathlib import Path

import cv2
from PySide6.QtCore import QEvent, QLibraryInfo, QLocale, Qt, QTimer, QTranslator
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from orbicut.analysis.analyze import analyze
from orbicut.camera.shots import render
from orbicut.gui.camera_tools import CameraTools
from orbicut.gui.clip_table import ClipTable
from orbicut.gui.export_dialog import ExportDialog
from orbicut.gui.player import Player
from orbicut.gui.recovery import Recovery
from orbicut.gui.sidebar import Sidebar
from orbicut.gui.texts import Texts
from orbicut.gui.widgets import Preview, Timeline, clock
from orbicut.gui.worker import Worker
from orbicut.i18n import LANGUAGES, set_language, tr
from orbicut.media.export import export
from orbicut.media.source import check_source, probe
from orbicut.project.editing import (
    between,
    film_duration,
    film_time,
    insert,
    move_edge,
    source_time,
    split,
)
from orbicut.project.model import (
    UNPLANNED,
    Clip,
    Keyframe,
    Project,
    Rules,
)
from orbicut.project.storage import load_project, save_project

# Widest picture rendered while playing; more would only cost time.
PLAYING_WIDTH = 1600
MARGINS = (18, 14, 18, 14)
# What opening, saving or starting a job may raise because of a file or a setting.
EXPECTED_ERRORS = (ValueError, TypeError, KeyError, OSError, RuntimeError, cv2.error)
VIDEO_FILES = "Video (*.mp4 *.mov *.mkv *.avi)"


class Window(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings  # keeps the language; without it nothing is stored
        self.texts = Texts()
        self.qt_texts = QTranslator(self)  # Yes, No and other texts that come from Qt
        self.project = None
        self.worker = None
        self._dirty = False
        self.recovery = Recovery(self)
        self.player = Player(self)
        self.closing = False
        self.busy = False
        self.frame = None
        self.time = 0.0  # source time of the frame on screen
        self.camera = CameraTools(self)
        self.history = []
        self.undone = []  # what redo brings back, newest last
        self.play_after_job = False
        self.quiet_start = None  # where the last analysis would begin the film
        self.covered = []  # what the full-screen preview hides; empty outside of it
        self.buttons = []
        self.setWindowTitle("Orbicut")
        self.resize(1280, 900)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(*MARGINS)
        layout.setSpacing(12)
        layout.addLayout(self.build_header())
        body = QHBoxLayout()
        body.setSpacing(12)
        editor = QVBoxLayout()
        editor.setSpacing(12)
        editor.addLayout(self.build_viewer(), 1)
        self.timeline = Timeline()
        self.timeline.seek.connect(lambda t: self.slider.setValue(int(t * 1000)))
        self.timeline.peeked.connect(self.peek)
        self.timeline.trimmed.connect(self.trim)
        self.texts.text(
            self.timeline.setToolTip,
            "Click to jump to a position · drag the edge of a clip to trim",
        )
        editor.addWidget(self.timeline)
        self.table = ClipTable(self.texts)
        self.table.toggled.connect(self.toggle_clip)
        self.table.cellClicked.connect(self.select_clip)
        self.table.currentCellChanged.connect(self.highlight_clip)
        editor.addWidget(self.table)
        body.addLayout(editor, 1)
        self.sidebar = Sidebar(self.texts, self)
        self.sidebar.rules_changed.connect(self.rules_changed)
        self.sidebar.lens_changed.connect(self.show_view)
        self.sidebar.opening_changed.connect(self.opening_changed)
        self.sidebar.yaw_chosen.connect(self.apply_yaw)
        self.sidebar.clip_changed.connect(self.edit_clip)
        self.sidebar.trim_chosen.connect(self.trim_here)
        body.addLayout(self.sidebar)
        layout.addLayout(body, 1)
        layout.addLayout(self.build_footer())
        self.player.played.connect(self.show_played)
        self.player.loaded.connect(self.show_loaded)
        self.player.state_changed.connect(lambda _: self.name_buttons())
        self.player.failed.connect(
            lambda message: self.error(tr("Playback failed: {error}", error=message))
        )
        self.set_busy(False)
        saved = settings.value("language", "en") if settings else "en"
        self.language.setCurrentIndex(max(0, self.language.findData(saved)))
        self.change_language()
        self.language.currentIndexChanged.connect(self.change_language)

    def change_language(self):
        code = self.language.currentData()
        if self.settings:
            self.settings.setValue("language", code)
        set_language(code)
        self.setLocale(QLocale(code))
        folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        self.qt_texts.load(f"qtbase_{code}", folder)
        QApplication.installTranslator(self.qt_texts)
        self.texts.refresh()
        self.name_buttons()
        if self.project:
            row = self.table.currentRow()
            self.show_clips()
            self.table.setCurrentCell(row, 1 if row >= 0 else -1)
            self.show_view()
        else:
            self.source_label.setText(tr("No video open"))
            self.preview.setText(
                tr(
                    "Open a 360° video to begin\n\n"
                    "Then analyze it, check the clips and export the film"
                )
            )
        if not self.busy:
            self.show_summary()

    def name_buttons(self):
        """Texts that depend on what the button would do next."""
        self.play.setText("❚❚  " + tr("Pause") if self.player.playing() else "▶  " + tr("Preview"))
        full = bool(self.covered)
        self.full_button.setText(tr("Leave full screen  (F)") if full else tr("Full screen  (F)"))
        marked = self.timeline.mark is not None
        self.remove.setText(tr("Remove up to here  (X)") if marked else tr("Remove from here  (X)"))

    def show_summary(self):
        if self.project:
            clips = self.project.clips
            text = tr("{count} clips", count=sum(clip.enabled for clip in clips))
            self.status.setText(f"{text} · {clock(film_duration(clips))}")
        else:
            self.status.setText(tr("Ready · please always check the suggestions"))

    @property
    def dirty(self):
        """Unsaved changes; every change schedules a backup, saving or discarding ends it."""
        return self._dirty

    @dirty.setter
    def dirty(self, value):
        self._dirty = value
        if value:
            self.recovery.schedule()
        else:
            self.recovery.discard()

    def build_header(self):
        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("Orbicut")
        title.setObjectName("title")
        header.addWidget(title)
        self.source_label = QLabel()
        self.source_label.setObjectName("muted")
        self.source_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header.addSpacing(8)
        header.addWidget(self.source_label, 1)
        for text, action in (
            ("Open video", self.open_video),
            ("Open project", self.load),
            ("Save", self.save),
            ("Analyze", self.analyze_video),
            ("Export", self.render),
        ):
            header.addWidget(self.button(text, action))
        self.buttons[-1].setObjectName("primary")
        self.always_available = self.buttons[:2]
        return header

    def button(self, text, action):
        """A button that needs an open project and no running job."""
        button = QPushButton()
        self.texts.text(button.setText, text)
        button.clicked.connect(action)
        self.buttons.append(button)
        return button

    def build_viewer(self):
        viewer = QVBoxLayout()
        viewer.setSpacing(10)
        self.preview = Preview()
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(640, 360)
        # Ignored: the picture follows the label size, never the other way round.
        self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.preview.picked.connect(self.camera.follow)
        self.preview.dragged.connect(self.camera.drag)
        # Later, so that a picture is not replaced in the middle of the layout.
        self.preview.resized.connect(lambda: QTimer.singleShot(0, self.show_view))
        self.preview.setCursor(Qt.CursorShape.OpenHandCursor)
        viewer.addWidget(self.preview, 1)
        playback = QHBoxLayout()
        playback.setSpacing(12)
        self.play = QPushButton()
        self.play.clicked.connect(self.toggle_play)
        self.buttons.append(self.play)
        playback.addWidget(self.play)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.texts.text(self.slider.setAccessibleName, "Position in the film")
        self.slider.valueChanged.connect(self.show_frame)
        playback.addWidget(self.slider, 1)
        self.time_label = QLabel(clock(0))
        self.time_label.setObjectName("time")
        playback.addWidget(self.time_label)
        for text, name, factor, keys in (
            ("−", "Show more of the timeline  (−)", 0.5, ("-",)),
            ("+", "Show the timeline larger  (+)", 2, ("+", "=")),  # = is + without Shift
        ):
            zoom = QPushButton(text)
            zoom.setObjectName("small")
            self.texts.text(zoom.setAccessibleName, name)
            self.texts.text(zoom.setToolTip, name)
            zoom.clicked.connect(lambda _, factor=factor: self.timeline.zoom(factor))
            for key in keys:
                QShortcut(QKeySequence(key), self, zoom.click)
            self.buttons.append(zoom)
            playback.addWidget(zoom)
        self.full_button = QPushButton()
        self.full_button.clicked.connect(self.toggle_full_preview)
        playback.addWidget(self.full_button)
        QShortcut(QKeySequence("F"), self, self.full_button.click)
        # Only in full screen: elsewhere the space bar presses the button that has the focus.
        self.full_keys = [
            QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.leave_full_preview),
            QShortcut(QKeySequence(Qt.Key.Key_Space), self, self.play.click),
        ]
        for key in self.full_keys:
            key.setEnabled(False)
        self.playback = playback
        viewer.addLayout(playback)
        wishes = QHBoxLayout()
        wishes.setSpacing(8)
        self.key_button = self.button("Set keyframe  (K)", self.camera.set_key)
        self.follow_button = self.button("Follow group  (G)", lambda: None)
        self.follow_button.setCheckable(True)
        self.follow_button.toggled.connect(self.camera.pick)
        self.remove = QPushButton()
        self.remove.clicked.connect(self.mark_removal)
        self.buttons.append(self.remove)
        self.undo_button = QPushButton()
        self.texts.text(self.undo_button.setText, "Undo")
        self.undo_button.clicked.connect(self.undo)
        self.redo_button = QPushButton()
        self.texts.text(self.redo_button.setText, "Redo")
        self.redo_button.clicked.connect(self.redo)
        # Not button.setShortcut(): every change of a button's text would drop its shortcut.
        for button, keys in (
            (self.key_button, "K"),
            (self.follow_button, "G"),
            (self.remove, "X"),
            (self.undo_button, QKeySequence.StandardKey.Undo),
            (self.redo_button, QKeySequence.StandardKey.Redo),
        ):
            QShortcut(QKeySequence(keys), self, button.click)
            wishes.addWidget(button)
        tip = self.texts.text
        tip(self.key_button.setToolTip, "Here the camera looks exactly as shown in the picture")
        tip(self.follow_button.setToolTip, "Then click the group in the picture; G again cancels")
        tip(self.remove.setToolTip, "Press at the beginning and at the end of the part")
        hint = QLabel()
        self.texts.text(hint.setText, "Drag the picture to turn the camera")
        hint.setObjectName("muted")
        wishes.addSpacing(4)
        wishes.addWidget(hint, 1)
        viewer.addLayout(wishes)
        return viewer

    def build_footer(self):
        footer = QHBoxLayout()
        footer.setSpacing(12)
        self.status = QLabel()
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(220, 6)
        footer.addWidget(self.progress)
        self.cancel = QPushButton()
        self.texts.text(self.cancel.setText, "Cancel")
        self.cancel.clicked.connect(self.cancel_job)
        footer.addWidget(self.cancel)
        # Keep the footer height so the picture does not jump when a job starts.
        policy = self.cancel.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.cancel.setSizePolicy(policy)
        self.language = QComboBox()
        self.texts.text(self.language.setAccessibleName, "Language")
        self.texts.text(self.language.setToolTip, "Language")
        for code, name in LANGUAGES.items():
            self.language.addItem(name, code)
        footer.addWidget(self.language)
        return footer

    def rules(self):
        rules = self.sidebar.rules(self.project.rules if self.project else Rules())
        rules.validate()
        return rules

    def rules_changed(self):
        if self.project:
            self.dirty = True
            self.status.setText(
                tr("Settings changed · clip lengths take effect after a new analysis")
            )

    def opening_changed(self):
        if self.project:
            self.dirty = True
            self.go_to(source_time(self.project.clips, 0) or 0)  # show what was chosen
            self.status.setText(tr("Opening changed · press play to see it"))

    def guard_discard(self):
        return (
            not self.dirty
            or QMessageBox.question(self, tr("Unsaved changes"), tr("Discard the unsaved changes?"))
            == QMessageBox.StandardButton.Yes
        )

    def open_video(self):
        if not self.guard_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("Open 360° video"), "", VIDEO_FILES)
        if path:
            try:
                duration, fps = probe(path)
                project = Project(
                    path,
                    duration,
                    fps,
                    self.rules(),
                    [Clip(0, duration, UNPLANNED, [Keyframe(0, 0)])],
                )
                self.set_project(project)
                self.dirty = True
            except EXPECTED_ERRORS as exc:
                self.error(str(exc))

    def set_project(self, project):
        self.player.open(project.source, project.fps)
        self.follow_button.setChecked(False)
        self.project = project
        self.frame = None
        self.sidebar.show_rules(project.rules)
        self.history.clear()
        self.undone.clear()
        self.timeline.project = project
        self.timeline.show_all()
        self.set_mark(None)
        self.show_clips()
        self.go_to(source_time(project.clips, 0) or 0)
        self.dirty = False
        name = Path(project.source).name
        self.source_label.setText(name)
        self.source_label.setToolTip(project.source)
        self.show_summary()
        self.update_controls()

    def show_clips(self):
        self.timeline.let_go()
        self.table.show_clips(self.project.clips)
        self.table.setCurrentCell(-1, -1)
        self.timeline.selected = -1
        self.show_length()
        self.update_controls()

    def show_length(self):
        """Close up around removed clips, or make room for clips that are back."""
        clips = self.project.clips
        self.table.show_times(clips)
        last = film_duration(clips) - 1 / self.project.fps
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(0, int(last * 1000)))
        self.slider.blockSignals(False)
        self.show_position(self.player.position / 1000)

    def remember(self):
        """Keep the clips as they are now for undo; call before every edit."""
        self.history.append(copy.deepcopy(self.project.clips))
        del self.history[:-50]
        self.undone.clear()
        self.redo_button.setEnabled(False)
        self.dirty = True
        self.undo_button.setEnabled(True)

    def undo(self):
        if self.timeline.mark is not None:
            self.set_mark(None)
        elif self.history:
            self.exchange(self.history, self.undone)
        self.update_controls()

    def redo(self):
        if self.undone:
            self.exchange(self.undone, self.history)

    def exchange(self, source, target):
        """Take the clips from one end of the history and keep the current ones at the other."""
        target.append(self.project.clips)
        self.project.clips = source.pop()
        self.camera.look = None
        self.dirty = True
        self.show_clips()
        self.show_view()

    def set_mark(self, time):
        self.timeline.mark = time
        self.timeline.update()
        self.name_buttons()
        self.update_controls()

    def mark_removal(self):
        """First press starts the part to remove, the second one ends it; order is free."""
        # Not the time of the picture: after a jump it arrives a moment later.
        time = self.player.position / 1000
        if self.timeline.mark is None:
            self.set_mark(time)
            return
        start, end = sorted((self.timeline.mark, time))
        self.set_mark(None)
        if end - start < 1 / self.project.fps:
            self.status.setText(tr("Nothing removed · beginning and end are at the same position"))
            return
        self.remove_part(start, end)
        clip = self.camera.clip_at(time)
        if clip and not clip.enabled:
            self.show_frame()  # continue where the two ends meet

    def remove_part(self, start, end):
        text = tr(
            "Removed: {start} to {end}", start=self.film_clock(start), end=self.film_clock(end)
        )
        self.remember()
        start, end = split(self.project.clips, start), split(self.project.clips, end)
        for clip in between(self.project.clips, start, end):
            clip.enabled, clip.pinned = False, True
        self.show_clips()
        self.status.setText(text)

    def peek(self, time):
        """Show where a dragged edge would lie."""
        if self.player.playing():
            self.player.pause()
        self.go_to(time)

    def trim_here(self, at_end):
        """Let the selected clip begin or end with the picture at the current position."""
        row, time = self.table.currentRow(), self.player.position / 1000
        if at_end:
            time += 1 / self.project.fps
        clips = list(self.project.clips)
        if not clips[row].enabled:
            self.status.setText(tr("This clip is removed · tick it in the table first"))
            return
        clip = clips[move_edge(clips, row, at_end, time, self.project.fps)]
        # Unlike a drag this may come from far away; never move the edge only part of the way.
        if abs((clip.end if at_end else clip.start) - time) > 1 / self.project.fps:
            self.status.setText(tr("The selected clip cannot reach this position"))
            return
        self.trim(row, at_end, time)

    def trim(self, row, at_end, time):
        if self.busy:
            return
        clips = list(self.project.clips)
        row = move_edge(clips, row, at_end, time, self.project.fps)
        if clips == self.project.clips:
            return
        self.remember()
        self.project.clips = clips
        self.show_clips()
        self.table.setCurrentCell(row, 1)
        clip = clips[row]
        self.peek(clip.end - 1 / self.project.fps if at_end else clip.start)
        start, end = self.film_clock(clip.start), self.film_clock(clip.end)
        self.status.setText(tr("Clip trimmed: {start} to {end}", start=start, end=end))

    def film_clock(self, time):
        return clock(film_time(self.project.clips, time))

    def show_position(self, time):
        """Move all displays to a source time; they count in the time of the film."""
        self.timeline.set_time(time)
        clips = self.project.clips
        self.slider.blockSignals(True)
        self.slider.setValue(round(film_time(clips, time) * 1000))
        self.slider.blockSignals(False)
        self.time_label.setText(f"{self.film_clock(time)} / {clock(film_duration(clips))}")

    def show_frame(self):
        if self.project:
            time = source_time(self.project.clips, self.slider.value() / 1000)
            if time is not None:
                self.go_to(time)

    def go_to(self, time):
        """Show a source time, also one that is removed from the film."""
        self.show_position(time)
        self.timeline.reveal()
        self.camera.look = None
        # Round up, or the start of a clip could still show the one before.
        self.player.seek(math.ceil(time * 1000 - 1e-6))

    def show_loaded(self, frame, time):
        self.frame, self.time = frame, time
        self.show_view()

    def show_played(self, frame, time):
        # Half a frame on: the export assigns frames to clips the same way.
        clip = self.camera.clip_at(time + 0.5 / self.project.fps)
        if clip and not clip.enabled:
            following = (c for c in self.project.clips if c.enabled and c.start >= clip.end)
            if target := next(following, None):
                self.player.jump(math.floor(target.start * self.project.fps + 0.5))
            else:
                self.player.position = round(self.time * 1000)
                self.player.pause()
            return
        self.frame, self.time = frame, time
        self.show_position(time)
        self.show_view()

    def show_view(self):
        """Project the current frame to the largest 16:9 picture that fits the preview."""
        if self.frame is None:
            return
        rules, clip, previous = self.camera.current_shot()
        ratio = self.preview.devicePixelRatioF()
        shown = min(self.preview.width(), self.preview.height() * 16 / 9)
        full = max(16, round(shown * ratio))
        width = min(full, PLAYING_WIDTH) if self.player.timer.isActive() else full
        view = render(
            self.frame,
            rules,
            self.camera.looking(clip),
            previous,
            self.time,
            width,
            round(width * 9 / 16),
            1 / self.project.fps,
            self.camera.film_time(clip),
        )
        if width < full:
            view = cv2.resize(view, (full, round(full * 9 / 16)))
        self.show_picture(view, *self.camera.notes(clip))

    def show_picture(self, view, note=None, box=None, points=()):
        self.preview.show_picture(view, note, box, points)

    def toggle_full_preview(self):
        if self.covered:
            self.leave_full_preview()
            return
        keep = (self.preview, self.play, self.slider, self.time_label, self.full_button)
        root = self.centralWidget()
        parts = root.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
        self.covered = [part for part in parts if part not in keep and not part.isHidden()]
        self.was_full = self.isFullScreen()  # the whole editor may already fill the screen
        self.arrange(True)
        self.setWindowState(self.windowState() | Qt.WindowState.WindowFullScreen)

    def leave_full_preview(self):
        if self.isFullScreen() and not self.was_full:
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowFullScreen)
        else:
            self.uncover()

    def uncover(self):
        if self.covered:
            self.arrange(False)
            self.covered = []
            self.name_buttons()
            self.set_busy(self.busy)  # a job may have ended or begun meanwhile

    def arrange(self, full):
        """Leave only the picture and the playback, or bring everything back."""
        policy = self.cancel.sizePolicy()
        policy.setRetainSizeWhenHidden(not full)
        self.cancel.setSizePolicy(policy)
        for part in self.covered:
            part.setVisible(not full)
        self.centralWidget().layout().setContentsMargins(*((0, 0, 0, 10) if full else MARGINS))
        self.playback.setContentsMargins(*((16, 0, 16, 0) if full else (0, 0, 0, 0)))
        for key in self.full_keys:
            key.setEnabled(full)
        self.name_buttons()

    def changeEvent(self, event):
        super().changeEvent(event)
        # The system can end full screen as well, for example with the green button on a Mac.
        if event.type() == QEvent.Type.WindowStateChange and not self.isFullScreen():
            # Later: the returning parts would enlarge the window before it has its old size.
            QTimer.singleShot(0, lambda: self.isFullScreen() or self.uncover())

    def highlight_clip(self, row, *_):
        self.timeline.selected = row
        self.timeline.update()
        if self.project and 0 <= row < len(self.project.clips):
            self.sidebar.show_clip(self.project.clips[row])
        self.update_controls()

    def edit_clip(self, name, value):
        row = self.table.currentRow()
        if self.project and row >= 0:
            self.remember()
            setattr(self.project.clips[row], name, value)
            self.project.clips[row].pinned = True
            self.timeline.update()
            self.table.describe(row, self.project.clips[row])
            self.show_view()

    def select_clip(self, row, column):
        self.go_to(self.project.clips[row].start)

    def toggle_clip(self, row, enabled):
        self.remember()
        clip = self.project.clips[row]
        clip.enabled, clip.pinned = enabled, True
        self.show_length()
        self.update_controls()
        self.show_view()

    def apply_yaw(self, yaw):
        row = self.table.currentRow()
        if self.project and row >= 0:
            self.remember()
            clip = self.project.clips[row]
            clip.pinned = True
            # Turn the whole shot: its keyframes also compensate the panorama's own rotation.
            keys = clip.keyframes or [Keyframe(clip.start, 0.0)]
            change = yaw - keys[0].yaw
            clip.keyframes = [replace(key, yaw=key.yaw + change) for key in keys]
            self.timeline.update()
            self.show_view()

    def toggle_play(self):
        if self.player.playing():
            self.player.pause()
        elif self.project:
            self.camera.look = None
            self.player.play()

    def run_job(self, name, action, callback):
        self.player.stop()
        self.follow_button.setChecked(False)
        self.set_busy(True)
        self.job_name = name
        self.worker = Worker(action)
        self.worker.completed.connect(callback)
        self.worker.failed.connect(self.job_failed)
        self.worker.cancelled.connect(
            lambda: self.status.setText(tr("{job} cancelled", job=self.job_name))
        )
        self.worker.progress.connect(self.job_progress)
        self.worker.picture.connect(self.camera.show_tracking)
        self.worker.finished.connect(self.job_finished)
        self.status.setText(tr("{job} running …", job=name))
        self.progress.setValue(0)
        self.worker.start()

    def cancel_job(self):
        self.worker.cancel.set()
        self.cancel.setEnabled(False)
        self.status.setText(tr("Cancelling {job} …", job=self.job_name))

    def job_progress(self, percent):
        if not self.worker.cancel.is_set():
            text = tr("{job} running · {percent}%", job=self.job_name, percent=percent)
            self.status.setText(text)
            self.progress.setValue(percent)

    def job_failed(self, message):
        message = tr("{job} failed: {error}", job=self.job_name, error=message)
        if self.closing:
            self.status.setText(message)
        else:
            self.error(message)

    def job_finished(self):
        self.worker.wait()
        self.set_busy(False)
        if self.camera.measured or self.camera.target:
            # Back from the followed group to the current frame.
            self.camera.target, self.camera.measured = None, 0
            self.show_position(self.player.position / 1000)
            self.show_view()
        if self.closing:
            self.closing = False
            self.close()
        elif self.play_after_job:
            self.toggle_play()
        self.play_after_job = False

    def set_busy(self, busy):
        self.busy = busy
        self.cancel.setEnabled(busy)
        self.cancel.setVisible(busy)
        self.progress.setVisible(busy)
        self.update_controls()

    def update_controls(self):
        ready = not self.busy and self.project is not None
        for button in self.buttons:
            button.setEnabled(ready or (not self.busy and button in self.always_available))
        row = self.table.currentRow()
        first = self.project and next(
            (n for n, c in enumerate(self.project.clips) if c.enabled), None
        )
        self.sidebar.set_enabled(not self.busy, ready and row >= 0, row >= 0 and row == first)
        self.undo_button.setEnabled(
            ready and (bool(self.history) or self.timeline.mark is not None)
        )
        self.redo_button.setEnabled(ready and bool(self.undone))
        self.timeline.editable = ready
        self.table.setEnabled(not self.busy)
        self.slider.setEnabled(self.project is not None)

    def analyze_video(self):
        if self.project:
            try:
                source, rules = self.project.source, self.rules()
                self.quiet_start = None

                def suggest(time):
                    self.quiet_start = time

                self.run_job(
                    tr("Analysis"),
                    lambda progress, cancel: analyze(
                        source, rules, progress, cancel, suggest_start=suggest
                    ),
                    self.analysis_done,
                )
            except EXPECTED_ERRORS as exc:
                self.error(str(exc))

    def analysis_done(self, project):
        """Take over the new plan, but keep every decision the user has made."""
        history = [*self.history, self.project.clips]
        # Before the first analysis one clip covers the film; it must not replace the whole plan.
        clips = self.project.clips
        wishes = copy.deepcopy([c for c in clips if c.pinned]) if len(clips) > 1 else []
        for wish in wishes:
            insert(project.clips, wish)
        self.set_project(project)
        self.history = history[-50:]
        self.dirty = True
        self.update_controls()
        if wishes:
            kept = tr("{count} of your own edits kept", count=len(wishes))
            self.status.setText(f"{self.status.text()} · {kept}")
        if self.quiet_start and not self.closing:
            QTimer.singleShot(0, self.offer_start)  # once the job has ended

    def offer_start(self):
        """Offer to leave out a quiet beginning, unless the user has already worked on it."""
        time, self.quiet_start = self.quiet_start, None
        if not time or any(c.pinned and c.start < time for c in self.project.clips):
            return
        answer = QMessageBox.question(
            self,
            tr("Quiet beginning"),
            tr(
                "Hardly anything happens before {time}. Let the film begin there?\n\n"
                "The part stays in the table and can be brought back.",
                time=clock(time)[:-3],
            ),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.remove_part(0, time)
            self.go_to(source_time(self.project.clips, 0) or 0)

    def save(self):
        if self.project:
            path, _ = QFileDialog.getSaveFileName(
                self, tr("Save project"), "project.orbicut.json", tr("Project") + " (*.json)"
            )
            if path:
                try:
                    self.project.rules = self.rules()
                    save_project(self.project, path)
                    self.dirty = False
                    self.status.setText(tr("Saved: {path}", path=path))
                except EXPECTED_ERRORS as exc:
                    self.error(str(exc))

    def load(self):
        if not self.guard_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Open project"), "", tr("Project") + " (*.json *.json.bak)"
        )
        if path:
            self.open_project(path)

    def open_project(self, path):
        try:
            project = load_project(path)
            original = project.source
            if not self.locate_source(project):
                self.status.setText(tr("Nothing opened · your current work is unchanged"))
                return False
            self.set_project(project)
            self.dirty = project.source != original
            return True
        except EXPECTED_ERRORS as exc:
            self.error(str(exc))
            return False

    def locate_source(self, project):
        """Offer relinking until the source fits the project; False if the user gives up."""
        while True:
            try:
                check_source(project)
                return True
            except (ValueError, cv2.error) as exc:
                answer = QMessageBox.question(
                    self,
                    tr("Find the source video"),
                    f"{exc}\n\n{project.source}\n\n" + tr("Choose another video?"),
                )
            if answer != QMessageBox.StandardButton.Yes:
                return False
            path, _ = QFileDialog.getOpenFileName(
                self, tr("Choose the source video"), "", VIDEO_FILES
            )
            if not path:
                return False
            project.source = path

    def render(self):
        if not self.project:
            return
        length = clock(film_duration(self.project.clips))
        name = f"{Path(self.project.source).stem}-{tr('film')}"
        dialog = ExportDialog(self, name, length, self.settings)
        if dialog.exec() != ExportDialog.DialogCode.Accepted:
            return
        path, ((width, height), codec, quality) = dialog.target(), dialog.options()
        try:
            project = copy.deepcopy(self.project)
            project.rules = self.rules()
            self.run_job(
                tr("Export"),
                lambda progress, cancel: export(
                    project, path, width, height, progress, cancel, codec, quality
                ),
                lambda _: self.status.setText(tr("Export finished: {path}", path=path)),
            )
        except EXPECTED_ERRORS as exc:
            self.error(str(exc))

    def error(self, message):
        self.status.setText(message)
        QMessageBox.warning(self, "Orbicut", message)

    def confirm_cancel(self):
        return (
            QMessageBox.question(
                self,
                tr("Work in progress"),
                tr("Cancel {job} and close the window?", job=self.job_name),
            )
            == QMessageBox.StandardButton.Yes
        )

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            event.ignore()
            if not self.closing and self.confirm_cancel() and self.worker.isRunning():
                # job_finished closes the window once the worker has cleaned up.
                self.closing = True
                self.cancel_job()
        elif not self.guard_discard():
            event.ignore()
        else:
            self.player.close()
            self.dirty = False
            event.accept()
