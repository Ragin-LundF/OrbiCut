"""Find people who come right up to the camera and stay for a moment.

Whoever passes by hides the ground beside the camera for a second or three. Whoever hands
something to the camera people, or teases them, hides it for longer. The camera people themselves
hide the same directions nearly all the time, so these are left out.
"""

from itertools import pairwise
from typing import NamedTuple

import cv2
import numpy as np

WIDTH, HEIGHT = 192, 60
# Rows of a panorama from -2 to -62 degrees, one per degree.
TOP, BOTTOM = 92 / 180, 152 / 180
GROUND = slice(24, None)  # tells the light
BESIDE = slice(42, None)  # the ground within about two metres
ABOVE = slice(2, 16)  # free above somebody who bends down, not above somebody who walks by
# Seconds compared at once, looked at before and after them, and between background pictures.
BLOCK, AROUND, DISTANCE = 60, 240, 5
CONTRAST, LEAST_CONTRAST = 0.25, 5  # share of the brightness that counts as a difference
BINS = 96
PERSON = 8  # bins, 30 degrees: the width of a person this near
OWN_PLACE = 0.25  # share of the time from which on a direction belongs to the camera people
MARGIN = 4  # bins beside them that they reach now and then
# Set with pictures of a real parade: how much is hidden, and for how many seconds.
CLOSE, STAY = 0.36, 6
SHORTEST = 4  # seconds
# Change within a second as a share of the brightness: 0.05 on free ground that was taken for a
# person because crowds had hidden it for minutes, 0.13 and more with people.
ALIVE = 0.09


class Visit(NamedTuple):
    """Times in seconds; one direction per sample, fixed in the scene, in degrees.

    ``around`` tells over how many degrees people hide the ground beside the camera."""

    start: float
    end: float
    directions: tuple[float, ...]
    around: float = 0.0


def near(frame: np.ndarray) -> np.ndarray:
    """Small picture of the ground beside the camera from an aligned panorama."""
    rows = frame[round(len(frame) * TOP) : round(len(frame) * BOTTOM)]
    return cv2.resize(rows, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)


def hidden_parts(pictures: np.ndarray, interval: float) -> tuple[np.ndarray, np.ndarray]:
    """Share that somebody hides beside the camera and above, per picture and direction."""
    block, around, distance = (max(1, round(v / interval)) for v in (BLOCK, AROUND, DISTANCE))
    kernel = np.ones((3, 3), np.uint8)
    blocks, lights = [], []
    for start in range(0, len(pictures), block):
        nearby = pictures[max(0, start - around) : start + block + around : distance]
        nearby = nearby.astype(np.float32)
        level = np.maximum(np.median(nearby[:, GROUND], axis=(1, 2), keepdims=True), 1)
        background = np.median(nearby / level, axis=0)
        part = pictures[start : start + block]
        # The camera and the dusk change the light; the usual ratio is that of the free ground.
        ratio = part[:, GROUND] / np.maximum(background[GROUND], 0.05)
        lights.append(np.median(ratio.reshape(len(part), -1), axis=1))
        blocks.append((part, cv2.erode(background, kernel), cv2.dilate(background, kernel)))
    # A crowd hides most of the ground, so the light must be the usual one of a while.
    light = _calm(np.concatenate(lights), interval)[:, None, None]
    beside, above, start = [], [], 0
    for part, low, high in blocks:
        now = light[start : start + len(part)]
        contrast = np.maximum(LEAST_CONTRAST, CONTRAST * now)
        away = (part < low * now - contrast) | (part > high * now + contrast)
        beside.append(away[:, BESIDE].mean(axis=1))
        above.append(away[:, ABOVE].mean(axis=1))
        start += len(part)
    shape = len(pictures), BINS, WIDTH // BINS
    return tuple(np.concatenate(part).reshape(shape).mean(axis=2) for part in (beside, above))


def _calm(values: np.ndarray, interval: float, seconds: float = 30) -> np.ndarray:
    """Moving median."""
    reach = max(1, round(seconds / 2 / interval))
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(values, reach, "edge"), 2 * reach + 1)
    return np.median(windows, axis=1)


def _change(pictures: np.ndarray, places: np.ndarray, interval: float) -> float:
    """How much changes from second to second where a person seems to be."""
    lag = max(1, round(1 / interval))
    ground = pictures[:, BESIDE].astype(np.float32)
    change = np.abs(ground[lag:] - ground[:-lag]).mean(axis=1).reshape(-1, BINS, WIDTH // BINS)
    columns = (places[:-lag, None] + np.arange(PERSON)) % BINS
    there = np.take_along_axis(change.mean(axis=2), columns, axis=1).mean(axis=1)
    return float(np.median(there) / max(1, np.median(ground)))


def free_places(hidden: np.ndarray) -> np.ndarray:
    """The widest range of neighbouring directions without the camera people, as bins."""
    free = hidden.mean(axis=0) < OWN_PLACE
    if free.all():
        return np.arange(BINS)
    first = int(np.argmin(free))  # not free, so no range is cut in two here
    order = (np.arange(BINS) + first) % BINS
    runs = np.split(order, np.flatnonzero(np.diff(free[order].astype(int))) + 1)
    widest = max((run for run in runs if free[run[0]]), key=len, default=order[:0])
    return widest[MARGIN : len(widest) - MARGIN]


def visits(pictures: np.ndarray, interval: float) -> list[Visit]:
    beside, above = hidden_parts(pictures, interval)
    places, length = free_places(beside), max(1, round(STAY / interval))
    if len(places) < 2 * PERSON or len(beside) < length:
        return []
    # In a dense group everything is hidden; nobody in it stands out.
    crowd = np.median(beside[:, places], axis=1, keepdims=True)
    person = _in_width(beside[:, places]) - 0.5 * _in_width(above[:, places]) - crowd
    most, place = person.max(axis=1), person.argmax(axis=1)
    windows = np.lib.stride_tricks.sliding_window_view(most, length)
    close = np.zeros(len(most), bool)
    for start in np.flatnonzero(np.quantile(windows, 0.25, axis=1) >= CLOSE):
        # A window may begin or end with a moment when nobody is there yet, or any more.
        there = start + np.flatnonzero(most[start : start + length] >= CLOSE)
        close[there[0] : there[-1] + 1] = True
    edges = np.flatnonzero(np.diff(np.concatenate([[0], close.astype(int), [0]])))
    found = []
    for start, end in edges.reshape(-1, 2):
        at = place[start:end]
        if (end - start) * interval < SHORTEST:
            continue
        if _change(pictures[start:end], places[at], interval) < ALIVE:
            continue
        # In order of the places, so that the seam of the panorama does not matter.
        way = places[0] + _calm(_middle(beside[start:end, places], at), interval, 5)
        # Somebody else on another side: cut there instead of panning over the empty street.
        jumps = start + 1 + np.flatnonzero(np.abs(np.diff(way)) > PERSON)
        for first, last in pairwise([start, *jumps, end]):
            if (last - first) * interval >= SHORTEST:
                directions = way[first - start : last - start] * 360 / BINS - 180
                begin, stop = float(first * interval), float(last * interval)
                hidden = (beside[first:last, places] > 0.5).sum(axis=1)
                around = float(np.median(hidden)) * 360 / BINS
                found.append(Visit(begin, stop, tuple(directions.tolist()), around))
    return found


def _middle(shares: np.ndarray, at: np.ndarray) -> np.ndarray:
    """Middle of what is hidden around a place; somebody who bends down is wider than a person."""
    bins = np.arange(shares.shape[1]) + 0.5
    middle = at + PERSON / 2
    for _ in range(3):
        weight = np.where(np.abs(bins - middle[:, None]) <= PERSON, shares**2, 0)
        middle = (weight * bins).sum(axis=1) / np.maximum(weight.sum(axis=1), 1e-6)
    return middle


def _in_width(shares: np.ndarray) -> np.ndarray:
    """Average over the width of a person, from every place on."""
    steps = np.cumsum(np.pad(shares, ((0, 0), (1, 0))), axis=1)
    return (steps[:, PERSON:] - steps[:, :-PERSON]) / PERSON
