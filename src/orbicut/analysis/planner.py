"""Shot planner: turns measured movement into clips and camera moves."""

import math
from itertools import cycle

import numpy as np

from orbicut.analysis.motion import BINS, Motion, salience
from orbicut.project.model import REVIEW, SUGGESTED, Clip, Keyframe, Rules, angle_delta

# In-view movement below this left only an empty street in the reviewed real footage.
MIN_MOVEMENT = 0.5


CLOSE_UP = 1.6


# A cut to a neighboring direction would only show the same street, framed worse.
OTHER_VIEW = 60


def segments(duration: float, rules: Rules) -> list[tuple[float, float]]:
    result = []
    start = 0.0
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
        score = in_view[np.arange(len(ease))[:, None], columns].mean(axis=0)
        score = np.where(allowed, score * (1 - 0.15 * abs(pan) / widest), -1)
        index = int(np.argmax(score))
        if score[index] > best[0]:
            best = (float(score[index]), index, float(pan))
    return best


# The film may begin slowly; only a clear jump of movement is worth a suggestion.
CLEAR_JUMP = 3.5


def quiet_start(motion: Motion, rules: Rules) -> float | None:
    """Time shortly before the action begins, if hardly anything happens until then."""
    ahead, shortest = round(60 / motion.interval), math.ceil(20 / motion.interval)
    movement = np.fft.rfft(salience(motion.activity, motion.interval), axis=1)
    in_view = np.fft.irfft(movement * _window(rules.fov), n=BINS, axis=1).max(axis=1)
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


def plan(motion: Motion, duration: float, rules: Rules) -> list[Clip]:
    """One calm shot per segment, varied by cuts, close-ups, transitions and tiny planets.

    A shot continues exactly where the previous one ended, unless another direction shows
    clearly more or it has lasted ``max_shot_seconds``. Then it cuts to the other direction
    if enough happens there, else between wide shot and close-up.
    """
    rules.validate()
    directions = (np.arange(BINS) + 0.5) * 360 / BINS - 180
    movement = salience(motion.activity, motion.interval)
    if motion.front is not None:
        movement = movement * motion.front
    spectrum = np.fft.rfft(movement, axis=1)
    tight_fov = math.degrees(2 * math.atan(math.tan(math.radians(rules.fov / 2)) / CLOSE_UP))
    wide = np.fft.irfft(spectrum * _window(rules.fov), n=BINS, axis=1)
    tight = np.fft.irfft(spectrum * _window(tight_fov), n=BINS, axis=1)
    sample_times = np.arange(len(motion.heading)) * motion.interval
    # Light smoothing removes measuring noise without lagging behind real camera rotation.
    heading = np.convolve(np.pad(motion.heading, 1, "edge"), [0.25, 0.5, 0.25], "valid")
    turn_transitions = cycle(("whip", "cut", "fade", "cut"))
    clips, direction, zoom = [], 0.0, 1.0
    shot_start = planet_time = 0.0
    for start, end in segments(duration, rules):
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
        clips.append(Clip(start, end, label, keys, True, zoom, view, transition))
        direction += pan
    return clips
