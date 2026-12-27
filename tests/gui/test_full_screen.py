from helpers import cancellable, drag, three_clips, wait_until
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QCursor, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from orbicut.project.model import CAMERA


def visible_parts(window):
    page = window.editor
    parts = page.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
    return [part for part in [window.header, *parts] if part.isVisible()]


def test_full_screen_preview_shows_only_the_film_and_can_be_left(window):
    window.activateWindow()
    before, width = visible_parts(window), window.preview.width()
    for leave in (Qt.Key.Key_F, Qt.Key.Key_Escape):
        QTest.keyClick(window, Qt.Key.Key_F)
        assert window.isFullScreen()
        assert set(visible_parts(window)) == {window.preview, window.deck}
        controls = (window.deck.slider, window.deck.time_label, window.deck.length_label)
        controls += (window.deck.repeat, *window.deck.transport, window.deck.full_button)
        assert all(part.isVisible() for part in (*controls, window.clip_list.decisions))
        assert window.deck.full_button.toolTip() == "Leave full screen  (F)"
        wait_until(lambda: window.preview.width() == window.width())
        assert window.preview.height() > window.height() - 130
        # The picture is rendered again for the new size.
        wait_until(
            lambda: (
                window.preview.pixmap().height() >= window.preview.height() - 1
                or window.preview.pixmap().width() >= window.preview.width() - 1
            )
        )
        QTest.keyClick(window, leave)
        wait_until(lambda: not window.full_screen.covered)
        assert not window.isFullScreen() and visible_parts(window) == before
        assert window.deck.full_button.toolTip() == "Full screen  (F)"
        wait_until(lambda: window.preview.width() == width)


def test_space_plays_in_the_editor_and_in_full_screen(window):
    window.activateWindow()
    window.deck.slider.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert window.player.playing()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert not window.player.playing()
    window.deck.full_button.click()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert window.player.playing()
    # Playing goes on when full screen is left.
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.player.playing()


def test_camera_and_undo_work_in_full_screen(window):
    window.activateWindow()
    window.deck.full_button.click()
    wait_until(lambda: window.preview.width() == window.width())
    drag(window, -100, 0)
    QTest.keyClick(window, Qt.Key.Key_K)
    assert window.project.clips[0].label == CAMERA
    QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Undo))
    assert window.project.clips[0].label == "test"


def test_full_screen_ended_by_the_system_brings_the_editor_back(window):
    before = visible_parts(window)
    window.deck.full_button.click()
    window.showNormal()
    wait_until(lambda: not window.full_screen.covered)
    assert visible_parts(window) == before


def test_full_screen_preview_returns_to_a_full_screen_editor(window):
    window.showFullScreen()
    before = visible_parts(window)
    window.deck.full_button.click()
    window.deck.full_button.click()
    assert window.isFullScreen() and visible_parts(window) == before


def test_a_job_that_ends_in_full_screen_leaves_no_controls_behind(window):
    before = visible_parts(window)
    window.jobs.run("Export", cancellable, lambda _: None)
    window.deck.full_button.click()
    window.jobs.worker.cancel.set()
    wait_until(lambda: not window.jobs.busy)
    window.deck.full_button.click()
    wait_until(lambda: not window.full_screen.covered)
    assert visible_parts(window) == before


def in_window(window, widget):
    return QRect(widget.mapTo(window, QPoint()), widget.size())


def enter(window):
    """Full screen, with the mouse at the top of the picture."""
    window.activateWindow()
    window.deck.full_button.click()
    wait_until(lambda: window.preview.size() == window.size())
    point_at(window, QPoint(300, 100))


def point_at(window, position):
    QCursor.setPos(window.mapToGlobal(position))
    QTest.mouseMove(window.windowHandle(), position)


def pointer_hidden(window):
    return window.preview.cursor().shape() == Qt.CursorShape.BlankCursor


def test_deck_floats_over_the_picture_and_messages_above_it(window):
    window.clip_list.select(0)
    enter(window)
    deck = window.deck
    card = in_window(window, deck)
    assert card.width() == 880 and window.height() - card.bottom() - 1 == 24
    assert abs(card.center().x() - window.rect().center().x()) <= 1
    assert card.height() == deck.sizeHint().height()
    assert deck.rect().contains(window.clip_list.decisions.geometry())
    QTest.keyClick(window, Qt.Key.Key_E)  # an edit: its message offers undo
    assert not window.project.clips[0].enabled
    window.full_screen.timer.timeout.emit()
    assert not deck.isVisible()
    assert window.status.isVisible() and window.status.undo.isVisible()
    assert in_window(window, window.status).bottom() < card.top()
    window.status.undo.click()
    assert window.project.clips[0].enabled
    window.resize(1000, 700)
    wait_until(lambda: window.preview.size() == window.size())
    assert deck.width() == min(880, round(window.width() * 0.94))
    assert window.height() - in_window(window, deck).bottom() - 1 == 24


def test_deck_and_pointer_hide_until_mouse_or_key(window):
    enter(window)
    assert window.badge.isVisible()
    window.full_screen.timer.start(1)
    wait_until(lambda: not window.deck.isVisible())
    assert pointer_hidden(window) and not window.badge.isVisible()
    QTest.mouseMove(window.windowHandle(), QPoint(300, 100))  # it did not move at all
    assert not window.deck.isVisible()
    point_at(window, QPoint(310, 110))
    assert window.deck.isVisible() and not pointer_hidden(window)
    assert window.badge.isVisible()
    window.full_screen.timer.timeout.emit()
    assert not window.deck.isVisible()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert window.deck.isVisible() and not pointer_hidden(window) and window.player.playing()
    # Leaving while it is hidden brings everything back, and nothing hides in the editor.
    window.full_screen.timer.timeout.emit()
    window.showNormal()
    wait_until(lambda: not window.full_screen.covered)
    assert window.deck.isVisible() and not pointer_hidden(window)
    assert not window.full_screen.timer.isActive() and window.status.lift == 0


def test_deck_stays_while_it_is_used(window):
    enter(window)
    point_at(window, in_window(window, window.deck).center())
    window.full_screen.timer.timeout.emit()
    assert window.deck.isVisible() and window.full_screen.timer.isActive()
    # A click leaves the focus on the button, which must not keep the deck.
    window.deck.repeat.setFocus()
    point_at(window, QPoint(300, 100))
    window.full_screen.timer.timeout.emit()
    assert not window.deck.isVisible() and window.focusWidget() is window.preview
    QTest.keyClick(window, Qt.Key.Key_Tab)
    assert window.deck.isAncestorOf(window.focusWidget())
    window.full_screen.timer.timeout.emit()
    assert window.deck.isVisible()


def test_clips_are_decided_in_full_screen_and_the_list_gets_its_buttons_back(window):
    three_clips(window)
    window.clip_list.select(0)
    clips, focus = window.clip_list, window.clip_list.view
    focus.setFocus()
    for _ in range(2):
        enter(window)
        assert window.deck.isAncestorOf(clips.keep) and clips.keep.isVisible()
        clips.keep.click()
        QTest.keyClick(window, Qt.Key.Key_E)
        QTest.keyClick(window, Qt.Key.Key_F)
        wait_until(lambda: not window.full_screen.covered)
        assert clips.isAncestorOf(clips.keep) and clips.keep.isVisible()
        assert clips.rect().contains(clips.decisions.geometry())
        assert window.focusWidget() is focus
        window.clip_list.select(0)
    assert window.project.clips[0].reviewed
