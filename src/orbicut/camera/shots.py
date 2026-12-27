"""Virtual camera shared by preview and export: shots, tiny planets and transitions."""

import math
from dataclasses import dataclass

import cv2
import numpy as np

from orbicut.camera.projection import project_view, viewing_angle
from orbicut.project.model import Clip, Rules, angle_delta

# Seconds a transition takes at the start of a clip, at most half of that clip.
TRANSITION_SECONDS = {"cut": 0.0, "fade": 0.8, "whip": 0.6, "planet": 2.5}
PLANET_SCALE = 4.2
WIDE_SCALE = 2.1  # an overview at zoom 1, bent like a planet but not looking straight down
PLANET_SPIN = 6.0  # degrees per second


@dataclass(frozen=True)
class Camera:
    yaw: float
    pitch: float
    scale: float  # half image width on the projection plane; larger shows more
    lens: float = 0.0  # 0 is a normal lens, 1 the stereographic lens of a tiny planet


def shot(clip: Clip, rules: Rules, time: float) -> Camera:
    yaw = clip.yaw_at(time)
    if clip.view == "planet":
        return Camera(yaw + PLANET_SPIN * (time - clip.start), -90, PLANET_SCALE, 1)
    pitch = clip.pitch_at(time)
    pitch = rules.pitch if pitch is None else pitch
    if clip.view == "wide":
        return Camera(yaw, pitch, WIDE_SCALE / clip.zoom, 1)
    return Camera(yaw, pitch, math.tan(math.radians(rules.fov / 2)) / clip.zoom)


def yaw_of(camera: Camera, x: float, y: float) -> float:
    """Direction shown at a position in a 16:9 picture, both from 0 to 1."""
    return camera.yaw + viewing_angle(camera.pitch, camera.scale, camera.lens, x, y)


def in_transition(clip: Clip, time: float) -> bool:
    seconds = min(TRANSITION_SECONDS[clip.transition], (clip.end - clip.start) / 2)
    return 0 <= time - clip.start < seconds


def in_opening(rules: Rules, film_time: float) -> bool:
    return film_time < TRANSITION_SECONDS[rules.opening]


def blend(a: Camera, b: Camera, share: float) -> Camera:
    share = share * share * (3 - 2 * share)
    return Camera(
        a.yaw + angle_delta(b.yaw, a.yaw) * share,
        a.pitch + (b.pitch - a.pitch) * share,
        a.scale * (b.scale / a.scale) ** share,
        a.lens + (b.lens - a.lens) * share,
    )


def through_planet(a: Camera | None, b: Camera, share: float) -> Camera:
    """Fly from one shot to the next by way of a planet, unless either already is one."""
    planet = Camera(b.yaw, -90, PLANET_SCALE, 1)
    if a is None:
        return blend(planet, b, share)
    if a.lens or b.lens:
        return blend(a, b, share)
    return blend(a, planet, 2 * share) if share < 0.5 else blend(planet, b, 2 * share - 1)


def render(
    frame: np.ndarray,
    rules: Rules,
    clip: Clip,
    previous: Clip | None,
    time: float,
    width: int,
    height: int,
    frame_seconds: float = 1 / 25,
    film_time: float = math.inf,
) -> np.ndarray:
    """Picture at a source time; ``previous`` is the clip shown before this one, if any.

    Transitions show both cameras in the same source frame, so they never change timing.
    ``film_time`` counts from the start of the film and brings in its opening effect, which may
    last longer than the first clip. Leave it out for a picture on its own.
    """

    def view(camera: Camera) -> np.ndarray:
        return project_view(
            frame, camera.yaw, camera.pitch, camera.scale, camera.lens, width, height
        )

    target = shot(clip, rules, time)
    if in_opening(rules, film_time):
        share = film_time / TRANSITION_SECONDS[rules.opening]
        if rules.opening == "planet":
            return view(through_planet(None, target, share))
        return cv2.convertScaleAbs(view(target), alpha=share)
    seconds = min(TRANSITION_SECONDS[clip.transition], (clip.end - clip.start) / 2)
    if not in_transition(clip, time):
        return view(target)
    share = (time - clip.start) / seconds
    origin = shot(previous, rules, time) if previous else None
    if clip.transition == "planet":
        return view(through_planet(origin, target, share))
    if clip.transition == "fade":
        before = view(origin) if origin else np.zeros((height, width, 3), np.uint8)
        return cv2.addWeighted(before, 1 - share, view(target), share, 0)
    if origin is None:
        return view(target)
    camera = blend(origin, target, share)
    following = blend(origin, target, min(1, share + frame_seconds / seconds))
    turned = math.radians(abs(angle_delta(following.yaw, camera.yaw)))
    # Half a frame of exposure, like a real camera that is swung around.
    blur = max(1, round(turned * width / (2 * camera.scale) / 2))
    return cv2.blur(view(camera), (blur, 1))
