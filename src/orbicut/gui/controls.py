"""Settings that dialogs and the panel share: sliders with their value, rows of buttons."""

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


def muted(text=""):
    label = QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    return label


def set_tip(button, key, text):
    button.setToolTip(f"{text}  ({key})")


class ButtonRow(QWidget):
    """One of several options; Tab reaches the row, the arrow keys choose in it."""

    changed = Signal()

    def __init__(self, options, chosen=None, columns=None):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        columns = columns or len(options)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for n, (key, text) in enumerate(options.items()):
            button = QPushButton(text)
            button.setCheckable(True)
            button.setAutoDefault(False)  # Enter confirms the dialog
            self.group.addButton(button)
            self.buttons[key] = button
            grid.addWidget(button, n // columns, n % columns)
            grid.setColumnStretch(n % columns, 1)
        self.choose(chosen if chosen in options else next(iter(options)))
        self.group.buttonToggled.connect(lambda _, on: on and self.changed.emit())

    def choose(self, key):
        self.buttons[key].setChecked(True)

    def chosen(self):
        return next(key for key, button in self.buttons.items() if button.isChecked())


class ValueSlider(QWidget):
    """A slider below its name and value.

    It keeps a value between two steps as it is until the user moves the slider.
    """

    changed = Signal(float, bool)  # the value; whether the same drag or key press goes on

    def __init__(self, unit, low, high, value, step=1, decimals=0):
        super().__init__()
        self.unit, self.low, self.high = unit, low, high
        self.step, self.decimals = step, decimals
        self.label, self.number = QLabel(), QLabel()
        self.label.setObjectName("muted")
        self.slider = GestureSlider()
        self.slider.setRange(round(low / step), round(high / step))
        self.slider.setPageStep(max(1, round((high - low) / step / 10)))
        self.slider.valueChanged.connect(self.moved)
        self.label.setBuddy(self.slider)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(self.label, 1)
        head.addWidget(self.number)
        box.addLayout(head)
        box.addWidget(self.slider)
        self.show_value(value)

    def name(self, text):
        self.label.setText(text)
        self.slider.setAccessibleName(text)

    def value(self):
        return self.exact

    def text(self):
        return self.number.text()

    def setValue(self, value):
        value = min(max(value, self.low), self.high)
        if value != self.exact:
            self.show_value(value)
            self.changed.emit(value, False)

    def show_value(self, value):
        """Display a value without reporting it; what the user does next is a new change."""
        self.slider.blockSignals(True)
        self.slider.setValue(round(value / self.step))
        self.slider.blockSignals(False)
        self.slider.changed_before = False
        self.exact = value
        self.describe()

    def moved(self, position):
        self.exact = round(position * self.step, 2)
        self.describe()
        continued = self.slider.held and self.slider.changed_before
        self.slider.changed_before = True
        self.changed.emit(self.exact, continued)

    def describe(self):
        text = self.locale().toString(float(self.exact), "f", self.decimals) + self.unit
        self.number.setText(text)
        self.slider.setAccessibleDescription(text)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.LocaleChange:
            self.describe()


class GestureSlider(QSlider):
    """Knows whether the mouse or a key is still held, so that one drag is one change."""

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.held = self.changed_before = False
        self.setMinimumHeight(24)

    def hold(self, held):
        self.held, self.changed_before = held, False

    def mousePressEvent(self, event):
        self.hold(True)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.hold(False)

    def keyPressEvent(self, event):
        if not event.isAutoRepeat():
            self.hold(True)
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        super().keyReleaseEvent(event)
        if not event.isAutoRepeat():
            self.hold(False)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.hold(False)

    def wheelEvent(self, event):
        event.ignore()  # the wheel scrolls the settings; it must not change one on the way
