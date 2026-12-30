"""What the export and the analysis dialog share: frame and disclosure."""

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QTransform
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from orbicut.gui.controls import muted
from orbicut.gui.icons import icon
from orbicut.gui.theme import ACCENT, BACKGROUND, CHECK, MUTED, RAISED, REMOVED, SURFACE
from orbicut.i18n import tr

SHEET = f"""
QDialog, QScrollArea, QWidget#body {{ background: {SURFACE}; }}
QLineEdit {{ min-height: 30px; }}
QAbstractSpinBox {{ min-height: 25px; }}
QPushButton, QCheckBox {{ outline: none; }}
QCheckBox {{ border: 2px solid transparent; border-radius: 8px; padding: 4px; }}
QCheckBox:focus {{ border-color: {ACCENT}; }}
QCheckBox::indicator:unchecked {{
    border: 1px solid {MUTED}; border-radius: 3px; background: {BACKGROUND};
}}
QFrame#line {{ background: {RAISED}; }}
QPushButton#disclosure, QPushButton#disclosure:checked {{
    background: transparent; border-color: transparent;
}}
QPushButton#disclosure:hover {{ background: {RAISED}; }}
QPushButton#disclosure:focus {{ border-color: {ACCENT}; }}
QLabel#change {{ color: {ACCENT}; }}
QLabel#warning {{ color: {CHECK}; }}
QLabel#problem {{ color: {REMOVED}; }}
"""
# The title bar belongs to the system and is not part of the size of a dialog.
TITLE_BAR = 40


def line():
    result = QFrame()
    result.setObjectName("line")
    result.setFixedHeight(1)
    return result


class Disclosure(QPushButton):
    """A line that opens and closes the rarely needed settings below it."""

    def __init__(self, content):
        super().__init__()
        self.setObjectName("disclosure")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.content = content
        self.summary = QLabel()
        change = QLabel(tr("Change"))
        change.setObjectName("change")
        self.arrow = QLabel()
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 8, 0)
        row.addWidget(self.summary, 1)
        row.addWidget(change)
        row.addWidget(self.arrow)
        for label in (self.summary, change, self.arrow):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.toggled.connect(self.unfold)
        self.unfold(False)

    def describe(self, text):
        self.summary.setText(text)
        self.setAccessibleName(f"{text} · {tr('Change')}")

    def unfold(self, on):
        self.content.setVisible(on)
        pixmap = icon("menu_down", ACCENT).pixmap(20, 20)
        self.arrow.setPixmap(pixmap.transformed(QTransform().rotate(180)) if on else pixmap)


class OptionsDialog(QDialog):
    """Settings above buttons that stay visible when the settings do not fit the screen."""

    def __init__(self, window, title, heading, width):
        super().__init__(window)
        self.setWindowTitle(title)
        self.setLocale(window.locale())  # windows do not inherit it
        self.setMinimumWidth(width)
        self.resize(width, 1)  # without any size Qt would replace that of fit() when it appears
        self.setStyleSheet(SHEET)
        content = QWidget()
        content.setObjectName("body")
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(24, 20, 24, 16)
        self.body.setSpacing(8)
        title = QLabel(heading)
        title.setObjectName("heading")
        self.body.addWidget(title)
        self.body.addSpacing(8)
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.scroll, 1)

    def add_label(self, text, field):
        label = QLabel(text)
        label.setObjectName("muted")
        label.setBuddy(field)
        self.body.addSpacing(4)
        self.body.addWidget(label)

    def add_disclosure(self, content):
        self.body.addSpacing(4)
        self.body.addWidget(line())
        disclosure = Disclosure(content)
        self.body.addWidget(disclosure)
        self.body.addWidget(content)
        disclosure.toggled.connect(self.fit)
        return disclosure

    def add_note(self):
        """The line that explains a problem, or what will happen."""
        self.note = muted()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        # Two lines at any time, so that the dialog does not jump while typing.
        self.note.setMinimumHeight(2 * self.note.fontMetrics().lineSpacing() + 4)
        # A long file name without spaces must not make the settings wider than the dialog.
        self.note.setMinimumWidth(1)
        self.body.addWidget(self.note)

    def explain(self, problem, otherwise):
        """Say why it cannot start yet; without a problem it can."""
        self.start.setEnabled(not problem)
        self.note.setObjectName("problem" if problem else "muted")
        self.note.style().polish(self.note)
        self.note.setText(problem or otherwise)

    def add_buttons(self, text):
        """Last, so that Tab reaches the buttons after all settings."""
        self.body.addStretch(1)
        buttons = QDialogButtonBox()
        buttons.setContentsMargins(24, 12, 24, 16)
        self.start = buttons.addButton(text, QDialogButtonBox.ButtonRole.AcceptRole)
        self.start.setObjectName("primary")
        self.start.setDefault(True)
        cancel = buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        cancel.setAutoDefault(True)  # Enter on it must not start anything
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.layout().addWidget(line())
        self.layout().addWidget(buttons)
        return buttons

    def eventFilter(self, field, event):
        """For numbers: the wheel scrolls the settings; it must not change one on the way."""
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return super().eventFilter(field, event)

    def event(self, event):
        # Fonts and styles are final only now.
        if event.type() == QEvent.Type.Polish:
            self.fit()
        return super().event(event)

    def fit(self):
        """As high as the settings, but never higher than the screen."""
        available = self.screen().availableGeometry()
        width = max(self.width(), self.minimumWidth())
        content = self.scroll.widget()
        content.ensurePolished()
        self.body.activate()
        rest = self.layout().sizeHint().height() - self.scroll.sizeHint().height()
        content_height = (
            self.body.totalHeightForWidth(width)
            if self.body.hasHeightForWidth()  # only with texts that wrap
            else self.body.totalSizeHint().height()
        )
        height = content_height + rest
        self.resize(width, min(height, available.height() - TITLE_BAR))
        if self.isVisible():
            self.move(
                self.x(),
                max(
                    available.top(),
                    min(self.y(), available.bottom() - self.frameGeometry().height()),
                ),
            )
