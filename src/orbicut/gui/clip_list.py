"""Clip list at the left: filters, progress, the clips and what to decide about them."""

from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtGui import QActionGroup, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from orbicut.gui.clip_model import FILTERS, ClipFilter, ClipModel
from orbicut.gui.clip_view import ClipView
from orbicut.gui.icons import icon
from orbicut.gui.theme import ACCENT, TEXT
from orbicut.i18n import tr
from orbicut.project.model import UNPLANNED

FILTER_TEXTS = {"all": "All", "check": "To check", "mine": "Mine", "removed": "Removed"}


class ClipList(QFrame):
    """``row`` is the current clip, -1 without one; ``select`` sets it, ``refresh`` shows edits."""

    selected = Signal(int)  # another clip became the current one, for whatever reason
    picked = Signal(int)  # the user chose it here: show it

    def __init__(self, window):
        super().__init__()
        self.editor = window
        self.setObjectName("card")
        self.clips = ClipModel(self)
        self.filter = ClipFilter(self.clips)
        self.view = ClipView(window, self.filter)
        self.view.picked.connect(self.pick)
        window.texts.text(self.view.setAccessibleName, "Clips")
        self.progress_text = QLabel()
        self.progress_text.setObjectName("muted")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 12, 2, 12)
        layout.setSpacing(8)
        layout.addLayout(self.build_filters())
        for widget in (self.progress_text, self.progress):
            row = QHBoxLayout()
            row.setContentsMargins(12, 0, 12, 0)
            row.addWidget(widget)
            layout.addLayout(row)
        layout.addWidget(self.view, 1)
        self.decisions = self.build_decisions()  # below the playback in full screen
        layout.addWidget(self.decisions)
        self.refresh()

    def build_filters(self):
        row = QHBoxLayout()
        row.setContentsMargins(10, 0, 10, 0)
        row.setSpacing(4)
        self.filters = {}
        for name in ("all", "check"):
            button = QPushButton()
            button.setCheckable(True)
            button.setStyleSheet("padding: 6px 4px;")
            button.clicked.connect(partial(self.choose, name))
            self.filters[name] = button
            row.addWidget(button, 1)
        self.editor.texts.text(self.filters["check"].setToolTip, "Next clip to check  (N)")
        self.more = QPushButton()
        self.more.setObjectName("icon")
        self.more.setStyleSheet("QPushButton::menu-indicator { image: none; width: 0; }")
        for setter in (self.more.setToolTip, self.more.setAccessibleName):
            self.editor.texts.text(setter, "Mine and removed")
        menu, group = QMenu(self.more), QActionGroup(self)
        # None is chosen while one of the two buttons is.
        group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        for name in ("mine", "removed"):
            action = menu.addAction("")
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(partial(self.choose, name))
            self.filters[name] = action
        self.more.setMenu(menu)
        row.addWidget(self.more)
        QShortcut(QKeySequence("N"), self.editor, self.next_to_check)
        for key, step in (("Up", -1), ("Down", 1)):
            QShortcut(QKeySequence(key), self.editor, partial(self.step, step))
        return row

    def build_decisions(self):
        decisions = QWidget()
        row = QHBoxLayout(decisions)
        row.setContentsMargins(10, 4, 10, 0)
        row.setSpacing(8)
        editing = self.editor.editing
        self.remove, self.keep = QPushButton(icon("remove"), ""), QPushButton()
        self.keep.setObjectName("primary")
        self.editor.texts.text(
            # A single & would mark the key of the button.
            lambda text: self.keep.setText(text.replace("&", "&&")),
            "Keep & next",
        )
        self.editor.texts.text(self.keep.setToolTip, "Keep & next  (Enter)")
        self.remove.clicked.connect(editing.remove_or_restore)
        self.keep.clicked.connect(editing.keep_and_next)
        for button, stretch in ((self.remove, 0), (self.keep, 1)):
            button.setStyleSheet("padding: 6px 8px; min-height: 28px;")
            row.addWidget(button, stretch)
        for keys, action in (
            (("E", "Backspace", "Delete"), self.remove.click),
            (("Return", "Enter"), self.keep_by_key),
        ):
            for key in keys:
                # Holding a key must not decide about one clip after the other.
                QShortcut(QKeySequence(key), self.editor, action).setAutoRepeat(False)
        return decisions

    def keep_by_key(self):
        # There Enter only confirms the choice.
        if not isinstance(QApplication.focusWidget(), QComboBox):
            self.keep.click()

    @property
    def row(self):
        return self.view.selected

    def select(self, row):
        """Make a clip the current one and scroll to it; the picture stays where it is."""
        if row != self.row:
            self.view.follow(row)
            self.selected.emit(row)

    def pick(self, row):
        self.select(row)
        self.picked.emit(row)

    def refresh(self):
        """Show the clips of the project as they are now."""
        clips = self.editor.project.clips if self.editor.project else []
        planned = [clip.label for clip in clips] != [UNPLANNED] and bool(clips)
        bar = self.view.verticalScrollBar()
        position = bar.value()
        self.view.updating = True
        self.clips.show(clips if planned else [])
        self.view.updating = False
        self.view.doItemsLayout()
        bar.setValue(position)
        for name, control in self.filters.items():
            control.setText(f"{tr(FILTER_TEXTS[name])} {sum(map(FILTERS[name], clips))}")
            control.setVisible(planned)
        for widget in (self.more, self.progress_text, self.progress, self.decisions):
            widget.setVisible(planned)
        self.progress.setRange(0, max(1, len(clips)))
        self.show_filter(planned)

    def show_filter(self, planned=True):
        """Everything that depends on the chosen filter."""
        name, clips = self.filter.name, self.clips.clips
        for key, control in self.filters.items():
            control.setChecked(key == name)
        hidden = name in ("mine", "removed")
        self.more.setIcon(icon("filter", ACCENT if hidden else TEXT))
        reviewed = sum(clip.reviewed for clip in clips)
        text = tr("{a} of {b} reviewed", a=reviewed, b=len(clips))
        # The menu is closed again, so say here what the list shows.
        self.progress_text.setText(f"{self.filters[name].text()} · {text}" if hidden else text)
        self.progress.setValue(reviewed)
        if not planned:
            self.view.empty_text = tr("Clips appear here after the analysis.")
        elif name == "check":
            self.view.empty_text = tr("Nothing left to check.")
        else:
            self.view.empty_text = tr("No clips in this list.")
        self.view.setAccessibleDescription("" if self.filter.rowCount() else self.view.empty_text)
        self.view.follow(self.row)

    def choose(self, name, *_):
        """Show only the clips of a filter, and one of them in the picture."""
        self.view.updating = True
        self.filter.choose(name)
        self.view.updating = False
        self.show_filter()
        if self.row < 0 or not self.filter.accepts(self.row):
            self.go_on()

    def go_on(self):
        """Go to the next clip of the filter; at the end to its first, if clips are left there."""
        row = self.filter.beside(self.row, 1)
        if row is None and not (self.row >= 0 and self.filter.accepts(self.row)):
            row = self.filter.beside(-1, 1)
        if row is not None:
            self.pick(row)

    def step(self, step):
        """Go to the clip above or below in the list, wherever the focus is."""
        row = self.filter.beside(self.row, step)
        if self.isEnabled() and row is not None:
            self.pick(row)

    def next_to_check(self):
        clips = self.clips.clips
        if not self.isEnabled() or not clips:
            return
        rows = [n for n, clip in enumerate(clips) if FILTERS["check"](clip)]
        if not rows:
            self.editor.status.setText(tr("Nothing left to check."))
            return
        row = next((n for n in rows if n > self.row), rows[0])
        if not self.filter.accepts(row):
            self.choose("check")
        self.pick(row)

    def show_controls(self, idle, ready):
        self.setEnabled(idle)
        clips = self.clips.clips
        chosen = 0 <= self.row < len(clips)
        removed = chosen and not clips[self.row].enabled
        self.remove.setText(tr("Restore") if removed else tr("Remove"))
        self.remove.setToolTip(tr("Restore  (E)") if removed else tr("Remove  (E)"))
        for button in (self.remove, self.keep):
            button.setEnabled(ready and chosen)
