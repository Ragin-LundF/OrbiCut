import pytest
from helpers import three_clips, wait_until
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QSlider

from orbicut.gui.theme import CHECK, REMOVED, YOURS
from orbicut.gui.window import Window
from orbicut.project.model import REVIEW, Clip


@pytest.fixture
def clips(window):
    """Three clips of two frames each, the picture in the middle of the second one."""
    three_clips(window)
    window.activateWindow()
    window.viewer.go_to(0.5)
    return window


def frame(window):
    return round(window.player.position / 1000 * 6)


def press(window, keys):
    QTest.keySequence(QApplication.focusWidget() or window, QKeySequence(keys))


@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize(
    ("place", "keys", "expected"),
    [
        (0, ("Home", "Shift+J"), 0),
        (1, ("J",), 0),
        (2, (",",), 0),
        (5, (".",), 4),
        (6, ("L",), 5),
        (7, ("End", "Shift+L"), 5),
    ],
)
def test_jumps_by_mouse_and_key_select_the_clip_they_land_in(clips, full, place, keys, expected):
    if full:
        clips.deck.full_button.click()
    clips.clip_list.view.setFocus()
    button = clips.deck.transport[place]
    for go in (lambda: QTest.mouseClick(button, Qt.MouseButton.LeftButton), *keys):
        clips.viewer.go_to(0.5)
        clips.clip_list.select(1)
        go() if callable(go) else press(clips, go)
        assert (frame(clips), clips.clip_list.row) == (expected, expected // 2)
        assert not clips.player.playing()


def test_nothing_follows_the_last_chapter(clips):
    clips.deck.transport[7].click()
    press(clips, ".")
    assert frame(clips) == 5


def test_arrows_move_the_position_but_not_the_selection(clips):
    clips.clip_list.select(1)
    for keys, expected in (("Left", 0), ("Right", 5), ("Shift+Left", 0), ("Shift+Right", 5)):
        press(clips, keys)
        assert (frame(clips), clips.clip_list.row) == (expected, 1)


def test_a_jump_while_playing_goes_on_there(clips):
    clips.deck.play.click()
    wait_until(lambda: clips.player.timer.isActive())
    press(clips, ".")
    assert clips.player.playing() and clips.clip_list.row == 2
    wait_until(lambda: clips.viewer.time >= 4 / 6)
    # The position line leads to another clip as well, else its own clip would call it back.
    clips.deck.slider.setValue(0)
    assert clips.player.playing() and clips.clip_list.row == 0


@pytest.mark.parametrize(("row", "enabled"), [(1, True), (1, False), (2, True)])
def test_the_selected_clip_repeats_also_a_removed_or_the_last_one(clips, row, enabled):
    clips.project.clips[row].enabled = enabled
    clips.show_clips()
    clips.clip_list.select(row)
    clips.show_clip(row)
    clips.deck.repeat.click()
    shown, starts, jump = [], [], clips.player.jump
    clips.player.played.connect(lambda _, time: shown.append(clips.viewer.time))
    clips.player.jump = lambda target: (starts.append(target), jump(target))
    clips.deck.play.click()
    wait_until(lambda: len(starts) == 2 and clips.player.upcoming > starts[-1])
    assert clips.player.playing() and starts == [row * 2] * 2
    assert {round(time * 6) for time in shown} <= {row * 2, row * 2 + 1}
    assert clips.clip_list.row == row


def test_repeating_gives_up_when_no_picture_comes(clips):
    clips.clip_list.select(2)
    clips.deck.repeat.click()
    clips.player.upcoming = 4  # the clip was begun, but the video had already ended
    clips.viewer.finish()
    assert not clips.player.playing()


def test_without_repeat_the_film_plays_on_and_the_selection_follows(clips):
    clips.project.clips[1].enabled = False
    clips.show_clips()
    assert not clips.deck.repeat.isChecked()  # as it starts
    clips.viewer.go_to(0)
    rows = []
    clips.clip_list.selected.connect(lambda row: rows.append(row))
    clips.deck.play.click()
    wait_until(lambda: not clips.player.playing())
    assert rows == [0, 2]


def test_stop_returns_to_where_playing_began(clips):
    clips.viewer.go_to(1 / 6)
    press(clips, "S")
    assert frame(clips) == 1  # nothing to stop
    press(clips, "Space")
    wait_until(lambda: clips.viewer.time > 2 / 6)
    assert clips.deck.play.accessibleName() == "Pause"
    press(clips, "S")
    assert not clips.player.playing() and clips.deck.play.accessibleName() == "Play"
    assert (frame(clips), clips.clip_list.row) == (1, 0)


def test_space_plays_right_after_a_project_was_opened(window):
    window.activateWindow()
    window.header.buttons[0].setFocus()
    window.set_project(window.project)
    press(window, "Space")
    assert window.player.playing()


def test_controls_with_a_use_for_a_key_keep_it(clips, monkeypatch):
    field = QLineEdit(clips)
    field.show()
    field.setFocus()
    press(clips, "Space")
    press(clips, "Home")
    assert field.text() == " " and not clips.player.playing() and frame(clips) == 3
    slider = QSlider(Qt.Orientation.Horizontal, clips)
    slider.show()
    slider.setFocus()
    press(clips, "Right")
    assert slider.value() == 1 and frame(clips) == 3
    save = clips.header.save
    saved = []
    save.clicked.disconnect()
    save.clicked.connect(lambda: saved.append(True))
    save.setFocus()
    press(clips, "Space")
    assert saved and not clips.player.playing()
    # After a click with the mouse the space bar still plays.
    clips.clip_list.view.setFocus()
    QTest.mouseClick(save, Qt.MouseButton.LeftButton)
    press(clips, "Space")
    assert len(saved) == 2 and clips.player.playing()


def test_keys_rest_without_a_project_and_space_during_a_job(window):
    empty = Window()
    assert not any(shortcut.isEnabled() for shortcut in empty.deck.shortcuts)
    empty.close()
    window.jobs.set_busy(True)
    assert not window.deck.play_key.isEnabled()
    window.jobs.set_busy(False)
    assert window.deck.play_key.isEnabled()


def test_the_scrubber_is_clicked_and_dragged(clips):
    slider, left = clips.deck.slider, Qt.MouseButton.LeftButton
    middle = slider.rect().center()
    clips.viewer.go_to(0)
    QTest.mousePress(slider, left, pos=middle)
    assert abs(slider.value() - slider.maximum() / 2) < 5
    QTest.mouseMove(slider, middle + QPoint(slider.width(), 0))
    assert slider.value() == slider.maximum()
    QTest.mouseMove(slider, QPoint(-50, 0))
    QTest.mouseRelease(slider, left, pos=QPoint(-50, 0))
    assert slider.value() == 0 and frame(clips) == 0


def test_the_scrubber_marks_clips_and_the_part_in_view(clips):
    slider = clips.deck.slider
    clips.project.clips = [
        Clip(0, 0.25, "a"),
        Clip(0.25, 0.5, REVIEW),
        Clip(0.5, 0.6, "gone", enabled=False),
        Clip(0.6, 0.85, "mine", pinned=True),
        Clip(0.85, 1, "b"),
    ]
    clips.show_clips()
    clips.viewer.go_to(0)

    def color(time, y):
        x = slider.EDGE + time / 0.9 * (slider.width() - 2 * slider.EDGE)
        ratio = slider.devicePixelRatioF()
        return slider.grab().toImage().pixelColor(round(x * ratio), round(y * ratio))

    assert color(0.4, 9) == QColor(CHECK) and color(0.6, 14) == QColor(YOURS)
    assert color(0.6, 9) != QColor(YOURS)  # only what needs a look stands out
    assert color(0.5, 1) == QColor(REMOVED)
    before = slider.grab().toImage()
    clips.timeline.SHORTEST_SPAN = 0.1
    clips.timeline.zoom(4)
    assert slider.grab().toImage() != before


def test_play_stands_in_the_middle_of_the_picture(clips):
    clips.resize(1280, 800)
    QApplication.processEvents()
    play = clips.deck.play
    middle = play.mapTo(clips.editor, play.rect().center()).x()
    assert abs(middle - clips.preview.geometry().center().x()) <= 1
