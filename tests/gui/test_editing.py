from helpers import ranges, three_clips, wait_until
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest

from orbicut.project.model import Clip, Project, Rules


def test_removing_a_part_can_be_undone_and_survives_a_new_analysis(window):
    window.deck.slider.setValue(500)
    wait_until(lambda: window.viewer.time == 0.5)
    window.rail.remove.click()
    assert window.rail.remove.isChecked() and "press X" in window.badge.text()
    window.deck.slider.setValue(167)
    window.rail.remove.click()  # at once: the picture of the new position is not there yet
    spans = [(round(c.start, 2), round(c.end, 2), c.enabled) for c in window.project.clips]
    assert spans == [(0, 0.17, True), (0.17, 0.5, False), (0.5, 1, True)]
    assert window.dirty and window.clip_list.clips.rowCount() == 3
    window.analysis.done(Project(window.project.source, 1, 6, Rules(), [Clip(0, 1, "new")]))
    assert [(c.label, c.enabled) for c in window.project.clips] == [
        ("new", True),
        ("test", False),
        ("new", True),
    ]
    window.rail.undo_button.click()
    window.rail.undo_button.click()
    assert [(c.start, c.end, c.enabled) for c in window.project.clips] == [(0, 1, True)]
    assert not window.rail.undo_button.isEnabled()


def test_film_closes_up_around_removed_parts(window):
    clips = [Clip(0, 1 / 3, "a"), Clip(1 / 3, 2 / 3, "b"), Clip(2 / 3, 1, "c")]
    window.project.clips = clips
    window.show_clips()
    window.editing.toggle(1, False)
    rows = window.clip_list.clips
    assert rows.starts == [0, 1 / 3, 1 / 3]
    assert [rows.details(row) for row in range(3)] == ["00:00", "– · ✓ reviewed", "00:00"]
    assert (
        window.deck.slider.maximum() == 500
        and window.deck.time_label.text() == "00:00.00"
        and window.deck.length_label.text() == "00:00.67"
    )
    # The second half of the film comes from behind the removed part.
    window.timeline.seek.emit(0.5)
    assert window.player.position == 834 and window.deck.time_label.text().startswith("00:00.50")
    wait_until(lambda: window.viewer.time == 0.834)
    # A removed clip can still be looked at from the list.
    window.show_clip(1)
    assert window.player.position == 334 and window.deck.slider.value() == 333
    window.editing.toggle(1, True)
    assert window.deck.time_label.text() == "00:00.33"
    assert window.deck.length_label.text() == "00:01.00"
    for row in range(3):
        window.editing.toggle(row, False)
    window.timeline.repaint()
    window.deck.play.click()
    wait_until(lambda: not window.player.playing())


def test_removing_backwards_continues_behind_the_cut(window):
    window.deck.slider.setValue(667)
    window.rail.remove.click()
    window.deck.slider.setValue(167)
    window.rail.remove.click()
    assert window.player.position == 667 and window.deck.slider.value() == 167
    assert window.status.text() == "Removed: 00:00.17 to 00:00.67"


def test_undo_first_drops_an_open_mark(window):
    window.rail.remove.click()
    window.rail.undo_button.click()
    assert not window.rail.remove.isChecked() and len(window.project.clips) == 1


def test_dragging_a_clip_edge_trims_and_can_be_undone_and_redone(window):
    three_clips(window)
    line, width = window.timeline, window.timeline.width()
    left = Qt.MouseButton.LeftButton
    QTest.mousePress(line, left, pos=QPoint(width - 2, 50))
    QTest.mouseMove(line, QPoint(width - 2 - round(width / 6), 50))
    # Until the edge is dropped only the display changes.
    assert ranges(window)[-1] == (4, 6, True) and not window.history.done
    line.repaint()
    QTest.mouseRelease(line, left, pos=QPoint(width - 2 - round(width / 6), 50))
    trimmed = [(0, 2, True), (2, 4, True), (4, 5, True), (5, 6, False)]
    assert ranges(window) == trimmed and window.clip_list.row == 2
    assert window.dirty and window.deck.slider.maximum() == 666
    assert window.status.text() == "Clip trimmed: 00:00.67 to 00:00.83"
    window.rail.undo_button.click()
    assert ranges(window) == [(0, 2, True), (2, 4, True), (4, 6, True)]
    window.rail.redo_button.click()
    assert ranges(window) == trimmed and not window.rail.redo_button.isEnabled()


def test_a_click_on_an_edge_still_jumps_there(window):
    three_clips(window)
    x = round(window.timeline.width() / 3) + 2
    QTest.mouseClick(window.timeline, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    assert abs(window.deck.slider.value() - 333) < 10
    assert not window.history.done and window.timeline.taken is None


def test_changing_clips_during_a_drag_drops_the_edge(window):
    three_clips(window)
    line, x = window.timeline, window.timeline.width() - 2
    QTest.mousePress(line, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    QTest.mouseMove(line, QPoint(x - 200, 50))
    window.editing.toggle(0, False)
    window.rail.undo_button.click()
    before = ranges(window)
    QTest.mouseRelease(line, Qt.MouseButton.LeftButton, pos=QPoint(x - 200, 50))
    assert ranges(window) == before


def test_keys_trim_the_selected_clip_to_the_picture_shown(window):
    three_clips(window)
    window.activateWindow()
    assert not window.panel.trims[0].isEnabled()
    QTest.keyClick(window, Qt.Key.Key_I)  # nothing is selected
    window.clip_list.select(1)
    window.deck.slider.setValue(500)
    QTest.keyClick(window, Qt.Key.Key_I)
    assert ranges(window) == [(0, 3, True), (3, 4, True), (4, 6, True)]
    # The picture shown stays in the clip, so pressing the key again changes nothing.
    window.deck.slider.setValue(667)
    for _ in range(2):
        QTest.keyClick(window, Qt.Key.Key_O)
        assert ranges(window) == [(0, 3, True), (3, 5, True), (5, 6, True)]
    assert len(window.history.done) == 2 and window.clip_list.row == 1


def test_keys_do_not_trim_from_far_away_or_removed_clips(window):
    three_clips(window)
    before = ranges(window)
    window.clip_list.select(2)
    window.deck.slider.setValue(0)
    QTest.keyClick(window, Qt.Key.Key_I)
    assert ranges(window) == before and "cannot reach" in window.status.text()
    window.editing.toggle(2, False)
    QTest.keyClick(window, Qt.Key.Key_I)
    assert "removed" in window.status.text() and len(window.history.done) == 1


def test_undo_and_redo_keys_go_through_fifty_edits(window):
    window.clip_list.select(0)
    window.activateWindow()
    states = [window.project.clips[0].zoom]
    for n in range(60):
        window.panel.zoom.setValue(1.05 + n / 100)
        states.append(window.project.clips[0].zoom)
    for step in range(1, 51):
        QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Undo))
        assert window.project.clips[0].zoom == states[-1 - step]
    assert not window.rail.undo_button.isEnabled()
    for step in range(50):
        QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Redo))
        assert window.project.clips[0].zoom == states[step - 50]
    assert not window.rail.redo_button.isEnabled()


def test_a_new_edit_or_project_ends_redo(window):
    window.clip_list.select(0)
    window.panel.zoom.setValue(2)
    window.rail.undo_button.click()
    assert window.rail.redo_button.isEnabled()
    window.clip_list.select(0)
    window.panel.zoom.setValue(3)
    assert not window.rail.redo_button.isEnabled() and not window.history.undone
    window.rail.undo_button.click()
    window.set_project(window.project)
    assert not window.rail.redo_button.isEnabled() and not window.history.undone
