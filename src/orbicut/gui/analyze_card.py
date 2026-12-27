"""Cards that cover the picture; this one until the video has been analyzed the first time."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout

from orbicut.gui.theme import BACKGROUND
from orbicut.gui.widgets import claim, text_button
from orbicut.i18n import tr


class PictureCard(QFrame):
    def __init__(self, window):
        super().__init__(window.preview)
        self.setObjectName("cover")
        self.setStyleSheet(
            "QFrame#cover { border-radius: 12px; background: qradialgradient("
            f"cx:0.5, cy:0.3, radius:0.7, fx:0.5, fy:0.3, stop:0 #142433, stop:1 {BACKGROUND}); }}"
        )
        # The picture below must not be turned through the card.
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        window.preview.resized.connect(lambda: self.resize(window.preview.size()))
        self.resize(window.preview.size())

    def build_title(self):
        title = QLabel()
        title.setStyleSheet("font-size: 26px; font-weight: 700;")
        return title

    def enlarge(self, button):
        button.setMinimumWidth(140)
        button.setStyleSheet("min-height: 28px;")  # 44 with its border; the theme sets a height too

    def event(self, event):
        # Here these keys press the button with the focus, instead of a clip or the playback.
        keys = Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space
        return claim(event, *keys) or super().event(event)


class AnalyzeCard(PictureCard):
    def __init__(self, window):
        super().__init__(window)
        middle = Qt.AlignmentFlag.AlignHCenter
        column = QVBoxLayout(self)
        column.addStretch(1)
        self.title = self.build_title()
        column.addWidget(self.title, 0, middle)
        text = QLabel()
        text.setObjectName("muted")
        window.texts.text(text.setText, "Finds the clips for your film. You check them afterwards.")
        column.addWidget(text, 0, middle)
        column.addSpacing(16)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(320, 6)
        column.addWidget(self.progress, 0, middle)
        column.addSpacing(16)
        buttons = QHBoxLayout()
        self.analyze = text_button(window.texts, "Analyze", window.analysis.start)
        self.analyze.setObjectName("primary")
        self.analyze.setAutoDefault(True)  # the Enter key works as well as the space bar
        self.cancel = text_button(window.texts, "Cancel", window.jobs.cancel)
        for button in (self.analyze, self.cancel):
            self.enlarge(button)
            buttons.addWidget(button)
        column.addLayout(buttons)
        column.setAlignment(buttons, middle)
        column.addStretch(1)
        window.texts.text(lambda _: self.end(), "Ready to analyze")
        self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        if not event.spontaneous():
            self.analyze.setFocus()

    def show_job(self, text, percent, cancellable=True):
        self.show_parts(text, running=True)
        self.progress.setValue(percent)
        self.cancel.setEnabled(cancellable)

    def end(self):
        self.show_parts(tr("Ready to analyze"), running=False)

    def show_parts(self, title, running):
        self.title.setText(title)
        self.progress.setVisible(running)
        self.cancel.setVisible(running)
        self.analyze.setVisible(not running)
