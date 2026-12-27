from helpers import three_clips, wait_until
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from orbicut.gui.theme import ACCENT, REMOVED, YOURS
from orbicut.project.model import UNPLANNED


def test_the_badge_names_the_clip_in_the_picture_and_its_state(window):
    badge = window.badge
    three_clips(window)
    window.show_clip(1)
    wait_until(lambda: badge.text() == "Clip 2 · b")
    assert badge.isVisible() and ACCENT in badge.dot.styleSheet()
    window.clip_list.select(1)
    window.panel.zoom.setValue(1.5)
    assert badge.text() == "Clip 2 · Your camera" and YOURS in badge.dot.styleSheet()
    window.editing.toggle(1, False)
    assert badge.text() == "Removed · not in the film" and REMOVED in badge.dot.styleSheet()
    window.project.clips = window.project.clips[:1]
    window.project.clips[0].label = UNPLANNED
    window.update_controls()
    assert badge.isHidden()


def test_the_badge_stays_away_while_it_rests(window):
    window.badge.rest(True)
    window.viewer.show_view()
    assert window.badge.isHidden()
    window.badge.rest(False)
    assert window.badge.isVisible()


def test_escape_cancels_an_open_cut_before_it_leaves_full_screen(window):
    window.activateWindow()
    for full in (False, True):
        QTest.keyClick(window, Qt.Key.Key_X)
        if full:
            QTest.keyClick(window, Qt.Key.Key_F)
        assert window.badge.text().startswith("Cut starts at 00:00.00 · press X at the end, Esc")
        QTest.keyClick(window, Qt.Key.Key_Escape)
        assert window.timeline.mark is None and window.badge.text() == "Clip 1 · test"
        assert not window.rail.remove.isChecked() and window.isFullScreen() == full
    QTest.keyClick(window, Qt.Key.Key_Escape)
    wait_until(lambda: not window.full_screen.covered)
    assert not window.history.done
