"""Top row of the window: the project menu, the open video, the running job, save and export."""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import (
    QActionGroup,
    QColor,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QPushButton, QWidget

from orbicut.gui.elided_label import ElidedLabel
from orbicut.gui.icons import icon
from orbicut.gui.job_strip import JobStrip
from orbicut.gui.shortcuts_dialog import ShortcutsDialog
from orbicut.gui.theme import ACCENT, ARROWS, BORDER, CHECK, DISABLED, HOVER, RAISED
from orbicut.gui.widgets import text_button
from orbicut.i18n import LANGUAGES, tr

SHEET = f"""
QPushButton#flat {{ background: transparent; }}
QPushButton#flat:hover {{ background: {RAISED}; }}
QPushButton#flat:disabled {{ border-color: transparent; }}
QPushButton#flat::menu-indicator {{
    image: url("{ARROWS}/arrow_down.svg"); width: 14px; height: 14px;
    subcontrol-origin: padding; subcontrol-position: right center; right: 8px;
}}
QMenu {{ background: {RAISED}; border: 1px solid {BORDER}; padding: 6px; }}
QMenu::item {{ padding: 9px 24px 9px 28px; border-radius: 8px; }}
QMenu::item:selected {{ background: {HOVER}; }}
QMenu::item:disabled {{ color: {DISABLED}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 6px 8px; }}
"""


class Header(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.setFixedHeight(56)
        self.setStyleSheet(SHEET)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 16, 0)
        row.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(icon("logo", ACCENT).pixmap(QSize(24, 24), self.devicePixelRatioF()))
        row.addWidget(logo)
        title = QLabel("Orbicut")
        title.setObjectName("title")
        row.addWidget(title)
        self.menu_button = QPushButton()
        self.menu_button.setObjectName("flat")
        self.menu_button.setStyleSheet("padding-right: 30px;")
        window.texts.text(self.menu_button.setText, "Project")
        self.menu_button.setMenu(self.build_menu(window))
        row.addWidget(self.menu_button)
        self.source_label = ElidedLabel()
        row.addWidget(self.source_label, 1)
        self.strip = JobStrip(window)
        row.addWidget(self.strip)
        self.save = text_button(window.texts, "Save", window.files.save)
        self.save.setObjectName("flat")
        self.save.setLayoutDirection(Qt.LayoutDirection.RightToLeft)  # the dot follows the text
        self.save.setIconSize(QSize(14, 8))
        QShortcut(QKeySequence(QKeySequence.StandardKey.Save), window, self.save.click)
        window.texts.text(lambda _: self.show_dirty(window.dirty), "Unsaved changes")
        row.addWidget(self.save)
        self.export = text_button(window.texts, "Export…", window.files.export_film)
        self.export.setObjectName("primary")
        row.addWidget(self.export)
        self.buttons = [self.menu_button, self.save, self.export]

    def build_menu(self, window):
        menu = QMenu(self)
        self.open_video = self.add_action(menu, "Open video", window.files.open_video)
        self.open_project = self.add_action(menu, "Open project", window.files.load)
        self.analyze_again = self.add_action(menu, "Analyze again …", window.analysis.start)
        menu.addSeparator()
        languages = menu.addMenu("")
        window.texts.text(languages.setTitle, "Language")
        self.languages = QActionGroup(self)
        for code, name in LANGUAGES.items():
            action = languages.addAction(name)
            action.setCheckable(True)
            action.setData(code)
            self.languages.addAction(action)
        self.languages.triggered.connect(lambda action: window.change_language(action.data()))
        self.shortcuts = self.add_action(menu, "Keyboard shortcuts", self.show_shortcuts)
        self.shortcuts.setShortcut("?")
        self.shortcuts.setShortcutVisibleInContextMenu(True)
        window.addAction(self.shortcuts)  # the key also works while the header is hidden
        return menu

    def add_action(self, menu, text, start):
        action = menu.addAction("")
        self.window_.texts.text(action.setText, text)
        action.triggered.connect(lambda: start())
        return action

    def show_shortcuts(self):
        ShortcutsDialog(self.window_).exec()

    def show_language(self, code):
        for action in self.languages.actions():
            action.setChecked(action.data() == code)

    def show_state(self, idle, opened, planned):
        """What is possible now: with no job running, a project open and clips to work on."""
        self.menu_button.setEnabled(idle)
        self.analyze_again.setVisible(planned)
        self.save.setEnabled(idle and opened)
        self.export.setEnabled(idle and planned)

    def show_dirty(self, dirty):
        """A dot behind the text; its place is kept free, so that nothing moves."""
        self.save.setIcon(dot(CHECK if dirty else "transparent"))
        tip = (
            tr("Save")
            + "  ("
            + QKeySequence(QKeySequence.StandardKey.Save).toString(
                QKeySequence.SequenceFormat.NativeText
            )
            + ")"
        )
        self.save.setToolTip(f"{tr('Unsaved changes')} · {tip}" if dirty else tip)
        self.save.setAccessibleDescription(tr("Unsaved changes") if dirty else "")


def dot(color):
    pixmap = QPixmap(28, 16)  # with some room before the dot
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(QRectF(12, 0, 16, 16))
    painter.end()
    result = QIcon()
    for mode in (QIcon.Mode.Normal, QIcon.Mode.Disabled):
        result.addPixmap(pixmap, mode)
    return result
