"""Cooperative cancellation shared by the application services; no Qt dependency."""

import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from threading import Event, Thread

from orbicut.i18n import tr


class JobCancelled(Exception):
    """The user stopped the job; this is an expected outcome, not a failure."""


def check_cancelled(cancel: Event) -> None:
    if cancel.is_set():
        raise JobCancelled(tr("Processing cancelled"))


@contextmanager
def ffmpeg(args: list[str], cancel: Event, read: bool = False) -> Iterator[subprocess.Popen]:
    """Run FFmpeg; the block feeds stdin or reads stdout, leaving it awaits success."""
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", *args],
            stdin=subprocess.DEVNULL if read else subprocess.PIPE,
            stdout=subprocess.PIPE if read else None,
            stderr=log,
        )
        pipe = process.stdout if read else process.stdin
        finished = Event()

        def kill_on_cancel() -> None:
            # Killing from another thread also wakes a pipe access or wait blocked on FFmpeg.
            while not finished.wait(0.05):
                if cancel.is_set():
                    process.kill()
                    return

        watcher = Thread(target=kill_on_cancel, daemon=True)
        watcher.start()
        try:
            # A broken pipe means FFmpeg ended early; its exit code and log explain why.
            with suppress(BrokenPipeError):
                yield process
                pipe.close()
            code = process.wait()
            check_cancelled(cancel)
            if code != 0:
                log.seek(0)
                message = log.read().decode(errors="replace")
                raise RuntimeError(message or tr("FFmpeg error {code}", code=code))
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            finished.set()
            watcher.join()
            with suppress(BrokenPipeError):
                pipe.close()
