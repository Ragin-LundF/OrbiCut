"""Playback below the picture: position in the film, play and jumps, full screen."""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSlider,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from orbicut.gui.icons import icon
from orbicut.gui.scrubber import Scrubber
from orbicut.gui.theme import BACKGROUND, BORDER
from orbicut.gui.widgets import clock
from orbicut.i18n import tr

# With these a slider or a group of buttons is operated as well.
MOVES = (
    Qt.Key.Key_Left,
    Qt.Key.Key_Right,
    Qt.Key.Key_Up,
    Qt.Key.Key_Down,
    Qt.Key.Key_Home,
    Qt.Key.Key_End,
)

CARD = f"""QFrame#deck {{
    background: rgba(18, 23, 31, 0.94); border: 1px solid {BORDER}; border-radius: 20px;
}}"""


class Deck(QFrame):
    def __init__(self, window):
        super().__init__()
        self.editor = window
        self.setObjectName("deck")
        self.rows = QVBoxLayout(self)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(8)
        self.buttons = []  # these need an open project and no running job
        self.shortcuts = []  # these only an open project
        self.rows.addLayout(self.build_scrubber())
        self.rows.addLayout(self.build_transport())
        for keys, seconds in (("Left", -1), ("Right", 1), ("Shift+Left", -5), ("Shift+Right", 5)):
            self.shortcut(keys, lambda seconds=seconds: window.viewer.step(seconds), repeat=True)
        window.installEventFilter(self)
        for button in window.header.findChildren(QPushButton):
            # A click must not leave the focus there, or the space bar would press it again.
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def build_scrubber(self):
        row = QHBoxLayout()
        row.setSpacing(12)
        self.slider = Scrubber(self.editor)
        self.editor.texts.text(self.slider.setAccessibleName, "Position in the film")
        self.slider.valueChanged.connect(self.editor.viewer.show_frame)
        self.time_label = self.build_time("time", Qt.AlignmentFlag.AlignLeft)
        self.length_label = self.build_time("muted", Qt.AlignmentFlag.AlignRight)
        row.addWidget(self.time_label)
        row.addWidget(self.slider, 1)
        row.addWidget(self.length_label)
        return row

    def build_time(self, style, side):
        label = QLabel(clock(0))
        label.setObjectName(style)
        # Room for a film of hours, so that nothing beside it moves at one hour.
        label.ensurePolished()
        label.setMinimumWidth(label.fontMetrics().horizontalAdvance("0:00:00.00"))
        label.setAlignment(side | Qt.AlignmentFlag.AlignVCenter)
        return label

    def build_transport(self):
        window, viewer = self.editor, self.editor.viewer
        self.repeat = self.build_button("repeat", "Repeat the selected clip")
        self.repeat.setCheckable(True)
        self.repeat.setChecked(True)
        before = [
            self.build_button("go_start", "Go to the start", viewer.jump_start, "Home", "Shift+J"),
            self.build_button("back30", "Back 30 seconds", lambda: viewer.jump_by(-30), "J"),
            self.build_button("chap_prev", "Previous chapter", viewer.jump_previous, ","),
        ]
        self.play = self.build_button("play", None, viewer.toggle_play)
        self.play.setObjectName("play")
        self.play.setIconSize(QSize(28, 28))
        self.play_key = self.shortcut("Space", self.play.click)
        self.stop = self.build_button(
            "stop", "Stop and return to where playing began", viewer.stop, "S"
        )
        after = [
            self.stop,
            self.build_button("chap_next", "Next chapter", viewer.jump_next, "."),
            self.build_button("fwd30", "Forward 30 seconds", lambda: viewer.jump_by(30), "L"),
            self.build_button("go_end", "Go to the end", viewer.jump_end, "End", "Shift+L"),
        ]
        self.transport = [*before, self.play, *after]
        # The two halves are equally wide, so that play stands in the middle of the picture.
        left, right = QHBoxLayout(), QHBoxLayout()
        for half in (left, right):
            half.setSpacing(8)
        left.addWidget(self.repeat)
        left.addStretch()
        for button in before:
            left.addWidget(button)
        for button in after:
            right.addWidget(button)
        right.addStretch()
        self.full_button = QPushButton()
        self.full_button.setObjectName("icon")
        self.full_button.setIcon(icon("fullscreen"))
        self.full_button.clicked.connect(window.full_screen.toggle)
        QShortcut(QKeySequence("F"), window, self.full_button.click)
        right.addWidget(self.full_button)
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addLayout(left, 1)
        row.addWidget(self.play)
        row.addLayout(right, 1)
        return row

    def build_button(self, shape, name=None, action=None, *keys):
        button = QPushButton(icon(shape), "")
        button.setObjectName("icon")
        if name:
            self.editor.texts.text(lambda text: describe(button, text, *keys), name)
        if action:
            button.clicked.connect(lambda _: action())
        for key in keys:
            self.shortcut(key, button.click)
        self.buttons.append(button)
        return button

    def shortcut(self, keys, action, repeat=False):
        shortcut = QShortcut(QKeySequence(keys), self.editor, action)
        shortcut.setAutoRepeat(repeat)
        self.shortcuts.append(shortcut)
        return shortcut

    def eventFilter(self, window, event):
        """Leave a key to the control that has the focus; text fields see to that themselves."""
        if event.type() == QEvent.Type.ShortcutOverride:
            focus = self.editor.focusWidget()
            if event.key() == Qt.Key.Key_Space:
                needed = focus is not None and self.editor.header.isAncestorOf(focus)
            elif isinstance(focus, QAbstractButton):
                needed = event.key() in MOVES and focus.group() is not None
            else:
                needed = event.key() in MOVES and isinstance(focus, QAbstractSlider | QComboBox)
                needed = needed and focus is not self.slider
            if needed:
                event.accept()
                return True
        return False

    def set_enabled(self, project, ready):
        """``ready`` is a project without a running job."""
        self.slider.setEnabled(project)
        for shortcut in self.shortcuts:
            shortcut.setEnabled(project)
        self.play_key.setEnabled(ready)  # otherwise the space bar belongs to Cancel, for example

    def set_floating(self, floating):
        """Be a card over the picture that also decides about the clip, or a row below it."""
        self.setStyleSheet(CARD if floating else "")
        self.rows.setContentsMargins(*((16, 12, 16, 12) if floating else (0, 0, 0, 0)))
        if floating:
            self.editor.picture.removeWidget(self)
        else:
            self.editor.picture.addWidget(self)
        decisions = self.editor.clip_list.decisions
        shown = not decisions.isHidden()
        if floating:
            self.rows.addWidget(decisions, 0, Qt.AlignmentFlag.AlignHCenter)
        else:
            self.editor.clip_list.layout().addWidget(decisions)
        decisions.setMinimumWidth(448 if floating else 0)
        decisions.setVisible(shown)  # a new parent hides it

    def name_buttons(self):
        """Texts that depend on what the button would do next."""
        playing = self.editor.player.playing()
        self.play.setIcon(icon("pause" if playing else "play", BACKGROUND))
        describe(self.play, tr("Pause") if playing else tr("Play"), "Space")
        full = bool(self.editor.full_screen.covered)
        describe(self.full_button, tr("Leave full screen") if full else tr("Full screen"), "F")

    def seek(self, time):
        """Go to a time in the film, as if the slider had been moved there."""
        self.slider.setValue(int(time * 1000))

    def show_length(self, last):
        """``last`` is the film time of the last frame."""
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(0, int(last * 1000)))
        self.slider.blockSignals(False)
        self.slider.update()  # in full screen the timeline does not report changed clips

    def show_position(self, time, duration):
        self.slider.blockSignals(True)
        self.slider.setValue(round(time * 1000))
        self.slider.blockSignals(False)
        self.time_label.setText(clock(time))
        self.length_label.setText(clock(duration))


def describe(button, name, *keys):
    """Name a button without text; its tooltip also tells the keys as this computer writes them."""
    native = QKeySequence.SequenceFormat.NativeText
    shown = " / ".join(QKeySequence(key).toString(native) for key in keys)
    button.setAccessibleName(name)
    button.setToolTip(f"{name}  ({shown})" if shown else name)
