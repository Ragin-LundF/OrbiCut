import pytest
from helpers import cancellable, three_clips, wait_until
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from orbicut.gui.shortcuts_dialog import ShortcutsDialog
from orbicut.gui.window import Window
from orbicut.project.model import UNPLANNED, Clip, Keyframe
from orbicut.project.storage import save_project


@pytest.fixture
def started(window, tmp_path):
    """A second window as after the start of the program, with settings."""
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    fresh = Window(settings)
    fresh.show()
    yield fresh
    if fresh.jobs.worker:
        fresh.jobs.worker.cancel.set()
        fresh.jobs.worker.wait()
    QApplication.processEvents()
    fresh.dirty = False
    fresh.close()


def names(window):
    return [entry.name for entry in window.recent.shown()]


def test_the_first_analysis_starts_and_is_cancelled_on_the_picture(started, tmp_path):
    window, header = started, started.header
    assert window.pages.currentWidget() is window.start
    assert window.focusWidget() is window.start.card.video
    window.deck.full_button.click()
    assert not window.isFullScreen()
    window.files.open_file(str(tmp_path / "demo.mp4"))
    assert window.pages.currentWidget() is window.editor and window.card.isVisible()
    assert window.card.size() == window.preview.size()
    assert header.save.isEnabled() and not header.export.isEnabled()
    assert not window.deck.play.isEnabled() and not header.analyze_again.isVisible()
    window.jobs.run("Analysis", cancellable, lambda _: None)
    wait_until(lambda: window.card.title.text() == "Analysis running · 40%")
    assert header.strip.isHidden() and window.card.analyze.isHidden()
    window.card.cancel.click()
    wait_until(lambda: not window.jobs.busy)
    assert window.card.title.text() == "Ready to analyze" and window.card.analyze.isVisible()


def test_the_card_goes_with_the_analysis_and_comes_back_with_undo(window):
    window.project.clips = [Clip(0, 1, UNPLANNED, [Keyframe(0, 0)])]
    window.update_controls()
    assert window.card.isVisible()
    window.history.remember()
    three_clips(window)
    assert window.card.isHidden()
    assert window.header.analyze_again.isVisible() and window.header.export.isEnabled()
    window.history.undo()
    assert window.card.isVisible() and window.rail.redo_button.isEnabled()
    window.rail.redo_button.click()
    assert window.card.isHidden()


def test_a_failed_job_can_be_tried_again(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: None)
    tries, strip = [], window.header.strip

    def failing(progress, cancel):
        raise OSError("full")

    window.jobs.run("Export", failing, lambda _: None, again=lambda: tries.append(1))
    wait_until(lambda: not window.jobs.busy)
    assert strip.label.text() == "Export failed: full" and strip.cancel.isHidden()
    strip.try_again.click()
    assert tries == [1] and strip.isHidden()


def test_the_folder_of_a_finished_export_can_be_opened(window, monkeypatch, tmp_path):
    opened, strip = [], window.header.strip
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()))
    strip.show_done("done", tmp_path / "film.mp4")
    strip.show_folder.click()
    assert opened == [str(tmp_path)]
    strip.dismiss.click()
    assert strip.isHidden()


def test_a_message_offers_undo_only_for_its_own_edit(window):
    toast = window.status
    window.editing.remove_part(0.5, 1)
    assert toast.isVisible() and toast.undo.isVisible()
    QApplication.processEvents()
    toast.setText("Saved")
    assert toast.undo.isHidden()
    window.editing.remove_part(0, 0.25)
    toast.undo.click()
    assert toast.isHidden()
    assert [clip.enabled for clip in window.project.clips] == [True, False]


def test_messages_stay_inside_the_picture_and_go_away(window):
    toast = window.status
    toast.timer.setInterval(10)
    toast.setText("Saved: " + "/a_long_folder_name" * 30)
    assert toast.width() <= window.preview.width() and toast.label.height() > 36
    assert "\u200b" not in toast.text()
    wait_until(toast.isHidden)


def test_unsaved_changes_are_marked_and_saved_by_key(window, monkeypatch, tmp_path):
    target = tmp_path / "mine.orbicut.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(target), ""))
    window.dirty = True
    assert "Unsaved changes" in window.header.save.toolTip()
    window.activateWindow()
    QTest.keyClick(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert target.exists() and "Unsaved changes" not in window.header.save.toolTip()


def test_the_question_mark_lists_the_keys(window, monkeypatch):
    shown = []
    monkeypatch.setattr(ShortcutsDialog, "exec", lambda dialog: shown.append(dialog))
    window.activateWindow()
    QTest.keyClick(window, "?")
    (dialog,) = shown
    dialog.show()
    QApplication.processEvents()
    assert dialog.scroll.verticalScrollBar().maximum() == 0  # all of them at a glance
    dialog.close()


def test_saved_and_opened_projects_are_remembered(started, window, monkeypatch, tmp_path):
    folder, suggested = tmp_path / "projects", []
    folder.mkdir()
    path = folder / "Parade.orbicut.json"
    save_project(window.project, path)
    started.start.recent_chosen.emit(str(path))
    assert started.pages.currentWidget() is started.editor and names(started) == ["Parade"]

    def choose(*a):
        suggested.append(a[2])
        return str(folder / "Second.orbicut.json"), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose)
    wait_until(lambda: started.viewer.view is not None)
    started.files.save()
    assert suggested == [str(path)]  # not the name of the video
    started.files.begin_project(window.project.source)
    started.files.save()
    assert suggested[1] == str(folder / "demo.orbicut.json")
    assert names(started) == ["Second", "Parade"]
    assert started.recent.thumbnail(str(folder / "Second.orbicut.json")).exists()


def test_a_dropped_file_never_replaces_unsaved_work_unasked(started, window, monkeypatch, tmp_path):
    path, dialogs = tmp_path / "bad.json", []
    path.write_text("{")
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))
    started.start.dropped.emit(str(path))
    assert "damaged" in dialogs[0] and started.project is None and not names(started)
    assert started.pages.currentWidget() is started.start
    before = window.project
    window.dirty = True
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    window.start.dropped.emit(str(tmp_path / "demo.mp4"))
    assert window.project is before and window.dirty


def test_a_restored_session_opens_the_editor_but_is_not_a_recent_project(
    started, window, monkeypatch, tmp_path
):
    path = tmp_path / "autosave.orbicut.json"
    save_project(window.project, path)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    started.recovery.start(path)
    assert started.pages.currentWidget() is started.editor and started.dirty
    assert not names(started)


def test_a_warning_stays_until_the_next_message(window):
    window.status.setText("no backup", stay=True)
    assert not window.status.timer.isActive() and not window.status.isHidden()
    window.status.setText("saved")
    assert window.status.timer.isActive()
