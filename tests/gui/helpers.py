import time

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbicut.media.ffmpeg import JobCancelled
from orbicut.project.model import Clip


def wait_until(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "Timed out"
        QApplication.processEvents()
        time.sleep(0.005)


def cancellable(progress, cancel):
    progress(40)
    assert cancel.wait(5)
    progress(41)
    raise JobCancelled


def drag(window, dx, dy):
    center = window.preview.rect().center()
    QTest.mousePress(window.preview, Qt.MouseButton.LeftButton, pos=center)
    QTest.mouseMove(window.preview, center + QPoint(dx // 2, dy // 2))
    QTest.mouseMove(window.preview, center + QPoint(dx, dy))
    QTest.mouseRelease(window.preview, Qt.MouseButton.LeftButton, pos=center + QPoint(dx, dy))


def three_clips(window):
    window.project.clips = [Clip(0, 1 / 3, "a"), Clip(1 / 3, 2 / 3, "b"), Clip(2 / 3, 1, "c")]
    window.show_clips()


def ranges(window):
    """Start and end in frames, and whether the clip is in the film."""
    return [(round(c.start * 6), round(c.end * 6), c.enabled) for c in window.project.clips]


def wheel(line, x, turn, modifier=Qt.KeyboardModifier.NoModifier):
    position = QPointF(x, 50)
    event = QWheelEvent(
        position,
        line.mapToGlobal(position),
        QPoint(),
        QPoint(0, turn),
        Qt.MouseButton.NoButton,
        modifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(line, event)
