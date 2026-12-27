"""Shared by all tests of the user interface."""

import os
from pathlib import Path

# The default screen of this platform is smaller than the window.
os.environ.setdefault(
    "QT_QPA_PLATFORM", f"offscreen:configfile={Path(__file__).with_name('screen.json')}"
)

import pytest
from helpers import wait_until
from PySide6.QtWidgets import QApplication, QMessageBox

from orbicut.demo import create_demo
from orbicut.gui.analysis_dialog import AnalysisDialog
from orbicut.gui.export_dialog import ExportDialog
from orbicut.gui.window import Window
from orbicut.project.model import Clip, Keyframe, Project, Rules


@pytest.fixture(autouse=True)
def no_waiting_for_a_user(monkeypatch):
    """A dialog that a test does not expect must fail, not wait forever."""
    for dialog in (AnalysisDialog, ExportDialog):
        monkeypatch.setattr(dialog, "exec", lambda *a: pytest.fail("unexpected dialog"))
    for name in ("question", "warning"):
        monkeypatch.setattr(QMessageBox, name, lambda *a: pytest.fail("unexpected dialog"))


@pytest.fixture
def window(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=1, fps=6)
    window = Window()
    # The opening effect would last longer than this film.
    rules, clips = Rules(opening="cut"), [Clip(0, 1, "test", [Keyframe(0, 0)])]
    window.set_project(Project(str(source), 1, 6, rules, clips))
    window.show()
    wait_until(lambda: window.viewer.frame is not None)
    yield window
    if window.jobs.worker:
        window.jobs.worker.cancel.set()
        window.jobs.worker.wait()
    app.processEvents()
    window.dirty = False
    window.close()
