import math

import pytest
from helpers import wheel
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbicut.gui.filmstrip import TILE, TOP, tiles_in_view
from orbicut.gui.theme import ACCENT, CHECK, RAISED, YOURS
from orbicut.gui.window import Window
from orbicut.project.editing import film_time
from orbicut.project.model import REVIEW, UNPLANNED, Clip


@pytest.fixture
def long_film(window):
    """95 minutes in clips of 8 seconds; only the timeline is tested, no picture is read."""
    window.player.seek = lambda position: setattr(window.player, "position", position)
    window.project.duration = 5704
    window.project.clips = [Clip(n * 8, n * 8 + 8, "a") for n in range(713)]
    window.show_clips()
    window.viewer.go_to(0)
    return window


def film_at(line, x):
    left, scale = line.view()
    return left + x / scale


def test_zooming_in_a_long_film_makes_edges_draggable(long_film):
    window, line = long_film, long_film.timeline
    width = line.width()
    assert line.edge_at(1) is None and not line.bar.isVisible()
    window.viewer.go_to(4000)
    window.activateWindow()
    for _ in range(8):
        QTest.keyClick(window, Qt.Key.Key_Plus)
    assert line.shows(4000) and line.bar.isVisible()
    left, scale = line.view()
    assert scale == pytest.approx(width / 5704 * 256)
    x = round((4000 - left) * scale) + 2
    assert line.edge_at(x) == (500, False)
    line.repaint()
    end = QPoint(x + round(2 * scale), 50)
    QTest.mousePress(line, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    QTest.mouseMove(line, end)
    # While an edge is held the view stays as it is.
    QTest.keyClick(window, Qt.Key.Key_Plus)
    wheel(line, 100, 120)
    assert line.view() == (left, scale)
    QTest.mouseRelease(line, Qt.MouseButton.LeftButton, pos=end)
    assert abs(window.project.clips[500].start - 4002) < 0.2
    assert line.view() == pytest.approx((left, scale))
    for _ in range(8):
        QTest.keyClick(window, Qt.Key.Key_Minus)
    assert line.span is None and line.view()[0] == 0 and not line.bar.isVisible()


def test_wheel_zooms_at_the_mouse_and_scrolls_within_the_film(long_film):
    line, x = long_film.timeline, 600
    before = film_at(line, x)
    for _ in range(12):
        wheel(line, x, 120, Qt.KeyboardModifier.ControlModifier)
    assert film_at(line, x) == pytest.approx(before) and line.span < 5704 / 10
    left = line.view()[0]
    wheel(line, x, -120)
    assert line.view()[0] > left and line.bar.value() == round(line.view()[0] * 1000)
    line.bar.setValue(line.bar.maximum())
    assert film_at(line, line.width()) == pytest.approx(5704, abs=0.01)
    wheel(line, x, -5000)
    assert film_at(line, line.width()) == pytest.approx(5704, abs=0.01)
    # A click means the time that is shown there.
    seen = film_at(line, x)
    QTest.mouseClick(line, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    assert long_film.player.position / 1000 == pytest.approx(seen, abs=0.01)
    for _ in range(80):
        wheel(line, x, 120, Qt.KeyboardModifier.ControlModifier)
    assert line.span == line.SHORTEST_SPAN


def test_zoomed_timeline_follows_the_position_unless_scrolled_away(long_film):
    window, line = long_film, long_film.timeline
    for _ in range(6):
        line.zoom(2)
    window.viewer.show_position(line.span + 1)  # playback runs out of the view
    assert line.shows(line.span + 1) and line.view()[0] > 0
    line.scroll_to(3000)
    window.viewer.show_position(line.span + 2)
    assert line.view()[0] == 3000  # looking elsewhere is not disturbed
    window.show_clip(20)
    assert line.shows(160)
    # Removing most of the film leaves the view inside what remains.
    line.scroll_to(5600)
    window.history.remember()
    for clip in window.project.clips[100:]:
        clip.enabled = False
    window.show_clips()
    assert line.view()[0] == pytest.approx(film_time(window.project.clips, 9999) - line.span)
    line.repaint()
    for clip in window.project.clips:
        clip.enabled = False
    window.show_clips()
    line.zoom(2)
    line.repaint()
    QTest.mouseClick(line, Qt.MouseButton.LeftButton, pos=QPoint(100, 50))
    window.rail.undo_button.click()
    window.set_project(window.project)
    assert line.span is None


def test_zoom_without_a_project_does_nothing():
    app = QApplication.instance() or QApplication([])
    empty = Window()
    empty.timeline.zoom(2)
    wheel(empty.timeline, 10, 120)
    wheel(empty.timeline, 10, 120, Qt.KeyboardModifier.ControlModifier)
    assert empty.timeline.span is None
    empty.close()
    app.processEvents()


def test_keys_on_a_slider_change_its_value_and_zoom_the_timeline(long_film):
    window, field = long_film, long_film.panel.fields["pitch"]
    window.panel.turn_to("all")
    window.timeline.zoom(8)
    span = window.timeline.span
    window.activateWindow()
    field.slider.setFocus()
    QTest.keyClick(field.slider, Qt.Key.Key_Left)
    assert field.value() == -13 and window.timeline.span == span
    QTest.keyClick(field.slider, Qt.Key.Key_Minus)
    assert field.value() == -13 and window.timeline.span == pytest.approx(2 * span)


def test_timeline_head_shows_the_length_and_zooms(long_film):
    window, box = long_film, long_film.timeline_box
    assert box.summary.text() == "713 clips · 1:35:04.00"
    window.editing.toggle(0, False)
    assert box.summary.text() == "712 clips · 1:34:56.00"
    smaller, larger, whole = box.buttons
    larger.click()
    larger.click()
    assert window.timeline.span == pytest.approx(5696 / 4)
    smaller.click()
    assert window.timeline.span == pytest.approx(5696 / 2)
    whole.click()
    assert window.timeline.span is None


@pytest.fixture
def asked(long_film, monkeypatch):
    """The clips whose pictures the timeline wants; every picture is plain red."""
    clips, red = [], QPixmap(192, 108)
    red.fill(QColor("red"))
    monkeypatch.setattr(long_film.clip_list.view, "paintEvent", lambda event: None)
    monkeypatch.setattr(
        long_film.thumbnails, "picture", lambda clip, rules: clips.append(clip) or red
    )
    return clips


def painted(line, x, y):
    return line.grab().toImage().pixelColor(round(x * line.devicePixelRatioF()), y).name()


def test_the_whole_film_shows_a_few_pictures_and_marks_what_matters(long_film, asked):
    window, line = long_film, long_film.timeline
    window.project.clips[300].label = REVIEW
    window.project.clips[500].pinned = True
    window.show_clips()
    left, scale = line.view()
    image = line.grab().toImage()
    ratio = image.devicePixelRatio()
    colors = {image.pixelColor(x, round((TOP + 1) * ratio)).name() for x in range(image.width())}
    assert CHECK in colors and YOURS in colors and ACCENT not in colors
    asked.clear()
    line.repaint()
    assert len(asked) == math.ceil(line.width() / TILE)
    assert window.thumbnails.visible["timeline"] == asked
    assert asked[1].start <= 1.5 * TILE / scale <= asked[1].end  # the clip in the middle
    assert painted(line, 1.5 * TILE, TOP + 30) == "#ff0000"
    window.thumbnails.picture = lambda clip, rules: None  # not loaded yet
    assert painted(line, 1.5 * TILE, TOP + 30) == RAISED
    line.selected = 100
    assert ACCENT in {painted(line, round(804 * scale) + n, TOP + 30) for n in (-2, -1, 0, 1)}


def test_scrolling_keeps_the_pictures_of_narrow_clips(long_film):
    clips = long_film.project.clips
    before = {clip.start: x for x, clip in tiles_in_view(clips, 1000, 1, 900)}
    after = {clip.start: x for x, clip in tiles_in_view(clips, 1030, 1, 900)}
    both = before.keys() & after.keys()
    assert len(both) >= len(before) - 1 and all(before[k] - after[k] == 30 for k in both)


def test_only_the_blocks_in_view_ask_for_pictures(long_film, asked):
    window, line = long_film, long_film.timeline
    line.zoom(5704 / 80)
    line.scroll_to(4004)
    asked.clear()
    # The position would lie on the picture.
    window.viewer.show_position(0)
    line.repaint()
    assert [clip.start for clip in asked] == [4000 + 8 * n for n in range(11)]
    assert window.thumbnails.visible["timeline"] == asked
    middle = (4012 - line.view()[0]) * line.view()[1]
    assert painted(line, middle, TOP + 20) == "#ff0000"
    asked.clear()
    line.show_all()
    line.repaint()
    assert window.thumbnails.visible["timeline"] == asked  # the others are given up


def test_dragging_an_edge_asks_for_no_new_pictures(long_film, asked):
    line = long_film.timeline
    line.zoom(5704 / 80)
    scale = line.view()[1]
    x = round(16 * scale) + 2
    QTest.mousePress(line, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    for seconds in (-1, 1, 2):
        QTest.mouseMove(line, QPoint(x + round(seconds * scale), 50))
        line.repaint()
    assert line.draft and line.draft != long_film.project.clips
    known = {id(clip) for clip in long_film.project.clips}
    assert asked and all(id(clip) in known for clip in asked)
    QTest.mouseRelease(line, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))


def test_before_the_analysis_the_timeline_shows_no_clip(long_film, asked):
    long_film.project.clips = [Clip(0, 5704, UNPLANNED)]
    long_film.show_clips()
    long_film.timeline.repaint()
    assert not asked
