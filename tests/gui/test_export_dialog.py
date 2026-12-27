import cv2
import pytest
from helpers import wait_until, wheel
from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from orbicut.gui import export_dialog
from orbicut.gui.export_dialog import ExportDialog
from orbicut.project.model import REVIEW, SUGGESTED, Clip


def choose(dialog, **choices):
    """Press the button of each option, as a user would."""
    for name, value in choices.items():
        getattr(dialog, name).buttons[value].click()


def warnings(dialog):
    return [label.text() for label in dialog.findChildren(QLabel, "warning")]


def answer_export(monkeypatch, folder, name, **choices):
    """Fill in the export dialog as a user would, then press Export."""

    def fill(dialog):
        dialog.folder.setText(str(folder))
        dialog.name.setText(name)
        choose(dialog, **choices)
        dialog.start.click()
        return dialog.result()

    monkeypatch.setattr(ExportDialog, "exec", fill)


def test_real_export_reports_completion_and_never_overwrites(window, monkeypatch, tmp_path):
    target = tmp_path / "cut.mp4"
    target.write_bytes(b"mine")
    answer_export(monkeypatch, tmp_path, name="cut.mp4")
    window.files.export_film()
    wait_until(lambda: window.buttons[0].isEnabled())
    assert window.header.strip.label.text() == "Export finished: cut-2.mp4"
    assert window.header.strip.label.toolTip() == str(tmp_path / "cut-2.mp4")
    assert (tmp_path / "cut-2.mp4").exists() and target.read_bytes() == b"mine"


@pytest.mark.parametrize(
    ("ending", "size", "pixels"), [(".mp4", "1080p", (1920, 1080)), (".mkv", "4k", (3840, 2160))]
)
def test_export_uses_the_chosen_format_and_size(
    window, monkeypatch, tmp_path, ending, size, pixels
):
    answer_export(monkeypatch, tmp_path, name="cut", format=ending, resolution=size)
    window.files.export_film()
    wait_until(lambda: not window.jobs.busy)
    capture = cv2.VideoCapture(str(tmp_path / f"cut{ending}"))
    shown = capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
    assert shown == pixels


def test_cancelled_export_dialog_starts_nothing(window, monkeypatch):
    monkeypatch.setattr(ExportDialog, "exec", lambda dialog: dialog.DialogCode.Rejected)
    window.files.export_film()
    assert not window.jobs.busy and window.jobs.worker is None


def test_export_dialog_explains_problems_and_remembers_choices(window, tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(export_dialog, "available_codecs", lambda: {"h264", "h265"})
    monkeypatch.setattr(export_dialog.shutil, "which", lambda name: name)
    dialog = ExportDialog(window, "film", 1, settings)
    dialog.folder.setText(str(tmp_path))
    assert dialog.start.isEnabled() and dialog.start.isDefault()
    assert "film.mp4" in dialog.note.text()
    assert not dialog.codec.buttons["av1"].isEnabled()
    assert dialog.codec.buttons["h265"].isEnabled()
    assert "AV1 · not in the installed FFmpeg" in dialog.codec_hint.text()
    for name in ("", " ", ".mp4", "a/b", "a:b"):
        dialog.name.setText(name)
        assert not dialog.start.isEnabled() and "file name" in dialog.note.text(), name
    dialog.name.setText("film v1.2")
    assert dialog.target() == tmp_path / "film v1.2.mp4"
    dialog.folder.setText(str(tmp_path / "gone"))
    assert not dialog.start.isEnabled() and "does not exist" in dialog.note.text()
    dialog.folder.setText(str(tmp_path))
    choose(dialog, format=".mkv", codec="h265", resolution="4k")
    dialog.start.click()
    again = ExportDialog(window, "film", 1, settings)
    assert again.target() == tmp_path / "film.mkv"
    assert again.options() == ((3840, 2160), "h265", 14)
    settings.setValue("export/codec", "av1")  # chosen before with another FFmpeg
    assert ExportDialog(window, "film", 1, settings).codec.chosen() == "h264"


def test_the_quality_suggests_a_bitrate_that_can_be_changed(window, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    dialog = ExportDialog(window, "film", 3600, settings)
    dialog.folder.setText(str(tmp_path))
    assert dialog.bitrate.value() == 12 and "5.5 GB" in dialog.note.text().replace(",", ".")
    choose(dialog, quality="high")
    assert dialog.bitrate.value() == 18
    choose(dialog, codec="h265", resolution="4k")
    assert dialog.bitrate.value() == 24
    wheel(dialog.bitrate, 10, 120)  # scrolling past it
    assert dialog.bitrate.value() == 24
    dialog.bitrate.setValue(30)
    assert dialog.disclosure.summary.text() == "MP4 · H.265 · 4K · 30 Mbit/s"
    assert "13.6 GB" in dialog.note.text().replace(",", ".")
    dialog.start.click()
    again = ExportDialog(window, "film", 60, settings, fps=60)
    assert again.options() == ((3840, 2160), "h265", 30)  # the own choice stays
    choose(again, quality="high")  # it was chosen all the time; back to its bitrate
    assert again.bitrate.value() == 36
    again.folder.setText(str(tmp_path))
    again.start.click()
    assert ExportDialog(window, "film", 60, settings).bitrate.value() == 24


def test_export_options_open_and_change_with_the_keyboard(window, tmp_path):
    dialog = ExportDialog(window, "film", 1)
    dialog.folder.setText(str(tmp_path))
    dialog.show()
    dialog.activateWindow()
    wait_until(dialog.name.hasFocus)

    def press(key):
        QTest.keyClick(QApplication.focusWidget(), key)

    assert not dialog.format.isVisible()
    assert dialog.disclosure.summary.text() == "MP4 · H.264 · 1080p · Standard · 12 Mbit/s"
    press(Qt.Key.Key_Tab)
    press(Qt.Key.Key_Space)
    assert dialog.format.isVisible()
    press(Qt.Key.Key_Tab)
    press(Qt.Key.Key_Right)
    assert dialog.disclosure.summary.text() == "MKV · H.264 · 1080p · Standard · 12 Mbit/s"
    assert dialog.ending.text() == ".mkv" and "film.mkv" in dialog.note.text()
    press(Qt.Key.Key_Return)
    assert dialog.result() == dialog.DialogCode.Accepted
    dialog.show()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.result() == dialog.DialogCode.Rejected


def test_export_buttons_stay_visible_on_a_low_screen(window, monkeypatch):
    class LowScreen:
        def availableGeometry(self):
            return QRect(0, 0, 1280, 600)

    monkeypatch.setattr(ExportDialog, "screen", lambda dialog: LowScreen())
    dialog = ExportDialog(window, "a_very_long_name_" * 10, 1)
    dialog.show()
    QApplication.processEvents()
    assert dialog.scroll.widget().width() == dialog.scroll.viewport().width()
    closed = dialog.height()
    dialog.disclosure.click()
    QApplication.processEvents()
    assert closed < dialog.height() < 600 and dialog.y() + dialog.height() <= 600
    assert dialog.scroll.verticalScrollBar().maximum() > 0
    bottom = dialog.start.mapTo(dialog, dialog.start.rect().bottomRight())
    assert dialog.rect().contains(bottom)
    dialog.disclosure.click()
    assert dialog.height() == closed


def test_export_warns_about_clips_nobody_has_checked(window, monkeypatch, tmp_path):
    shown = []

    def look(dialog):
        dialog.folder.setText(str(tmp_path))
        shown.append((warnings(dialog), dialog.start.isEnabled(), dialog.note.text()))
        return dialog.DialogCode.Rejected

    monkeypatch.setattr(ExportDialog, "exec", look)
    clips = [
        Clip(0, 0.2, REVIEW),
        Clip(0.2, 0.4, REVIEW),
        Clip(0.4, 0.6, REVIEW, pinned=True),
        Clip(0.6, 0.8, REVIEW, enabled=False),
        Clip(0.8, 1, SUGGESTED),
    ]
    window.project.clips = clips
    window.files.export_film()
    (warning,), possible, _ = shown.pop()
    assert "2 clips have not been checked" in warning and possible
    for clip in clips:
        clip.enabled = False
    window.files.export_film()
    none, possible, reason = shown.pop()
    assert not none and not possible and "No clips are active" in reason


def test_enter_on_cancel_does_not_start_the_export(window):
    dialog = ExportDialog(window, "film", 1)
    dialog.show()
    dialog.activateWindow()  # Enter also has a meaning in the main window
    wait_until(lambda: QApplication.activeWindow() is dialog)
    cancel = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Cancel")
    cancel.setFocus()
    QTest.keyClick(cancel, Qt.Key.Key_Return)
    assert not dialog.isVisible() and dialog.result() == ExportDialog.DialogCode.Rejected
