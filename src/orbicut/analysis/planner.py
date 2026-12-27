"""Shot planner: turns measured movement into clips and camera moves."""

import math
from collections.abc import Sequence
from itertools import cycle

import numpy as np

from orbicut.analysis.motion import BINS, Motion, salience
from orbicut.analysis.street import fullness
from orbicut.project.model import REVIEW, SUGGESTED, Clip, Keyframe, Rules, angle_delta

# In-view movement below this left only an empty street in the reviewed real footage.
MIN_MOVEMENT = 0.5


CLOSE_UP = 1.6


# A cut to a neighboring direction would only show the same street, framed worse.
OTHER_VIEW = 60


def segments(duration: float, rules: Rules, start: float = 0.0) -> list[tuple[float, float]]:
    result = []
    while start < duration - 1e-6:
        end = min(start + rules.max_clip_seconds, duration)
        if 0 < duration - end < rules.min_clip_seconds:
            # Balance the last two clips when possible without exceeding maximum.
            remaining = duration - start
            if remaining <= 2 * rules.max_clip_seconds:
                end = start + remaining / 2
        result.append((start, end))
        start = end
    return result


def _window(fov: float) -> np.ndarray:
    """Spectrum of a weight that favors movement near the picture center."""
    offsets = (np.arange(BINS) + BINS // 2) % BINS - BINS // 2
    reach = 0.45 * fov * BINS / 360
    return np.fft.rfft(np.sqrt(np.maximum(np.cos(np.clip(offsets / reach, -1, 1) * np.pi / 2), 0)))


def _best_shot(
    in_view: np.ndarray, ease: np.ndarray, widest: float, allowed: np.ndarray
) -> tuple[float, int, float]:
    """Score, start bin and pan in degrees of the view that keeps most movement in frame."""
    best = (-1.0, 0, 0.0)
    for pan in np.linspace(-widest, widest, 13):
        moved = np.round(ease * pan * BINS / 360).astype(int)
        columns = (np.arange(BINS) + moved[:, None]) % BINS
        seen = in_view[np.arange(len(ease))[:, None], columns]
        # The average alone would let a pan leave the group and end at a wall.
        weakest = np.min(
            [part.mean(axis=0) for part in np.array_split(seen, min(3, len(seen)))], axis=0
        )
        score = (seen.mean(axis=0) + weakest) / 2
        score = np.where(allowed, score * (1 - 0.15 * abs(pan) / widest), -1)
        index = int(np.argmax(score))
        if score[index] > best[0]:
            best = (float(score[index]), index, float(pan))
    return best


def _usual(movement: np.ndarray, interval: float) -> np.ndarray:
    """Weight per direction, halved where next to nothing happens during the whole film."""
    if len(movement) * interval < 600:
        return np.ones(BINS)  # too short to know
    usual = np.fft.irfft(np.fft.rfft(movement.mean(axis=0)) * _window(40), n=BINS)
    return 0.5 + 0.5 * np.clip(2 * usual / max(usual.max(), 1e-9), 0, 1)


# The film may begin slowly; only a clear jump of movement is worth a suggestion.
CLEAR_JUMP = 3.5


def _most_in_view(motion: Motion, rules: Rules) -> np.ndarray:
    """Movement per sample in the direction that shows most of it."""
    movement = np.fft.rfft(salience(motion.activity, motion.interval), axis=1)
    return np.fft.irfft(movement * _window(rules.fov), n=BINS, axis=1).max(axis=1)


def quiet_start(motion: Motion, rules: Rules) -> float | None:
    """Time shortly before the action begins, if hardly anything happens until then."""
    ahead, shortest = round(60 / motion.interval), math.ceil(20 / motion.interval)
    in_view = _most_in_view(motion, rules)
    latest = min(round(600 / motion.interval), len(in_view) // 4, len(in_view) - ahead)
    if latest <= shortest:
        return None
    total = np.concatenate([[0], np.cumsum(in_view)])
    starts = np.arange(shortest, latest)
    before = total[starts] / starts
    after = (total[starts + ahead] - total[starts]) / ahead
    # Hardly any floor here: a higher one would move the start into the action.
    best = int(np.argmax(after / np.maximum(before, 1e-3)))
    if after[best] < CLEAR_JUMP * max(before[best], 0.1) or after[best] < np.median(in_view):
        return None
    return float(starts[best] * motion.interval - 3)


# Set with pictures of a real parade. Performers who stand still hide more of the street, those
# who walk through alone move more. Shorter stretches were often a single person after all.
FREE_STREET, LITTLE_MOVEMENT = 0.21, 1.5
SHORTEST_EMPTY = 12  # seconds
ROOM_BEFORE, ROOM_AFTER = 2, 4  # seconds that stay in the film; the next group is seen coming


def empty_parts(motion: Motion, rules: Rules) -> list[tuple[float, float]]:
    """Stretches in which the street is free and hardly anything moves."""
    if motion.ground is None or len(motion.ground) * motion.interval < 120:
        return []  # Not wanted, or too short to know what the empty street looks like.
    size = max(1, round(5 / motion.interval)) | 1

    def smooth(values: np.ndarray) -> np.ndarray:
        return np.convolve(np.pad(values, size // 2, "edge"), np.full(size, 1 / size), "valid")

    empty = smooth(fullness(motion.ground, motion.interval)) < FREE_STREET
    empty &= smooth(_most_in_view(motion, rules)) < LITTLE_MOVEMENT
    edges = np.flatnonzero(np.diff(np.concatenate([[0], empty.astype(int), [0]])))
    parts = (edges.reshape(-1, 2) * motion.interval).tolist()
    return [(a + ROOM_BEFORE, b - ROOM_AFTER) for a, b in parts if b - a >= SHORTEST_EMPTY]


def plan(
    motion: Motion, duration: float, rules: Rules, empty: Sequence[tuple[float, float]] = ()
) -> list[Clip]:
    """One calm shot per segment, varied by cuts, close-ups, transitions and tiny planets.

    A shot continues exactly where the previous one ended, unless another direction shows
    clearly more or it has lasted ``max_shot_seconds``. Then it cuts to the other direction
    if enough happens there, else between wide shot and close-up. ``empty`` stretches become
    removed clips.
    """
    rules.validate()
    directions = (np.arange(BINS) + 0.5) * 360 / BINS - 180
    movement = salience(motion.activity, motion.interval)
    if motion.front is not None:
        movement = movement * motion.front
    usual = _usual(movement, motion.interval)
    spectrum = np.fft.rfft(movement, axis=1)
    tight_fov = math.degrees(2 * math.atan(math.tan(math.radians(rules.fov / 2)) / CLOSE_UP))
    wide = np.fft.irfft(spectrum * _window(rules.fov), n=BINS, axis=1) * usual
    tight = np.fft.irfft(spectrum * _window(tight_fov), n=BINS, axis=1) * usual
    sample_times = np.arange(len(motion.heading)) * motion.interval
    # Light smoothing removes measuring noise without lagging behind real camera rotation.
    heading = np.convolve(np.pad(motion.heading, 1, "edge"), [0.25, 0.5, 0.25], "valid")
    turn_transitions = cycle(("whip", "cut", "fade", "cut"))
    clips, direction, zoom = [], 0.0, 1.0
    shot_start = planet_time = 0.0
    pieces, begin = [], 0.0
    for first, last in empty:
        pieces += segments(first, rules, begin) + [(first, last)]
        begin = last
    for start, end in pieces + segments(duration, rules, begin):
        steps = max(1, math.ceil((end - start) / motion.interval))
        times = np.linspace(start, end, steps + 1)
        ease = np.linspace(0, 1, steps + 1)
        ease = ease * ease * (3 - 2 * ease)
        rows = np.clip(np.round(times / motion.interval).astype(int), 0, len(wide) - 1)
        # The eased pan peaks at 1.5 times its average speed.
        widest = rules.max_pan_speed * (end - start) / 1.5
        away = np.abs(angle_delta(directions, direction))
        # On the very first clip every direction is a new one.
        same = (away <= 180 / BINS) & bool(clips)
        current = wide if zoom == 1 else tight
        stay = _best_shot(current[rows], ease, widest, same)
        overdue = end - shot_start > rules.max_shot_seconds and stay[0] >= MIN_MOVEMENT
        # A cut made only for variety must not show the edge of the same group again.
        distance = 90 if overdue else OTHER_VIEW
        turn = _best_shot(wide[rows], ease, widest, (away >= distance) | (not clips))
        view, transition = "normal", "cut"
        was_planet = bool(clips) and clips[-1].view == "planet"
        if turn[0] > (0.35 * stay[0] if overdue else 1.3 * max(stay[0], 0)) and (
            not clips or turn[0] >= MIN_MOVEMENT
        ):
            score, index, pan = turn
            direction, zoom, changed = float(directions[index]), 1.0, True
            transition = next(turn_transitions) if clips else "cut"
        elif overdue:
            zoom, changed = (CLOSE_UP if zoom == 1 else 1.0), True
            nearby = tight if zoom > 1 else wide
            score, index, pan = _best_shot(nearby[rows], ease, widest, away <= 15)
            direction = float(directions[index])
        else:
            score, _, pan = stay
            # Without movement there is nothing to pan to.
            pan, changed = (pan if score > 0 else 0.0), False
        if rules.planet_every_seconds:
            if was_planet:
                transition, changed = "planet", True
            elif changed and start - planet_time >= rules.planet_every_seconds:
                view, transition, planet_time, zoom = "planet", "planet", end, 1.0
        if changed:
            shot_start = start
        yaws = direction + ease * pan + np.interp(times, sample_times, heading)
        keys = [Keyframe(float(t), float(y)) for t, y in zip(times, yaws, strict=True)]
        label = SUGGESTED if score >= MIN_MOVEMENT else REVIEW
        clips.append(
            Clip(start, end, label, keys, (start, end) not in empty, zoom, view, transition)
        )
        direction += pan
    return clips
