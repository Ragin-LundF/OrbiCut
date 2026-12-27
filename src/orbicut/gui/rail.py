"""Rail of editing tools at the right edge; its first and last button open the panel."""

from functools import partial

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QToolButton, QVBoxLayout

from orbicut.gui.controls import set_tip
from orbicut.gui.icons import icon
from orbicut.gui.theme import ACCENT, BORDER, DISABLED, RAISED, TEXT

SHEET = f"""
QToolButton {{
    background: transparent; border: 2px solid transparent; border-radius: 8px;
    font-size: 11px; padding: 4px 0; min-width: 72px; max-width: 72px;
    min-height: 44px; max-height: 44px;
}}
QToolButton:hover, QToolButton:checked {{ background: {RAISED}; }}
QToolButton:pressed {{ background: {BORDER}; padding-top: 5px; padding-bottom: 3px; }}
QToolButton:checked {{ color: {ACCENT}; font-weight: 600; }}
QToolButton:focus {{ border-color: {ACCENT}; }}
QToolButton:checked:focus {{ border-color: {TEXT}; }}
QToolButton:disabled {{ color: {DISABLED}; }}
QFrame#line {{ background: {BORDER}; margin: 0 12px; }}
"""


class Rail(QFrame):
    def __init__(self, window):
        super().__init__()
        self.editor = window
        self.setObjectName("card")
        self.setStyleSheet(SHEET)
        self.setFixedWidth(80)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(2, 8, 2, 8)
        self.column.setSpacing(4)
        clip = self.tool("adjust", "Clip", "Settings of this clip", "A")
        self.key_button = self.tool(
            "keyframe", "Keyframe", "Here the camera looks exactly as shown in the picture", "K"
        )
        self.follow_button = self.tool(
            "follow", "Follow", "Then click the group in the picture; G again cancels", "G"
        )
        self.remove = self.tool(
            "cut", "Cut out", "Press at the beginning and at the end of the part", "X"
        )
        line = QFrame()
        line.setObjectName("line")
        line.setFixedHeight(1)
        self.column.addWidget(line)
        self.undo_button = self.tool("undo", "Undo", "Undo", QKeySequence.StandardKey.Undo)
        self.redo_button = self.tool("redo", "Redo", "Redo", QKeySequence.StandardKey.Redo)
        self.column.addStretch(1)
        film = self.tool("all_clips", "All clips", "Camera for all clips")
        self.pages = {"clip": clip, "all": film}
        for page, button in self.pages.items():
            button.setCheckable(True)
            button.clicked.connect(partial(self.open_page, page))
        window.panel.turned.connect(self.show_page)
        self.show_page()
        self.follow_button.setCheckable(True)
        self.remove.setCheckable(True)
        self.key_button.clicked.connect(window.camera.set_key)
        self.follow_button.toggled.connect(window.camera.pick)
        self.remove.clicked.connect(window.editing.mark_removal)
        self.undo_button.clicked.connect(window.history.undo)
        self.redo_button.clicked.connect(window.history.redo)
        # These change the project; the pages can be looked at any time.
        self.buttons = [self.key_button, self.follow_button, self.remove]

    def tool(self, shape, name, tip, key=None):
        button = QToolButton()
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setIcon(icon(shape))
        button.setIconSize(QSize(20, 20))
        texts = self.editor.texts
        texts.text(button.setText, name)
        if key is not None:
            keys = QKeySequence(key)
            native = keys.toString(QKeySequence.SequenceFormat.NativeText)
            texts.text(partial(set_tip, button, native), tip)
            # Not button.setShortcut(): every change of a button's text would drop its shortcut.
            QShortcut(keys, self.editor, button.click)
        else:
            texts.text(button.setToolTip, tip)
        self.column.addWidget(button)
        return button

    def open_page(self, page):
        self.editor.panel.toggle(page)

    def show_page(self):
        for page, button in self.pages.items():
            button.setChecked(self.editor.panel.page == page)
