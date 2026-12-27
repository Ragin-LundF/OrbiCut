"""The film as a row of clips: jump, zoom, scroll and drag the edges of clips."""

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QScrollBar, QWidget

from orbicut.gui.analysis_job import planned
from orbicut.gui.filmstrip import HEIGHT, TOP, paint_film
from orbicut.gui.theme import MUTED
from orbicut.i18n import tr
from orbicut.project.editing import film_duration, film_time, move_edge


class Timeline(QWidget):
    """The film as it will be exported: removed parts leave no gap, only a small mark.

    ``time`` and ``mark`` are source times, ``seek`` reports a time in the film. It shows the
    whole film, or ``span`` seconds of it from ``left`` on.
    """

    seek = Signal(float)
    peeked = Signal(float)  # source time to show while an edge is dragged
    trimmed = Signal(int, bool, float)  # row, end instead of start, new source time
    GRIP = 5  # pixels inside a clip where its edge can be taken
    SHORTEST_SPAN = 2.0  # seconds

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.project = None
        self.time = 0.0
        self.selected = -1
        self.mark = None  # where the part to remove begins
        self.editable = True
        self.span = None  # seconds shown; None is the whole film, however long it becomes
        self.left = 0.0
        self.bar = QScrollBar(Qt.Orientation.Horizontal, self)
        self.bar.hide()
        self.bar.valueChanged.connect(lambda value: self.scroll_to(value / 1000))
        self.taken = None  # position, row, end or start, source time and view of a taken edge
        self.draft = None  # the clips as they would be if the edge were dropped now
        self.setFixedHeight(TOP + HEIGHT + 12)  # the scroll bar lies below the clips
        editor.thumbnails.changed.connect(self.update)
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
        self.bar.setGeometry(4, self.height() - 11, self.width() - 8, 10)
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
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        clips = self.draft or (self.project.clips if self.project else [])
        duration = film_duration(clips)
        if planned(self.project) and duration:
            paint_film(painter, self, clips, duration)
            return
        painter.setPen(QColor(MUTED))
        text = tr("Clips appear here after the analysis.")
        if planned(self.project):
            text = tr("Everything is removed · undo or restore a clip in the list")
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, text)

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
