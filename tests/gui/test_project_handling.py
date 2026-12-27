import signal
import subprocess
import sys

from helpers import wait_until
from PySide6.QtWidgets import QFileDialog, QMessageBox

from orbicut.demo import create_demo
from orbicut.gui.window import Window
from orbicut.project.model import Clip, Keyframe, Project, Rules
from orbicut.project.storage import save_project


def test_loading_project_with_missing_source_relinks(window, monkeypatch, tmp_path):
    source = tmp_path / "moving.mp4"
    create_demo(source, seconds=2, fps=6)
    path = tmp_path / "p.orbicut.json"
    clips = [Clip(0, 2, "new", [Keyframe(0, 30)], enabled=False)]
    save_project(Project(str(source), 2, 6, Rules(), clips), path)
    target = tmp_path / "elsewhere" / "renamed.mp4"
    target.parent.mkdir()
    source.rename(target)
    yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
    before, answers = window.project, []
    chosen = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (chosen.pop(0), ""))
    # Declining, or closing the file dialog, keeps the open project.
    for answers_given, files in [([no], [path]), ([yes], [path, ""])]:
        answers[:], chosen[:] = answers_given, map(str, files)
        window.files.load()
        assert window.project is before and not window.dirty
        assert not answers and not chosen
    # The first pick is unrelated footage and is refused; the second one fits.
    answers[:], chosen[:] = [yes, yes], [str(path), before.source, str(target)]
    window.files.load()
    assert window.project.source == str(target)
    assert window.project.clips == clips
    assert window.dirty


def test_failed_load_preserves_unsaved_project(window, monkeypatch, tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{")
    before, dialogs = window.project, []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))
    window.dirty = True
    window.files.load()
    assert window.project is before and window.dirty
    assert "damaged" in dialogs[0]


def test_unsaved_changes_survive_a_crash(window, monkeypatch, tmp_path):
    path = tmp_path / "data" / "autosave.orbicut.json"
    window.recovery.start(path)
    window.recovery.timer.setInterval(10)
    window.clip_list.select(0)
    window.panel.zoom.setValue(1.5)
    wait_until(path.exists)
    # A second window stands in for the next start after a crash.
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    restarted = Window()
    restarted.recovery.start(path)
    assert restarted.project.clips[0].zoom == 1.5 and restarted.dirty
    restarted.recovery.save()
    assert path.exists()
    restarted.close()
    assert not list(path.parent.iterdir())


def test_declined_recovery_is_discarded(window, monkeypatch, tmp_path):
    path = tmp_path / "autosave.orbicut.json"
    save_project(window.project, path)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    empty = Window()
    empty.recovery.start(path)
    assert empty.project is None and not path.exists()
    empty.close()


def test_recovery_without_its_video_is_kept(window, monkeypatch, tmp_path):
    path = tmp_path / "autosave.orbicut.json"
    save_project(window.project, path)
    (tmp_path / "demo.mp4").rename(tmp_path / "gone.mp4")
    yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
    answers, dialogs = [yes, no], []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))
    empty = Window()
    empty.recovery.start(path)
    empty.close()
    kept = list(tmp_path.glob("unsaved-*.orbicut.json"))
    assert len(kept) == 1 and str(kept[0]) in dialogs[0]


def test_saving_removes_the_recovery_file(window, monkeypatch, tmp_path):
    path, target = tmp_path / "autosave.orbicut.json", tmp_path / "mine.orbicut.json"
    window.recovery.start(path)
    window.recovery.save()
    assert path.exists()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(target), ""))
    window.files.save()
    assert target.exists() and not path.exists() and not window.dirty


def test_the_app_starts_and_restores_after_being_killed(window, tmp_path):
    save_project(window.project, tmp_path / "p.json")
    script = """
import os, signal, sys
from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox
from orbicut.gui import app
from orbicut.project.storage import load_project

folder, step = sys.argv[1:]
class Paths(QStandardPaths):
    writableLocation = staticmethod(lambda kind: folder)
app.QStandardPaths = Paths
QMessageBox.question = lambda *a: QMessageBox.StandardButton.Yes
def act():
    window = next(w for w in QApplication.topLevelWidgets() if isinstance(w, app.Window))
    if step == "crash":
        window.set_project(load_project(folder + "/p.json"))
        window.clip_list.select(0)
        window.panel.zoom.setValue(2.5)
        window.recovery.save()
        os.kill(os.getpid(), signal.SIGKILL)
    print(window.project.clips[0].zoom, window.dirty)
    window.close()
QTimer.singleShot(0, act)
app.launch()
"""
    runs = [
        subprocess.run(
            [sys.executable, "-c", script, str(tmp_path), step],
            capture_output=True,
            text=True,
            timeout=30,
        )
        for step in ("crash", "restart")
    ]
    assert runs[0].returncode == -signal.SIGKILL, runs[0].stderr
    assert runs[1].stdout.split() == ["2.5", "True"], runs[1].stderr
    assert not (tmp_path / "Orbicut" / "autosave.orbicut.json").exists()
