import math
import shutil

import cv2
import numpy as np
import pytest

from orbicut.analysis.analyze import analyze
from orbicut.analysis.motion import BINS, Motion, salience
from orbicut.analysis.planner import plan
from orbicut.project.model import REVIEW, Rules, angle_delta

needs_ffmpeg = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required"
)


def moving(tracks, count=24, amount=0.2):
    """Activity of groups given as functions from sample to direction in degrees."""
    activity = np.zeros((count, BINS))
    for track in tracks:
        for sample in range(count):
            center = int((track(sample) + 180) * BINS / 360)
            activity[sample, np.arange(center - 4, center + 5) % BINS] += amount
    return Motion(1.0, np.zeros(count), activity)


def views(clip, step=0.1):
    times = np.arange(clip.start, clip.end, step)
    return np.unwrap([clip.yaw_at(t) for t in times], period=360)


def test_shots_follow_a_crossing_group_through_the_seam_within_the_speed_limit():
    def group(sample):
        return 120 + 5 * sample

    rules = Rules(max_pan_speed=6)
    clips = plan(moving([group]), 24, rules)
    for clip in clips:
        assert np.abs(np.diff(views(clip))).max() <= 6 * 0.1 + 1e-6
        for sample in range(int(clip.start), int(clip.end)):
            assert abs(angle_delta(clip.yaw_at(sample), group(sample))) < rules.fov / 2


def test_consecutive_shots_continue_exactly_or_cut_clearly():
    tracks = [lambda s: -60 if s < 12 else 100, lambda s: 30 if 6 < s < 18 else 170]
    clips = plan(moving(tracks, count=48), 48, Rules(max_clip_seconds=4))
    jumps = [
        abs(angle_delta(b.yaw_at(b.start), a.yaw_at(a.end)))
        for a, b in zip(clips, clips[1:], strict=False)
        if a.zoom == b.zoom
    ]
    assert all(jump < 1e-6 or jump >= 45 for jump in jumps)
    assert max(jumps) >= 30


def test_long_shots_are_broken_up_by_close_ups_or_another_busy_direction():
    lonely = plan(
        moving([lambda s: 40], count=64), 64, Rules(max_shot_seconds=16, planet_every_seconds=0)
    )
    assert [c.zoom for c in lonely] == [1, 1, 1.6, 1.6, 1, 1, 1.6, 1.6]
    assert {c.transition for c in lonely} == {"cut"}
    tracks = [lambda s: 40, lambda s: -100]
    busy = moving(tracks, count=64)
    busy.activity[:, : BINS // 2] *= 0.6
    clips = plan(busy, 64, Rules(max_shot_seconds=16, planet_every_seconds=0))
    assert {c.zoom for c in clips} == {1}
    sides = [c.yaw_at(c.start) > 0 for c in clips]
    assert sides == [True, True, False, True, True, False, True, True]
    assert {"whip", "cut", "fade"} == {c.transition for c in clips}


def test_planets_open_the_film_and_return_at_the_chosen_interval():
    motion = moving([lambda s: 40], count=112)
    clips = plan(motion, 112, Rules(planet_every_seconds=40))
    assert clips[0].transition == "planet" and clips[0].view == "normal"
    planets = [n for n, c in enumerate(clips) if c.view == "planet"]
    assert len(planets) == 2
    for n in planets:
        assert clips[n].transition == "planet"
        # The film may also end on a planet.
        assert all((c.transition, c.view) == ("planet", "normal") for c in clips[n + 1 : n + 2])
    assert clips[planets[1]].start - clips[planets[0]].end >= 40
    plain = plan(motion, 112, Rules(planet_every_seconds=0))
    assert all("planet" not in (c.view, c.transition) for c in plain)


def test_shot_compensates_the_rotation_of_the_panorama():
    motion = moving([lambda s: 40])
    motion.heading = np.arange(24) * 2.0
    clip = plan(motion, 24, Rules())[1]
    for time in (9, 11.5, 14):
        assert abs(angle_delta(clip.yaw_at(time), 40 + 2 * time)) < 20


def test_empty_street_keeps_direction_and_asks_for_review():
    motion = moving([lambda s: 80])
    motion.activity[8:] = 0
    clips = plan(motion, 24, Rules())
    assert [c.label == REVIEW for c in clips] == [False, True, True]
    assert clips[2].yaw_at(20) == pytest.approx(clips[0].yaw_at(8))


def test_permanent_and_global_movement_is_not_salient():
    activity = np.zeros((300, BINS))
    activity[:, 10] = 0.3  # someone fidgeting all the time
    activity[50] += 0.5  # one badly aligned sample
    activity[100:110, 90] = 0.3  # a group passing by
    result = salience(activity, 1.0)
    assert result[:, 10].max() < 0.01 and result[50].max() < 0.01
    assert result[100:110, 90].min() > 0.25


@needs_ffmpeg
def test_analysis_of_a_turning_panorama_finds_the_walker_not_the_spectators(tmp_path):
    source, fps, seconds, turning = tmp_path / "turning.mp4", 4, 24, 1.5
    noise = np.random.default_rng(1).integers(40, 215, (16, 64), np.uint8)
    scene = cv2.resize(noise, (1024, 512), interpolation=cv2.INTER_NEAREST)
    scene[256:] = 120
    for x in (600, 640, 680, 720):
        scene[256:310, x : x + 14] = 20  # standing spectators

    def walker(time):
        return -100 + 4 * time

    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1024, 512))
    for n in range(seconds * fps):
        image = scene.copy()
        x = int((walker(n / fps) / 360 + 0.5) * 1024)
        image[256:320, x : x + 24] = 240
        image = np.roll(image, round(turning * n / fps * 1024 / 360), axis=1)
        writer.write(cv2.cvtColor(image, cv2.COLOR_GRAY2BGR))
    writer.release()
    values = []
    project = analyze(source, Rules(), values.append)
    project.validate()
    assert values == sorted(values) and values[-1] == 100
    assert len(project.clips) == math.ceil(seconds / 8)
    for time in range(1, seconds - 1):
        clip = next(c for c in project.clips if c.start <= time < c.end)
        assert clip.label != REVIEW
        actual = walker(time) + turning * time
        assert abs(angle_delta(clip.yaw_at(time), actual)) < project.rules.fov / 2
