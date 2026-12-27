import numpy as np
import pytest
from test_motion import moving

from orbicut.analysis.planner import plan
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
    assert shown[0].yaw_at(8) == pytest.approx(120) and shown[0].pitch_at(8) == -40
    across = [c.yaw_at(t) for c in shown if c.start >= 40 for t in np.arange(c.start, c.end, 0.5)]
    assert max(abs(angle_delta(yaw, 200)) for yaw in across) <= 11  # the short way round
    assert np.abs(angle_delta(np.array(across[1:]), np.array(across[:-1]))).max() <= 3 + 1e-6
    for a, b in zip(shown, shown[1:], strict=False):
        if a.end == b.start:
            assert abs(angle_delta(a.yaw_at(a.end), b.yaw_at(b.start))) < 1e-6
