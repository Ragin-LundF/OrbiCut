"""Edit decisions: rules, keyframes, clips and projects. All times refer to source seconds."""

import math
from dataclasses import asdict, dataclass, field

from orbicut.i18n import tr

SCHEMA_VERSION = 2


VIEWS = ("normal", "wide", "planet")


TRANSITIONS = ("cut", "fade", "whip", "planet")


OPENINGS = ("planet", "fade", "cut")


# Clip labels are stored in project files as they are; only the display is translated.
SUGGESTED = "Suggested group"
REVIEW = "Check manually"
VISITOR = "Close to the camera"
FOLLOWED = "Following a group"
CAMERA = "Your camera"
UNPLANNED = "Not analyzed yet"
LEAST_ZOOM, MOST_ZOOM = 0.5, 4


def angle_delta(target: float, current: float) -> float:
    return (target - current + 180) % 360 - 180


@dataclass
class Rules:
    sample_seconds: float = 1.0
    min_clip_seconds: float = 2.0
    max_clip_seconds: float = 8.0
    group_gap_degrees: float = 25.0
    max_pan_speed: float = 6.0
    fov: float = 75.0
    pitch: float = -12.0
    max_shot_seconds: float = 24.0
    planet_every_seconds: float = 300.0
    prefer_front: bool = True  # show groups that arrive rather than those that leave
    skip_empty: bool = True  # a new analysis removes stretches in which nothing happens
    show_visitors: bool = False  # look at people who come right up to the camera and stay
    max_zoom: float = 1.4  # of close-ups that a new analysis chooses; 1 means none
    usual_zoom: float = 1.0  # of the other normal shots in a new analysis; smaller shows more
    opening: str = "planet"  # how the film begins, whichever clip comes first

    def validate(self) -> None:
        values = asdict(self)
        if values.pop("opening") not in OPENINGS:
            raise ValueError(tr("Unknown opening"))
        switches = ("prefer_front", "skip_empty", "show_visitors")
        if {type(values.pop(name)) for name in switches} != {bool}:
            raise ValueError(tr("{names} must be true or false", names=", ".join(switches)))
        if not all(math.isfinite(v) for v in values.values()):
            raise ValueError(tr("Rules must contain finite numbers"))
        if not 0.1 <= self.sample_seconds <= 10:
            raise ValueError(tr("The analysis interval must be between 0.1 and 10 seconds"))
        if not 0 < self.min_clip_seconds <= self.max_clip_seconds:
            raise ValueError(tr("Clip lengths must satisfy 0 < minimum <= maximum"))
        if not 0 < self.max_pan_speed <= 60 or not 1 <= self.group_gap_degrees <= 180:
            raise ValueError(tr("Invalid pan speed or invalid group distance"))
        if not 20 <= self.fov <= 140:
            raise ValueError(tr("The field of view must be between 20 and 140 degrees"))
        if self.max_shot_seconds <= 0 or self.planet_every_seconds < 0:
            raise ValueError(tr("Invalid interval for cuts or tiny planets"))
        if not 1 <= self.max_zoom <= 2:
            raise ValueError(tr("The maximum zoom must be between 1 and 2"))
        if not 0.6 <= self.usual_zoom <= 1:
            raise ValueError(tr("The usual zoom must be between 0.6 and 1"))
        if not -60 <= self.pitch <= 60:
            raise ValueError(tr("The tilt must be between -60 and 60 degrees"))


@dataclass
class Keyframe:
    time: float
    yaw: float
    pitch: float | None = None  # None follows the rules; within a clip all or none are set
    user: bool = False  # set by hand; the camera then moves smoothly through all keyframes


@dataclass
class Clip:
    start: float
    end: float
    label: str
    keyframes: list[Keyframe] = field(default_factory=list)
    enabled: bool = True
    zoom: float = 1.0
    view: str = "normal"
    transition: str = "cut"  # leads into this clip
    pinned: bool = False  # the user's own decision; a new analysis keeps it
    reviewed: bool = False  # the user has looked at it and decided

    def yaw_at(self, time: float) -> float:
        if not self.keyframes:
            return 0.0
        return self._between_keys(time, [key.yaw for key in self.keyframes])

    def pitch_at(self, time: float) -> float | None:
        if not self.keyframes or self.keyframes[0].pitch is None:
            return None
        return self._between_keys(time, [key.pitch for key in self.keyframes])

    def _between_keys(self, time: float, angles: list[float]) -> float:
        keys = self.keyframes
        if time <= keys[0].time:
            return angles[0]
        if time >= keys[-1].time:
            return angles[-1]
        n = next(n for n, key in enumerate(keys) if time <= key.time) - 1
        seconds = keys[n + 1].time - keys[n].time
        change = angle_delta(angles[n + 1], angles[n])
        share = (time - keys[n].time) / seconds
        if not any(key.user for key in keys):
            return angles[n] + change * share

        def speed(m: int) -> float:
            # Stand still at both ends and where the direction reverses, else pass through.
            if m in (0, len(keys) - 1):
                return 0.0
            before = angle_delta(angles[m], angles[m - 1]) / (keys[m].time - keys[m - 1].time)
            after = angle_delta(angles[m + 1], angles[m]) / (keys[m + 1].time - keys[m].time)
            return 2 * before * after / (before + after) if before * after > 0 else 0.0

        # Cubic Hermite curve; the harmonic mean above keeps it from overshooting a keyframe.
        return (
            angles[n]
            + change * share * share * (3 - 2 * share)
            + seconds * speed(n) * share * (1 - share) ** 2
            - seconds * speed(n + 1) * share * share * (1 - share)
        )


def needs_check(clip: Clip) -> bool:
    """Whether the analysis was unsure about a clip of the film and nobody has decided yet."""
    return clip.enabled and clip.label == REVIEW and not clip.pinned and not clip.reviewed


@dataclass
class Project:
    source: str
    duration: float
    fps: float
    rules: Rules
    clips: list[Clip]
    schema_version: int = SCHEMA_VERSION

    def validate(self) -> None:
        self.rules.validate()
        if not isinstance(self.source, str) or not self.source:
            raise ValueError(tr("The source path is missing"))
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(tr("Unknown project version"))
        if not all(math.isfinite(v) and v > 0 for v in (self.duration, self.fps)):
            raise ValueError(tr("Invalid video metadata"))
        previous_end = 0.0
        for clip in self.clips:
            if not (
                math.isfinite(clip.start)
                and math.isfinite(clip.end)
                and previous_end <= clip.start < clip.end <= self.duration + 1e-6
            ):
                raise ValueError(
                    tr("Clips must be in order, must not overlap and must lie within the video")
                )
            previous_end = clip.end
            if clip.view not in VIEWS or clip.transition not in TRANSITIONS:
                raise ValueError(tr("Unknown view or unknown transition"))
            if not LEAST_ZOOM <= clip.zoom <= MOST_ZOOM:
                raise ValueError(tr("The zoom must be between 0.5 and 4"))
            previous_time = -1.0
            for key in clip.keyframes:
                if not (
                    math.isfinite(key.time)
                    and math.isfinite(key.yaw)
                    and clip.start <= key.time <= clip.end
                    and key.time > previous_time
                ):
                    raise ValueError(tr("Invalid camera keyframes"))
                previous_time = key.time
                if key.pitch is not None and not (
                    type(key.pitch) in (int, float) and -90 <= key.pitch <= 90
                ):
                    raise ValueError(tr("The tilt of a keyframe must be between -90 and 90"))
            if len({key.pitch is None for key in clip.keyframes}) > 1:
                raise ValueError(tr("Either all keyframes of a clip have a tilt or none"))
