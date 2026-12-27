import time

from helpers import wait_until
from PySide6.QtMultimedia import QAudio
from PySide6.QtWidgets import QMessageBox

from orbicut.gui import player
from orbicut.project.model import Clip


def test_playback_shows_every_frame_in_order_in_real_time_and_stops_at_the_end(window):
    shown = []
    show_view = window.viewer.show_view
    window.viewer.show_view = lambda: (shown.append(window.viewer.time), show_view())
    started = time.monotonic()
    window.deck.repeat.setChecked(False)
    window.deck.play.click()
    assert window.player.playing()
    wait_until(lambda: not window.player.playing())
    assert time.monotonic() - started > 0.8
    assert shown[:6] == [n / 6 for n in range(6)]
    assert window.deck.play.accessibleName() == "Play"
    wait_until(lambda: window.player.reading is None)


def test_seeking_while_playing_continues_from_the_new_position(window):
    window.deck.play.click()
    wait_until(lambda: window.viewer.time > 0)
    window.deck.slider.setValue(500)
    assert window.player.playing() and not window.player.streams
    wait_until(lambda: window.player.timer.isActive())
    assert window.player.upcoming == 3
    window.deck.play.click()
    assert not window.player.playing() and not window.player.streams


def test_quick_seeks_end_on_the_newest_position(window):
    for position in (100, 300, 700, 500):
        window.deck.slider.setValue(position)
    wait_until(lambda: window.player.reading is None)
    assert window.viewer.time == 0.5


def test_failing_playback_reports_and_stops(window, monkeypatch):
    dialogs = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: dialogs.append(a[2]))
    window.player.source = "/missing.mp4"
    window.deck.play.click()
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
    window.deck.repeat.setChecked(False)
    window.deck.play.click()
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
    window.deck.repeat.setChecked(False)
    window.deck.play.click()
    wait_until(lambda: not window.player.playing())
    assert shown[0] == 0


def test_picture_continues_when_the_sound_output_is_lost(window, monkeypatch):
    monkeypatch.setattr(player, "open_sound", lambda: FakeSink(lost=True))
    monkeypatch.setattr(player, "stream_sound", lambda s, t, sounds, c: sounds.put(bytes(100)))
    window.deck.repeat.setChecked(False)
    window.deck.play.click()
    wait_until(lambda: not window.player.playing())
    assert window.viewer.time > 0.8


def test_playback_skips_removed_parts(window):
    window.project.clips = [Clip(0, 1 / 3, "a"), Clip(1 / 3, 2 / 3, "b", enabled=False)]
    window.project.clips.append(Clip(2 / 3, 1, "c"))
    shown, show_view = [], window.viewer.show_view
    window.viewer.show_view = lambda: (shown.append(round(window.viewer.time * 6)), show_view())
    window.deck.repeat.setChecked(False)
    window.deck.play.click()
    wait_until(lambda: not window.player.playing())
    # A busy computer may drop late pictures, but never shows removed ones.
    assert not {2, 3} & set(shown) and shown[-1] == 5
