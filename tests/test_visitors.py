from itertools import pairwise

import numpy as np
import pytest
from test_motion import moving

from orbicut.analysis.planner import CROWD, FRAMINGS, plan
from orbicut.analysis.visitors import BINS, HEIGHT, WIDTH, Visit, near, visits
from orbicut.project.model import VISITOR, Rules, angle_delta


def ground(people, seconds=600, alive=True):
    """Pictures of a street; people are (from, to, direction at a second, width, upright)."""
    noise = np.random.default_rng(1)
    street = noise.integers(90, 130, (HEIGHT, WIDTH))
    pictures = np.repeat(street[None], seconds, axis=0).astype(np.float32)
    pictures *= np.linspace(1, 0.5, seconds)[:, None, None]  # dusk falls
    directions = (np.arange(WIDTH) + 0.5) * 360 / WIDTH - 180
    for start, end, direction, width, upright in people:
        for second in range(start, end):
            there = np.abs(angle_delta(directions, direction(second))) < width / 2
            # Who bends down leaves the street behind visible.
            top = 0 if upright else 25
            pictures[second][top:, there] = 10 + 30 * (second % 2) if alive else 20
    return pictures.astype(np.uint8)


def at(direction):
    return lambda second: direction


@pytest.mark.parametrize("turned", [0, 90, 180])
def test_only_who_stays_close_is_a_visitor(turned):
    people = [
        (0, 600, at(-120 + turned), 70, False),  # the camera people
        (100, 112, at(40 + turned), 40, False),  # stops and bends down
        (200, 203, at(40 + turned), 40, False),  # passes quickly
        (300, 312, at(40 + turned), 200, True),  # a dense group
        (
            400,
            414,
            lambda s: turned + (0 if s < 407 else 60),
            40,
            False,
        ),  # two, one after the other
    ]
    found = visits(ground(people), 1.0)
    assert [round(v.start / 100) for v in found] == [1, 4, 4]
    first, second, third = found
    assert 30 <= first.around <= 50  # one person of 40 degrees
    assert abs(second.end - third.start) < 1e-6  # a cut, no pan over the empty street
    assert abs(first.start - 100) <= 2 and abs(first.end - 112) <= 2
    assert abs(angle_delta(first.directions[5], 40 + turned)) < 10
    assert abs(angle_delta(second.directions[0], turned)) < 20
    assert abs(angle_delta(third.directions[-1], 60 + turned)) < 20


def test_nobody_is_found_on_an_empty_street_or_in_a_very_short_film():
    assert visits(ground([]), 1.0) == []
    # What does not move at all is no person, such as ground that was hidden for minutes.
    assert visits(ground([(100, 112, at(40), 40, False)], alive=False), 1.0) == []
    assert visits(ground([(0, 4, at(0), 40, False)], seconds=5), 1.0) == []


def test_near_shows_only_the_ground_beside_the_camera():
    frame = np.zeros((480, 960), np.uint8)
    frame[250:400, 480:] = 200
    picture = near(frame)
    assert picture.shape == (HEIGHT, WIDTH) and WIDTH % BINS == 0
    assert picture[:, : WIDTH // 2 - 1].max() == 0 and picture[5:-5, WIDTH // 2 + 1 :].min() == 200


def test_a_visitor_gets_a_view_of_their_own_without_gaps_or_tiny_rests():
    motion = moving([at(-60)], count=60)
    motion.heading[:] = 20
    rules = Rules(planet_every_seconds=0)
    seen = [
        Visit(9.0, 20.0, tuple(np.linspace(100, 130, 11))),
        Visit(41.0, 58.0, (-170.0,) * 8 + (170.0,) * 9),  # jumps to somebody else
    ]
    clips = plan(motion, 60, rules, [(18, 26), (30, 36)], seen)
    assert clips[0].start == 0 and clips[-1].end == 60
    assert all(a.end == b.start for a, b in zip(clips, clips[1:], strict=False))
    assert min(c.end - c.start for c in clips) >= rules.min_clip_seconds
    assert max(c.end - c.start for c in clips) <= rules.max_clip_seconds
    # The empty stretch that overlaps a visit stays in the film, the other one does not.
    assert [(c.start, c.end) for c in clips if not c.enabled] == [(30, 36)]
    shown = [c for c in clips if c.label == VISITOR]
    assert (shown[0].start, shown[-1].end) == (8, 60)
    assert abs(angle_delta(shown[0].yaw_at(8), 135)) <= 15
    across = [c.yaw_at(t) for c in shown if c.start >= 40 for t in np.arange(c.start, c.end, 0.5)]
    assert max(abs(angle_delta(yaw, 200)) for yaw in across) <= 11  # the short way round


def framings(around):
    motion = moving([at(-60)], count=600)
    seen = [Visit(t, t + 6.0, tuple(range(6)), around) for t in np.arange(10.0, 590, 12)]
    rules = Rules(planet_every_seconds=0)
    first, again = (plan(motion, 600, rules, [], seen) for _ in range(2))
    assert first == again  # by chance, but not another film each time
    shown = [c for c in first if c.label == VISITOR]
    for clip in shown:
        yaws = np.array([clip.yaw_at(t) for t in np.linspace(clip.start, clip.end, 20)])
        fastest = 0 if clip.view == "wide" else rules.max_pan_speed
        assert np.ptp(yaws) <= fastest * (clip.end - clip.start) + 1e-6
    return [(c.view, c.pitch_at(c.start), c.zoom) for c in shown]


def test_visits_are_mostly_overviews_and_change_from_one_to_the_next():
    alone, crowded = framings(CROWD - 1), framings(CROWD)
    assert set(alone) == set(FRAMINGS) and set(crowded) == set(FRAMINGS[1:])
    assert all(a != b for a, b in pairwise(alone)) and all(a != b for a, b in pairwise(crowded))
    assert alone.count(FRAMINGS[0]) < len(alone) / 3
    assert crowded.count(FRAMINGS[-1]) > alone.count(FRAMINGS[-1])
