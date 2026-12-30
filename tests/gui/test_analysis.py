import shutil

import pytest
from helpers import ranges, three_clips, wait_until, wheel
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbicut.gui.analysis_dialog import DEFAULTS, AnalysisDialog, default_rules
from orbicut.media.panoramas import PanoramaCache
from orbicut.project.model import REVIEW, SUGGESTED, Clip, Project, Rules


def middle(window):
    return window.preview.pixmap().toImage()


def test_the_opening_stays_when_the_beginning_is_removed(window):
    three_clips(window)
    window.panel.opening.setCurrentIndex(window.panel.opening.findData("planet"))
    wait_until(lambda: window.player.reading is None)
    opened = middle(window)
    window.panel.opening.setCurrentIndex(window.panel.opening.findData("cut"))
    wait_until(lambda: window.player.reading is None)
    plain = middle(window)
    assert window.dirty and plain != opened and window.rules().opening == "cut"
    window.panel.opening.setCurrentIndex(window.panel.opening.findData("planet"))
    window.editing.toggle(0, False)
    window.viewer.go_to(1 / 3)
    wait_until(lambda: window.player.reading is None and window.viewer.time > 0.3)
    with_planet = middle(window)
    window.panel.opening.setCurrentIndex(window.panel.opening.findData("cut"))
    wait_until(lambda: window.player.reading is None)
    assert middle(window) != with_planet
    # The removed clip itself is shown without it.
    window.show_clip(0)
    assert window.camera.film_time(window.project.clips[0]) == float("inf")


def test_the_first_clip_has_no_transition_of_its_own(window):
    three_clips(window)
    window.clip_list.select(0)
    assert not window.panel.transition.isEnabled() and window.panel.view.isEnabled()
    window.clip_list.select(1)
    assert window.panel.transition.isEnabled()
    window.editing.toggle(0, False)
    assert not window.panel.transition.isEnabled()


def test_a_quiet_beginning_is_removed_only_on_request(window):
    card = window.result
    window.analysis.quiet_start = 0.5
    window.analysis.show_result()
    assert "before 00:00" in card.question.text() and card.quiet.isVisible()
    card.keep_beginning.click()
    assert card.isVisible() and card.quiet.isHidden() and ranges(window) == [(0, 6, True)]
    window.analysis.show_result()
    assert card.quiet.isHidden()  # asked once
    window.analysis.quiet_start = 0.5
    window.analysis.show_result()
    card.begin_later.click()
    assert ranges(window) == [(0, 3, False), (3, 6, True)] and window.deck.slider.value() == 0
    assert card.isVisible() and card.quiet.isHidden()
    # Now the beginning is the user's own decision.
    window.analysis.quiet_start = 0.7
    window.analysis.show_result()
    assert card.quiet.isHidden()
    window.rail.undo_button.click()
    assert ranges(window) == [(0, 6, True)] and card.isHidden()


def suggestions(window):
    clips = [
        Clip(0, 1 / 6, "Nothing happens here", enabled=False),
        Clip(1 / 6, 2 / 6, SUGGESTED),
        Clip(2 / 6, 3 / 6, REVIEW),
        Clip(3 / 6, 4 / 6, REVIEW),
        Clip(4 / 6, 1, "Your camera", pinned=True),
    ]
    window.project.clips = clips
    window.show_clips()
    window.analysis.show_result()
    return window.result


def test_the_card_after_the_analysis_leads_into_the_review(window):
    card, panel = suggestions(window), window.clip_list
    assert card.title.text() == "3 clips suggested" and card.check.text() == "Check these 2"
    assert card.empty_text.text() == "1 empty scene left out, 00:00"
    window.activateWindow()
    QTest.keyClick(card.check, Qt.Key.Key_Return)  # not the key that keeps a clip
    assert card.isHidden() and panel.filter.name == "check" and panel.row == 2
    assert window.focusWidget() is panel.view and not window.history.done
    card = suggestions(window)
    window.project.clips[2].reviewed = window.project.clips[0].pinned = True
    window.analysis.show_result()
    assert card.check.text() == "Check this one" and card.empty.isHidden()
    card.review.click()
    assert card.isHidden() and panel.filter.name == "all" and panel.row == 1
    card = suggestions(window)
    card.show_empty.click()
    assert card.isHidden() and panel.filter.name == "removed" and panel.row == 0


def test_the_card_has_nothing_to_check_without_doubtful_clips(window):
    window.analysis.show_result()
    card = window.result
    assert card.check.isHidden() and card.advice.isHidden() and card.empty.isHidden()
    assert card.review.objectName() == "primary" and window.focusWidget() is card.review


@pytest.mark.parametrize(
    "leave",
    [
        lambda w: w.result.close_button.click(),
        lambda w: QTest.keyClick(w.result.check, Qt.Key.Key_Escape),
        lambda w: w.deck.play.click(),
        lambda w: w.clip_list.pick(3),
        lambda w: w.deck.slider.setValue(300),
        lambda w: w.editing.toggle(1, False),
        lambda w: w.rail.follow_button.click(),
        lambda w: w.jobs.set_busy(True),
    ],
    ids=["close", "escape", "play", "clip", "seek", "edit", "follow", "job"],
)
def test_the_card_goes_away(window, leave):
    window.activateWindow()
    card = suggestions(window)
    assert card.isVisible() and card.size() == window.preview.size()
    leave(window)
    assert card.isHidden()
    window.jobs.set_busy(False)


def test_analysis_starts_only_after_its_options_are_confirmed(window, monkeypatch):
    monkeypatch.setattr("orbicut.gui.analysis_job.analyze", lambda *a, **k: pytest.fail("started"))
    monkeypatch.setattr(AnalysisDialog, "exec", lambda dialog: 0)
    before = window.project
    window.analysis.start()
    assert not window.jobs.busy and window.project is before and not window.dirty


def test_analysis_dialog_explains_impossible_lengths(window):
    dialog = AnalysisDialog(window, Rules(fov=60), again=True)
    kept = dialog.note.text()
    assert not dialog.disclosure.isChecked() and dialog.disclosure.content.isHidden()
    dialog.fields["min_clip_seconds"].setValue(9)
    assert not dialog.start.isEnabled() and "minimum" in dialog.note.text()
    assert dialog.disclosure.isChecked() and not dialog.disclosure.content.isHidden()
    dialog.fields["max_clip_seconds"].setValue(9)
    assert dialog.start.isEnabled() and dialog.note.text() == kept
    rules = dialog.rules()
    assert (rules.fov, rules.min_clip_seconds, rules.max_clip_seconds) == (60, 9, 9)
    wheel(dialog.fields["min_clip_seconds"], 10, 120)  # scrolling past a field
    wheel(dialog.zoom.slider, 10, 120)
    assert dialog.rules() == rules


def test_analysis_dialog_opens_high_enough_and_in_the_chosen_language(window):
    for language, zoom in (("de", "1,40 ×"), ("en", "1.40 ×")):
        window.change_language(language)
        dialog = AnalysisDialog(window, Rules())
        dialog.show()
        QApplication.processEvents()
        assert dialog.scroll.verticalScrollBar().maximum() == 0
        assert dialog.zoom.text() == zoom
        dialog.close()


def test_saved_defaults_are_used_for_new_videos(window, tmp_path):
    window.settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    dialog = AnalysisDialog(window, window.rules())
    dialog.visitors.setChecked(True)
    dialog.usual_zoom.setValue(0.8)
    dialog.fields["max_clip_seconds"].setValue(15)
    dialog.save.click()
    assert "Saved" in dialog.note.text()
    dialog.visitors.setChecked(False)
    assert "Saved" not in dialog.note.text()  # this change is not part of it
    assert window.rules().usual_zoom == 1  # the open project stays as it is
    window.files.begin_project(window.project.source)
    rules = window.rules()
    assert (rules.show_visitors, rules.usual_zoom, rules.max_clip_seconds) == (True, 0.8, 15)
    for damaged in ("{", "[]", '{"max_zoom": 9}', '{"unknown": 1}'):
        window.settings.setValue(DEFAULTS, damaged)
        assert default_rules(window.settings) is None


def test_analysis_passes_its_suggestion_on(window, monkeypatch):
    offered = []

    def analyze(source, rules, progress, cancel, suggest_start, frames_dir):
        assert rules.prefer_front is False and rules.skip_empty is False
        assert rules.show_visitors is True and rules.max_zoom == 1.5
        suggest_start(0.5)
        return Project(
            source, 1, 6, rules, [Clip(0, 0.5, "new"), Clip(0.5, 1, "empty", enabled=False)]
        )

    monkeypatch.setattr("orbicut.gui.analysis_job.analyze", analyze)
    monkeypatch.setattr(
        window.analysis,
        "show_result",
        lambda: offered.append((window.jobs.busy, window.analysis.quiet_start)),
    )

    def choose(dialog):
        dialog.front.setChecked(False)
        dialog.skip_empty.setChecked(False)
        assert not dialog.visitors.isChecked()
        dialog.visitors.setChecked(True)
        dialog.zoom.setValue(1.5)
        dialog.fields["max_clip_seconds"].setValue(15)
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(AnalysisDialog, "exec", choose)
    window.analysis.start()
    wait_until(lambda: offered)
    assert offered == [(False, 0.5)] and window.rules().max_clip_seconds == 15
    assert not window.rules().prefer_front


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg is not installed")
def test_an_analysis_leaves_pictures_for_the_clips(window, monkeypatch, tmp_path):
    window.cache = PanoramaCache(tmp_path / "thumbs")
    monkeypatch.setattr(AnalysisDialog, "exec", lambda dialog: 1)
    window.analysis.start()
    wait_until(lambda: not window.jobs.busy)
    clip, rules = window.project.clips[0], window.rules()
    wait_until(lambda: window.thumbnails.picture(clip, rules) is not None)
