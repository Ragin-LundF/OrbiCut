"""Dark editor look: one palette shared by the stylesheet and the painted timeline."""

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

BACKGROUND = "#090c11"
SURFACE = "#12171f"
RAISED = "#1c2330"
HOVER = "#28313f"
BORDER = "#323d4f"
TEXT = "#eef2f8"
MUTED = "#9aa7ba"
DISABLED = "#667285"
ACCENT = "#38e8c4"
ACCENT2 = "#5cc2ff"
ON_ACCENT = "#04201b"
# States of a clip; always shown together with a symbol and a word.
CHECK = "#ffc766"
YOURS = "#7f9cff"
REMOVED = "#e4636d"
SCROLL_HANDLE = "#8391a8"

GRADIENT = "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {}, stop:1 {})"
PRIMARY = GRADIENT.format(ACCENT, ACCENT2)
PRIMARY_HOVER = GRADIENT.format("#5ff0d3", "#7dd0ff")

# Stylesheets take pictures from files only.
ARROWS = Path(__file__).parent.as_posix()

# The border of a button is always there, so that the focus ring does not move anything.
STYLESHEET = f"""
QWidget {{ font-size: 13px; }}
QLabel#title {{ font-size: 17px; font-weight: 700; }}
QLabel#heading {{ font-size: 15px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#time {{ font-size: 15px; font-weight: 600; }}
QLabel#preview {{
    background: #000000; color: {MUTED}; border-radius: 12px; font-size: 15px;
}}
QFrame#card {{ background: {SURFACE}; border-radius: 12px; }}
QPushButton {{
    background: {RAISED}; border: 2px solid transparent; border-radius: 8px;
    padding: 6px 12px; min-height: 20px;
}}
QPushButton:hover {{ background: {HOVER}; }}
QPushButton:pressed {{ background: {BORDER}; padding-top: 7px; padding-bottom: 5px; }}
QPushButton:checked {{ border-color: {ACCENT}; color: {ACCENT}; font-weight: 600; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:checked:focus {{ border-color: {TEXT}; }}
QPushButton:disabled {{ background: {SURFACE}; border-color: {RAISED}; color: {DISABLED}; }}
QPushButton#icon {{
    padding: 8px; min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px;
}}
QPushButton#icon:pressed {{ padding-top: 9px; padding-bottom: 7px; }}
QPushButton#play {{
    background: {TEXT}; border-radius: 32px; padding: 0;
    min-width: 60px; max-width: 60px; min-height: 60px; max-height: 60px;
}}
QPushButton#play:hover {{ background: {ACCENT}; }}
QPushButton#play:hover:focus {{ border-color: {TEXT}; }}
QPushButton#play:pressed {{ padding-top: 2px; }}
QPushButton#play:disabled {{ background: {SURFACE}; }}
QPushButton#primary {{ background: {PRIMARY}; color: {ON_ACCENT}; font-weight: 700; }}
QPushButton#primary:hover, QPushButton#primary:pressed {{ background: {PRIMARY_HOVER}; }}
QPushButton#primary:focus {{ border-color: {TEXT}; }}
QPushButton#primary:disabled {{
    background: {SURFACE}; border-color: {RAISED}; color: {DISABLED};
}}
QLineEdit, QComboBox, QAbstractSpinBox {{
    background: {BACKGROUND}; border: 1px solid {BORDER}; border-radius: 8px; padding: 2px 8px;
}}
QComboBox::drop-down {{ border: none; width: 24px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ border: none; width: 20px; }}
QComboBox::down-arrow, QAbstractSpinBox::down-arrow {{
    image: url("{ARROWS}/arrow_down.svg"); width: 14px; height: 14px;
}}
QAbstractSpinBox::up-arrow {{ image: url("{ARROWS}/arrow_up.svg"); width: 14px; height: 14px; }}
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{ color: {DISABLED}; }}
QListView#clips {{ background: {SURFACE}; border: 2px solid transparent; border-radius: 8px; }}
QListView#clips[framed="true"] {{ border-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {TEXT}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
}}
QSlider::handle:horizontal:focus {{ background: {ACCENT}; }}
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled {{
    background: {BORDER};
}}
QScrollBar {{ background: {RAISED}; border: none; border-radius: 5px; }}
QScrollBar:vertical {{ width: 10px; }}
QScrollBar:horizontal {{ height: 10px; }}
QScrollBar::handle {{
    background: {SCROLL_HANDLE}; border: 2px solid {RAISED}; border-radius: 5px;
}}
QScrollBar::handle:hover {{ background: #b3bfd2; }}
QScrollBar::handle:vertical {{ min-height: 40px; }}
QScrollBar::handle:horizontal {{ min-width: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ background: {PRIMARY}; border-radius: 3px; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    # Also turns the native title bar and file dialogs dark.
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    palette = QPalette()
    role = QPalette.ColorRole
    for color, roles in {
        BACKGROUND: (role.Window, role.Base),
        SURFACE: (role.AlternateBase, role.ToolTipBase),
        RAISED: (role.Button,),
        TEXT: (role.WindowText, role.Text, role.ButtonText, role.ToolTipText),
        MUTED: (role.PlaceholderText,),
        ACCENT: (role.Highlight,),
        ON_ACCENT: (role.HighlightedText,),
    }.items():
        for item in roles:
            palette.setColor(item, QColor(color))
    for item in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, item, QColor(DISABLED))
    app.setPalette(palette)
    # Digits of equal width, so that a running time stands still, and a zero unlike an 8 or O.
    font = app.font()
    # The system font of a Mac keeps its slashed zero under another name.
    for feature in ("tnum", "ss06" if sys.platform == "darwin" else "zero"):
        font.setFeature(QFont.Tag(feature), 1)
    app.setFont(font)
    app.setStyleSheet(STYLESHEET)
