import pytest
from helpers import cancellable, wait_until
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbicut.gui.clip_view import ROW_HEIGHT
from orbicut.project.model import FOLLOWED, REVIEW, SUGGESTED, UNPLANNED, Clip, Project, Rules


def fill(window, labels, **states):
    """One clip per label, each three frames of a film that is longer than the demo."""
    clips = [Clip(n / 2, (n + 1) / 2, label) for n, label in enumerate(labels)]
    for name, rows in states.items():
        for row in rows:
            setattr(clips[row], name, name != "enabled")
    window.project.clips = clips
    window.show_clips()
    QApplication.processEvents()


def press(window, *keys):
    window.activateWindow()
    window.clip_list.view.setFocus()
    for key in keys:
        QTest.keyClick(window.clip_list.view, key)


def shown(window):
    """Rows of the clips that the filter lets through."""
    view = window.clip_list.view
    return [view.source_row(view.model().index(n, 0)) for n in range(view.model().rowCount())]


def click(window, row):
    view = window.clip_list.view
    place = view.visualRect(view.model().index(row, 0)).center()
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=place)


def test_a_row_says_everything_about_its_clip(window):
    labels = [SUGGESTED, REVIEW, FOLLOWED, SUGGESTED, SUGGESTED]
    fill(window, labels, enabled=[1], pinned=[2, 3], reviewed=[1, 4])
    window.project.clips[4].end = 5000
    window.clip_list.refresh()
    index = window.clip_list.clips.index
    role = Qt.ItemDataRole.AccessibleTextRole
    assert [index(row).data(role) for row in range(5)] == [
        "Clip 1, 00:00, Suggested group",
        "Clip 2, – · ✓ reviewed, Removed",
        "Clip 3, 00:00, Following a group",
        "Clip 4, 00:01, Your camera",
        "Clip 5, 00:01 · ✓ reviewed, Suggested group",
    ]
    symbols = [window.clip_list.clips.state(row)[0] for row in range(5)]
    assert symbols == ["●", "✕", "◎", "◆", "●"]


def test_each_filter_shows_its_clips_and_goes_to_one_of_them(window):
    labels = [SUGGESTED, REVIEW, REVIEW, REVIEW, REVIEW, REVIEW]
    fill(window, labels, enabled=[2], pinned=[3], reviewed=[4])
    panel = window.clip_list
    for name, rows, text in (
        ("check", [1, 5], "To check 2"),
        ("mine", [3], "Mine 1"),
        ("removed", [2], "Removed 1"),
        ("all", [0, 1, 2, 3, 4, 5], "All 6"),
    ):
        control = panel.filters[name]
        assert control.text() == text
        (control.click if name in ("all", "check") else control.trigger)()
        assert shown(window) == rows and panel.row in rows
        assert [key for key, other in panel.filters.items() if other.isChecked()] == [name]
        assert text in panel.progress_text.text() or name in ("all", "check")
    assert panel.progress_text.text() == "1 of 6 reviewed"


def test_keep_and_next_goes_through_the_clips_to_check_and_can_be_undone(window):
    fill(window, [REVIEW, SUGGESTED, REVIEW, REVIEW])
    panel = window.clip_list
    panel.filters["check"].click()
    window.show_clip(2)
    panel.select(2)
    press(window, Qt.Key.Key_Return)
    assert panel.row == 3 and window.player.position == 1500
    # At the end those that were left out come next.
    press(window, Qt.Key.Key_Return)
    assert panel.row == 0 and shown(window) == [0]
    press(window, Qt.Key.Key_Enter)
    assert shown(window) == [] and panel.view.empty_text == "Nothing left to check."
    assert [clip.reviewed for clip in window.project.clips] == [True, False, True, True]
    assert not any(clip.pinned for clip in window.project.clips)
    window.clip_list.view.viewport().repaint()
    window.rail.undo_button.click()
    window.rail.undo_button.click()
    assert panel.row == 3 and shown(window) == [0, 3] and window.player.position == 1500
    window.rail.redo_button.click()
    assert shown(window) == [0]


def test_keeping_a_reviewed_clip_again_is_no_edit(window):
    fill(window, [REVIEW, REVIEW], reviewed=[0])
    window.clip_list.select(0)
    press(window, Qt.Key.Key_Return)
    assert window.clip_list.row == 1 and not window.history.done and not window.dirty


@pytest.mark.parametrize("key", [Qt.Key.Key_E, Qt.Key.Key_Backspace, Qt.Key.Key_Delete])
def test_remove_and_restore_go_on_and_can_be_undone(window, key):
    fill(window, [SUGGESTED, REVIEW, SUGGESTED])
    panel, clips = window.clip_list, window.project.clips
    panel.select(1)
    assert panel.remove.text() == "Remove"
    press(window, key)
    assert (clips[1].enabled, clips[1].pinned, clips[1].reviewed) == (False, True, True)
    assert panel.row == 2 and window.status.text() == "Clip 2 removed"
    panel.filters["removed"].trigger()
    assert panel.row == 1 and panel.remove.text() == "Restore"
    press(window, key)
    assert clips[1].enabled and shown(window) == [] and window.status.text() == "Clip 2 restored"
    window.rail.undo_button.click()
    window.rail.undo_button.click()
    assert window.project.clips[1] == Clip(0.5, 1, REVIEW)
    assert panel.row == 1 and window.player.position == 500


def test_arrows_and_n_choose_clips_and_show_them(window):
    fill(window, [REVIEW, SUGGESTED, REVIEW, SUGGESTED, REVIEW])
    panel = window.clip_list
    press(window, Qt.Key.Key_Down, Qt.Key.Key_Down)
    assert panel.row == 1 and window.player.position == 500
    press(window, Qt.Key.Key_Up)
    assert panel.row == 0 and window.timeline.selected == 0
    press(window, Qt.Key.Key_N, Qt.Key.Key_N, Qt.Key.Key_N)
    assert panel.row == 0  # around the end
    # A clip that the filter leaves out can be the current one, for example while playing.
    panel.filters["check"].click()
    panel.select(3)
    press(window, Qt.Key.Key_Up)
    assert panel.row == 2
    panel.select(3)
    press(window, Qt.Key.Key_Down)
    assert panel.row == 4
    panel.filters["removed"].trigger()
    press(window, Qt.Key.Key_N)
    assert panel.filter.name == "check" and panel.row == 0


def test_commands_of_one_letter_work_while_the_list_has_the_focus(window):
    window.clip_list.select(0)
    span = window.timeline.span
    press(window, Qt.Key.Key_G)
    assert window.rail.follow_button.isChecked()
    press(window, Qt.Key.Key_G, Qt.Key.Key_X)
    assert window.timeline.mark is not None
    press(window, Qt.Key.Key_K)
    assert any(key.user for key in window.project.clips[0].keyframes)
    fill(window, [SUGGESTED] * 9)
    press(window, Qt.Key.Key_Plus)
    assert window.timeline.span != span
    window.clip_list.select(0)
    # C begins every name; it must not look for one.
    press(window, Qt.Key.Key_C, Qt.Key.Key_C)
    assert window.clip_list.row == 0
    press(window, Qt.Key.Key_F)
    assert window.isFullScreen()


def test_enter_on_a_choice_does_not_decide_about_the_clip(window):
    window.clip_list.select(0)
    window.activateWindow()
    window.panel.turn_to("all")
    window.panel.opening.setFocus()
    assert QApplication.focusWidget() is window.panel.opening
    QTest.keyClick(window.panel.opening, Qt.Key.Key_Return)
    assert not window.project.clips[0].reviewed


def test_a_click_goes_to_the_beginning_also_of_the_current_clip(window):
    fill(window, [SUGGESTED] * 3)
    click(window, 1)
    assert window.clip_list.row == 1 and window.player.position == 500
    window.viewer.go_to(0.8)
    click(window, 1)
    assert window.player.position == 500


def test_nothing_is_decided_during_a_job(window):
    fill(window, [REVIEW, REVIEW])
    window.clip_list.select(0)
    window.jobs.run("Export", cancellable, lambda _: None)
    window.activateWindow()
    for key in (Qt.Key.Key_E, Qt.Key.Key_Return, Qt.Key.Key_N):
        QTest.keyClick(window, key)
    assert window.clip_list.row == 0 and not window.history.done
    window.jobs.worker.cancel.set()
    wait_until(lambda: not window.jobs.busy)


def test_more_below_is_visible_until_the_end_is_reached(window):
    fill(window, [SUGGESTED] * 200)
    view, bar = window.clip_list.view, window.clip_list.view.verticalScrollBar()
    assert bar.isVisible() and view.fade.isVisible()
    assert bar.maximum() == 200 * ROW_HEIGHT - view.viewport().height()
    # The fade covers the last row, which must still take the mouse.
    place = QPoint(50, view.viewport().height() - 5)
    assert view.childAt(place) is not view.fade
    bar.setValue(bar.maximum())
    assert not view.fade.isVisible()
    # An edit that changes the number of clips keeps the place in the list.
    bar.setValue(100 * ROW_HEIGHT)
    window.editing.remove_part(50.1, 50.3)
    assert len(window.project.clips) == 202 and bar.value() == 100 * ROW_HEIGHT


def test_before_the_analysis_the_list_only_says_what_will_come(window):
    fill(window, [UNPLANNED])
    panel = window.clip_list
    assert panel.view.empty_text == "Clips appear here after the analysis."
    assert not panel.keep.isVisible() and not panel.filters["all"].isVisible()
    press(window, Qt.Key.Key_E, Qt.Key.Key_Return, Qt.Key.Key_N)
    assert not window.history.done
    fill(window, [SUGGESTED, SUGGESTED])
    assert panel.keep.isVisible() and shown(window) == [0, 1]


def test_only_visible_clips_ask_for_pictures(window, monkeypatch):
    asked, kept = set(), []
    monkeypatch.setattr(window.thumbnails, "picture", lambda c, rules: asked.add(c.start))
    monkeypatch.setattr(window.thumbnails, "keep", lambda clips, rules: kept.append(clips))
    fill(window, [SUGGESTED] * 200)
    view = window.clip_list.view
    view.verticalScrollBar().setValue(100 * ROW_HEIGHT)
    asked.clear()
    view.viewport().repaint()
    visible = {clip.start for clip in kept[-1]}
    assert 50 in asked and asked <= visible and len(visible) <= view.height() / ROW_HEIGHT + 2


def test_a_new_analysis_keeps_reviewed_only_for_clips_it_keeps(window):
    fill(window, [REVIEW, REVIEW], reviewed=[0, 1], pinned=[1])
    window.analysis.done(Project(window.project.source, 1, 6, Rules(), [Clip(0, 1, REVIEW)]))
    assert [clip.reviewed for clip in window.project.clips] == [False, True]
