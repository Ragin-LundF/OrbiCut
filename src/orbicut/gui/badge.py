"""Badge in the corner of the picture: which clip it belongs to and what is going on there."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from orbicut.gui.analysis_job import planned
from orbicut.gui.widgets import clip_state, state_text
from orbicut.i18n import tr

MARGIN = 12


class Badge(QFrame):
    """``rest(True)`` hides it until ``rest(False)``, whatever else happens meanwhile."""

    def __init__(self, window):
        super().__init__(window.preview)
        self.editor = window
        self.note = None  # what the camera has to say about the picture
        self.resting = False
        self.shown = None
        self.setObjectName("badge")
        self.setStyleSheet(
            "QFrame#badge { background: rgba(9, 12, 17, 210); border-radius: 15px; }"
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(30)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 14, 0)
        row.setSpacing(8)
        self.dot, self.label = QLabel(), QLabel()
        self.dot.setFixedSize(9, 9)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.dot)
        row.addWidget(self.label)
        self.move(MARGIN, MARGIN)
        self.hide()
        window.preview.noted.connect(self.show_note)
        window.preview.resized.connect(self.refresh)

    def text(self):
        return self.shown[0] if self.shown else ""

    def rest(self, resting):
        self.resting = resting
        self.refresh()

    def show_note(self, note):
        self.note = note
        self.refresh()

    def refresh(self):
        """Follow the picture and the clips; called for every picture while playing."""
        window = self.editor
        row = window.viewer.row_at(window.viewer.time) if window.project else -1
        if self.resting or row < 0 or not planned(window.project):
            self.hide()
            return
        clip, mark = window.project.clips[row], window.timeline.mark
        if mark is not None and not window.jobs.busy:
            text = tr(
                "Cut starts at {time} · press X at the end, Esc cancels",
                time=window.viewer.film_clock(mark),
            )
        else:
            text = self.note or f"{tr('Clip {number}', number=row + 1)} · {state_text(clip)}"
        shown = text, clip_state(clip)[1], window.preview.width()
        if shown != self.shown:
            self.shown = shown
            self.dot.setStyleSheet(f"background: {shown[1]}; border-radius: 4px;")
            self.label.setAccessibleName(text)
            self.label.ensurePolished()
            room = shown[2] - 2 * MARGIN - (self.sizeHint().width() - self.label.sizeHint().width())
            self.label.setText(
                self.label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, room)
            )
            self.adjustSize()
        self.show()
