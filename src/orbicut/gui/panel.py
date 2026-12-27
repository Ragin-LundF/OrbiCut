"""Settings beside the picture: a page for the selected clip and one for the whole film."""

from dataclasses import replace
from functools import partial

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from orbicut.gui.controls import ButtonRow, ValueSlider, muted, set_tip
from orbicut.gui.icons import icon
from orbicut.gui.theme import SURFACE
from orbicut.i18n import tr
from orbicut.project.model import LEAST_ZOOM, MOST_ZOOM, Rules, angle_delta

VIEW_TEXTS = {"normal": "Normal", "wide": "Overview", "planet": "Tiny planet"}
TRANSITION_TEXTS = {
    "cut": "Cut",
    "fade": "Crossfade",
    "whip": "Whip pan",
    "planet": "Planet flight",
}
OPENING_TEXTS = {"planet": "Planet flight", "fade": "Fade in", "cut": "None"}
SETTING = "panel"  # the open page; empty while the panel is closed
SHEET = f"""
QScrollArea, QWidget#body {{ background: {SURFACE}; }}
QWidget#body QPushButton {{ padding-left: 4px; padding-right: 4px; }}
QPushButton#icon {{ background: transparent; }}
"""


class Panel(QFrame):
    turned = Signal()  # another page, opened or closed
    rules_changed = Signal()
    lens_changed = Signal()  # visible at once, without a new analysis
    opening_changed = Signal()
    analysis_chosen = Signal()
    trim_chosen = Signal(bool)  # the selected clip begins (False) or ends (True) here
    # Name and value of a setting of the selected clip; whether the same drag goes on.
    clip_changed = Signal(str, object, bool)

    def __init__(self, window):
        super().__init__()
        self.editor = window
        self.texts = window.texts
        self.setObjectName("card")
        self.setStyleSheet(SHEET)
        self.setFixedWidth(264)
        self.title = QLabel()
        self.title.setObjectName("heading")
        close = QPushButton(icon("close"), "")
        close.setObjectName("icon")
        self.texts.text(close.setToolTip, "Close")
        self.texts.text(close.setAccessibleName, "Close")
        close.clicked.connect(lambda: self.turn_to(None))
        head = QHBoxLayout()
        head.setContentsMargins(16, 0, 0, 0)
        head.addWidget(self.title, 1)
        head.addWidget(close)
        self.pages = {"clip": self.build_clip_page(), "all": self.build_film_page()}
        body = QWidget()
        body.setObjectName("body")
        rows = QVBoxLayout(body)
        rows.setContentsMargins(16, 8, 16, 16)
        for page in self.pages.values():
            rows.addWidget(page)
        rows.addStretch(1)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 8, 8)
        outer.setSpacing(0)
        outer.addLayout(head)
        outer.addWidget(scroll, 1)
        self.row = -1
        stored = window.settings.value(SETTING) if window.settings else None
        self.page = stored if stored in self.pages else None
        self.show_page()

    # Pages

    def toggle(self, page):
        self.turn_to(None if self.page == page else page)

    def turn_to(self, page):
        # In full screen only the picture and the playback are visible.
        if not self.editor.full_screen.covered:
            self.page = page
            if self.editor.settings:
                self.editor.settings.setValue(SETTING, page or "")
            self.show_page()
        self.turned.emit()

    def show_page(self):
        for name, page in self.pages.items():
            page.setVisible(name == self.page)
        self.setVisible(self.page is not None)
        self.name_page()

    def name_page(self):
        if self.page == "all":
            self.title.setText(tr("All clips"))
        elif self.row >= 0:
            self.title.setText(tr("Clip {number}", number=self.row + 1))
        else:
            self.title.setText(tr("This clip"))

    def build_page(self):
        page = QWidget()
        rows = QVBoxLayout(page)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)
        return page, rows

    def build_clip_page(self):
        page, rows = self.build_page()
        self.hint = self.note(rows, "Choose a clip in the list first.")
        self.yaw = self.slider(rows, "Direction", " °", -180, 180, 0)
        self.note(rows, "Drag the picture to turn the camera")
        rows.addSpacing(8)
        self.zoom = self.slider(rows, "Zoom", " ×", LEAST_ZOOM, MOST_ZOOM, 1, step=0.1, decimals=2)
        self.view = self.choice(rows, "View", VIEW_TEXTS)
        self.transition = self.choice(rows, "Transition", TRANSITION_TEXTS)
        self.texts.text(self.transition.setToolTip, "How the selected clip begins")
        self.opening_note = self.note(rows, "The opening of the film takes its place")
        for name in ("yaw", "zoom"):
            getattr(self, name).changed.connect(partial(self.clip_changed.emit, name))
        for name in ("view", "transition"):
            row = getattr(self, name)
            row.changed.connect(
                lambda name=name, row=row: self.clip_changed.emit(name, row.chosen(), False)
            )
        self.heading(rows, "Trim to the picture shown")
        trims = QHBoxLayout()
        trims.setSpacing(8)
        self.trims = []
        for at_end, text, key, tip in (
            (False, "Begin here", "I", "The selected clip begins with the picture shown"),
            (True, "End here", "O", "The selected clip ends with the picture shown"),
        ):
            button = QPushButton()
            self.texts.text(button.setText, text)
            self.texts.text(partial(set_tip, button, key), tip)
            button.clicked.connect(lambda _, at_end=at_end: self.trim_chosen.emit(at_end))
            QShortcut(QKeySequence(key), self.editor, button.click)
            trims.addWidget(button, 1)
            self.trims.append(button)
        rows.addLayout(trims)
        return page

    def build_film_page(self):
        page, rows = self.build_page()
        rules = Rules()
        self.fields = {
            "fov": self.slider(rows, "Field of view", " °", 20, 140, rules.fov),
            "pitch": self.slider(rows, "Tilt", " °", -60, 60, rules.pitch),
        }
        for field in self.fields.values():
            field.changed.connect(lambda *_: self.rules_changed.emit())
            field.changed.connect(lambda *_: self.lens_changed.emit())
        self.opening = QComboBox()
        for index, (key, text) in enumerate(OPENING_TEXTS.items()):
            self.opening.addItem("", key)
            self.texts.text(partial(self.opening.setItemText, index), text)
        self.opening.setCurrentIndex(self.opening.findData(rules.opening))
        self.opening.setMinimumHeight(36)
        self.opening.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.opening.installEventFilter(self)
        tip = "How the film begins, whichever clip comes first"
        self.texts.text(self.opening.setToolTip, tip)
        self.opening.currentIndexChanged.connect(lambda _: self.opening_changed.emit())
        self.heading(rows, "Opening").setBuddy(self.opening)
        rows.addWidget(self.opening)
        rows.addSpacing(16)
        self.again = QPushButton()
        self.texts.text(self.again.setText, "Analyze again …")
        self.again.clicked.connect(self.analysis_chosen)
        rows.addWidget(self.again)
        self.note(rows, "Your own edits are kept.")
        return page

    # Rows of a page

    def note(self, rows, text):
        label = muted()
        self.texts.text(label.setText, text)
        rows.addWidget(label)
        return label

    def heading(self, rows, text):
        label = self.note(rows, text)
        label.setContentsMargins(0, 8, 0, 0)
        return label

    def slider(self, rows, label, unit, low, high, value, **steps):
        field = ValueSlider(unit, low, high, value, **steps)
        self.texts.text(field.name, label)
        rows.addWidget(field)
        return field

    def choice(self, rows, label, options):
        self.heading(rows, label)
        row = ButtonRow(options, columns=2)
        for key, button in row.buttons.items():
            self.texts.text(button.setText, options[key])
            self.texts.text(button.setAccessibleDescription, label)
        rows.addWidget(row)
        return row

    def eventFilter(self, widget, event):
        """The wheel scrolls the settings; it must not change one on the way."""
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return super().eventFilter(widget, event)

    # In step with the project

    def rules(self, current):
        values = {name: field.value() for name, field in self.fields.items()}
        return replace(current, **values, opening=self.opening.currentData())

    def show_rules(self, rules):
        for name, field in self.fields.items():
            field.show_value(getattr(rules, name))
        self.opening.blockSignals(True)
        self.opening.setCurrentIndex(self.opening.findData(rules.opening))
        self.opening.blockSignals(False)

    def show_clip(self, clip):
        self.yaw.show_value(angle_delta(clip.yaw_at(clip.start), 0))
        self.zoom.show_value(clip.zoom)
        for row, key in ((self.view, clip.view), (self.transition, clip.transition)):
            row.blockSignals(True)
            row.choose(key)
            row.blockSignals(False)

    def set_enabled(self, idle, ready, row, first):
        """``row`` is the selected clip or -1; ``first`` whether it begins the film."""
        for field in (*self.fields.values(), self.opening):
            field.setEnabled(idle)
        self.again.setEnabled(ready)
        self.row = row
        for widget in (self.yaw, self.zoom, self.view, self.transition, *self.trims):
            widget.setEnabled(ready and row >= 0)
        if first:
            self.transition.setEnabled(False)
        self.hint.setVisible(row < 0)
        self.opening_note.setVisible(first)
        self.name_page()
