from helpers import three_clips
from PySide6.QtCore import QEvent, QPoint, QSettings, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbicut.gui.analysis_dialog import AnalysisDialog
from orbicut.gui.window import Window
from orbicut.project.model import Keyframe

LEFT = Qt.MouseButton.LeftButton


def test_rail_and_key_open_and_close_the_pages(window):
    panel, pages = window.panel, window.rail.pages
    window.activateWindow()
    assert not panel.isVisible()
    width = window.preview.width()
    QTest.keyClick(window, Qt.Key.Key_A)
    QApplication.processEvents()
    assert panel.isVisible() and pages["clip"].isChecked() and window.preview.width() < width
    pages["all"].click()
    assert panel.fields["fov"].isVisible() and not panel.yaw.isVisible()
    assert pages["all"].isChecked() and not pages["clip"].isChecked()
    pages["all"].click()
    assert not panel.isVisible() and not pages["all"].isChecked()
    # Selecting a clip opens nothing that the user has closed.
    window.clip_list.select(0)
    assert not panel.isVisible()


def test_page_is_remembered_and_nonsense_is_ignored(window, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    first = Window(settings)
    assert first.panel.page is None
    for page in ("all", None):
        first.panel.turn_to(page)
        again = Window(settings)
        assert again.panel.page == page
        assert again.rail.pages["all"].isChecked() == (page == "all")
        again.close()
    settings.setValue("panel", "gone")
    broken = Window(settings)
    assert broken.panel.page is None
    broken.close()
    first.close()


def test_panel_stays_away_in_full_screen(window):
    window.activateWindow()
    window.deck.full_button.click()
    QTest.keyClick(window, Qt.Key.Key_A)
    assert not window.panel.isVisible() and not window.rail.pages["clip"].isChecked()
    window.deck.full_button.click()


def test_title_and_hints_follow_the_selected_clip(window):
    three_clips(window)
    panel = window.panel
    panel.turn_to("clip")
    assert panel.title.text() == "This clip" and panel.hint.isVisible()
    window.clip_list.select(0)
    assert panel.title.text() == "Clip 1" and not panel.hint.isVisible()
    assert panel.opening_note.isVisible()
    window.clip_list.select(1)
    assert panel.title.text() == "Clip 2" and not panel.opening_note.isVisible()
    panel.turn_to("all")
    assert panel.title.text() == "All clips"


def drag_slider(slider, *steps):
    middle = slider.rect().center()
    start = QPoint(slider.width() * slider.sliderPosition() // slider.maximum(), middle.y())
    if slider.minimum() < 0:
        start = middle
    QTest.mousePress(slider, LEFT, pos=start)
    for step in steps:
        QTest.mouseMove(slider, start + QPoint(step, 0))
    QTest.mouseRelease(slider, LEFT, pos=start + QPoint(steps[-1], 0))


def test_a_drag_of_the_direction_is_live_and_one_undo_step(window):
    keys = [Keyframe(0, 0), Keyframe(1, 30)]
    window.project.clips[0].keyframes = keys
    window.clip_list.select(0)
    window.panel.turn_to("clip")
    QApplication.processEvents()
    yaw, seen = window.panel.yaw, []
    yaw.changed.connect(lambda value, _: seen.append((value, window.project.clips[0].yaw_at(0))))
    before = window.preview.pixmap().toImage()
    drag_slider(yaw.slider, 10, 20, 40)
    assert len(seen) >= 3 and all(value == turned for value, turned in seen)
    assert window.preview.pixmap().toImage() != before
    clip = window.project.clips[0]
    # The whole shot turns; its own movement stays.
    assert clip.yaw_at(1) - clip.yaw_at(0) == 30 and clip.pinned
    assert len(window.history.done) == 1
    drag_slider(yaw.slider, 0, -40)
    assert len(window.history.done) == 2
    window.history.undo()
    window.history.undo()
    assert window.project.clips[0].keyframes == keys


def test_a_held_key_is_one_undo_step(window):
    window.clip_list.select(0)
    zoom = window.panel.zoom
    QTest.keyClick(window, Qt.Key.Key_A)
    zoom.slider.setFocus()
    for repeated in (False, True, True):
        key = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_Right,
            Qt.KeyboardModifier.NoModifier,
            autorep=repeated,
        )
        QApplication.sendEvent(zoom.slider, key)
    assert window.project.clips[0].zoom == 1.3 and len(window.history.done) == 1
    # Another clip or state under a held key must get a step of its own.
    window.panel.show_clip(window.project.clips[0])
    QApplication.sendEvent(zoom.slider, key)
    assert len(window.history.done) == 2
    QTest.keyRelease(zoom.slider, Qt.Key.Key_Right)
    QTest.keyClick(zoom.slider, Qt.Key.Key_Left)
    assert window.project.clips[0].zoom == 1.3 and len(window.history.done) == 3


def test_a_value_between_two_steps_is_not_rounded(window):
    window.project.rules.fov = 72.5
    window.set_project(window.project)
    assert window.rules().fov == 72.5


def test_the_page_for_all_clips_starts_the_analysis(window, monkeypatch):
    started = []
    monkeypatch.setattr(AnalysisDialog, "exec", lambda dialog: started.append(dialog))
    window.panel.again.click()
    assert len(started) == 1 and not window.jobs.busy
