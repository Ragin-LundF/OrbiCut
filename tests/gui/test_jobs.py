import pytest
from helpers import cancellable, ranges, three_clips, wait_until
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from orbicut.gui.worker import Worker


def test_worker_delivers_errors_without_blocking_event_loop():
    from PySide6.QtCore import QEventLoop, QThread, QTimer

    app = QApplication.instance() or QApplication([])
    loop = QEventLoop()
    errors, ticks = [], []

    def failing_action(progress, cancel):
        QThread.msleep(60)
        raise ValueError("expected test failure")

    worker = Worker(failing_action)
    worker.failed.connect(errors.append)
    worker.finished.connect(loop.quit)
    heartbeat = QTimer()
    heartbeat.timeout.connect(lambda: ticks.append(1))
    heartbeat.start(5)
    QTimer.singleShot(3000, loop.quit)
    worker.start()
    loop.exec()
    heartbeat.stop()
    worker.wait(1000)
    app.processEvents()
    assert not worker.isRunning()
    assert errors == ["expected test failure"]
    assert ticks


def test_cancelled_job_restores_controls_without_error_dialog(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: pytest.fail("unexpected dialog"))
    assert not window.header.strip.cancel.isEnabled()
    window.jobs.run("Export", cancellable, lambda _: pytest.fail("must not complete"))
    assert window.header.strip.cancel.isEnabled() and not window.buttons[0].isEnabled()
    wait_until(lambda: window.header.strip.label.text() == "Export running · 40%")
    window.header.strip.cancel.click()
    assert window.header.strip.label.text() == "Cancelling Export …"
    wait_until(lambda: window.buttons[0].isEnabled())
    assert window.status.text() == "Export cancelled"
    assert not window.header.strip.cancel.isEnabled()


def test_failed_job_shows_error_and_restores_controls(window, monkeypatch):
    dialogs = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))

    def failing(progress, cancel):
        raise ValueError("broken")

    window.jobs.run("Analysis", failing, lambda _: pytest.fail("must not complete"))
    wait_until(lambda: window.buttons[0].isEnabled())
    assert dialogs == ["Analysis failed: broken"] == [window.header.strip.label.text()]
    assert not window.header.strip.cancel.isEnabled()


def test_closing_cancels_running_job_and_still_protects_edits(window, monkeypatch):
    answers = [QMessageBox.StandardButton.No]
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    window.dirty = True
    window.jobs.run("Export", cancellable, lambda _: None)
    window.close()
    assert window.isVisible() and not window.jobs.worker.cancel.is_set()
    # Confirm the cancellation, then decline to discard the unsaved edits.
    answers += [QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No]
    window.close()
    wait_until(lambda: not answers and window.buttons[0].isEnabled())
    assert window.isVisible() and window.dirty
    window.dirty = False
    window.jobs.run("Export", cancellable, lambda _: None)
    answers.append(QMessageBox.StandardButton.Yes)
    window.close()
    wait_until(lambda: not window.isVisible())
    assert not window.jobs.worker.isRunning()


def test_nothing_can_be_edited_during_a_job(window):
    three_clips(window)
    window.clip_list.select(1)
    window.panel.zoom.setValue(2)
    window.rail.undo_button.click()
    before = ranges(window)
    window.clip_list.select(1)
    window.jobs.run("Export", cancellable, lambda _: None)
    window.activateWindow()
    for key in "IOXK":
        QTest.keyClick(window, key)
    QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Redo))
    line, x = window.timeline, window.timeline.width() - 2
    QTest.mousePress(line, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    QTest.mouseMove(line, QPoint(x - 200, 50))
    QTest.mouseRelease(line, Qt.MouseButton.LeftButton, pos=QPoint(x - 200, 50))
    window.editing.trim(1, True, 0.5)
    assert ranges(window) == before and len(window.history.undone) == 1 and not window.history.done
    window.header.strip.cancel.click()
    wait_until(lambda: not window.jobs.busy)
    assert window.rail.redo_button.isEnabled()
