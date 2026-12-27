import numpy as np
import pytest
from helpers import cancellable, drag, three_clips, wait_until, wheel
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from orbicut.gui import camera_tools
from orbicut.project.model import CAMERA, FOLLOWED, Keyframe, Rules


def test_click_in_the_picture_turns_the_camera_to_the_group(window, monkeypatch):
    calls = []

    def follow(source, fps, size, start, end, yaw, progress, cancel, watch):
        calls.append((start, end, yaw))
        return [Keyframe(start, yaw), Keyframe(end, yaw)]

    monkeypatch.setattr(camera_tools, "follow", follow)
    window.viewer.show_view()
    picture = window.preview.pixmap().deviceIndependentSize()
    # The right edge of a normal lens lies at half the field of view on the horizon.
    window.panel.fields["pitch"].setValue(0)
    center = window.preview.rect().center()
    edge = QPoint(center.x() + int(picture.width() / 2) - 1, center.y())
    QTest.mouseClick(window.preview, Qt.MouseButton.LeftButton, pos=edge)
    assert not window.jobs.busy and window.camera.look is None  # a plain click does nothing
    window.rail.follow_button.click()
    QTest.mouseClick(window.preview, Qt.MouseButton.LeftButton, pos=edge)
    assert not window.rail.follow_button.isChecked() and not window.preview.picking
    wait_until(lambda: calls and not window.jobs.busy)
    assert calls[0][:2] == (0, 1) and abs(calls[0][2] - 37.5) < 1
    clip = window.project.clips[0]
    assert clip.label == FOLLOWED and clip.pinned
    # It starts where the camera was looking and turns from there.
    assert abs(clip.yaw_at(0)) < 1e-6 and window.rail.undo_button.isEnabled()


def test_focus_while_playing_continues_the_playback(window, monkeypatch):
    monkeypatch.setattr(
        camera_tools, "follow", lambda *a: [Keyframe(a[3], a[5]), Keyframe(a[4], a[5])]
    )
    window.deck.play.click()
    wait_until(lambda: window.viewer.time > 0)
    window.camera.follow(0.5, 0.5)
    assert not window.player.playing()
    wait_until(lambda: not window.jobs.busy)
    assert window.player.playing() and len(window.project.clips) == 2


def test_dragging_turns_the_camera_and_k_sets_a_keyframe(window, monkeypatch):
    monkeypatch.setattr(camera_tools, "follow", lambda *a: pytest.fail("a drag is not a click"))
    window.viewer.show_view()
    before = window.preview.pixmap().toImage()
    drag(window, -100, 40)
    assert window.preview.pixmap().toImage() != before
    # The scene follows the mouse: pulled left shows what is right, pulled down looks up.
    yaw, pitch = window.camera.look
    assert yaw > 5 and pitch > Rules().pitch + 2
    assert len(window.history.done) == 0
    turned = window.preview.pixmap().toImage()
    window.rail.key_button.click()
    clip = window.project.clips[0]
    assert window.camera.look is None and window.preview.pixmap().toImage() == turned
    assert (clip.label, clip.pinned) == (CAMERA, True)
    assert (clip.yaw_at(0), clip.pitch_at(0)) == (yaw, pitch)
    window.rail.undo_button.click()
    assert window.project.clips[0].keyframes == [Keyframe(0, 0)]
    assert window.preview.pixmap().toImage() == before


def test_unused_mouse_direction_is_dropped_when_moving_on(window):
    drag(window, -100, 0)
    assert window.camera.look
    window.deck.slider.setValue(500)
    assert window.camera.look is None and window.project.clips[0].keyframes == [Keyframe(0, 0)]


def test_dragging_pauses_the_playback(window):
    window.deck.play.click()
    wait_until(lambda: window.viewer.time > 0)
    drag(window, -100, 0)
    assert window.camera.look and not window.player.playing()


def test_followed_group_is_shown_while_it_is_measured(window, monkeypatch):
    seen = []
    show = window.preview.show_picture
    monkeypatch.setattr(
        window.preview,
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
    wait_until(lambda: not window.jobs.busy)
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
    wait_until(lambda: "40%" in window.header.strip.label.text())
    window.header.strip.cancel.click()
    wait_until(lambda: not window.jobs.busy)
    assert window.preview.pixmap().toImage() == before and len(window.project.clips) == 1


def test_choosing_a_group_can_be_left_again(window):
    before = window.preview.pixmap().toImage()
    window.rail.follow_button.click()
    assert window.badge.text() == "Click the group that the camera should follow"
    # Shaky clicks must not turn the camera while choosing.
    window.preview.picked.disconnect()
    drag(window, -100, 0)
    assert window.camera.look is None
    window.rail.follow_button.click()
    assert window.preview.pixmap().toImage() == before and window.badge.text() == "Clip 1 · test"
    drag(window, -100, 0)
    assert window.camera.look


def test_the_wheel_zooms_the_clip_in_the_picture_as_one_undo_step(window):
    three_clips(window)
    clips = window.project.clips
    window.viewer.go_to(0.5)
    wait_until(lambda: window.viewer.time == 0.5)
    window.clip_list.select(0)
    before = window.viewer.view.copy()
    for _ in range(3):
        wheel(window.preview, 200, 120)
    assert [clip.zoom for clip in clips] == [1, pytest.approx(1.002**360, abs=1e-3), 1]
    assert window.clip_list.row == 1 and len(window.history.done) == 1
    assert window.panel.zoom.value() == pytest.approx(clips[1].zoom, abs=0.01)
    assert not np.array_equal(window.viewer.view, before)
    assert window.status.undo.isVisible() and "zoom 2.1" in window.status.text()
    window.camera.zooming.stop()  # a pause: the next turn is another step
    wheel(window.preview, 200, 12000)
    assert clips[1].zoom == 4 and len(window.history.done) == 2
    wheel(window.preview, 200, 120)  # nothing nearer than that
    assert len(window.history.done) == 2
    window.rail.undo_button.click()
    window.rail.undo_button.click()
    assert [clip.zoom for clip in window.project.clips] == [1, 1, 1]


def test_no_zooming_during_a_job(window):
    three_clips(window)
    window.jobs.run("Test", cancellable, lambda result: None)
    wheel(window.preview, 200, 120)
    assert window.project.clips[0].zoom == 1 and not window.history.done
    window.jobs.cancel()
    wait_until(lambda: not window.jobs.busy)
