"""Background jobs that report to the user interface through Qt signals."""

from threading import Event

from PySide6.QtCore import QThread, Signal

from orbicut.media.ffmpeg import JobCancelled


class Worker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    cancelled = Signal()
    progress = Signal(int)
    picture = Signal(float, object, object)

    def __init__(self, action):
        super().__init__()
        self.action = action
        self.cancel = Event()

    def run(self):
        try:
            self.completed.emit(self.action(self.progress.emit, self.cancel))
        except JobCancelled:
            self.cancelled.emit()
        except Exception as exc:  # noqa: BLE001 - report unexpected failures across thread boundary
            self.failed.emit(str(exc))
