import math
import shutil
from itertools import pairwise
from threading import Event

import cv2
import numpy as np
import pytest

from orbicut.analysis.analyze import analyze
from orbicut.analysis.motion import BINS, Motion, salience
from orbicut.analysis.planner import _best_shot, empty_parts, plan, quiet_start
from orbicut.analysis.street import HEIGHT, WIDTH
from orbicut.analysis.visitors import Visit
from orbicut.analysis.walking import DIRECTIONS, find_front, front_weight
from orbicut.project.model import REVIEW, VISITOR, Rules, angle_delta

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


def test_long_shots_are_broken_up_by_another_zoom_or_another_busy_direction():
    lonely = plan(
        moving([lambda s: 40], count=96), 96, Rules(max_shot_seconds=16, planet_every_seconds=0)
    )
    # Mostly a wider picture, now and then a close-up.
    assert [c.zoom for c in lonely[::2]] == [1, 0.75, 1, 0.75, 1, 1.4]
    assert all(a.zoom == b.zoom for a, b in zip(lonely[::2], lonely[1::2], strict=True))
    rules = Rules(max_shot_seconds=16, planet_every_seconds=0, max_zoom=1)
    assert {c.zoom for c in plan(moving([lambda s: 40], count=96), 96, rules)} == {1, 0.75}
    rules = Rules(max_shot_seconds=16, planet_every_seconds=0, usual_zoom=0.8)
    zooms = {c.zoom for c in plan(moving([lambda s: 40], count=96), 96, rules)}
    assert zooms == {0.8, 0.6, 1.4}
    assert {c.transition for c in lonely} == {"cut"}
    tracks = [lambda s: 40, lambda s: -100]
    busy = moving(tracks, count=64)
    busy.activity[:, : BINS // 2] *= 0.6
    clips = plan(busy, 64, Rules(max_shot_seconds=16, planet_every_seconds=0))
    assert {c.zoom for c in clips} == {1}
    sides = [c.yaw_at(c.start) > 0 for c in clips]
    assert sides == [True, True, False, True, True, False, True, True]
    assert {"whip", "cut", "fade"} == {c.transition for c in clips}


def test_planets_return_at_the_chosen_interval():
    motion = moving([lambda s: 40], count=112)
    clips = plan(motion, 112, Rules(planet_every_seconds=40))
    # The opening of the film is a rule of its own.
    assert clips[0].transition == "cut" and clips[0].view == "normal"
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


def parade(gaps, standing=(), seconds=600):
    """People hide a third of the street and move, except in the gaps; some only stand still."""
    motion = moving([], seconds)
    motion.ground = np.full((seconds, HEIGHT, WIDTH), 90, np.uint8)
    for second in range(seconds):
        if any(a <= second < b for a, b in gaps):
            continue
        place = 40 * (second // 7 % 12)  # nobody stays, or they would belong to the street
        motion.ground[second].T[np.arange(place, place + 200) % WIDTH] = 200
        if not any(a <= second < b for a, b in standing):
            motion.activity[second, np.arange(place, place + 200) % WIDTH * BINS // WIDTH] = 0.3
    return motion


def test_only_long_empty_stretches_are_left_out_not_people_who_stand_still():
    motion = parade(gaps=[(200, 230), (400, 407)], standing=[(300, 330)])
    ((start, end),) = empty_parts(motion, Rules())
    assert 200 <= start <= 205 and 222 <= end <= 230
    motion.ground = None
    assert empty_parts(motion, Rules()) == []


def test_only_a_free_street_asks_for_review_not_people_who_hardly_move():
    clips = plan(parade(gaps=[(200, 230)], standing=[(300, 330)]), 600, Rules())
    assert [c.label == REVIEW for c in clips if 200 <= c.start and c.end <= 230] == [True] * 3
    assert all(c.label != REVIEW for c in clips if c.end <= 200 or c.start >= 230)


def test_empty_stretches_become_removed_clips_without_gaps():
    clips = plan(moving([lambda s: 80], 60), 60, Rules(), [(20, 33)])
    assert [(c.start, c.end) for c in clips if not c.enabled] == [(20, 33)]
    assert clips[0].start == 0 and clips[-1].end == 60
    assert all(a.end == b.start for a, b in zip(clips, clips[1:], strict=False))


def test_a_pan_does_not_end_where_nothing_happens():
    # A strong group walks away and is gone, while something goes on where it started.
    ease, start = np.linspace(0, 1, 16), BINS // 2
    in_view = np.zeros((16, BINS))
    in_view[:, start - 3 : start + 4] = 0.35
    for sample in range(10):
        place = start + round(ease[sample] * 60 * BINS / 360)
        in_view[sample, place - 3 : place + 4] = 1
    _, _, pan = _best_shot(in_view, ease, 60, np.arange(BINS) == start)
    assert abs(pan) < 10


def test_a_direction_where_usually_nothing_happens_needs_more_movement():
    seconds, gap = 700, slice(300, 320)
    motion = moving([lambda s: 0], seconds)
    motion.activity[::2] = 0  # a group that never pauses would count as background
    motion.activity[gap] = 0
    motion.activity[gap] += moving([lambda s: -160], 20, 0.24).activity
    motion.activity[gap] += moving([lambda s: 0], 20, 0.18).activity
    clips = plan(motion, seconds, Rules(planet_every_seconds=0))
    clip = next(c for c in clips if c.start <= 308 < c.end)
    assert abs(angle_delta(clip.yaw_at(308), 0)) < 20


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


@needs_ffmpeg
def test_two_recordings_joined_in_one_file_keep_the_directions(tmp_path):
    source, fps, join = tmp_path / "joined.mp4", 8, 20.5
    noise = np.random.default_rng(1).integers(40, 215, (16, 64), np.uint8)
    scene = cv2.resize(noise, (1024, 512), interpolation=cv2.INTER_NEAREST)
    scene[256:] = 120

    def turned(time):
        return 0.5 * time - (110 if time >= join else 0)

    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1024, 512))
    for n in range(40 * fps):
        image = scene.copy()
        x = 500 + n % 40
        image[256:320, x : x + 24] = 240  # somebody at about -5 to 14 degrees
        image = np.roll(image, round(turned(n / fps) * 1024 / 360), axis=1)
        writer.write(cv2.cvtColor(image, cv2.COLOR_GRAY2BGR))
    writer.release()
    clips = analyze(source, Rules(planet_every_seconds=0)).clips
    assert any(abs(c.start - join) < 0.01 for c in clips)
    for time in np.arange(1, 39, 0.25):
        clip = next(c for c in clips if c.start - 1e-6 <= time < c.end - 1e-6)
        assert abs(angle_delta(clip.yaw_at(time), turned(time))) < 40


def test_a_visit_across_a_join_is_shown_in_two_clips():
    motion = moving([lambda s: -60], count=60)
    motion.heading[30:] = 150
    motion.joins = [(29.5, 30)]
    visit = Visit(26, 34, [40.0] * 8)
    clips = plan(motion, 60, Rules(planet_every_seconds=0), visits=[visit])
    assert clips[0].start == 0 and clips[-1].end == 60
    assert all(a.end == b.start for a, b in pairwise(clips))
    assert not any(c.start < 29.5 < c.end for c in clips)
    before, after = (c for c in clips if c.label == VISITOR)
    assert abs(angle_delta(before.yaw_at(29.4), 40)) < 1
    assert abs(angle_delta(after.yaw_at(29.6), 190)) < 1


def street(start, length, way, samples=30):
    """Speed and share of movement: a one-way street, restless onlookers everywhere else."""
    rng = np.random.default_rng(3)
    speed = rng.choice([-6.0, 6.0], (samples, DIRECTIONS))
    inside = (np.arange(DIRECTIONS) * 5 - 180 - start) % 360 < length
    speed[:, inside] = np.where(rng.random((samples, inside.sum())) < 0.7, 6.0 * way, 1.0)
    return speed, np.full((samples, DIRECTIONS), 0.3)


def weight_at(weights, yaw):
    return weights[int((yaw + 180) % 360 * BINS / 360)]


@pytest.mark.parametrize(("start", "way"), [(-45, 1), (-45, -1), (110, 1), (110, -1)])
def test_people_who_leave_count_less_also_across_the_seam(start, way):
    weights = front_weight(*street(start, 150, way))
    arriving, leaving = (start + 20, start + 130)[::way]
    assert weight_at(weights, arriving) == 1
    assert weight_at(weights, leaving) == pytest.approx(0.1)
    assert weight_at(weights, start + 250) == pytest.approx(0.1)  # behind the camera


def test_without_a_common_way_nothing_is_preferred():
    assert front_weight(*street(0, 0, 1)) is None
    assert front_weight(*street(0, 40, 1)) is None  # too narrow for a street
    assert front_weight(*street(0, 360, 1)) is None  # everything turns: not a street
    speed, moving = street(-90, 150, 1)
    assert front_weight(speed, moving * 0) is None
    both = np.where(np.arange(DIRECTIONS) < DIRECTIONS // 2, 6.0, -6.0)
    assert front_weight(np.tile(both, (30, 1)), moving) is None


def test_planner_prefers_the_side_where_groups_arrive():
    motion = moving([lambda s: -60, lambda s: 100], count=48)
    motion.activity[:, BINS // 2 :] *= 1.5  # more movement where they leave
    rules = Rules(max_shot_seconds=100, planet_every_seconds=0)
    assert all(c.yaw_at(c.start) > 0 for c in plan(motion, 48, rules))
    motion.front = front_weight(*street(-90, 220, 1))
    assert all(c.yaw_at(c.start) < 0 for c in plan(motion, 48, rules))


def test_planner_stays_on_the_street_when_much_moves_behind_the_camera():
    motion = moving([lambda s: -60, lambda s: 170], count=48)
    motion.activity[:, BINS * 3 // 4 :] *= 1.5
    motion.front = front_weight(*street(-90, 150, 1))
    clips = plan(motion, 48, Rules(planet_every_seconds=0))
    assert all(abs(angle_delta(c.yaw_at(c.start), -60)) < 40 for c in clips)


def test_quiet_beginning_is_found_only_with_a_clear_jump():
    motion = moving([lambda s: 40], count=600)
    motion.activity[:100] *= 0.1
    motion.activity[300:] = 0.02
    assert quiet_start(motion, Rules()) == pytest.approx(97, abs=2)
    assert quiet_start(moving([lambda s: 40], count=600), Rules()) is None
    assert quiet_start(moving([lambda s: 40], count=24), Rules()) is None
    motion.activity[:] = 0
    assert quiet_start(motion, Rules()) is None


@needs_ffmpeg
def test_walking_direction_is_measured_in_a_turning_panorama(tmp_path):
    source, fps, seconds, turning = tmp_path / "street.mp4", 24, 44, 1.0
    rng = np.random.default_rng(1)
    noise = rng.integers(40, 215, (45, 180), np.uint8)
    scene = cv2.resize(noise, (1440, 720), interpolation=cv2.INTER_LINEAR)
    people = cv2.resize(
        rng.integers(0, 255, (12, 180), np.uint8), (1440, 96), interpolation=cv2.INTER_LINEAR
    )
    street_ahead = slice(540, 1140)  # directions from -45 to 105
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1440, 720))
    for n in range(seconds * fps):
        image = scene.copy()
        walked = np.roll(people, round(n * 12 * 4 / fps), axis=1)  # 12 degrees per second
        image[350:446, street_ahead] = walked[:, street_ahead]
        image = np.roll(image, round(turning * n / fps * 4), axis=1)
        writer.write(cv2.cvtColor(image, cv2.COLOR_GRAY2BGR))
    writer.release()
    heading, shares = np.arange(seconds) * turning, []
    weights = find_front(str(source), seconds, heading, 1.0, shares.append, Event())
    assert weight_at(weights, -30) == 1 and weight_at(weights, 90) < 0.5
    assert shares[-1] == 1 and shares == sorted(shares)
    assert find_front(str(source), 20, heading, 1.0, shares.append, Event()) is None
