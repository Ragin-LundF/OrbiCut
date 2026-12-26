import hashlib
import json
import shutil
import subprocess

import cv2
import pytest

from faschingcut.demo import create_demo
from faschingcut.domain import Clip, Keyframe, Project, Rules
from faschingcut.export import export
from faschingcut.pipeline import analyze, probe
from faschingcut.vision import PeopleDetector


class FixedDetector:
    def detect(self, frame):
        return [30, 35, 40]


def test_analyze_local_video_and_real_hog(tmp_path):
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=2, fps=6)
    project = analyze(source, Rules(sample_seconds=0.5), detector=FixedDetector())
    project.validate()
    assert project.duration == pytest.approx(2)
    assert project.clips[0].keyframes[-1].yaw > project.clips[0].keyframes[0].yaw
    # Real local model executes; no accuracy claim on drawn figures.
    cap = cv2.VideoCapture(str(source))
    ok, frame = cap.read()
    cap.release()
    assert ok
    assert isinstance(PeopleDetector().detect(frame), list)


def test_bad_input_rejected(tmp_path):
    with pytest.raises(ValueError, match="gelesen"):
        probe(tmp_path / "missing.mp4")


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required"
)
@pytest.mark.parametrize("audio", [False, True])
def test_export_selected_clips_and_audio(tmp_path, audio):
    source = tmp_path / "source.mp4"
    create_demo(source, seconds=3, fps=12)
    if audio:
        # A silent synthetic audio track tests muxing without generating music.
        with_audio = tmp_path / "audio.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(source),
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo",
                "-t",
                "3",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                str(with_audio),
            ],
            check=True,
        )
        source = with_audio
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    project = Project(
        str(source),
        3,
        12,
        Rules(),
        [
            Clip(0, 1, "a", [Keyframe(0, 0), Keyframe(0.9, 45)]),
            Clip(1, 2, "skip", [Keyframe(1, 90)], False),
            Clip(2, 3, "b", [Keyframe(2, -90)]),
        ],
    )
    target = tmp_path / "cut.mp4"
    export(project, target, 320, 180)
    result = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(target)]
        )
    )
    streams = result["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (320, 180)
    assert int(video["nb_frames"]) == 24
    assert abs(float(result["format"]["duration"]) - 2) < 0.1
    assert any(s["codec_type"] == "audio" for s in streams) == audio
    if audio:
        sound = next(s for s in streams if s["codec_type"] == "audio")
        assert abs(float(sound["duration"]) - float(video["duration"])) <= 1 / 12
    cap = cv2.VideoCapture(str(target))
    ok, first = cap.read()
    cap.set(cv2.CAP_PROP_POS_FRAMES, 12)
    ok_second, second = cap.read()
    cap.release()
    assert ok and ok_second
    assert not (first == second).all()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    with pytest.raises(ValueError, match="existiert"):
        export(project, target)
    with pytest.raises(ValueError, match="Quellvideo"):
        export(project, source)
    assert not list(tmp_path.glob("faschingcut-*"))


def test_export_requires_active_clips(tmp_path):
    project = Project("missing.mp4", 1, 12, Rules(), [Clip(0, 1, "a", enabled=False)])
    with pytest.raises(ValueError, match="aktiven"):
        export(project, tmp_path / "cut.mp4")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")
def test_failed_render_leaves_no_output(tmp_path):
    source = tmp_path / "short.mp4"
    create_demo(source, seconds=1, fps=6)
    # Project metadata falsely claims a longer source: fail midway through rendering.
    project = Project(str(source), 2, 6, Rules(), [Clip(0, 2, "bad", [Keyframe(0, 0)])])
    target = tmp_path / "result.mp4"
    with pytest.raises(ValueError, match="endet"):
        export(project, target, 160, 90)
    assert not target.exists()
    assert not list(tmp_path.glob("faschingcut-*"))
