"""Serializable edit decisions; all times refer to source seconds."""

import json
import math
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Self


def angle_delta(target: float, current: float) -> float:
    return (target - current + 180) % 360 - 180


@dataclass
class Rules:
    sample_seconds: float = 1.0
    min_clip_seconds: float = 2.0
    max_clip_seconds: float = 8.0
    group_gap_degrees: float = 25.0
    smoothing: float = 0.35
    fov: float = 90.0

    def validate(self) -> None:
        if not all(math.isfinite(v) for v in asdict(self).values()):
            raise ValueError("Regeln müssen endliche Zahlen enthalten")
        if not 0.1 <= self.sample_seconds <= 10:
            raise ValueError("Analyseintervall muss zwischen 0.1 und 10 Sekunden liegen")
        if not 0 < self.min_clip_seconds <= self.max_clip_seconds:
            raise ValueError("Es gilt: 0 < minimale <= maximale Schnittlänge")
        if not 0 < self.smoothing <= 1 or not 1 <= self.group_gap_degrees <= 180:
            raise ValueError("Ungültige Glättung oder Gruppendistanz")
        if not 20 <= self.fov <= 140:
            raise ValueError("Sichtfeld muss zwischen 20 und 140 Grad liegen")


@dataclass
class Keyframe:
    time: float
    yaw: float


@dataclass
class Clip:
    start: float
    end: float
    label: str
    keyframes: list[Keyframe] = field(default_factory=list)
    enabled: bool = True

    def yaw_at(self, time: float) -> float:
        if not self.keyframes:
            return 0.0
        if time <= self.keyframes[0].time:
            return self.keyframes[0].yaw
        for a, b in pairwise(self.keyframes):
            if time <= b.time:
                fraction = (time - a.time) / (b.time - a.time)
                return a.yaw + angle_delta(b.yaw, a.yaw) * fraction
        return self.keyframes[-1].yaw


@dataclass
class Project:
    source: str
    duration: float
    fps: float
    rules: Rules
    clips: list[Clip]
    schema_version: int = 1

    def validate(self) -> None:
        self.rules.validate()
        if not isinstance(self.source, str) or not self.source:
            raise ValueError("Quellpfad fehlt")
        if self.schema_version != 1:
            raise ValueError("Unbekannte Projektversion")
        if not all(math.isfinite(v) and v > 0 for v in (self.duration, self.fps)):
            raise ValueError("Ungültige Videometadaten")
        previous_end = 0.0
        for clip in self.clips:
            if not (
                math.isfinite(clip.start)
                and math.isfinite(clip.end)
                and previous_end <= clip.start < clip.end <= self.duration + 1e-6
            ):
                raise ValueError("Clips müssen sortiert, überlappungsfrei und im Video liegen")
            previous_end = clip.end
            previous_time = -1.0
            for key in clip.keyframes:
                if not (
                    math.isfinite(key.time)
                    and math.isfinite(key.yaw)
                    and clip.start <= key.time <= clip.end
                    and key.time > previous_time
                ):
                    raise ValueError("Ungültige Kamerakeyframes")
                previous_time = key.time

    def save(self, path: str | Path) -> None:
        self.validate()
        target = Path(path)
        if target.resolve() == Path(self.source).resolve():
            raise ValueError("Projekt darf Quellvideo nicht überschreiben")
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        temporary.replace(target)

    @classmethod
    def load(cls, path: str | Path) -> Self:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Projekt muss ein JSON-Objekt sein")
        if data.get("schema_version") != 1:
            raise ValueError("Unbekannte Projektversion")
        data["rules"] = Rules(**data["rules"])
        data["clips"] = [
            Clip(**{**c, "keyframes": [Keyframe(**k) for k in c["keyframes"]]})
            for c in data["clips"]
        ]
        project = cls(**data)
        project.validate()
        return project
