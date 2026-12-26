"""Render dynamic camera via OpenCV; encode, trim audio and concatenate via FFmpeg."""

import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2

from faschingcut.domain import Project
from faschingcut.vision import perspective


def export(
    project: Project,
    destination: str | Path,
    width: int = 1280,
    height: int = 720,
) -> None:
    project.validate()
    target = Path(destination).resolve()
    if target == Path(project.source).resolve():
        raise ValueError("Quellvideo darf nicht überschrieben werden")
    if target.exists():
        raise ValueError("Exportziel existiert bereits; bitte neuen Dateinamen wählen")
    clips = [c for c in project.clips if c.enabled]
    if not clips:
        raise ValueError("Keine aktiven Clips")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg fehlt im PATH")
    if width <= 0 or height <= 0 or width % 2 or height % 2:
        raise ValueError("Exportmaße müssen positiv und gerade sein")
    if not Path(project.source).is_file():
        raise ValueError("Quellvideo fehlt oder ist nicht lokal")
    target.parent.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(project.source)
    if not cap.isOpened():
        cap.release()
        raise ValueError("Quellvideo fehlt oder ist nicht lesbar")
    try:
        with tempfile.TemporaryDirectory(prefix="faschingcut-", dir=target.parent) as temp:
            folder = Path(temp)
            for number, clip in enumerate(clips):
                cap.set(cv2.CAP_PROP_POS_MSEC, clip.start * 1000)
                args = [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "bgr24",
                    "-s",
                    f"{width}x{height}",
                    "-r",
                    str(project.fps),
                    "-i",
                    "pipe:0",
                    "-ss",
                    str(clip.start),
                    "-t",
                    str(clip.end - clip.start),
                    "-i",
                    project.source,
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0?",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-crf",
                    "20",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-t",
                    str(clip.end - clip.start),
                    str(folder / f"{number}.mp4"),
                ]
                with (folder / "encode.log").open("w+b") as log:
                    process = subprocess.Popen(args, stdin=subprocess.PIPE, stderr=log)
                    try:
                        for index in range(math.ceil((clip.end - clip.start) * project.fps)):
                            ok, frame = cap.read()
                            if not ok:
                                raise ValueError("Video endet vor dem Schnittende")
                            view = perspective(
                                frame,
                                clip.yaw_at(clip.start + index / project.fps),
                                project.rules.fov,
                                width,
                                height,
                            )
                            process.stdin.write(view.tobytes())
                        process.stdin.close()
                        if process.wait() != 0:
                            log.seek(0)
                            raise RuntimeError(log.read().decode(errors="replace"))
                    finally:
                        if process.poll() is None:
                            process.kill()
                            process.wait()
            manifest = folder / "concat.txt"
            manifest.write_text("".join(f"file '{n}.mp4'\n" for n in range(len(clips))))
            result = folder / "result.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(manifest),
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(result),
                ],
                check=True,
                capture_output=True,
            )
            # Hard link atomically refuses a destination created during rendering.
            os.link(result, target)
    finally:
        cap.release()
