"""The timeline with a head: length of the film and how much of it is shown."""

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from orbicut.gui.icons import icon
from orbicut.gui.widgets import clock, text_button
from orbicut.i18n import tr
from orbicut.project.editing import film_duration


def film_summary(clips):
    number = sum(clip.enabled for clip in clips)
    count = tr("1 clip") if number == 1 else tr("{count} clips", count=number)
    return f"{count} · {clock(film_duration(clips))}"


class TimelineBox(QFrame):
    def __init__(self, window, timeline):
        super().__init__()
        self.setObjectName("card")
        self.summary = QLabel()
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(self.summary, 1)
        self.buttons = []
        for shape, name, factor, keys in (
            ("minus", "Show more of the timeline  (−)", 0.5, ("-",)),
            ("plus", "Show the timeline larger  (+)", 2, ("+", "=")),  # = is + without Shift
        ):
            zoom = QPushButton(icon(shape), "")
            zoom.setObjectName("icon")
            window.texts.text(zoom.setAccessibleName, name)
            window.texts.text(zoom.setToolTip, name)
            zoom.clicked.connect(lambda _, factor=factor: timeline.zoom(factor))
            for key in keys:
                QShortcut(QKeySequence(key), window, zoom.click)
            self.buttons.append(zoom)
        self.buttons.append(text_button(window.texts, "Whole film", timeline.show_all))
        for button in self.buttons:
            head.addWidget(button)
        rows = QVBoxLayout(self)
        rows.setContentsMargins(12, 4, 12, 8)
        rows.setSpacing(0)
        rows.addLayout(head)
        rows.addWidget(timeline)

    def show_length(self, clips):
        self.summary.setText(film_summary(clips))
