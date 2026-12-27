import os
import shutil
from threading import Event

import cv2
import numpy as np
import pytest

from orbicut.analysis.analyze import analyze
from orbicut.demo import create_demo
from orbicut.media import panoramas
from orbicut.media.ffmpeg import JobCancelled
from orbicut.media.panoramas import HEIGHT, WIDTH, Album, PanoramaCache
from orbicut.project.model import Clip, Keyframe, Rules

needs_ffmpeg = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required"
)


@pytest.fixture
def cache(tmp_path):
    # FFmpeg reads a file name with % as a pattern.
    return PanoramaCache(tmp_path / "100%d" / "thumbs")


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "source.mp4"
    path.write_bytes(b"video")
    return path


def record(cache, source, interval=1.0, size=10):
    with cache.recording(source, interval) as folder:
        (folder / "000001.jpg").write_bytes(bytes(size))
    return cache.find(source, interval)


def names(cache):
    return sorted(entry.name for entry in cache.root.iterdir())


@needs_ffmpeg
@pytest.mark.parametrize("keyframes", [1, 100], ids=["keyframes-only", "all-pictures"])
def test_analysis_writes_the_panorama_of_every_sample(tmp_path, cache, keyframes):
    source, fps, seconds = tmp_path / "colours.avi", 4, 8
    # Every second has its own brightness and a red mark to the right.
    codec = cv2.VideoWriter_fourcc(*("MJPG" if keyframes == 1 else "mp4v"))
    writer = cv2.VideoWriter(str(source), codec, fps, (768, 384))
    for n in range(seconds * fps):
        picture = np.full((384, 768, 3), 20 + 25 * (n // fps), np.uint8)
        picture[160:224, 544:608] = (0, 0, 255)  # yaw 90
        writer.write(picture)
    writer.release()
    before = source.read_bytes()
    rules = Rules()
    plain = analyze(source, rules)
    with cache.recording(source, 1.0) as folder:
        project = analyze(source, rules, frames_dir=folder)
        assert cache.find(source, 1.0) is None  # not finished yet
    assert project == plain
    assert source.read_bytes() == before
    album = cache.find(source, 1.0)
    assert album.count == seconds
    rules = Rules(pitch=0)
    for second in (0, 3, 7):
        clip = Clip(second, second + 0.2, "", [Keyframe(second, 90)])
        thumbnail = album.thumbnail(*album.view(clip, rules))
        assert thumbnail.shape == (HEIGHT, WIDTH, 3)
        blue, _, red = thumbnail[HEIGHT // 2, WIDTH // 2]
        assert red > 200 and blue < 60
        assert thumbnail[:20, :20].mean() == pytest.approx(20 + 25 * second, abs=8)


@needs_ffmpeg
def test_a_cancelled_analysis_leaves_nothing_and_keeps_the_older_album(tmp_path, cache):
    source, cancel = tmp_path / "demo.mp4", Event()
    create_demo(source, seconds=2, fps=12)
    album = record(cache, source, 0.1)
    with pytest.raises(JobCancelled), cache.recording(source, 0.1) as folder:
        analyze(source, Rules(sample_seconds=0.1), lambda _: cancel.set(), cancel, None, folder)
    assert names(cache) == [album.folder.name]
    assert cache.find(source, 0.1)


def test_an_album_belongs_to_one_state_of_the_source_and_one_interval(cache, source):
    assert cache.find(source, 1.0) is None
    record(cache, source)
    assert cache.find(source, 0.5) is None
    os.utime(source, (1, 1))
    assert cache.find(source, 1.0) is None


def test_the_last_used_albums_stay_within_number_and_size(cache, source, monkeypatch):
    albums = [record(cache, source, n) for n in range(1, 6)]
    for age, album in enumerate(albums):
        os.utime(album.folder, (1000 + age, 1000 + age))
    cache.find(source, 1)  # the oldest is in use again
    record(cache, source, 6)
    assert [n for n in range(1, 7) if cache.find(source, n)] == [1, 3, 4, 5, 6]
    monkeypatch.setattr(panoramas, "MOST_BYTES", 25)
    record(cache, source, 7)
    assert len(names(cache)) == 2 and cache.find(source, 7)
    album = record(cache, source, 8, size=30)  # too large on its own
    assert names(cache) == [album.folder.name]


def test_only_own_folders_inside_the_cache_are_ever_deleted(cache, source, tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "film.mp4").write_bytes(b"film")
    cache.root.mkdir(parents=True)
    foreign = ["holiday", "a" * 63, "A" * 64, "a" * 64 + ".b.c"]
    for name in foreign:
        (cache.root / name).mkdir()
        (cache.root / name / "000001.jpg").write_bytes(b"photo")
    (cache.root / ("c" * 64)).write_bytes(b"a file")
    (cache.root / ("d" * 64)).symlink_to(outside, target_is_directory=True)
    (cache.root / ("e" * 64 + ".crashed")).mkdir()
    for path in cache.root.iterdir():
        os.utime(path, (1, 1))
    running = cache.root / ("e" * 64 + ".running")
    running.mkdir()
    monkeypatch.setattr(panoramas, "MOST_ALBUMS", 0)
    record(cache, source)
    assert names(cache) == sorted([*foreign, "c" * 64, "d" * 64, running.name])
    assert all((cache.root / name / "000001.jpg").exists() for name in foreign)
    assert (outside / "film.mp4").read_bytes() == b"film"
    assert source.read_bytes() == b"video"


def test_without_a_usable_cache_the_analysis_still_runs(source, tmp_path, monkeypatch):
    with PanoramaCache(source / "thumbs").recording(source, 1.0) as folder:
        assert folder is None
    monkeypatch.setattr(panoramas, "MOST_BYTES", 10**18)
    with PanoramaCache(tmp_path / "full").recording(source, 1.0) as folder:
        assert folder is None


def test_the_nearest_panorama_is_chosen_up_to_the_last_one(tmp_path):
    album = Album(tmp_path, 2.0, 5)
    numbers = [album.view(Clip(t, t + 1, ""), Rules())[0] for t in (0, 1, 2, 7, 11)]
    assert numbers == [1, 2, 2, 5, 5]


def test_missing_and_broken_panoramas_give_no_thumbnail(tmp_path):
    album = Album(tmp_path, 1.0, 3)
    (tmp_path / "000002.jpg").touch()
    (tmp_path / "000003.jpg").write_bytes(b"no picture")
    camera = album.view(Clip(0, 1, ""), Rules())[1]
    assert [album.thumbnail(n, camera) for n in (1, 2, 3)] == [None] * 3
