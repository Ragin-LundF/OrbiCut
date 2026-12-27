"""Playback of picture and sound for the preview, and single frames while seeking."""

from queue import Empty, Queue
from time import perf_counter

import cv2
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices

from orbicut.gui.worker import Worker
from orbicut.media.streaming import SOUND_BYTES, SOUND_RATE, stream, stream_sound

# Picture and sound may differ by this many seconds before the picture is corrected.
MAX_DRIFT = 0.04


def open_sound():
    """Sound output of the computer, or None without one."""
    device = QMediaDevices.defaultAudioOutput()
    sound_format = QAudioFormat()
    sound_format.setSampleRate(SOUND_RATE)
    sound_format.setChannelCount(2)
    sound_format.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    if device.isNull() or not device.isFormatSupported(sound_format):
        return None
    sink = QAudioSink(device, sound_format)
    sink.setBufferSize(SOUND_BYTES // 2)
    return sink


class Player(QObject):
    """Delivers panorama frames: one for every seek, or all of them in time with the sound."""

    played = Signal(object, float)  # frame and its source time while playing
    loaded = Signal(object, float)  # the same for a single frame
    ended = Signal()  # playing has reached the end of the video; the receiver pauses or jumps
    state_changed = Signal(bool)
    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.cap = None
        self.position = 0  # milliseconds; where playing starts and which single frame is wanted
        self.reading = None
        self.streams = []
        self.sink = None
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        # Seeking while playing continues from the new position once it rests.
        self.resume = QTimer(self)
        self.resume.setSingleShot(True)
        self.resume.setInterval(250)
        self.resume.timeout.connect(self.start)

    def open(self, source, fps):
        self.close()
        self.source, self.fps, self.position = source, fps, 0
        self.cap = cv2.VideoCapture(source)
        self.size = tuple(
            int(self.cap.get(key)) for key in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT)
        )

    def close(self):
        self.stop()
        if self.reading:
            self.reading.wait()
            self.reading = None
        if self.cap:
            self.cap.release()

    def seek(self, position):
        self.position = position
        if self.playing():
            self.stop_streams()
            self.resume.start()
        self.load()

    def load(self):
        """Read the wanted frame in the background; seeking in 8K takes about 0.6 s."""
        if self.reading:
            return  # reading_done catches up with the newest position
        cap, position = self.cap, self.position

        def read(progress, cancel):
            cap.set(cv2.CAP_PROP_POS_MSEC, position)
            return cap, position, cap.read()[1]

        self.reading = Worker(read)
        self.reading.completed.connect(self.reading_done)
        self.reading.start()

    def reading_done(self, result):
        cap, position, frame = result
        if cap is not self.cap or not self.reading:
            return  # belongs to a video that has been closed meanwhile
        self.reading.wait()
        self.reading = None
        if self.timer.isActive():
            return
        if frame is not None:
            self.loaded.emit(frame, position / 1000)
        if position != self.position:
            self.load()

    def playing(self):
        return self.timer.isActive() or self.resume.isActive()

    def play(self):
        self.start()
        self.state_changed.emit(True)

    def stop(self):
        self.resume.stop()
        self.stop_streams()
        self.state_changed.emit(False)

    def pause(self):
        self.stop()
        self.load()  # replace the reduced playback picture by the full one

    def jump(self, frame):
        """Continue playing at another frame, without the wait after a seek by hand."""
        self.stop_streams()
        self.position = round(frame / self.fps * 1000)
        self.start()

    def start(self):
        source, fps, size = self.source, self.fps, self.size
        first = round(self.position / 1000 * fps)
        self.first = self.upcoming = first
        self.clock = None  # perf_counter() at source time 0; set once both streams deliver
        self.frames, self.sounds = frames, sounds = Queue(8), Queue(20)
        self.sound = b""
        self.sink = open_sound()
        self.streams = [
            Worker(lambda progress, cancel: stream(source, first, fps, size, frames, cancel))
        ]
        if self.sink:
            self.streams.append(
                Worker(lambda progress, cancel: stream_sound(source, first / fps, sounds, cancel))
            )
        for worker in self.streams:
            worker.failed.connect(self.stream_failed)
            worker.start()
        self.timer.start(max(1, round(500 / fps)))

    def stop_streams(self):
        self.timer.stop()
        if self.sink:
            self.sink.reset()
            self.sink = None
        for worker in self.streams:
            worker.cancel.set()
        for worker in self.streams:
            worker.wait()
        self.streams = []

    def stream_failed(self, message):
        if self.playing():  # otherwise the other stream has already reported the problem
            self.stop()
            self.failed.emit(message)

    def feed_sound(self):
        """Hand sound to the output and let the picture follow what has been heard."""
        if self.sink.state() == QAudio.State.StoppedState:
            self.sound = None  # output lost, e.g. unplugged: go on silently
        while self.sound is not None:
            if not self.sound:
                try:
                    self.sound = self.sounds.get_nowait()
                except Empty:
                    break
                continue
            written = self.speaker.write(self.sound[: self.sink.bytesFree()])
            if written <= 0:
                break
            self.sound = self.sound[written:]
        if self.sound is not None:  # after its end the picture continues on its own
            heard = self.first / self.fps + self.sink.processedUSecs() / 1e6
            if abs(perf_counter() - self.clock - heard) > MAX_DRIFT:
                self.clock = perf_counter() - heard

    def advance(self):
        """Deliver the frame that is due now; skip late ones, wait for a slow decoder."""
        if self.clock is None:
            if self.frames.empty() or (self.sink and self.sounds.empty()):
                return
            if self.sink:
                self.speaker = self.sink.start()
            # Only now: opening a slow sound device must not count as time played.
            self.clock = perf_counter() - self.first / self.fps
        if self.sink:
            self.feed_sound()
        now, frame = perf_counter(), None
        while self.upcoming <= (now - self.clock) * self.fps:
            try:
                item = self.frames.get_nowait()
            except Empty:
                self.clock = now - self.upcoming / self.fps
                break
            if item is None:
                self.ended.emit()
                return
            frame, time = item, self.upcoming / self.fps
            self.upcoming += 1
        if frame is not None:
            self.position = round(time * 1000)
            self.played.emit(frame, time)
