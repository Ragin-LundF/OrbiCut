import hashlib
import json
import shutil
import subprocess

import cv2
import numpy as np
import pytest

from orbicut.analysis.motion import BINS, Motion
from orbicut.analysis.people import PeopleDetector
from orbicut.analysis.planner import plan
from orbicut.demo import create_demo
from orbicut.media import export as export_module
from orbicut.media.export import CODECS, QUALITIES, available_codecs, export, usual_bitrate
from orbicut.media.source import probe
from orbicut.project.model import Clip, Keyframe, Project, Rules


def test_real_hog_runs_locally(tmp_path):
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=1, fps=6)
    cap = cv2.VideoCapture(str(source))
    ok, frame = cap.read()
    cap.release()
    assert ok
    # No accuracy claim on drawn figures.
    assert isinstance(PeopleDetector().detect(frame), list)


def test_bad_input_rejected(tmp_path):
    with pytest.raises(ValueError, match="cannot be read"):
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
    with pytest.raises(ValueError, match="already exists"):
        export(project, target)
    with pytest.raises(ValueError, match="source video"):
        export(project, source)
    assert not list(tmp_path.glob("orbicut-*"))


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")
def test_boundaries_between_frames_neither_repeat_nor_skip_frames(tmp_path):
    source = tmp_path / "odd.mp4"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"mp4v"), 12, (256, 128))
    for value in range(25):
        writer.write(np.full((128, 256, 3), value * 10, np.uint8))
    writer.release()
    duration, fps = probe(source)
    rules = Rules(min_clip_seconds=1, max_clip_seconds=2)
    clips = plan(Motion(1.0, np.zeros(3), np.zeros((3, BINS))), duration, rules)
    assert clips[0].end * fps == pytest.approx(12.5)
    target = tmp_path / "cut.mp4"
    export(Project(str(source), duration, fps, rules, clips), target, 64, 36)
    cap = cv2.VideoCapture(str(target))
    shades = []
    while (result := cap.read())[0]:
        shades.append(round(result[1].mean() / 10))
    cap.release()
    assert shades == list(range(25))


def test_export_requires_active_clips(tmp_path):
    project = Project("missing.mp4", 1, 12, Rules(), [Clip(0, 1, "a", enabled=False)])
    with pytest.raises(ValueError, match="active"):
        export(project, tmp_path / "cut.mp4")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")
def test_failed_render_leaves_no_output(tmp_path):
    source = tmp_path / "short.mp4"
    create_demo(source, seconds=1, fps=6)
    # Project metadata falsely claims a longer source: fail midway through rendering.
    project = Project(str(source), 2, 6, Rules(), [Clip(0, 2, "bad", [Keyframe(0, 0)])])
    target = tmp_path / "result.mp4"
    with pytest.raises(ValueError, match="ends"):
        export(project, target, 160, 90)
    assert not target.exists()
    assert not list(tmp_path.glob("orbicut-*"))


def test_sound_runs_through_adjacent_clips_and_stays_in_sync(tmp_path):
    source, target = tmp_path / "tone.mp4", tmp_path / "cut.mp4"
    # A steady tone, and at 9 s a loud one that shows whether sound and picture drifted apart.
    tone = "0.2*sin(2*PI*220*t)+if(gte(t,9),0.6*sin(2*PI*3000*t),0)"
    args = ["-f", "lavfi", "-i", "color=gray:s=320x160:r=24:d=10"]
    args += ["-f", "lavfi", "-i", f"aevalsrc='{tone}':s=48000:d=10", "-c:a", "aac"]
    subprocess.run(["ffmpeg", "-v", "error", *args, str(source)], check=True)
    # Boundaries between frames, and one removed second.
    edges = [n * 0.37 for n in range(28)]
    clips = [Clip(a, b, "") for a, b in zip(edges, edges[1:], strict=False)]
    removed = clips[5]
    removed.enabled = False
    export(Project(str(source), 10, 24, Rules(), clips), target, 320, 180)
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", target, "-ac", "1", "-ar", "48000", "-f", "s16le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    sound = np.abs(np.frombuffer(raw, "<i2").astype(int))
    onset = np.argmax(sound > 16000) / 48000
    gone = (round(removed.end * 24) - round(removed.start * 24)) / 24
    assert abs(onset - (9 - gone)) < 0.005
    # 5 ms pieces; only the fades around the removed part may be quiet.
    pieces = sound[: 48000 * 9 // 240 * 240].reshape(-1, 240).max(axis=1)[4:-4]
    quiet = np.flatnonzero(pieces < 4000) * 0.005
    assert len(quiet) <= 4 and all(abs(quiet + 0.02 - removed.start) < 0.05)


@pytest.mark.parametrize("ending", [".mp4", ".mkv"])
@pytest.mark.parametrize("codec", CODECS)
def test_every_encoding_joins_clips_without_losing_frames(tmp_path, codec, ending):
    if codec not in available_codecs():
        pytest.skip("not in this FFmpeg")
    source, target = tmp_path / "steps.mp4", tmp_path / f"cut{ending}"
    # Every second one shade brighter, with a tone.
    args = [
        "-f",
        "lavfi",
        "-i",
        "color=gray:s=512x256:r=24:d=4,geq=lum='60+40*floor(T)':cb=128:cr=128",
    ]
    args += ["-f", "lavfi", "-i", "sine=300:d=4", "-c:a", "aac"]
    subprocess.run(["ffmpeg", "-v", "error", *args, str(source)], check=True)
    clips = [Clip(0, 1, ""), Clip(1, 2, "", enabled=False), Clip(2, 3, ""), Clip(3, 4, "")]
    project = Project(str(source), 4, 24, Rules(opening="cut"), clips)
    export(project, target, 320, 180, codec=codec, quality="small")
    probe_args = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json"]
    found = json.loads(subprocess.check_output([*probe_args, str(target)]))
    video, sound = found["streams"]
    assert video["codec_name"] == {"h264": "h264", "h265": "hevc", "av1": "av1"}[codec]
    assert sound["codec_name"] == "aac"
    if (codec, ending) == ("h265", ".mp4"):
        assert video["codec_tag_string"] == "hvc1"
    assert abs(float(found["format"]["duration"]) - 3) < 0.1
    decode = ["ffmpeg", "-v", "error", "-i", str(target), "-map", "0:v", "-fps_mode", "passthrough"]
    raw = subprocess.run(
        [*decode, "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True, check=True
    )
    assert not raw.stderr
    shades = np.frombuffer(raw.stdout, np.uint8).reshape(-1, 180, 320).mean(axis=(1, 2))
    assert len(shades) == 72
    steps = shades.reshape(3, 24)
    assert np.ptp(steps, axis=1).max() < 4 and np.diff(steps.mean(axis=1)).min() > 25


@pytest.mark.parametrize("codec", CODECS)
def test_export_keeps_to_the_chosen_bitrate(tmp_path, codec):
    if codec not in available_codecs():
        pytest.skip("not in this FFmpeg")
    source, target = tmp_path / "noise.mp4", tmp_path / "cut.mp4"
    args = ["-f", "lavfi", "-i", "testsrc2=s=512x256:r=24:d=8,noise=alls=40:allf=t"]
    subprocess.run(["ffmpeg", "-v", "error", *args, str(source)], check=True)
    project = Project(str(source), 8, 24, Rules(opening="cut"), [Clip(0, 8, "")])
    # One pass needs a few seconds to settle; AV1 is 30 % off in a clip of 4 seconds.
    export(project, target, 640, 360, codec=codec, bitrate=1.5)
    assert target.stat().st_size * 8 / 8 / 1e6 == pytest.approx(1.5, rel=0.25)


def test_every_offered_quality_has_a_bitrate():
    for codec in CODECS:
        for size in ("1080p", "4k"):
            rates = [usual_bitrate(size, codec, quality, 24) for quality in QUALITIES]
            assert rates == sorted(set(rates))
    assert usual_bitrate("4k", "h264", "high", 60) == 1.5 * usual_bitrate("4k", "h264", "high", 30)


def test_export_refuses_unknown_formats_and_missing_encoders(tmp_path, monkeypatch):
    project = Project("missing.mp4", 1, 12, Rules(), [Clip(0, 1, "a")])
    for name, options in (("a.avi", {}), ("a.mkv", {"codec": "x"}), ("a.mkv", {"quality": "x"})):
        with pytest.raises(ValueError, match="MP4 or MKV"):
            export(project, tmp_path / name, **options)
    for bitrate in (0, -1, float("nan"), 1001):
        with pytest.raises(ValueError, match="bitrate"):
            export(project, tmp_path / "a.mkv", bitrate=bitrate)
    monkeypatch.setattr(export_module, "available_codecs", lambda: {"h264"})
    with pytest.raises(RuntimeError, match="cannot encode AV1"):
        export(project, tmp_path / "a.mkv", codec="av1")


def test_exported_film_opens_with_the_effect_after_a_removed_beginning(tmp_path):
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=5, fps=6)
    clips = [Clip(0, 1, "", enabled=False), Clip(1, 2, "", transition="whip"), Clip(2, 5, "")]
    pictures = {}
    for opening in ("planet", "cut"):
        target = tmp_path / f"{opening}.mp4"
        export(Project(str(source), 5, 6, Rules(opening=opening), clips), target, 320, 180)
        capture = cv2.VideoCapture(str(target))
        pictures[opening] = [capture.read()[1].astype(int) for _ in range(24)]
        capture.release()
    apart = [np.abs(a - b).mean() for a, b in zip(pictures["planet"], pictures["cut"], strict=True)]
    # 2.5 s at 6 frames per second, although the first clip lasts only one second.
    assert min(apart[0], apart[7]) > 5 and max(apart[15:]) < 2
