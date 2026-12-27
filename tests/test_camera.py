import math

import numpy as np
import pytest

from orbicut.camera.projection import perspective, project_view
from orbicut.camera.shots import TRANSITION_SECONDS, render
from orbicut.project.model import TRANSITIONS, Clip, Keyframe, Rules

RULES = Rules(fov=80, pitch=-10)
SIZE = (160, 90)


@pytest.fixture
def frame():
    noise = np.random.default_rng(2).integers(0, 255, (18, 36, 3), np.uint8)
    return noise.repeat(20, axis=0).repeat(20, axis=1)


def clip(start, yaw, **options):
    return Clip(start, start + 8, "x", [Keyframe(start, yaw)], **options)


def test_every_transition_starts_at_the_old_view_and_ends_at_the_new_one(frame):
    assert set(TRANSITION_SECONDS) == set(TRANSITIONS)
    before, plain = clip(0, 20), clip(8, 150)
    old = perspective(frame, 20, 80, *SIZE, -10)
    new = perspective(frame, 150, 80, *SIZE, -10)
    for name in ("fade", "whip", "planet"):
        shown = clip(8, 150, transition=name)
        first = render(frame, RULES, shown, before, 8, *SIZE, frame_seconds=1e-4)
        assert np.abs(first.astype(int) - old).mean() < 1
        done = 8 + TRANSITION_SECONDS[name]
        assert np.array_equal(render(frame, RULES, shown, before, done, *SIZE), new)
        middle = render(frame, RULES, shown, before, 8 + TRANSITION_SECONDS[name] / 2, *SIZE)
        assert np.abs(middle.astype(int) - new).mean() > 5
    assert np.array_equal(render(frame, RULES, plain, before, 8, *SIZE), new)


def test_first_clip_can_open_from_black_or_from_a_planet(frame):
    assert not render(frame, RULES, clip(0, 0, transition="fade"), None, 0, *SIZE).any()
    opening = render(frame, RULES, clip(0, 0, transition="planet"), None, 0, *SIZE)
    planet = render(frame, RULES, clip(0, 0, view="planet"), None, 0, *SIZE)
    assert np.array_equal(opening, planet)


def test_planet_shows_the_ground_in_the_center_and_the_view_direction_on_top():
    frame = np.zeros((180, 360, 3), np.uint8)
    frame[:, :, 0] = np.arange(180)[:, None]
    frame[:, 175:185, 1] = 255  # marks yaw 0
    planet = project_view(frame, 0, -90, 4.0, 1.0, 101, 101)
    assert planet[50, 50, 0] >= 177
    # On a stereographic planet the horizon is a circle of radius 2 around the nadir.
    assert int(planet[25, 50, 0]) == pytest.approx(90, abs=2)
    assert planet[25, 50, 1] == 255 and planet[75, 50, 1] == 0


def test_zoom_narrows_the_view_like_a_smaller_fov(frame):
    fov = 2 * math.degrees(math.atan(math.tan(math.radians(40)) / 2))
    zoomed = render(frame, RULES, clip(0, 30, zoom=2.0), None, 1, *SIZE)
    assert np.abs(zoomed.astype(int) - perspective(frame, 30, fov, *SIZE, -10)).max() <= 2


def test_transition_of_a_short_clip_ends_within_it(frame):
    short = Clip(8, 9, "x", [Keyframe(8, 150)], transition="planet")
    shown = render(frame, RULES, short, clip(0, 20), 8.5, *SIZE)
    assert np.array_equal(shown, perspective(frame, 150, 80, *SIZE, -10))


def test_opening_runs_over_a_short_first_clip_and_replaces_other_effects(frame):
    rules = Rules(fov=80, pitch=-10, opening="planet")
    first, second = Clip(8, 9, "x", [Keyframe(8, 20)]), clip(9, 150, transition="fade")
    start = render(frame, rules, first, None, 8, *SIZE, film_time=0)
    assert np.array_equal(start, render(frame, rules, clip(8, 20, view="planet"), None, 8, *SIZE))
    plain = clip(9, 150)
    still_flying = render(frame, rules, second, first, 9.5, *SIZE, film_time=1.5)
    assert (
        np.abs(still_flying.astype(int) - render(frame, rules, plain, None, 9.5, *SIZE)).max() > 5
    )
    landed = render(frame, rules, plain, first, 11, *SIZE, film_time=2.5)
    assert np.array_equal(landed, render(frame, rules, plain, None, 11, *SIZE))
    dark = Rules(fov=80, pitch=-10, opening="fade")
    assert not render(frame, dark, first, None, 8, *SIZE, film_time=0).any()
    off = Rules(fov=80, pitch=-10, opening="cut")
    assert np.array_equal(
        render(frame, off, plain, None, 9, *SIZE, film_time=0),
        render(frame, off, plain, None, 9, *SIZE),
    )


def test_an_overview_shows_the_ground_below_and_the_view_direction_at_once():
    frame = np.zeros((180, 360, 3), np.uint8)
    frame[:, :, 0] = np.arange(180)[:, None]
    frame[:, 175:185, 1] = 255  # marks yaw 0
    looking = Clip(0, 8, "x", [Keyframe(0, 0, -65)], view="wide")
    column = render(frame, RULES, looking, None, 1, *SIZE)[:, SIZE[0] // 2].astype(int)
    assert column[:, 0].min() < 100 and column[:, 0].max() > 176  # nearly the horizon, and below
    assert column[45, 0] == pytest.approx(155, abs=2) and column[45, 1] == 255
    looking.zoom = 2
    assert render(frame, RULES, looking, None, 1, *SIZE)[0, SIZE[0] // 2, 0] > column[0, 0]
