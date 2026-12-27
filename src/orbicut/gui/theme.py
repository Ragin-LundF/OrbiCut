"""Dark editor look: one palette shared by the stylesheet and the painted timeline."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

BACKGROUND = "#12161d"
SURFACE = "#1b212b"
RAISED = "#28303d"
BORDER = "#364152"
TEXT = "#e8ecf3"
MUTED = "#9aa6b8"
DISABLED = "#667285"
ACCENT = "#2dd4bf"
ON_ACCENT = "#06201d"
CLIP = "#1f7a70"
REVIEW = "#93601a"
WISH = "#4f6fd0"
REMOVE = "#d0525a"

STYLESHEET = f"""
QWidget {{ font-size: 13px; }}
QLabel#title {{ font-size: 18px; font-weight: 700; }}
QLabel#heading {{ font-size: 14px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#time {{ font-size: 14px; font-weight: 600; }}
QLabel#preview {{
    background: #0a0d12; color: {MUTED}; border-radius: 10px; font-size: 15px;
}}
QFrame#card {{ background: {SURFACE}; border-radius: 10px; }}
QPushButton {{
    background: {RAISED}; border: 1px solid {BORDER}; border-radius: 7px; padding: 7px 14px;
}}
QPushButton:hover {{ background: {BORDER}; }}
QPushButton:pressed {{ background: {SURFACE}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: {ON_ACCENT}; }}
QPushButton:disabled {{ background: {SURFACE}; border-color: {RAISED}; color: {DISABLED}; }}
QPushButton#primary {{
    background: {ACCENT}; border-color: {ACCENT}; color: {ON_ACCENT}; font-weight: 600;
}}
QPushButton#primary:hover {{ background: #5eead4; }}
QPushButton#primary:focus {{ border-color: {TEXT}; }}
QPushButton#primary:disabled {{
    background: {SURFACE}; border-color: {RAISED}; color: {DISABLED};
}}
QTableWidget {{
    background: {SURFACE}; border: none; border-radius: 10px; gridline-color: transparent;
}}
QTableWidget::item {{ padding: 4px 10px; border-bottom: 1px solid {RAISED}; }}
QTableWidget::item:selected {{ background: {BORDER}; color: {TEXT}; }}
QTableWidget::indicator:unchecked {{
    border: 1px solid {MUTED}; border-radius: 3px; background: {BACKGROUND};
}}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: {SURFACE}; color: {MUTED}; border: none; padding: 7px 10px; font-weight: 600;
}}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {TEXT}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
}}
QSlider::handle:horizontal:focus {{ background: {ACCENT}; }}
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled {{
    background: {BORDER};
}}
QScrollBar#timeline {{ background: transparent; border: none; height: 6px; }}
QScrollBar#timeline::handle {{ background: {MUTED}; border-radius: 3px; min-width: 24px; }}
QScrollBar#timeline::handle:hover {{ background: {TEXT}; }}
QScrollBar#timeline::add-line, QScrollBar#timeline::sub-line {{ width: 0; }}
QPushButton#small {{ padding: 7px 11px; }}
QProgressBar {{ background: {RAISED}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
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
    app.setStyleSheet(STYLESHEET)
