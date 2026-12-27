"""Picture, timeline and small building blocks of the main window."""

import cv2
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel, QScrollBar, QWidget

from orbicut.analysis.motion import BOTTOM, HEIGHT, TOP, WIDTH
from orbicut.analysis.tracking import LEFT, RIGHT
from orbicut.gui.theme import (
    ACCENT,
    BORDER,
    CLIP,
    MUTED,
    REMOVE,
    REVIEW,
    SURFACE,
    TEXT,
    WISH,
)
from orbicut.i18n import tr
from orbicut.project.editing import film_duration, film_time, move_edge
from orbicut.project.model import REVIEW as REVIEW_LABEL


def clock(seconds: float) -> str:
    # Round first so 59.999 becomes 01:00.00 instead of 00:60.00.
    minutes, rest = divmod(round(seconds * 100), 6000)
    return f"{minutes:02d}:{rest / 100:05.2f}"


class Preview(QLabel):
    """The picture; reports drags, or the next click while ``picking``.

    Positions and distances are parts of its width and height.
    """

    picked = Signal(float, float)
    dragged = Signal(float, float)
    resized = Signal()
    last = None
    picking = False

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
        if note:
            size = image.deviceIndependentSize()
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint_notes(painter, size.width(), size.height(), note, box, points)
            painter.end()
        self.setPixmap(QPixmap.fromImage(image))


class Timeline(QWidget):
    """The film as it will be exported: removed parts leave no gap, only a small mark.

    ``time`` and ``mark`` are source times, ``seek`` reports a time in the film. It shows the
    whole film, or ``span`` seconds of it from ``left`` on.
    """

    seek = Signal(float)
    peeked = Signal(float)  # source time to show while an edge is dragged
    trimmed = Signal(int, bool, float)  # row, end instead of start, new source time
    RULER = 22
    GRIP = 5  # pixels inside a clip where its edge can be taken
    SHORTEST_SPAN = 2.0  # seconds

    def __init__(self):
        super().__init__()
        self.project = None
        self.time = 0.0
        self.selected = -1
        self.mark = None  # where the part to remove begins
        self.editable = True
        self.span = None  # seconds shown; None is the whole film, however long it becomes
        self.left = 0.0
        self.bar = QScrollBar(Qt.Orientation.Horizontal, self)
        self.bar.setObjectName("timeline")
        self.bar.hide()
        self.bar.valueChanged.connect(lambda value: self.scroll_to(value / 1000))
        self.taken = None  # position, row, end or start, source time and view of a taken edge
        self.draft = None  # the clips as they would be if the edge were dropped now
        self.setFixedHeight(92)
        self.setMouseTracking(True)

    def set_time(self, time):
        """Move the position; the view turns the page when the position runs out of it."""
        followed = self.shows(self.time)
        self.time = time
        if followed:
            self.reveal()
        self.update_bar()
        self.update()

    def view(self):
        """First film time shown and pixels per second."""
        if self.taken:
            return self.taken[-1]  # a taken edge must stay under the mouse
        duration = film_duration(self.project.clips) if self.project else 0
        span = min(self.span or duration, duration)
        return max(0.0, min(self.left, duration - span)), self.width() / span if span else 0.0

    def shows(self, time):
        """Whether a source time is in view; a pixel outside is only rounding."""
        if not self.project:
            return True
        left, scale = self.view()
        return -1 <= (film_time(self.project.clips, time) - left) * scale <= self.width() + 1

    def reveal(self):
        """Bring the position into view, with most of the room after it."""
        if self.taken or self.span is None or self.shows(self.time):
            return
        self.scroll_to(film_time(self.project.clips, self.time) - self.span / 10)

    def scroll_to(self, left):
        if self.taken or not self.project:
            return
        self.left = left
        self.left = self.view()[0]
        self.update_bar()
        self.update()

    def zoom(self, factor, x=None):
        """Show ``factor`` times less of the film; what lies at ``x`` stays there.

        Without ``x`` the current position stays, or the middle if the position is out of view.
        """
        duration = film_duration(self.project.clips) if self.project else 0
        if self.taken or not duration:
            return
        left, scale = self.view()
        if x is None:
            x = self.width() / 2
            if self.shows(self.time):
                x = (film_time(self.project.clips, self.time) - left) * scale
        fixed = left + x / scale
        span = max(self.SHORTEST_SPAN, self.width() / scale / factor)
        self.span = span if span < duration else None
        self.scroll_to(fixed - x / self.view()[1])

    def show_all(self):
        self.span, self.left = None, 0.0
        self.update_bar()
        self.update()

    def update_bar(self):
        left, scale = self.view()
        shown = self.width() / scale if scale else 0
        duration = film_duration(self.project.clips) if self.project else 0
        self.bar.setVisible(duration - shown > 1e-6)
        self.bar.blockSignals(True)
        self.bar.setRange(0, round(max(0, duration - shown) * 1000))
        self.bar.setPageStep(round(shown * 1000))
        self.bar.setSingleStep(round(shown * 100))
        self.bar.setValue(round(left * 1000))
        self.bar.blockSignals(False)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.bar.setGeometry(4, self.height() - 7, self.width() - 8, 6)
        self.update_bar()

    def wheelEvent(self, event):
        """Scroll sideways; with Ctrl, or Cmd on a Mac, zoom at the mouse."""
        turned = event.angleDelta()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom(1.002 ** turned.y(), event.position().x())
        elif self.span is None:
            event.ignore()
            return
        else:
            moved = turned if event.pixelDelta().isNull() else event.pixelDelta()
            pixels = moved.x() if abs(moved.x()) > abs(moved.y()) else moved.y()
            left, scale = self.view()
            self.scroll_to(left - pixels / scale)
        event.accept()

    def event(self, event):
        if (
            event.type() == QEvent.Type.NativeGesture
            and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture
        ):
            self.zoom(max(0.1, 1 + event.value()), event.position().x())
            return True
        return super().event(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(SURFACE))
        painter.drawRoundedRect(self.rect(), 10, 10)
        if not self.project:
            painter.setPen(QColor(MUTED))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("No clips yet"))
            return
        clips = self.draft or self.project.clips
        duration = film_duration(clips)
        if not duration:
            painter.setPen(QColor(MUTED))
            text = tr("Everything is removed · undo or tick a clip in the table")
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, text)
            return
        left, scale = self.view()
        # From here on x counts from the beginning of the film.
        painter.translate(-left * scale, 0)
        self.paint_ruler(painter, scale, left, duration)
        start, joins = 0.0, set()
        for row, clip in enumerate(clips):
            if clip.enabled:
                end = start + clip.end - clip.start
                if end >= left and (start - left) * scale <= self.width():
                    self.paint_clip(painter, clip, start, scale, row == self.selected, left)
                start = end
            else:
                joins.add(start * scale)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(REVIEW))
        for x in joins:
            top = self.RULER + 2
            painter.drawPolygon([QPointF(x - 4, top), QPointF(x + 4, top), QPointF(x, top + 6)])
        x = film_time(clips, self.time) * scale
        if self.mark is not None:
            start = film_time(clips, self.mark) * scale
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(REMOVE))
            painter.drawRect(QRectF(min(x, start), self.RULER + 4, max(2, abs(x - start)), 58))
        painter.setPen(QPen(QColor(TEXT), 2))
        painter.drawLine(QPointF(x, 4), QPointF(x, self.height() - 4))

    def paint_ruler(self, painter, scale, first, duration):
        steps = (1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600)
        step = next((n for n in steps if n * scale >= 70), steps[-1])
        # One more, because the text of a line stands before it.
        last = min(int(duration), int(first + self.width() / scale) + step)
        for second in range(max(1, int(first // step)) * step, last + 1, step):
            x = second * scale
            painter.setPen(QColor(BORDER))
            painter.drawLine(QPointF(x, 14), QPointF(x, self.RULER))
            painter.setPen(QColor(MUTED))
            label = QRectF(x - 60, 3, 56, 16)
            painter.drawText(label, Qt.AlignmentFlag.AlignRight, clock(second)[:-3])

    def paint_clip(self, painter, clip, start, scale, selected, left):
        """Paint a clip that begins at ``start`` in the film; its text stays right of ``left``."""
        width = (clip.end - clip.start) * scale
        gap = 1 if width > 6 else 0
        rect = QRectF(start * scale + gap, self.RULER + 4, max(1, width - 2 * gap), 58)
        color = WISH if clip.pinned else REVIEW if clip.label == REVIEW_LABEL else CLIP
        painter.setPen(QPen(QColor(TEXT), 2) if selected else Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(rect, 5 if gap else 0, 5 if gap else 0)
        room = QRectF(rect)
        room.setLeft(max(rect.left(), left * scale))
        if room.width() > 68:
            painter.setPen(QColor(TEXT))
            text = f"{tr(clip.label)}\n{clip.end - clip.start:.1f} s"
            painter.drawText(room.adjusted(9, 8, -6, -6), Qt.AlignmentFlag.AlignLeft, text)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(TEXT))
        for key in clip.keyframes:
            if key.user:
                painter.drawEllipse(
                    QPointF((start + key.time - clip.start) * scale, rect.bottom() - 9), 4, 4
                )

    def edge_at(self, x):
        """Row and side of the clip edge at a position; None if there is none to take."""
        if not self.project or not self.editable:
            return None
        first, scale = self.view()
        right = -first * scale
        for row, clip in enumerate(self.project.clips):
            if clip.enabled:
                width = (clip.end - clip.start) * scale
                left, right = right, right + width
                # Leave room between the edges of a clip to click on it.
                if width >= 3 * self.GRIP:
                    if left <= x < left + self.GRIP:
                        return row, False
                    if right - self.GRIP < x <= right:
                        return row, True
        return None

    def mousePressEvent(self, event):
        if not self.project:
            return
        x = event.position().x()
        edge = self.edge_at(x) if event.button() == Qt.MouseButton.LeftButton else None
        if edge:
            row, at_end = edge
            clip = self.project.clips[row]
            time = clip.end if at_end else clip.start
            self.taken = (x, row, at_end, time, self.view())
        else:
            self.seek_to(x)

    def seek_to(self, x):
        left, scale = self.view()
        self.seek.emit(left + x / scale if scale else 0.0)

    def mouseMoveEvent(self, event):
        x = event.position().x()
        if not self.taken:
            edge = self.edge_at(x)
            self.setCursor(Qt.CursorShape.SizeHorCursor if edge else Qt.CursorShape.ArrowCursor)
            return
        if self.draft is None and abs(x - self.taken[0]) < 3:
            return  # still a click
        self.draft = list(self.project.clips)
        row, at_end, time = self.dragged_to(x)
        fps = self.project.fps
        clip = self.draft[move_edge(self.draft, row, at_end, time, fps)]
        self.peeked.emit(clip.end - 1 / fps if at_end else clip.start)
        self.update()

    def dragged_to(self, x):
        pressed, row, at_end, time, view = self.taken
        return row, at_end, time + (x - pressed) / view[1]

    def mouseReleaseEvent(self, event):
        if not self.taken or event.button() != Qt.MouseButton.LeftButton:
            return
        x, moved, target = self.taken[0], self.draft is not None, None
        if moved:
            target = self.dragged_to(event.position().x())
        self.let_go()
        if moved:
            self.trimmed.emit(*target)
        else:
            self.seek_to(x)

    def let_go(self):
        """Forget a taken edge, for example because the clips changed meanwhile."""
        self.taken = self.draft = None
        self.update()


# Part of the picture in which a group is followed: center and size, from 0 to 1.
BOX_WIDTH = (RIGHT - LEFT) / WIDTH
BOX_HEIGHT = (BOTTOM - TOP) / HEIGHT
TRACKED = (0.5, (TOP + BOTTOM) / 2 / HEIGHT)


def paint_notes(painter, width, height, note, box, points):
    """Corners around the followed group, the points found on it, and a line of text."""
    accent = QColor(ACCENT)
    if box:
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
    text = painter.fontMetrics().horizontalAdvance(note)
    badge = QRectF(14, 14, text + 40, 30)
    painter.setBrush(QColor(0, 0, 0, 170))
    painter.drawRoundedRect(badge, 15, 15)
    painter.setBrush(accent)
    painter.drawEllipse(QPointF(30, 29), 4, 4)
    painter.setPen(QColor(TEXT))
    painter.drawText(badge.adjusted(27, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, note)
