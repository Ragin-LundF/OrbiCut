import os
import signal
import subprocess
import sys
import time
from pathlib import Path

# The default screen of this platform is smaller than the window.
os.environ.setdefault(
    "QT_QPA_PLATFORM", f"offscreen:configfile={Path(__file__).with_name('screen.json')}"
)

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QKeySequence, QWheelEvent
from PySide6.QtMultimedia import QAudio
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QWidget

from orbicut.demo import create_demo
from orbicut.gui import camera_tools, export_dialog, player
from orbicut.gui.export_dialog import ExportDialog
from orbicut.gui.window import Window
from orbicut.gui.worker import Worker
from orbicut.i18n.de import TEXTS
from orbicut.media.ffmpeg import JobCancelled
from orbicut.project.editing import film_time
from orbicut.project.model import CAMERA, FOLLOWED, Clip, Keyframe, Project, Rules
from orbicut.project.storage import load_project, save_project


def test_gui_project_seek_toggle_and_manual_camera(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=1, fps=6)
    window = Window()
    window.show()
    app.processEvents()
    assert window.project is None
    window.set_project(Project(str(source), 1, 6, Rules(), [Clip(0, 1, "test", [Keyframe(0, 0)])]))
    wait_until(lambda: window.frame is not None)
    assert window.table.rowCount() == 1
    assert not window.preview.pixmap().isNull()
    window.slider.setValue(500)
    assert "0.50" in window.time_label.text()
    window.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    assert not window.project.clips[0].enabled
    window.table.selectRow(0)
    window.sidebar.yaw.setValue(90)
    window.sidebar.apply.click()
    assert window.project.clips[0].yaw_at(0.5) == 90
    window.set_busy(True)
    assert not window.buttons[0].isEnabled()
    window.set_busy(False)
    window.dirty = False
    window.close()
    app.processEvents()


def test_worker_delivers_errors_without_blocking_event_loop():
    from PySide6.QtCore import QEventLoop, QThread, QTimer

    app = QApplication.instance() or QApplication([])
    loop = QEventLoop()
    errors, ticks = [], []

    def failing_action(progress, cancel):
        QThread.msleep(60)
        raise ValueError("expected test failure")

    worker = Worker(failing_action)
    worker.failed.connect(errors.append)
    worker.finished.connect(loop.quit)
    heartbeat = QTimer()
    heartbeat.timeout.connect(lambda: ticks.append(1))
    heartbeat.start(5)
    QTimer.singleShot(3000, loop.quit)
    worker.start()
    loop.exec()
    heartbeat.stop()
    worker.wait(1000)
    app.processEvents()
    assert not worker.isRunning()
    assert errors == ["expected test failure"]
    assert ticks


@pytest.fixture(autouse=True)
def no_waiting_for_a_user(monkeypatch):
    """A dialog that a test does not expect must fail, not wait forever."""
    monkeypatch.setattr(ExportDialog, "exec", lambda *a: pytest.fail("unexpected dialog"))
    for name in ("question", "warning"):
        monkeypatch.setattr(QMessageBox, name, lambda *a: pytest.fail("unexpected dialog"))


@pytest.fixture
def window(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=1, fps=6)
    window = Window()
    # The opening effect would last longer than this film.
    rules, clips = Rules(opening="cut"), [Clip(0, 1, "test", [Keyframe(0, 0)])]
    window.set_project(Project(str(source), 1, 6, rules, clips))
    window.show()
    wait_until(lambda: window.frame is not None)
    yield window
    if window.worker:
        window.worker.cancel.set()
        window.worker.wait()
    app.processEvents()
    window.dirty = False
    window.close()


def wait_until(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "Timed out"
        QApplication.processEvents()
        time.sleep(0.005)


def cancellable(progress, cancel):
    progress(40)
    assert cancel.wait(5)
    progress(41)
    raise JobCancelled


def test_cancelled_job_restores_controls_without_error_dialog(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: pytest.fail("unexpected dialog"))
    assert not window.cancel.isEnabled()
    window.run_job("Export", cancellable, lambda _: pytest.fail("must not complete"))
    assert window.cancel.isEnabled() and not window.buttons[0].isEnabled()
    wait_until(lambda: window.status.text() == "Export running · 40%")
    window.cancel.click()
    assert window.status.text() == "Cancelling Export …"
    wait_until(lambda: window.buttons[0].isEnabled())
    assert window.status.text() == "Export cancelled"
    assert not window.cancel.isEnabled()


def test_failed_job_shows_error_and_restores_controls(window, monkeypatch):
    dialogs = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))

    def failing(progress, cancel):
        raise ValueError("broken")

    window.run_job("Analysis", failing, lambda _: pytest.fail("must not complete"))
    wait_until(lambda: window.buttons[0].isEnabled())
    assert dialogs == ["Analysis failed: broken"] == [window.status.text()]
    assert not window.cancel.isEnabled()


def answer_export(monkeypatch, folder, **choices):
    """Fill in the export dialog as a user would, then press Export."""

    def fill(dialog):
        dialog.folder.setText(str(folder))
        for name, value in choices.items():
            field = getattr(dialog, name)
            if name == "name":
                field.setText(value)
            else:
                field.setCurrentIndex(field.findData(value))
        dialog.start.click()
        return dialog.result()

    monkeypatch.setattr(ExportDialog, "exec", fill)


def test_real_export_reports_completion_and_never_overwrites(window, monkeypatch, tmp_path):
    target = tmp_path / "cut.mp4"
    target.write_bytes(b"mine")
    answer_export(monkeypatch, tmp_path, name="cut.mp4")
    window.render()
    wait_until(lambda: window.buttons[0].isEnabled())
    assert window.status.text() == f"Export finished: {tmp_path / 'cut-2.mp4'}"
    assert (tmp_path / "cut-2.mp4").exists() and target.read_bytes() == b"mine"


@pytest.mark.parametrize(
    ("ending", "size", "pixels"), [(".mp4", "1080p", (1920, 1080)), (".mkv", "4k", (3840, 2160))]
)
def test_export_uses_the_chosen_format_and_size(
    window, monkeypatch, tmp_path, ending, size, pixels
):
    answer_export(monkeypatch, tmp_path, name="cut", format=ending, resolution=size)
    window.render()
    wait_until(lambda: not window.busy)
    capture = cv2.VideoCapture(str(tmp_path / f"cut{ending}"))
    shown = capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
    assert shown == pixels


def test_cancelled_export_dialog_starts_nothing(window, monkeypatch):
    monkeypatch.setattr(ExportDialog, "exec", lambda dialog: dialog.DialogCode.Rejected)
    window.render()
    assert not window.busy and window.worker is None


def test_export_dialog_explains_problems_and_remembers_choices(window, tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(export_dialog, "available_codecs", lambda: {"h264", "h265"})
    monkeypatch.setattr(export_dialog.shutil, "which", lambda name: name)
    dialog = ExportDialog(window, "film", "00:01.00", settings)
    dialog.folder.setText(str(tmp_path))
    assert dialog.start.isEnabled() and dialog.start.isDefault()
    assert "film.mp4" in dialog.note.text()
    assert not dialog.codec.model().item(2).isEnabled()
    assert "not in the installed FFmpeg" in dialog.codec.itemText(2)
    for name in ("", " ", ".mp4", "a/b", "a:b"):
        dialog.name.setText(name)
        assert not dialog.start.isEnabled() and "file name" in dialog.note.text(), name
    dialog.name.setText("film v1.2")
    assert dialog.target() == tmp_path / "film v1.2.mp4"
    dialog.folder.setText(str(tmp_path / "gone"))
    assert not dialog.start.isEnabled() and "does not exist" in dialog.note.text()
    dialog.folder.setText(str(tmp_path))
    for field, value in (
        (dialog.format, ".mkv"),
        (dialog.codec, "h265"),
        (dialog.resolution, "4k"),
    ):
        field.setCurrentIndex(field.findData(value))
    dialog.start.click()
    again = ExportDialog(window, "film", "00:01.00", settings)
    assert again.target() == tmp_path / "film.mkv"
    assert again.options() == ((3840, 2160), "h265", "standard")
    settings.setValue("export/codec", "av1")  # chosen before with another FFmpeg
    assert ExportDialog(window, "film", "", settings).codec.currentData() == "h264"


def test_closing_cancels_running_job_and_still_protects_edits(window, monkeypatch):
    answers = [QMessageBox.StandardButton.No]
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    window.dirty = True
    window.run_job("Export", cancellable, lambda _: None)
    window.close()
    assert window.isVisible() and not window.worker.cancel.is_set()
    # Confirm the cancellation, then decline to discard the unsaved edits.
    answers += [QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No]
    window.close()
    wait_until(lambda: not answers and window.buttons[0].isEnabled())
    assert window.isVisible() and window.dirty
    window.dirty = False
    window.run_job("Export", cancellable, lambda _: None)
    answers.append(QMessageBox.StandardButton.Yes)
    window.close()
    wait_until(lambda: not window.isVisible())
    assert not window.worker.isRunning()


def test_loading_project_with_missing_source_relinks(window, monkeypatch, tmp_path):
    source = tmp_path / "moving.mp4"
    create_demo(source, seconds=2, fps=6)
    path = tmp_path / "p.orbicut.json"
    clips = [Clip(0, 2, "new", [Keyframe(0, 30)], enabled=False)]
    save_project(Project(str(source), 2, 6, Rules(), clips), path)
    target = tmp_path / "elsewhere" / "renamed.mp4"
    target.parent.mkdir()
    source.rename(target)
    yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
    before, answers = window.project, []
    chosen = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (chosen.pop(0), ""))
    # Declining, or closing the file dialog, keeps the open project.
    for answers_given, files in [([no], [path]), ([yes], [path, ""])]:
        answers[:], chosen[:] = answers_given, map(str, files)
        window.load()
        assert window.project is before and not window.dirty
        assert not answers and not chosen
    # The first pick is unrelated footage and is refused; the second one fits.
    answers[:], chosen[:] = [yes, yes], [str(path), before.source, str(target)]
    window.load()
    assert window.project.source == str(target)
    assert window.project.clips == clips
    assert window.dirty


def test_failed_load_preserves_unsaved_project(window, monkeypatch, tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{")
    before, dialogs = window.project, []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))
    window.dirty = True
    window.load()
    assert window.project is before and window.dirty
    assert "damaged" in dialogs[0]


def test_actions_needing_a_project_are_disabled_when_empty():
    app = QApplication.instance() or QApplication([])
    empty = Window()
    enabled = [b.text() for b in empty.buttons if b.isEnabled()]
    assert enabled == ["Open video", "Open project"]
    assert not empty.slider.isEnabled()
    empty.close()
    app.processEvents()


def test_preview_follows_field_of_view_and_window_size(window):
    before = window.preview.pixmap().toImage()
    window.sidebar.fields["fov"].setValue(40)
    assert window.preview.pixmap().toImage() != before
    width = window.preview.pixmap().width()
    window.resize(window.width() + 300, window.height() + 300)
    wait_until(lambda: window.preview.pixmap().width() > width)


def test_clip_settings_change_the_selected_clip_and_survive_saving(window, tmp_path):
    assert not window.sidebar.view.isEnabled()
    window.table.selectRow(0)
    assert window.sidebar.view.isEnabled() and not window.dirty
    before = window.preview.pixmap().toImage()
    window.sidebar.view.setCurrentIndex(window.sidebar.view.findData("planet"))
    assert window.preview.pixmap().toImage() != before
    window.sidebar.transition.setCurrentIndex(window.sidebar.transition.findData("fade"))
    window.sidebar.zoom.setValue(1.5)
    assert window.dirty
    assert window.table.item(0, 4).text() == "Tiny planet"
    assert window.table.item(0, 5).text() == "Crossfade"
    save_project(window.project, tmp_path / "p.json")
    clip = load_project(tmp_path / "p.json").clips[0]
    assert (clip.view, clip.transition, clip.zoom) == ("planet", "fade", 1.5)


def test_playback_shows_every_frame_in_order_in_real_time_and_stops_at_the_end(window):
    shown = []
    show_view = window.show_view
    window.show_view = lambda: (shown.append(window.time), show_view())
    started = time.monotonic()
    window.play.click()
    assert window.player.playing()
    wait_until(lambda: not window.player.playing())
    assert time.monotonic() - started > 0.8
    assert shown[:6] == [n / 6 for n in range(6)]
    assert window.play.text() == "▶  Preview"
    wait_until(lambda: window.player.reading is None)


def test_seeking_while_playing_continues_from_the_new_position(window):
    window.play.click()
    wait_until(lambda: window.time > 0)
    window.slider.setValue(500)
    assert window.player.playing() and not window.player.streams
    wait_until(lambda: window.player.timer.isActive())
    assert window.player.upcoming == 3
    window.play.click()
    assert not window.player.playing() and not window.player.streams


def test_quick_seeks_end_on_the_newest_position(window):
    for position in (100, 300, 700, 500):
        window.slider.setValue(position)
    wait_until(lambda: window.player.reading is None)
    assert window.time == 0.5


def test_failing_playback_reports_and_stops(window, monkeypatch):
    dialogs = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))
    window.player.source = "/missing.mp4"
    window.play.click()
    wait_until(lambda: dialogs)
    assert "Playback failed" in dialogs[0]
    assert not window.player.playing()


class FakeSink:
    """Sound output whose clock runs at half speed or stops because the device is gone."""

    def __init__(self, lost=False):
        self.lost, self.started, self.free = lost, None, 4000

    def start(self):
        self.started = time.monotonic()
        return self

    def write(self, data):
        self.free -= len(data)
        return len(data)

    def bytesFree(self):
        return self.free

    def processedUSecs(self):
        return 0 if self.lost else (time.monotonic() - self.started) * 0.5e6

    def state(self):
        return QAudio.State.StoppedState if self.lost else QAudio.State.ActiveState

    def reset(self):
        pass


def test_picture_follows_the_sound_clock(window, monkeypatch):
    sink = FakeSink()
    monkeypatch.setattr(player, "open_sound", lambda: sink)
    # More sound than the output takes, so that its clock counts until the picture ends.
    monkeypatch.setattr(player, "stream_sound", lambda s, t, sounds, c: sounds.put(bytes(10**6)))
    window.play.click()
    wait_until(lambda: not window.player.playing())
    assert time.monotonic() - sink.started > 1.5


def test_a_slow_sound_device_does_not_skip_the_first_pictures(window, monkeypatch):
    class SlowSink(FakeSink):
        def start(self):
            time.sleep(0.4)
            return super().start()

    monkeypatch.setattr(player, "open_sound", lambda: SlowSink(lost=True))
    monkeypatch.setattr(player, "stream_sound", lambda s, t, sounds, c: sounds.put(bytes(100)))
    shown = []
    window.player.played.connect(lambda frame, time: shown.append(time))
    window.play.click()
    wait_until(lambda: not window.player.playing())
    assert shown[0] == 0


def test_picture_continues_when_the_sound_output_is_lost(window, monkeypatch):
    monkeypatch.setattr(player, "open_sound", lambda: FakeSink(lost=True))
    monkeypatch.setattr(player, "stream_sound", lambda s, t, sounds, c: sounds.put(bytes(100)))
    window.play.click()
    wait_until(lambda: not window.player.playing())
    assert window.time > 0.8


def test_removing_a_part_can_be_undone_and_survives_a_new_analysis(window):
    window.slider.setValue(500)
    wait_until(lambda: window.time == 0.5)
    window.remove.click()
    assert window.remove.text() == "Remove up to here  (X)"
    window.slider.setValue(167)
    window.remove.click()  # at once: the picture of the new position is not there yet
    spans = [(round(c.start, 2), round(c.end, 2), c.enabled) for c in window.project.clips]
    assert spans == [(0, 0.17, True), (0.17, 0.5, False), (0.5, 1, True)]
    assert window.dirty and window.table.rowCount() == 3
    window.analysis_done(Project(window.project.source, 1, 6, Rules(), [Clip(0, 1, "new")]))
    assert [(c.label, c.enabled) for c in window.project.clips] == [
        ("new", True),
        ("test", False),
        ("new", True),
    ]
    window.undo_button.click()
    window.undo_button.click()
    assert [(c.start, c.end, c.enabled) for c in window.project.clips] == [(0, 1, True)]
    assert not window.undo_button.isEnabled()


def test_shortcuts_survive_a_changing_button_text(window):
    window.activateWindow()
    QTest.keyClick(window, Qt.Key.Key_X)
    window.slider.setValue(500)
    QTest.keyClick(window, Qt.Key.Key_X)
    assert [clip.enabled for clip in window.project.clips] == [False, True]


def test_language_changes_at_once_and_is_remembered(window, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    window.settings = settings
    window.project.clips[0].label = FOLLOWED
    window.project.clips[0].zoom = 1.5
    window.table.selectRow(0)
    window.language.setCurrentIndex(window.language.findData("de"))
    try:
        assert not [text for _, text in window.texts.entries if text not in TEXTS]
        assert window.buttons[0].text() == "Video öffnen"
        assert window.play.text() == "▶  Vorschau"
        assert window.sidebar.zoom.text() == "1,50 ×" and window.table.currentRow() == 0
        shown = [window.table.item(0, column).text() for column in (3, 4, 5)]
        assert shown == ["Folgt einer Gruppe", "Zoom 1,5×", "Schnitt"]
        assert window.project.clips[0].label == FOLLOWED and not window.dirty
        assert QApplication.translate("QPlatformTheme", "&No") == "&Nein"
        restarted = Window(settings)
        assert restarted.buttons[0].text() == "Video öffnen"
        restarted.close()
    finally:
        window.language.setCurrentIndex(window.language.findData("en"))
    assert window.buttons[0].text() == "Open video"


def test_film_closes_up_around_removed_parts(window):
    clips = [Clip(0, 1 / 3, "a"), Clip(1 / 3, 2 / 3, "b"), Clip(2 / 3, 1, "c")]
    window.project.clips = clips
    window.show_clips()
    window.table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
    times = [[window.table.item(row, column).text() for column in (1, 2)] for row in range(3)]
    assert times == [["00:00.00", "00:00.33"], ["–", "–"], ["00:00.33", "00:00.67"]]
    assert window.slider.maximum() == 500 and window.time_label.text() == "00:00.00 / 00:00.67"
    # The second half of the film comes from behind the removed part.
    window.timeline.seek.emit(0.5)
    assert window.player.position == 834 and window.time_label.text().startswith("00:00.50")
    wait_until(lambda: window.time == 0.834)
    # A removed clip can still be looked at from the table.
    window.select_clip(1, 0)
    assert window.player.position == 334 and window.slider.value() == 333
    window.table.item(1, 0).setCheckState(Qt.CheckState.Checked)
    assert window.time_label.text() == "00:00.33 / 00:01.00"
    for row in range(3):
        window.table.item(row, 0).setCheckState(Qt.CheckState.Unchecked)
    window.timeline.repaint()
    window.play.click()
    wait_until(lambda: not window.player.playing())


def test_removing_backwards_continues_behind_the_cut(window):
    window.slider.setValue(667)
    window.remove.click()
    window.slider.setValue(167)
    window.remove.click()
    assert window.player.position == 667 and window.slider.value() == 167
    assert window.status.text() == "Removed: 00:00.17 to 00:00.67"


def test_undo_first_drops_an_open_mark(window):
    window.remove.click()
    window.undo_button.click()
    assert window.remove.text() == "Remove from here  (X)" and len(window.project.clips) == 1


def test_playback_skips_removed_parts(window):
    window.project.clips = [Clip(0, 1 / 3, "a"), Clip(1 / 3, 2 / 3, "b", enabled=False)]
    window.project.clips.append(Clip(2 / 3, 1, "c"))
    shown, show_view = [], window.show_view
    window.show_view = lambda: (shown.append(round(window.time * 6)), show_view())
    window.play.click()
    wait_until(lambda: not window.player.playing())
    # A busy computer may drop late pictures, but never shows removed ones.
    assert not {2, 3} & set(shown) and shown[-1] == 5


def test_click_in_the_picture_turns_the_camera_to_the_group(window, monkeypatch):
    calls = []

    def follow(source, fps, size, start, end, yaw, progress, cancel, watch):
        calls.append((start, end, yaw))
        return [Keyframe(start, yaw), Keyframe(end, yaw)]

    monkeypatch.setattr(camera_tools, "follow", follow)
    window.show_view()
    picture = window.preview.pixmap().deviceIndependentSize()
    # The right edge of a normal lens lies at half the field of view on the horizon.
    window.sidebar.fields["pitch"].setValue(0)
    center = window.preview.rect().center()
    edge = QPoint(center.x() + int(picture.width() / 2) - 1, center.y())
    QTest.mouseClick(window.preview, Qt.MouseButton.LeftButton, pos=edge)
    assert not window.busy and window.camera.look is None  # a plain click does nothing
    window.follow_button.click()
    QTest.mouseClick(window.preview, Qt.MouseButton.LeftButton, pos=edge)
    assert not window.follow_button.isChecked() and not window.preview.picking
    wait_until(lambda: calls and not window.busy)
    assert calls[0][:2] == (0, 1) and abs(calls[0][2] - 37.5) < 1
    clip = window.project.clips[0]
    assert clip.label == FOLLOWED and clip.pinned
    # It starts where the camera was looking and turns from there.
    assert abs(clip.yaw_at(0)) < 1e-6 and window.undo_button.isEnabled()


def test_focus_while_playing_continues_the_playback(window, monkeypatch):
    monkeypatch.setattr(
        camera_tools, "follow", lambda *a: [Keyframe(a[3], a[5]), Keyframe(a[4], a[5])]
    )
    window.play.click()
    wait_until(lambda: window.time > 0)
    window.camera.follow(0.5, 0.5)
    assert not window.player.playing()
    wait_until(lambda: not window.busy)
    assert window.player.playing() and len(window.project.clips) == 2


def test_unsaved_changes_survive_a_crash(window, monkeypatch, tmp_path):
    path = tmp_path / "data" / "autosave.orbicut.json"
    window.recovery.start(path)
    window.recovery.timer.setInterval(10)
    window.table.selectRow(0)
    window.sidebar.zoom.setValue(1.5)
    window.sidebar.fields["min_clip_seconds"].setValue(
        window.sidebar.fields["max_clip_seconds"].value() + 1
    )
    wait_until(path.exists)
    # A second window stands in for the next start after a crash.
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    restarted = Window()
    restarted.recovery.start(path)
    assert restarted.project.clips[0].zoom == 1.5 and restarted.dirty
    restarted.recovery.save()
    assert path.exists()
    restarted.close()
    assert not list(path.parent.iterdir())


def test_declined_recovery_is_discarded(window, monkeypatch, tmp_path):
    path = tmp_path / "autosave.orbicut.json"
    save_project(window.project, path)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    empty = Window()
    empty.recovery.start(path)
    assert empty.project is None and not path.exists()
    empty.close()


def test_recovery_without_its_video_is_kept(window, monkeypatch, tmp_path):
    path = tmp_path / "autosave.orbicut.json"
    save_project(window.project, path)
    (tmp_path / "demo.mp4").rename(tmp_path / "gone.mp4")
    yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
    answers, dialogs = [yes, no], []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))
    empty = Window()
    empty.recovery.start(path)
    empty.close()
    kept = list(tmp_path.glob("unsaved-*.orbicut.json"))
    assert len(kept) == 1 and str(kept[0]) in dialogs[0]


def test_saving_removes_the_recovery_file(window, monkeypatch, tmp_path):
    path, target = tmp_path / "autosave.orbicut.json", tmp_path / "mine.orbicut.json"
    window.recovery.start(path)
    window.recovery.save()
    assert path.exists()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(target), ""))
    window.save()
    assert target.exists() and not path.exists() and not window.dirty


def test_the_app_starts_and_restores_after_being_killed(window, tmp_path):
    save_project(window.project, tmp_path / "p.json")
    script = """
import os, signal, sys
from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox
from orbicut.gui import app
from orbicut.project.storage import load_project

folder, step = sys.argv[1:]
class Paths(QStandardPaths):
    writableLocation = staticmethod(lambda kind: folder)
app.QStandardPaths = Paths
QMessageBox.question = lambda *a: QMessageBox.StandardButton.Yes
def act():
    window = next(w for w in QApplication.topLevelWidgets() if isinstance(w, app.Window))
    if step == "crash":
        window.set_project(load_project(folder + "/p.json"))
        window.table.selectRow(0)
        window.sidebar.zoom.setValue(2.5)
        window.recovery.save()
        os.kill(os.getpid(), signal.SIGKILL)
    print(window.project.clips[0].zoom, window.dirty)
    window.close()
QTimer.singleShot(0, act)
app.launch()
"""
    runs = [
        subprocess.run(
            [sys.executable, "-c", script, str(tmp_path), step],
            capture_output=True,
            text=True,
            timeout=30,
        )
        for step in ("crash", "restart")
    ]
    assert runs[0].returncode == -signal.SIGKILL, runs[0].stderr
    assert runs[1].stdout.split() == ["2.5", "True"], runs[1].stderr
    assert not (tmp_path / "Orbicut" / "autosave.orbicut.json").exists()


def drag(window, dx, dy):
    center = window.preview.rect().center()
    QTest.mousePress(window.preview, Qt.MouseButton.LeftButton, pos=center)
    QTest.mouseMove(window.preview, center + QPoint(dx // 2, dy // 2))
    QTest.mouseMove(window.preview, center + QPoint(dx, dy))
    QTest.mouseRelease(window.preview, Qt.MouseButton.LeftButton, pos=center + QPoint(dx, dy))


def test_dragging_turns_the_camera_and_k_sets_a_keyframe(window, monkeypatch):
    monkeypatch.setattr(camera_tools, "follow", lambda *a: pytest.fail("a drag is not a click"))
    window.show_view()
    before = window.preview.pixmap().toImage()
    drag(window, -100, 40)
    assert window.preview.pixmap().toImage() != before
    # The scene follows the mouse: pulled left shows what is right, pulled down looks up.
    yaw, pitch = window.camera.look
    assert yaw > 5 and pitch > Rules().pitch + 2
    assert len(window.history) == 0
    turned = window.preview.pixmap().toImage()
    window.key_button.click()
    clip = window.project.clips[0]
    assert window.camera.look is None and window.preview.pixmap().toImage() == turned
    assert (clip.label, clip.pinned) == (CAMERA, True)
    assert (clip.yaw_at(0), clip.pitch_at(0)) == (yaw, pitch)
    window.undo_button.click()
    assert window.project.clips[0].keyframes == [Keyframe(0, 0)]
    assert window.preview.pixmap().toImage() == before


def test_unused_mouse_direction_is_dropped_when_moving_on(window):
    drag(window, -100, 0)
    assert window.camera.look
    window.slider.setValue(500)
    assert window.camera.look is None and window.project.clips[0].keyframes == [Keyframe(0, 0)]


def test_dragging_pauses_the_playback(window):
    window.play.click()
    wait_until(lambda: window.time > 0)
    drag(window, -100, 0)
    assert window.camera.look and not window.player.playing()


def test_followed_group_is_shown_while_it_is_measured(window, monkeypatch):
    seen = []
    show = window.show_picture
    monkeypatch.setattr(
        window,
        "show_picture",
        lambda *a: (seen.append((a[1], a[2], len(a[3:] and a[3]))), show(*a)),
    )

    def follow(source, fps, size, start, end, yaw, progress, cancel, watch):
        view = np.zeros((540, 960, 3), np.uint8)
        watch(0.2, view, np.array([[480.0, 270.0]]))
        watch(0.3, view, np.empty((0, 2)))
        return [Keyframe(start, yaw), Keyframe(end, yaw)]

    monkeypatch.setattr(camera_tools, "follow", follow)
    window.camera.follow(0.4, 0.5)
    # The answer to the click is on screen before any measuring.
    assert seen == [("Looking for the group …", (0.4, 0.5), 0)]
    wait_until(lambda: not window.busy)
    assert [(note.split(" · ")[0], points) for note, _, points in seen[1:3]] == [
        ("Learning the path of the group", 1),
        ("The group is hidden", 0),
    ]
    assert seen[-1][0].startswith("The camera follows the group")
    assert "often hidden" in window.status.text() and window.camera.target is None


def test_cancelled_following_leaves_no_marks(window, monkeypatch):
    monkeypatch.setattr(camera_tools, "follow", lambda *a: cancellable(a[6], a[7]))
    before = window.preview.pixmap().toImage()
    window.camera.follow(0.4, 0.5)
    assert window.preview.pixmap().toImage() != before
    wait_until(lambda: "40%" in window.status.text())
    window.cancel.click()
    wait_until(lambda: not window.busy)
    assert window.preview.pixmap().toImage() == before and len(window.project.clips) == 1


def test_choosing_a_group_can_be_left_again(window):
    before = window.preview.pixmap().toImage()
    window.follow_button.click()
    assert window.preview.pixmap().toImage() != before
    # Shaky clicks must not turn the camera while choosing.
    window.preview.picked.disconnect()
    drag(window, -100, 0)
    assert window.camera.look is None
    window.follow_button.click()
    assert window.preview.pixmap().toImage() == before
    drag(window, -100, 0)
    assert window.camera.look


def three_clips(window):
    window.project.clips = [Clip(0, 1 / 3, "a"), Clip(1 / 3, 2 / 3, "b"), Clip(2 / 3, 1, "c")]
    window.show_clips()


def ranges(window):
    """Start and end in frames, and whether the clip is in the film."""
    return [(round(c.start * 6), round(c.end * 6), c.enabled) for c in window.project.clips]


def test_dragging_a_clip_edge_trims_and_can_be_undone_and_redone(window):
    three_clips(window)
    line, width = window.timeline, window.timeline.width()
    left = Qt.MouseButton.LeftButton
    QTest.mousePress(line, left, pos=QPoint(width - 2, 50))
    QTest.mouseMove(line, QPoint(width - 2 - round(width / 6), 50))
    # Until the edge is dropped only the display changes.
    assert ranges(window)[-1] == (4, 6, True) and not window.history
    line.repaint()
    QTest.mouseRelease(line, left, pos=QPoint(width - 2 - round(width / 6), 50))
    trimmed = [(0, 2, True), (2, 4, True), (4, 5, True), (5, 6, False)]
    assert ranges(window) == trimmed and window.table.currentRow() == 2
    assert window.dirty and window.slider.maximum() == 666
    assert window.status.text() == "Clip trimmed: 00:00.67 to 00:00.83"
    window.undo_button.click()
    assert ranges(window) == [(0, 2, True), (2, 4, True), (4, 6, True)]
    window.redo_button.click()
    assert ranges(window) == trimmed and not window.redo_button.isEnabled()


def test_a_click_on_an_edge_still_jumps_there(window):
    three_clips(window)
    x = round(window.timeline.width() / 3) + 2
    QTest.mouseClick(window.timeline, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    assert abs(window.slider.value() - 333) < 10
    assert not window.history and window.timeline.taken is None


def test_changing_clips_during_a_drag_drops_the_edge(window):
    three_clips(window)
    line, x = window.timeline, window.timeline.width() - 2
    QTest.mousePress(line, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    QTest.mouseMove(line, QPoint(x - 200, 50))
    window.toggle_clip(0, False)
    window.undo_button.click()
    before = ranges(window)
    QTest.mouseRelease(line, Qt.MouseButton.LeftButton, pos=QPoint(x - 200, 50))
    assert ranges(window) == before


def test_keys_trim_the_selected_clip_to_the_picture_shown(window):
    three_clips(window)
    window.activateWindow()
    assert not window.sidebar.trims[0].isEnabled()
    QTest.keyClick(window, Qt.Key.Key_I)  # nothing is selected
    window.table.selectRow(1)
    window.slider.setValue(500)
    QTest.keyClick(window, Qt.Key.Key_I)
    assert ranges(window) == [(0, 3, True), (3, 4, True), (4, 6, True)]
    # The picture shown stays in the clip, so pressing the key again changes nothing.
    window.slider.setValue(667)
    for _ in range(2):
        QTest.keyClick(window, Qt.Key.Key_O)
        assert ranges(window) == [(0, 3, True), (3, 5, True), (5, 6, True)]
    assert len(window.history) == 2 and window.table.currentRow() == 1


def test_keys_do_not_trim_from_far_away_or_removed_clips(window):
    three_clips(window)
    before = ranges(window)
    window.table.selectRow(2)
    window.slider.setValue(0)
    QTest.keyClick(window, Qt.Key.Key_I)
    assert ranges(window) == before and "cannot reach" in window.status.text()
    window.table.item(2, 0).setCheckState(Qt.CheckState.Unchecked)
    QTest.keyClick(window, Qt.Key.Key_I)
    assert "removed" in window.status.text() and len(window.history) == 1


def test_undo_and_redo_keys_go_through_fifty_edits(window):
    window.table.selectRow(0)
    window.activateWindow()
    states = [window.project.clips[0].zoom]
    for n in range(60):
        window.sidebar.zoom.setValue(1.05 + n / 100)
        states.append(window.project.clips[0].zoom)
    for step in range(1, 51):
        QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Undo))
        assert window.project.clips[0].zoom == states[-1 - step]
    assert not window.undo_button.isEnabled()
    for step in range(50):
        QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Redo))
        assert window.project.clips[0].zoom == states[step - 50]
    assert not window.redo_button.isEnabled()


def test_a_new_edit_or_project_ends_redo(window):
    window.table.selectRow(0)
    window.sidebar.zoom.setValue(2)
    window.undo_button.click()
    assert window.redo_button.isEnabled()
    window.table.selectRow(0)
    window.sidebar.zoom.setValue(3)
    assert not window.redo_button.isEnabled() and not window.undone
    window.undo_button.click()
    window.set_project(window.project)
    assert not window.redo_button.isEnabled() and not window.undone


def test_nothing_can_be_edited_during_a_job(window):
    three_clips(window)
    window.table.selectRow(1)
    window.sidebar.zoom.setValue(2)
    window.undo_button.click()
    before = ranges(window)
    window.table.selectRow(1)
    window.run_job("Export", cancellable, lambda _: None)
    window.activateWindow()
    for key in "IOXK":
        QTest.keyClick(window, key)
    QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Redo))
    line, x = window.timeline, window.timeline.width() - 2
    QTest.mousePress(line, Qt.MouseButton.LeftButton, pos=QPoint(x, 50))
    QTest.mouseMove(line, QPoint(x - 200, 50))
    QTest.mouseRelease(line, Qt.MouseButton.LeftButton, pos=QPoint(x - 200, 50))
    window.trim(1, True, 0.5)
    assert ranges(window) == before and len(window.undone) == 1 and not window.history
    window.cancel.click()
    wait_until(lambda: not window.busy)
    assert window.redo_button.isEnabled()


@pytest.fixture
def long_film(window):
    """95 minutes in clips of 8 seconds; only the timeline is tested, no picture is read."""
    window.player.seek = lambda position: setattr(window.player, "position", position)
    window.project.duration = 5704
    window.project.clips = [Clip(n * 8, n * 8 + 8, "a") for n in range(713)]
    window.show_clips()
    window.go_to(0)
    return window


def wheel(line, x, turn, modifier=Qt.KeyboardModifier.NoModifier):
    position = QPointF(x, 50)
    event = QWheelEvent(
        position,
        line.mapToGlobal(position),
        QPoint(),
        QPoint(0, turn),
        Qt.MouseButton.NoButton,
        modifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(line, event)


def film_at(line, x):
    left, scale = line.view()
    return left + x / scale


def test_zooming_in_a_long_film_makes_edges_draggable(long_film):
    window, line = long_film, long_film.timeline
    width = line.width()
    assert line.edge_at(1) is None and not line.bar.isVisible()
    window.go_to(4000)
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
    window.show_position(line.span + 1)  # playback runs out of the view
    assert line.shows(line.span + 1) and line.view()[0] > 0
    line.scroll_to(3000)
    window.show_position(line.span + 2)
    assert line.view()[0] == 3000  # looking elsewhere is not disturbed
    window.select_clip(20, 0)
    assert line.shows(160)
    # Removing most of the film leaves the view inside what remains.
    line.scroll_to(5600)
    window.remember()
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
    window.undo_button.click()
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


def test_typing_a_minus_in_a_field_does_not_zoom(long_film):
    window, field = long_film, long_film.sidebar.fields["pitch"]
    window.timeline.zoom(8)
    span = window.timeline.span
    window.activateWindow()
    field.setFocus()
    field.selectAll()
    QTest.keyClicks(field, "-20")
    assert field.value() == -20 and window.timeline.span == span


def visible_parts(window):
    root = window.centralWidget()
    parts = root.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
    return [part for part in parts if part.isVisible()]


def test_full_screen_preview_shows_only_the_film_and_can_be_left(window):
    window.activateWindow()
    before, width = visible_parts(window), window.preview.width()
    for leave in (Qt.Key.Key_F, Qt.Key.Key_Escape):
        QTest.keyClick(window, Qt.Key.Key_F)
        assert window.isFullScreen() and len(visible_parts(window)) == 5
        assert window.full_button.text() == "Leave full screen  (F)"
        wait_until(lambda: window.preview.width() == window.width())
        assert window.preview.height() > window.height() - 70
        # The picture is rendered again for the new size.
        wait_until(
            lambda: (
                window.preview.pixmap().height() >= window.preview.height() - 1
                or window.preview.pixmap().width() >= window.preview.width() - 1
            )
        )
        QTest.keyClick(window, leave)
        wait_until(lambda: not window.covered)
        assert not window.isFullScreen() and visible_parts(window) == before
        assert window.full_button.text() == "Full screen  (F)"
        wait_until(lambda: window.preview.width() == width)


def test_space_plays_only_in_full_screen(window):
    window.activateWindow()
    window.slider.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert not window.player.playing()
    window.full_button.click()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert window.player.playing()
    # Playing goes on when full screen is left.
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert window.player.playing()


def test_camera_and_undo_work_in_full_screen(window):
    window.activateWindow()
    window.full_button.click()
    wait_until(lambda: window.preview.width() == window.width())
    drag(window, -100, 0)
    QTest.keyClick(window, Qt.Key.Key_K)
    assert window.project.clips[0].label == CAMERA
    QTest.keySequence(window, QKeySequence(QKeySequence.StandardKey.Undo))
    assert window.project.clips[0].label == "test"


def test_full_screen_ended_by_the_system_brings_the_editor_back(window):
    before = visible_parts(window)
    window.full_button.click()
    window.showNormal()
    wait_until(lambda: not window.covered)
    assert visible_parts(window) == before


def test_full_screen_preview_returns_to_a_full_screen_editor(window):
    window.showFullScreen()
    before = visible_parts(window)
    window.full_button.click()
    window.full_button.click()
    assert window.isFullScreen() and visible_parts(window) == before


def test_a_job_that_ends_in_full_screen_leaves_no_controls_behind(window):
    before = visible_parts(window)
    window.run_job("Export", cancellable, lambda _: None)
    window.full_button.click()
    window.worker.cancel.set()
    wait_until(lambda: not window.busy)
    window.full_button.click()
    wait_until(lambda: not window.covered)
    assert visible_parts(window) == before


def middle(window):
    return window.preview.pixmap().toImage()


def test_the_opening_stays_when_the_beginning_is_removed(window):
    three_clips(window)
    window.sidebar.opening.setCurrentIndex(window.sidebar.opening.findData("planet"))
    wait_until(lambda: window.player.reading is None)
    opened = middle(window)
    window.sidebar.opening.setCurrentIndex(window.sidebar.opening.findData("cut"))
    wait_until(lambda: window.player.reading is None)
    plain = middle(window)
    assert window.dirty and plain != opened and window.rules().opening == "cut"
    window.sidebar.opening.setCurrentIndex(window.sidebar.opening.findData("planet"))
    window.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    window.go_to(1 / 3)
    wait_until(lambda: window.player.reading is None and window.time > 0.3)
    with_planet = middle(window)
    window.sidebar.opening.setCurrentIndex(window.sidebar.opening.findData("cut"))
    wait_until(lambda: window.player.reading is None)
    assert middle(window) != with_planet
    # The removed clip itself is shown without it.
    window.select_clip(0, 0)
    assert window.camera.film_time(window.project.clips[0]) == float("inf")


def test_the_first_clip_has_no_transition_of_its_own(window):
    three_clips(window)
    window.table.selectRow(0)
    assert not window.sidebar.transition.isEnabled() and window.sidebar.view.isEnabled()
    window.table.selectRow(1)
    assert window.sidebar.transition.isEnabled()
    window.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    assert not window.sidebar.transition.isEnabled()


def test_a_quiet_beginning_is_removed_only_on_request(window, monkeypatch):
    questions = []
    answer = QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", lambda *a: (questions.append(a[2]), answer)[1])
    window.quiet_start = 0.5
    window.offer_start()
    assert "before 00:00" in questions[0] and ranges(window) == [(0, 6, True)]
    answer = QMessageBox.StandardButton.Yes
    window.offer_start()
    assert len(questions) == 1  # asked once
    window.quiet_start = 0.5
    window.offer_start()
    assert ranges(window) == [(0, 3, False), (3, 6, True)] and window.slider.value() == 0
    # Now the beginning is the user's own decision.
    window.quiet_start = 0.7
    window.offer_start()
    assert len(questions) == 2
    window.undo_button.click()
    assert ranges(window) == [(0, 6, True)]


def test_analysis_passes_its_suggestion_on(window, monkeypatch):
    offered = []

    def analyze(source, rules, progress, cancel, suggest_start):
        assert rules.prefer_front is False
        suggest_start(0.5)
        return Project(source, 1, 6, rules, [Clip(0, 1, "new")])

    monkeypatch.setattr("orbicut.gui.window.analyze", analyze)
    monkeypatch.setattr(
        window, "offer_start", lambda: offered.append((window.busy, window.quiet_start))
    )
    window.sidebar.front.setChecked(False)
    window.analyze_video()
    wait_until(lambda: offered)
    assert offered == [(False, 0.5)] and not window.sidebar.front.isChecked()
