"""Project files: JSON with schema migration, atomic saving and one backup."""

import json
import os
import shutil
from dataclasses import MISSING, asdict, fields
from pathlib import Path

from orbicut.i18n import tr
from orbicut.project.model import (
    CAMERA,
    FOLLOWED,
    REVIEW,
    SCHEMA_VERSION,
    SUGGESTED,
    UNPLANNED,
    Clip,
    Keyframe,
    Project,
    Rules,
)


def save_project(project: Project, path: str | Path) -> None:
    """Replace atomically; the previous file is kept once as ``<name>.bak``."""
    project.validate()
    target = Path(path)
    temporary = target.with_name(target.name + ".tmp")
    backup = target.with_name(target.name + ".bak")
    if any(_same_file(p, Path(project.source)) for p in (target, temporary, backup)):
        raise ValueError(tr("The project must not overwrite the source video"))
    data = asdict(project) | {"source_relative": _relative_source(project.source, target)}
    try:
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        if target.exists():
            shutil.copy2(target, backup)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


def load_project(path: str | Path) -> Project:
    """Load schema 1 or 2; a source found relative to the project file takes precedence."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(
            tr("The project file is damaged (not valid JSON): {error}", error=exc)
        ) from exc
    if not isinstance(data, dict):
        raise ValueError(tr("The project must be a JSON object"))
    version = data.get("schema_version")
    if version not in (1, SCHEMA_VERSION):
        raise ValueError(tr("Unknown project version: {version}", version=version))
    # Schema 1 only lacks source_relative.
    relative = data.pop("source_relative", None) if version == SCHEMA_VERSION else None
    if not isinstance(relative, str | None):
        raise ValueError(
            tr(
                '{where}: field "{name}" has an invalid value',
                where=tr("Project"),
                name="source_relative",
            )
        )
    data["schema_version"] = SCHEMA_VERSION
    rules = data.get("rules")
    if isinstance(rules, dict):
        # Files from before the calm camera: drop its predecessor, keep their level horizon.
        rules = {"pitch": 0.0} | {k: v for k, v in rules.items() if k != "smoothing"}
    data["rules"] = build_from_json(Rules, rules, tr("Rules"))
    if not isinstance(data.get("clips"), list):
        raise ValueError(
            tr(
                '{where}: field "{name}" is missing or not a list',
                where=tr("Project"),
                name="clips",
            )
        )
    data["clips"] = [
        _build_clip(clip, tr("Clip {number}", number=number))
        for number, clip in enumerate(data["clips"], 1)
    ]
    project = build_from_json(Project, data, tr("Project"))
    if "opening" not in rules:
        project.rules.opening = _former_opening(project.clips)
    project.validate()
    if relative:
        candidate = Path(path).resolve().parent / relative
        if candidate.is_file():
            project.source = str(candidate.resolve())
    return project


def _former_opening(clips: list[Clip]) -> str:
    """Files from before the opening effect kept it in the first clip, even if that is removed."""
    first = next((clip for clip in clips if clip.enabled), None)
    begins = {clip.transition for clip in (first, *clips[:1]) if clip}
    return (
        "planet"
        if "planet" in begins
        else "fade"
        if first and first.transition == "fade"
        else "cut"
    )


def _same_file(a: Path, b: Path) -> bool:
    # samefile also catches spellings that differ only in case or Unicode normalization.
    return a.resolve() == b.resolve() or (a.exists() and b.exists() and a.samefile(b))


def _relative_source(source: str, project_file: Path) -> str | None:
    try:
        relative = os.path.relpath(Path(source).resolve(), project_file.resolve().parent)
    except ValueError:  # Windows: no relative path between drives.
        return None
    return Path(relative).as_posix()


# Labels in files saved before they became English.
LEGACY_LABELS = {
    "Gruppenvorschlag": SUGGESTED,
    "Manuell prüfen": REVIEW,
    "Dein Fokus": FOLLOWED,
    "Deine Kamera": CAMERA,
    "Noch nicht analysiert": UNPLANNED,
}


def _build_clip(data: object, where: str) -> Clip:
    if isinstance(data, dict) and isinstance(data.get("keyframes"), list):
        keys = [
            build_from_json(Keyframe, key, tr("{where}, keyframe", where=where))
            for key in data["keyframes"]
        ]
        clip = build_from_json(Clip, data | {"keyframes": keys}, where)
        clip.label = LEGACY_LABELS.get(clip.label, clip.label)
        return clip
    raise ValueError(
        tr('{where}: field "{name}" is missing or not a list', where=where, name="keyframes")
    )


def build_from_json[T](kind: type[T], data: object, where: str) -> T:
    """Construct a dataclass from JSON, naming the offending field on any mismatch."""
    if not isinstance(data, dict):
        raise ValueError(tr("{where}: expected a JSON object", where=where))
    known = {f.name: f for f in fields(kind)}
    if unknown := data.keys() - known.keys():
        raise ValueError(
            tr("{where}: unknown fields: {names}", where=where, names=", ".join(sorted(unknown)))
        )
    for name, spec in known.items():
        if name not in data:
            if spec.default is MISSING and spec.default_factory is MISSING:
                raise ValueError(tr('{where}: field "{name}" is missing', where=where, name=name))
        elif spec.type in (float, str, bool):
            # JSON integers are valid floats, but bool is an int subclass and is not.
            accepted = {float: (int, float), str: (str,), bool: (bool,)}[spec.type]
            if type(data[name]) not in accepted:
                raise ValueError(
                    tr('{where}: field "{name}" has an invalid value', where=where, name=name)
                )
    return kind(**data)
