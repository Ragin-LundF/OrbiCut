"""The running job in the header, and afterwards how it ended."""

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QPushButton, QWidget

from orbicut.gui.elided_label import ElidedLabel
from orbicut.gui.icons import icon
from orbicut.gui.widgets import text_button


class JobStrip(QWidget):
    def __init__(self, window):
        super().__init__()
        self.path = None  # what the finished job has written
        self.again = None  # starts the failed job once more
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.label = ElidedLabel()
        self.label.setMaximumWidth(420)
        row.addWidget(self.label)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(120, 6)
        row.addWidget(self.progress)
        texts = window.texts
        self.cancel = text_button(texts, "Cancel", window.jobs.cancel)
        self.show_folder = text_button(texts, "Show in folder", self.open_folder)
        self.try_again = text_button(texts, "Try again", self.repeat)
        self.dismiss = QPushButton(icon("close"), "")
        self.dismiss.setObjectName("icon")
        self.dismiss.clicked.connect(self.end)
        texts.text(self.dismiss.setAccessibleName, "Close")
        texts.text(self.dismiss.setToolTip, "Close")
        for button in (self.cancel, self.show_folder, self.try_again, self.dismiss):
            row.addWidget(button)
        self.end()

    def show_job(self, text, percent, cancellable=True):
        self.show_parts(text, text, self.progress, self.cancel)
        self.progress.setValue(percent)
        self.cancel.setEnabled(cancellable)

    def show_done(self, text, path):
        self.path = Path(path)
        self.show_parts(text, str(path), self.show_folder, self.dismiss)

    def show_failed(self, text, again=None):
        self.again = again
        self.show_parts(text, text, self.dismiss, *([self.try_again] if again else []))

    def end(self):
        self.cancel.setEnabled(False)
        self.hide()

    def show_parts(self, text, tip, *shown):
        self.label.setText(text)
        self.label.setToolTip(tip)
        for part in (self.progress, self.cancel, self.show_folder, self.try_again, self.dismiss):
            part.setVisible(part in shown)
        self.cancel.setEnabled(self.cancel in shown)
        self.show()

    def open_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent)))

    def repeat(self):
        self.end()
        self.again()
