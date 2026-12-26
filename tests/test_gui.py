import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from faschingcut.demo import create_demo
from faschingcut.domain import Clip, Keyframe, Project, Rules
from faschingcut.gui import Window


def test_gui_project_seek_toggle_and_manual_camera(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=1, fps=6)
    window = Window()
    window.show()
    app.processEvents()
    assert window.project is None
    window.set_project(Project(str(source), 1, 6, Rules(), [Clip(0, 1, "test", [Keyframe(0, 0)])]))
    app.processEvents()
    assert window.table.rowCount() == 1
    assert not window.preview.pixmap().isNull()
    window.slider.setValue(500)
    assert "0.50" in window.time_label.text()
    window.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    assert not window.project.clips[0].enabled
    window.table.selectRow(0)
    window.yaw.setValue(90)
    window.apply_yaw()
    assert window.project.clips[0].yaw_at(0.5) == 90
    window.set_busy(True)
    assert not window.buttons[0].isEnabled()
    window.set_busy(False)
    window.dirty = False
    window.close()
    app.processEvents()


def test_worker_delivers_errors_without_blocking_event_loop():
    from PySide6.QtCore import QEventLoop, QThread, QTimer

    from faschingcut.gui import Worker

    app = QApplication.instance() or QApplication([])
    loop = QEventLoop()
    errors, ticks = [], []

    def failing_action(progress):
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
