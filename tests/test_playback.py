import subprocess
from queue import Queue
from threading import Event

import numpy as np

from orbicut.demo import create_demo
from orbicut.media.streaming import SOUND_RATE, stream_sound


def sound(source, start):
    sounds = Queue()
    stream_sound(str(source), start, sounds, Event())
    pieces = [sounds.get() for _ in range(sounds.qsize())]
    assert pieces.pop() is None
    return np.frombuffer(b"".join(pieces), "<i2").reshape(-1, 2)


def test_sound_starts_exactly_at_the_requested_time(tmp_path):
    source = tmp_path / "tone.mp4"
    # Silence for one second, then a tone.
    tone = "aevalsrc='if(gte(t,1),0.5*sin(2*PI*880*t),0)':s=48000:d=2"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", tone, "-c:a", "aac", str(source)],
        check=True,
    )
    for start in (0, 0.4):
        samples = sound(source, start)
        onset = np.argmax(np.abs(samples[:, 0].astype(int)) > 3000) / SOUND_RATE
        assert abs(onset - (1 - start)) < 0.01


def test_video_without_audio_track_delivers_only_the_end(tmp_path):
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=1, fps=6)
    assert len(sound(source, 0)) == 0
