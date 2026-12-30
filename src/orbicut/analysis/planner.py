"""Shot planner: turns measured movement into clips and camera moves."""

import math
import random
from collections.abc import Callable, Sequence
from itertools import cycle, pairwise

import numpy as np

from orbicut.analysis.motion import BINS, Motion, salience
from orbicut.analysis.street import fullness
from orbicut.analysis.visitors import Visit
from orbicut.project.model import (
    LEAST_ZOOM,
    REVIEW,
    SUGGESTED,
    VISITOR,
    Clip,
    Keyframe,
    Rules,
    angle_delta,
)

# In-view movement below this left only an empty street in the reviewed real footage.
MIN_MOVEMENT = 0.5


WIDER = 0.75  # times the usual zoom: a cut made only for variety, which costs no sharpness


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


def _fullness(motion: Motion) -> np.ndarray | None:
    """How full the street is per sample; None if not measured or the film is too short to know."""
    if motion.ground is None or len(motion.ground) * motion.interval < 120:
        return None
    return fullness(motion.ground, motion.interval)


def empty_parts(motion: Motion, rules: Rules) -> list[tuple[float, float]]:
    """Stretches in which the street is free and hardly anything moves."""
    full = _fullness(motion)
    if full is None:
        return []
    size = max(1, round(5 / motion.interval)) | 1

    def smooth(values: np.ndarray) -> np.ndarray:
        return np.convolve(np.pad(values, size // 2, "edge"), np.full(size, 1 / size), "valid")

    empty = smooth(full) < FREE_STREET
    empty &= smooth(_most_in_view(motion, rules)) < LITTLE_MOVEMENT
    edges = np.flatnonzero(np.diff(np.concatenate([[0], empty.astype(int), [0]])))
    parts = (edges.reshape(-1, 2) * motion.interval).tolist()
    return [(a + ROOM_BEFORE, b - ROOM_AFTER) for a, b in parts if b - a >= SHORTEST_EMPTY]


# View, tilt and zoom for a visit. The camera people stand nearly below the camera, so only the
# overviews show whom somebody visits; the last one is almost a tiny planet.
FRAMINGS = (("normal", -40, 1.0), ("wide", -55, 1.4), ("wide", -65, 1.0), ("wide", -75, 0.7))
# How often each is chosen, and when people fill much of the space around the camera.
USUALLY, CROWDED = (2, 4, 4, 1), (0, 3, 4, 2)
CROWD = 45  # degrees


def _with_room(
    visits: Sequence[Visit], empty: Sequence[tuple[float, float]], duration: float, rules: Rules
) -> list[tuple[Visit, float]]:
    """The visits with a second more at both ends, and no tiny rest of a clip beside them.

    Beside each stands the time at which it really began."""
    result, before = [], 0.0
    for n, visit in enumerate(visits):
        before = max([before, *(end for _, end in empty if end <= visit.start)])
        after = min([duration, *(start for start, _ in empty if start >= visit.end)])
        start, end = max(before, visit.start - 1), min(after, visit.end + 1)
        if n + 1 < len(visits):
            after = min(after, max(end, visits[n + 1].start - 1))
        if start - before < rules.min_clip_seconds:
            start = before
        if after - end < rules.min_clip_seconds:
            end = after
        if end - start > 1e-6:
            result.append((visit._replace(start=start, end=end), visit.start))
            before = end
    return result


def _at_joins(
    joins: Sequence[tuple[float, int]],
    interval: float,
    empty: Sequence[tuple[float, float]],
    visits: Sequence[Visit],
) -> tuple[list[tuple[float, float]], list[Visit]]:
    """Divide what lies across a join of two recordings, so that no clip shows both."""
    empty, visits = list(empty), list(visits)
    for time, _ in joins:
        empty = [
            part
            for a, b in empty
            for part in ([(a, time), (time, b)] if a < time < b else [(a, b)])
        ]
        parts = []
        for visit in visits:
            if visit.start < time < visit.end:
                seen = visit.directions
                n = min(max(1, round((time - visit.start) / interval)), max(1, len(seen) - 1))
                parts.append(visit._replace(end=time, directions=seen[:n]))
                visit = visit._replace(start=time, directions=seen[min(n, len(seen) - 1) :])
            parts.append(visit)
        visits = parts
    return empty, visits


def _heading(motion: Motion) -> Callable[[np.ndarray, float], np.ndarray]:
    """Heading at the times of a clip that begins at a time; it jumps only where films join."""
    samples = np.arange(len(motion.heading))
    jumps = [(time, n, motion.heading[n] - motion.heading[n - 1]) for time, n in motion.joins]
    steady = motion.heading - sum((jump * (samples >= n) for _, n, jump in jumps), 0.0)
    # Light smoothing removes measuring noise without lagging behind real camera rotation.
    steady = np.convolve(np.pad(steady, 1, "edge"), [0.25, 0.5, 0.25], "valid")

    def heading(times: np.ndarray, start: float) -> np.ndarray:
        jumped = sum(jump for time, _, jump in jumps if time <= start)
        return np.interp(times, samples * motion.interval, steady) + jumped

    return heading


def _visit_clips(
    visit: Visit,
    seen: float,
    rules: Rules,
    heading: Callable[[np.ndarray, float], np.ndarray],
    interval: float,
    before: tuple | None,
) -> tuple[list[Clip], tuple]:
    """Views of the visitor and mostly also of the camera people, and the last framing.

    The framing varies by chance, but equally in every analysis of the same film. ``before`` is
    the one of the previous visit. The visit may have got more room than was ``seen``."""
    chance = random.Random(round(visit.start))
    length = visit.end - visit.start
    way = [visit.directions[0]]
    for direction in visit.directions[1:]:
        widest = rules.max_pan_speed * interval
        way.append(way[-1] + max(-widest, min(widest, angle_delta(direction, way[-1]))))
    clips = []
    # Equal parts, or a tiny rest would remain of a visit just over the longest clip.
    count = max(1, math.ceil(length / rules.max_clip_seconds - 1e-6))
    edges = np.linspace(visit.start, visit.end, count + 1).tolist()
    for start, end in pairwise(edges):
        often = CROWDED if visit.around >= CROWD else USUALLY
        often = [0 if framing == before else n for n, framing in zip(often, FRAMINGS, strict=True)]
        before = chance.choices(FRAMINGS, often)[0]
        view, pitch, zoom = before
        at = np.linspace(start, end, max(1, math.ceil((end - start) / interval)) + 1)
        yaws = np.interp(at, seen + np.arange(len(way)) * interval, way)
        if view == "wide":
            yaws[:] = (yaws.min() + yaws.max()) / 2  # everybody is in view, so it stands still
        else:
            zoom *= rules.usual_zoom
        yaws = yaws + heading(at, start)
        pitch = float(min(rules.pitch, pitch))
        keys = [Keyframe(float(t), float(y), pitch) for t, y in zip(at, yaws, strict=True)]
        clips.append(Clip(start, end, VISITOR, keys, zoom=zoom, view=view))
    return clips, before


def plan(
    motion: Motion,
    duration: float,
    rules: Rules,
    empty: Sequence[tuple[float, float]] = (),
    visits: Sequence[Visit] = (),
) -> list[Clip]:
    """One calm shot per segment, varied by cuts, close-ups, transitions and tiny planets.

    A shot continues exactly where the previous one ended, unless another direction shows
    clearly more or it has lasted ``max_shot_seconds``. Then it cuts to the other direction
    if enough happens there, else to a wider picture or now and then a close-up, and back. ``empty`` stretches become
    removed clips, unless somebody visits the camera then; ``visits`` get views of their own.
    """
    rules.validate()
    directions = (np.arange(BINS) + 0.5) * 360 / BINS - 180
    movement = salience(motion.activity, motion.interval)
    if motion.front is not None:
        movement = movement * motion.front
    usual = _usual(movement, motion.interval)
    spectrum = np.fft.rfft(movement, axis=1)
    half = math.tan(math.radians(rules.fov / 2))
    wide, tight = (
        np.fft.irfft(spectrum * _window(math.degrees(2 * math.atan(half / zoom))), n=BINS, axis=1)
        * usual
        for zoom in (rules.usual_zoom, rules.max_zoom)
    )
    full = _fullness(motion)
    heading = _heading(motion)
    turn_transitions = cycle(("whip", "cut", "fade", "cut"))
    wider = max(LEAST_ZOOM, round(WIDER * rules.usual_zoom, 2))
    other_zooms = cycle((wider, wider, rules.max_zoom) if rules.max_zoom > 1 else (wider,))
    clips, direction, zoom = [], 0.0, rules.usual_zoom
    shot_start = planet_time = 0.0
    framing = None  # of the last visit
    empty = [(a, b) for a, b in empty if not any(v.start < b and v.end > a for v in visits)]
    empty, visits = _at_joins(motion.joins, motion.interval, empty, visits)
    joins = [(time, time) for time, _ in motion.joins]
    room = _with_room(visits, [*empty, *joins], duration, rules)
    visits = {(v.start, v.end): (v, seen) for v, seen in room}
    pieces, begin = [], 0.0
    for first, last in sorted([*empty, *joins, *visits]):
        pieces += segments(first, rules, begin)
        if last > first:
            pieces.append((first, last))
        begin = last
    for start, end in pieces + segments(duration, rules, begin):
        if visit := visits.get((start, end)):
            shown, framing = _visit_clips(*visit, rules, heading, motion.interval, framing)
            if clips and clips[-1].view == "planet":
                shown[0].transition = "planet"
            direction = direction if clips else visit[0].directions[-1]
            clips += shown
            shot_start = end
            continue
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
        current = tight if zoom > 1 else wide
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
            direction, zoom, changed = float(directions[index]), rules.usual_zoom, True
            transition = next(turn_transitions) if clips else "cut"
        elif overdue:
            zoom = next(other_zooms) if zoom == rules.usual_zoom else rules.usual_zoom
            changed = True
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
                view, transition, planet_time = "planet", "planet", end
                zoom = rules.usual_zoom
        if changed:
            shot_start = start
        yaws = direction + ease * pan + heading(times, start)
        keys = [Keyframe(float(t), float(y)) for t, y in zip(times, yaws, strict=True)]
        # Groups that come from far away or stand still hardly move, but they do fill the street.
        busy = score >= MIN_MOVEMENT or (full is not None and full[rows].mean() >= FREE_STREET)
        label = SUGGESTED if busy else REVIEW
        clips.append(
            Clip(start, end, label, keys, (start, end) not in empty, zoom, view, transition)
        )
        direction += pan
    return clips
