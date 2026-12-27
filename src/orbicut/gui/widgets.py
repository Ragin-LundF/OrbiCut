"""The picture and small building blocks that several parts of the main window share."""

import cv2
from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy

from orbicut.analysis.motion import BOTTOM, HEIGHT, TOP, WIDTH
from orbicut.analysis.tracking import LEFT, RIGHT
from orbicut.gui.theme import ACCENT, CHECK, REMOVED, YOURS
from orbicut.i18n import tr
from orbicut.project.model import CAMERA, FOLLOWED, REVIEW


def clock(seconds: float) -> str:
    # Round first so 59.999 becomes 01:00.00 instead of 00:60.00.
    minutes, rest = divmod(round(seconds * 100), 6000)
    hours, minutes = divmod(minutes, 60)
    # With hours, or 92:04 could be taken for two hours and four minutes.
    return f"{f'{hours}:' if hours else ''}{minutes:02d}:{rest / 100:05.2f}"


def clip_state(clip) -> tuple[str, str]:
    """Symbol and colour that stand for the state of a clip."""
    if not clip.enabled:
        return "✕", REMOVED
    if clip.pinned:
        return "◎" if clip.label == FOLLOWED else "◆", YOURS
    return ("!", CHECK) if clip.label == REVIEW else ("●", ACCENT)


def state_text(clip) -> str:
    """The word for the same state."""
    if not clip.enabled:
        return tr("Removed")
    return tr(CAMERA if clip.pinned and clip.label != FOLLOWED else clip.label)


def claim(event, *keys) -> bool:
    """Whether the event asks for one of the keys; the focused control then gets it, no shortcut."""
    wanted = event.type() == QEvent.Type.ShortcutOverride and event.key() in keys
    if wanted:
        event.accept()
    return wanted


def pinched(event) -> float | None:
    """How many times larger two fingers on a trackpad want it; None for any other event."""
    if (
        event.type() == QEvent.Type.NativeGesture
        and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture
    ):
        return max(0.1, 1 + event.value())
    return None


def text_button(texts, text, action) -> QPushButton:
    button = QPushButton()
    texts.text(button.setText, text)
    button.clicked.connect(action)
    return button


class Preview(QLabel):
    """The picture; reports drags, or the next click while ``picking``.

    Positions and distances are parts of its width and height.
    """

    picked = Signal(float, float)
    dragged = Signal(float, float)
    zoomed = Signal(float)  # how many times nearer
    resized = Signal()
    noted = Signal(object)  # the text that belongs to the picture shown, or None
    last = None
    picking = False

    def __init__(self):
        super().__init__()
        self.setObjectName("preview")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(480, 270)
        # Ignored: the picture follows the label size, never the other way round.
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event):
        size = self.pixmap().deviceIndependentSize()
        if event.button() != Qt.MouseButton.LeftButton or size.isEmpty():
            return
        x = (event.position().x() - self.width() / 2) / size.width() + 0.5
        y = (event.position().y() - self.height() / 2) / size.height() + 0.5
        if not (0 <= x < 1 and 0 <= y < 1):
            return
        if self.picking:
            self.picked.emit(x, y)
        else:
            self.last = event.position()

    def mouseMoveEvent(self, event):
        if self.last is None:
            return
        position = event.position()
        size = self.pixmap().deviceIndependentSize()
        step, self.last = position - self.last, position
        self.dragged.emit(step.x() / size.width(), step.y() / size.height())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.last = None

    def wheelEvent(self, event):
        self.zoomed.emit(1.002 ** event.angleDelta().y())
        event.accept()

    def event(self, event):
        if zoom := pinched(event):
            self.zoomed.emit(zoom)
            return True
        return super().event(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()

    def show_picture(self, view, note=None, box=None, points=()):
        """Show a picture; the notes are only for the operator and never exported."""
        ratio = self.devicePixelRatioF()
        rgb = cv2.cvtColor(view, cv2.COLOR_BGR2RGB)
        image = QImage(
            rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format.Format_RGB888
        ).copy()
        image.setDevicePixelRatio(ratio)
        if box:
            size = image.deviceIndependentSize()
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint_notes(painter, size.width(), size.height(), box, points)
            painter.end()
        self.setPixmap(QPixmap.fromImage(image))
        self.noted.emit(note)


# Part of the picture in which a group is followed: center and size, from 0 to 1.
BOX_WIDTH = (RIGHT - LEFT) / WIDTH
BOX_HEIGHT = (BOTTOM - TOP) / HEIGHT
TRACKED = (0.5, (TOP + BOTTOM) / 2 / HEIGHT)


def paint_notes(painter, width, height, box, points):
    """Corners around the followed group and the points found on it."""
    accent = QColor(ACCENT)
    w, h = BOX_WIDTH * width, BOX_HEIGHT * height
    x, y, arm = box[0] * width - w / 2, box[1] * height - h / 2, w / 5
    for color, thickness in ((QColor(0, 0, 0, 140), 5), (accent, 2.5)):
        painter.setPen(QPen(color, thickness))
        for cx, cy, dx, dy in (
            (x, y, arm, arm),
            (x + w, y, -arm, arm),
            (x, y + h, arm, -arm),
            (x + w, y + h, -arm, -arm),
        ):
            painter.drawLine(QPointF(cx, cy), QPointF(cx + dx, cy))
            painter.drawLine(QPointF(cx, cy), QPointF(cx, cy + dy))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(accent)
    for x, y in points:
        painter.drawEllipse(QPointF(x * width, y * height), 2.5, 2.5)
