"""The one long job that may run in the background, such as an analysis or an export."""

import cv2
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMessageBox

from orbicut.gui.worker import Worker
from orbicut.i18n import tr

# What opening, saving or starting a job may raise because of a file or a setting.
EXPECTED_ERRORS = (ValueError, TypeError, KeyError, OSError, RuntimeError, cv2.error)


class Jobs(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.worker = None
        self.name = ""
        self.again = None
        self.percent = 0
        self.busy = False
        self.closing = False  # the window closes as soon as the job has ended
        self.play_after = False

    def run(self, name, action, callback, again=None):
        """``again`` lets the user start it once more after a failure."""
        self.window.player.stop()
        self.window.rail.follow_button.setChecked(False)
        self.set_busy(True)
        self.name, self.again = name, again
        self.window.status.hide()  # its undo must not interfere
        if self.window.full_screen.covered:
            self.window.status.setText(tr("{job} running · Esc cancels", job=name), stay=True)
        self.worker = Worker(action)
        self.worker.completed.connect(self.end)
        self.worker.completed.connect(callback)
        self.worker.failed.connect(self.failed)
        self.worker.cancelled.connect(self.cancelled)
        self.worker.progress.connect(self.show_progress)
        self.worker.picture.connect(self.window.camera.show_tracking)
        self.worker.finished.connect(self.finished)
        self.show(tr("{job} running …", job=name), 0)
        self.worker.start()

    def set_busy(self, busy):
        self.busy = busy
        self.window.update_controls()

    def show(self, text, percent, cancellable=True):
        card = self.window.card
        # The first analysis is shown on its card, everything else in the header.
        place = self.window.header.strip if card.isHidden() else card
        self.percent = percent
        place.show_job(text, percent, cancellable)

    def end(self):
        self.window.header.strip.end()
        self.window.card.end()
        self.window.status.hide()

    def cancel(self):
        self.worker.cancel.set()
        self.show(tr("Cancelling {job} …", job=self.name), self.percent, cancellable=False)

    def show_progress(self, percent):
        if not self.worker.cancel.is_set():
            text = tr("{job} running · {percent}%", job=self.name, percent=percent)
            self.show(text, percent)

    def cancelled(self):
        self.end()
        self.window.status.setText(tr("{job} cancelled", job=self.name))

    def failed(self, message):
        message = tr("{job} failed: {error}", job=self.name, error=message)
        self.end()
        self.window.header.strip.show_failed(message, self.again)
        if not self.closing:
            self.window.error(message)

    def finished(self):
        self.worker.wait()
        self.set_busy(False)
        self.window.camera.end_tracking()
        if self.closing:
            self.closing = False
            self.window.close()
        elif self.play_after:
            self.window.viewer.toggle_play()
        self.play_after = False

    def running(self):
        return self.worker is not None and self.worker.isRunning()

    def offer_closing(self):
        """Ask whether to cancel the job; the window then closes once it has cleaned up."""
        if not self.closing and self.confirm_cancel() and self.running():
            self.closing = True
            self.cancel()

    def confirm_cancel(self):
        return (
            QMessageBox.question(
                self.window,
                tr("Work in progress"),
                tr("Cancel {job} and close the window?", job=self.name),
            )
            == QMessageBox.StandardButton.Yes
        )
