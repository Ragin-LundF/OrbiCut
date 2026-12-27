import os
import shutil
import signal
import subprocess
import sys
import time
from threading import Event, Timer

import pytest

from orbicut.analysis.analyze import analyze
from orbicut.demo import create_demo
from orbicut.media import export as export_module
from orbicut.media.export import export
from orbicut.media.ffmpeg import JobCancelled
from orbicut.project.model import Clip, Keyframe, Project, Rules
from orbicut.project.storage import save_project

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")


@pytest.fixture
def project(tmp_path):
    source = tmp_path / "source.mp4"
    create_demo(source, seconds=2, fps=12)
    clips = [
        Clip(0, 1, "a", [Keyframe(0, 0)]),
        Clip(1, 2, "b", [Keyframe(1, 90)]),
    ]
    return Project(str(source), 2, 12, Rules(), clips)


@pytest.fixture
def processes(monkeypatch):
    """Record every FFmpeg process the export starts."""
    started = []
    original = subprocess.Popen

    def recording(*args, **kwargs):
        started.append(original(*args, **kwargs))
        return started[-1]

    monkeypatch.setattr(subprocess, "Popen", recording)
    return started


def assert_clean(tmp_path, processes):
    assert sorted(p.name for p in tmp_path.iterdir()) == ["source.mp4"]
    assert processes and all(p.returncode is not None for p in processes)


@needs_ffmpeg
def test_analysis_cancelled_between_samples(project, tmp_path, processes):
    cancel, values = Event(), []

    def progress(value):
        values.append(value)
        cancel.set()

    with pytest.raises(JobCancelled):
        analyze(project.source, Rules(sample_seconds=0.1), progress, cancel)
    assert max(values) < 100
    assert_clean(tmp_path, processes)


@needs_ffmpeg
@pytest.mark.parametrize("percent", [1, 60, 99])
def test_export_cancelled_while_rendering_or_finalizing(project, tmp_path, processes, percent):
    cancel, values = Event(), []

    def progress(value):
        values.append(value)
        if value >= percent:
            cancel.set()

    with pytest.raises(JobCancelled):
        export(project, tmp_path / "cut.mp4", 160, 90, progress, cancel)
    assert 100 not in values
    assert_clean(tmp_path, processes)


@pytest.mark.parametrize("clip_seconds", [1, 1 / 12], ids=["blocked-write", "blocked-wait"])
def test_cancel_interrupts_stalled_ffmpeg(project, tmp_path, processes, monkeypatch, clip_seconds):
    # A stand-in FFmpeg that never reads its input and never exits by itself.
    tools = tmp_path.parent / f"{tmp_path.name}-tools"
    tools.mkdir()
    stalled = tools / "ffmpeg"
    stalled.write_text("#!/bin/sh\nexec sleep 60\n")
    stalled.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    project.clips = [Clip(0, clip_seconds, "a", [Keyframe(0, 0)])]
    # One 16x16 frame fits into the pipe, so only the full-size case blocks in write().
    size = (640, 360) if clip_seconds == 1 else (16, 16)
    cancel = Event()
    timer = Timer(0.3, cancel.set)
    timer.start()
    started = time.monotonic()
    with pytest.raises(JobCancelled):
        export(project, tmp_path / "cut.mp4", *size, cancel=cancel)
    assert time.monotonic() - started < 10
    assert_clean(tmp_path, processes)


@needs_ffmpeg
def test_progress_is_monotonic_and_completes_only_after_publication(project, tmp_path):
    target, values = tmp_path / "cut.mp4", []

    def progress(value):
        assert target.exists() == (value == 100)
        values.append(value)

    export(project, target, 160, 90, progress)
    assert values == sorted(set(values))
    assert values[0] == 0 and values[-2:] == [99, 100]


@needs_ffmpeg
def test_destination_created_during_export_is_preserved(project, tmp_path, processes):
    target = tmp_path / "cut.mp4"

    def progress(value):
        if value == 99:
            target.write_bytes(b"other")

    with pytest.raises(FileExistsError):
        export(project, target, 160, 90, progress)
    assert target.read_bytes() == b"other"
    target.unlink()
    assert_clean(tmp_path, processes)


@needs_ffmpeg
def test_encoder_failure_reports_ffmpeg_log(project, tmp_path, processes, monkeypatch):
    # Hide the source from FFmpeg only: OpenCV already holds it open.
    original = export_module.tempfile.TemporaryDirectory

    def hide_source(*args, **kwargs):
        os.rename(project.source, tmp_path / "moved.mp4")
        return original(*args, **kwargs)

    monkeypatch.setattr(export_module.tempfile, "TemporaryDirectory", hide_source)
    with pytest.raises(RuntimeError, match="No such file"):
        export(project, tmp_path / "cut.mp4", 640, 360)
    os.rename(tmp_path / "moved.mp4", project.source)
    assert_clean(tmp_path, processes)


@needs_ffmpeg
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_cli_interrupt_cleans_up(tmp_path):
    source, saved = tmp_path / "source.mp4", tmp_path / "p.json"
    create_demo(source, seconds=30, fps=12)
    save_project(Project(str(source), 30, 12, Rules(), [Clip(0, 30, "a", [Keyframe(0, 0)])]), saved)
    # Background shells pass on an ignored SIGINT; restore the terminal default explicitly.
    script = (
        "import signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler);"
        "from orbicut.cli import main; main(sys.argv[1:])"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, "export", str(saved), str(tmp_path / "cut.mp4")],
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    deadline = time.monotonic() + 20
    while not list(tmp_path.glob("orbicut-*/0.mp4")) and time.monotonic() < deadline:
        time.sleep(0.02)
    os.killpg(process.pid, signal.SIGINT)  # What Ctrl+C in a terminal does.
    _, message = process.communicate(timeout=20)
    assert process.returncode == 130, message
    assert "Cancelled" in message and "Traceback" not in message
    assert sorted(p.name for p in tmp_path.iterdir()) == ["p.json", "source.mp4"]
