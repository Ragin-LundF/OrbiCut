"""The whole film as one thin line: where it stands, what needs a look, what is removed."""

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSlider

from orbicut.gui.theme import ACCENT, BACKGROUND, BORDER, CHECK, DISABLED, REMOVED, TEXT, YOURS
from orbicut.gui.widgets import clip_state
from orbicut.project.editing import film_duration


class Scrubber(QSlider):
    """Its value is the position in the film in milliseconds.

    Installed as event filter of the timeline it stays in step with the clips and the part in view.
    """

    EDGE = 10  # room for the handle beside the line
    LINE, TALL = 6, 14

    def __init__(self, editor):
        super().__init__(Qt.Orientation.Horizontal)
        self.editor = editor
        self.setFixedHeight(28)
        self.setSingleStep(1000)
        self.setPageStep(5000)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def eventFilter(self, timeline, event):
        if event.type() == QEvent.Type.Paint:
            self.update()
        return False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.move_to(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.move_to(event.position().x())

    def mouseReleaseEvent(self, event):
        pass  # the position is already there

    def wheelEvent(self, event):
        event.ignore()

    def move_to(self, x):
        share = (x - self.EDGE) / max(1, self.width() - 2 * self.EDGE)
        self.setValue(round(max(0.0, min(1.0, share)) * self.maximum()))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        width, middle = self.width() - 2 * self.EDGE, self.height() / 2
        painter.translate(self.EDGE, 0)

        def bar(x, length, height, color):
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(x, middle - height / 2, length, height), 1.5, 1.5)

        bar(0, width, self.LINE, BORDER)
        clips = self.editor.project.clips if self.editor.project else []
        duration = film_duration(clips)
        if not duration:
            return
        scale = width / duration
        played = self.value() / max(1, self.maximum()) * width
        bar(0, played, self.LINE, ACCENT if self.isEnabled() else DISABLED)
        start, yours, checks, joins = 0.0, [], [], set()
        for clip in clips:
            if not clip.enabled:
                joins.add(round(start * scale))
                continue
            length = clip.end - clip.start
            color = clip_state(clip)[1]
            if color in (YOURS, CHECK):
                # Also a short clip in a long film must be seen.
                (yours if color == YOURS else checks).append((start * scale, length * scale))
            start += length
        for x, length in yours:
            bar(x, max(2, length), self.LINE, YOURS)
        for x, length in checks:
            bar(x, max(2, length), self.TALL, CHECK)
        painter.setBrush(QColor(REMOVED))
        for x in joins:
            painter.drawPolygon([QPointF(x - 4, 0), QPointF(x + 4, 0), QPointF(x, 6)])
        self.paint_view(painter, scale)
        handle = QPointF(played, middle)
        if self.hasFocus():
            painter.setBrush(QColor(ACCENT))
            painter.drawEllipse(handle, 10, 10)
        painter.setBrush(QColor(BACKGROUND))
        painter.drawEllipse(handle, 8, 8)
        painter.setBrush(QColor(TEXT if self.isEnabled() else DISABLED))
        painter.drawEllipse(handle, 6, 6)

    def paint_view(self, painter, scale):
        """Frame the part of the film that the timeline shows, unless it shows all of it."""
        timeline = self.editor.timeline
        if timeline.span is None:
            return
        left, pixels = timeline.view()
        length = max(10, timeline.width() / pixels * scale) if pixels else 0
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(TEXT), 1.5))
        painter.drawRoundedRect(QRectF(left * scale, 4, length, self.height() - 8), 4, 4)
        painter.setPen(Qt.PenStyle.NoPen)
