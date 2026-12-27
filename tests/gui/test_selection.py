"""The clip list, the selection and the picture stay together after edits, whatever has the focus."""

import pytest
from helpers import cancellable, three_clips, wait_until
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbicut.gui.window import Window
from orbicut.project.model import REVIEW, Clip, Keyframe


def listed(window):
    return window.clip_list.filter.rowCount()


def go(window, position):
    window.deck.slider.setValue(position)
    wait_until(lambda: window.viewer.time == window.player.position / 1000 and window.viewer.time)


def enter(window):
    window.full_screen.toggle()
    wait_until(window.isFullScreen)


def test_after_a_cut_and_its_undo_all_clips_are_listed_and_one_is_selected(window):
    three_clips(window)
    go(window, 167)
    window.rail.remove.click()
    go(window, 500)
    window.rail.remove.click()
    assert listed(window) == len(window.project.clips) == 5
    row = window.clip_list.row
    assert row == window.viewer.row_at(window.player.position / 1000)
    assert window.project.clips[row].enabled and window.clip_list.keep.isEnabled()
    window.rail.undo_button.click()
    assert listed(window) == len(window.project.clips) == 3 and window.clip_list.row >= 0


def test_a_keyframe_that_joins_clips_leaves_no_empty_rows(window):
    three_clips(window)
    go(window, 167)
    window.camera.set_key()
    go(window, 834)
    window.camera.set_key()
    assert listed(window) == len(window.project.clips) < 3
    assert window.clip_list.row == window.viewer.row_at(window.viewer.time) >= 0


def test_in_full_screen_the_clip_in_the_picture_is_the_one_decided_about(window):
    three_clips(window)
    window.clip_list.select(0)
    enter(window)
    QTest.keyClick(window, Qt.Key.Key_End)
    QTest.keyClick(window, Qt.Key.Key_Left)
    window.clip_list.select(0)
    window.viewer.go_to(0.7)  # what the scrubber and the arrow keys do
    wait_until(lambda: window.badge.text().startswith("Clip 3"))
    QTest.keyClick(window, Qt.Key.Key_E)
    assert [clip.enabled for clip in window.project.clips] == [True, True, False]


@pytest.mark.parametrize("focus", ["keep", "scrubber", "play", "rail", "full screen"])
def test_up_and_down_choose_clips_wherever_the_focus_is(window, focus):
    three_clips(window)
    window.clip_list.select(0)
    parts = {
        "keep": window.clip_list.keep,
        "scrubber": window.deck.slider,
        "play": window.deck.play,
        "rail": window.rail.key_button,
    }
    if focus in parts:
        parts[focus].setFocus()
    else:
        enter(window)
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Down)
    assert window.clip_list.row == 1 and window.player.position == 334
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Up)
    assert window.clip_list.row == 0


def test_up_and_down_still_move_a_slider_of_the_settings(window):
    three_clips(window)
    window.clip_list.select(0)
    window.panel.turn_to("all")
    slider = window.panel.fields["fov"].slider
    slider.setFocus()
    before = slider.value()
    QTest.keyClick(slider, Qt.Key.Key_Up)
    assert slider.value() > before and window.clip_list.row == 0


def test_escape_in_full_screen_first_cancels_a_job(window):
    enter(window)
    window.jobs.run("Following", cancellable, lambda result: None)
    assert "Esc cancels" in window.status.text() and window.status.isVisible()
    QTest.keySequence(window, QKeySequence(Qt.Key.Key_Escape))
    wait_until(lambda: not window.jobs.busy)
    assert window.full_screen.covered and window.status.text() == "Following cancelled"


def test_the_help_opens_in_full_screen(window, monkeypatch):
    opened = []
    monkeypatch.setattr("orbicut.gui.header.ShortcutsDialog.exec", lambda dialog: opened.append(1))
    QTest.keyClick(window, "?")
    enter(window)
    QTest.keyClick(window, "?")
    assert opened == [1, 1]


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space])
def test_keys_on_the_start_page_press_its_buttons(window, key):
    start = Window()
    start.show()
    seen = []
    start.start.video_wanted.disconnect()
    start.start.video_wanted.connect(lambda: seen.append(1))
    start.start.card.video.setFocus()
    QTest.keyClick(start.start.card.video, key)
    QTest.keyClick(start, Qt.Key.Key_N)
    assert seen == [1] and not start.status.isVisible()
    start.close()


def test_space_presses_the_button_of_the_card_after_the_analysis(window):
    window.project.clips = [Clip(0, 0.5, "a", [Keyframe(0, 0)]), Clip(0.5, 1, REVIEW)]
    window.show_clips()
    window.result.open()
    QTest.keyClick(window.result.check, Qt.Key.Key_Space)
    assert window.result.isHidden() and window.clip_list.row == 1
    assert not window.player.playing()
