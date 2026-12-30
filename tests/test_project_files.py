import json
import os
import shutil

import pytest

from orbicut.cli import main
from orbicut.demo import create_demo
from orbicut.media.source import check_source
from orbicut.project.model import (
    CAMERA,
    FOLLOWED,
    REVIEW,
    SUGGESTED,
    UNPLANNED,
    Clip,
    Keyframe,
    Project,
    Rules,
)
from orbicut.project.storage import LEGACY_LABELS, load_project, save_project


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "parade"
    (folder / "media").mkdir(parents=True)
    create_demo(folder / "media" / "source.mp4", seconds=2, fps=6)
    return folder


def build(source):
    clips = [
        Clip(0, 1, "a", [Keyframe(0, 170), Keyframe(0.5, 190)]),
        Clip(1, 2, "b", [Keyframe(1, 5)], enabled=False),
    ]
    return Project(str(source), 2, 6, Rules(fov=70), clips)


def test_schema_1_file_loads_and_is_upgraded_with_backup(folder):
    path = folder / "alt.orbicut.json"
    legacy = {
        "source": str(folder / "media" / "source.mp4"),
        "duration": 2,
        "fps": 6,
        "rules": {"fov": 70, "smoothing": 0.35},
        "clips": [
            {
                "start": 0,
                "end": 2,
                "label": "a",
                "keyframes": [{"time": 0, "yaw": 5}],
                "enabled": False,
            }
        ],
        "schema_version": 1,
    }
    path.write_text(json.dumps(legacy))
    project = load_project(path)
    assert project.clips == [Clip(0, 2, "a", [Keyframe(0, 5)], enabled=False)]
    # The former camera looked at the horizon; the upgrade must not tilt finished edits.
    assert project.rules == Rules(fov=70, pitch=0, opening="cut")
    save_project(project, path)
    assert json.loads(path.read_text())["schema_version"] == 2
    assert json.loads((folder / "alt.orbicut.json.bak").read_text()) == legacy
    assert load_project(path) == project


def test_moved_and_copied_folders_use_their_own_media(folder, tmp_path):
    project = build(folder / "media" / "source.mp4")
    save_project(project, folder / "p.orbicut.json")
    copy = tmp_path / "copy"
    shutil.copytree(folder, copy)
    loaded = load_project(copy / "p.orbicut.json")
    assert os.path.samefile(loaded.source, copy / "media" / "source.mp4")
    assert loaded.clips == project.clips
    # The project file alone may move: the absolute reference still works.
    moved = tmp_path / "p.orbicut.json"
    (folder / "p.orbicut.json").rename(moved)
    assert os.path.samefile(load_project(moved).source, project.source)


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d.pop("clips"), "clips"),
        (lambda d: d.pop("fps"), 'Project: field "fps" is missing'),
        (lambda d: d.update(duration="2"), '"duration"'),
        (lambda d: d.update(source=None), '"source"'),
        (lambda d: d.update(source_relative=5), "source_relative"),
        (lambda d: d.update(rules=None), "Rules"),
        (lambda d: d["rules"].update(zoom=1), "zoom"),
        (lambda d: d["clips"][1].update(enabled="false"), 'Clip 2: field "enabled"'),
        (lambda d: d["clips"][1].update(reviewed=1), 'Clip 2: field "reviewed"'),
        (lambda d: d["clips"][0].pop("keyframes"), 'Clip 1: field "keyframes"'),
        (lambda d: d["clips"][0]["keyframes"][0].pop("yaw"), 'Clip 1, keyframe: field "yaw"'),
        (lambda d: d.update(schema_version=3), "project version: 3"),
    ],
)
def test_invalid_fields_are_named(folder, change, message):
    path = folder / "p.json"
    save_project(build(folder / "media" / "source.mp4"), path)
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=message):
        load_project(path)


def test_reviewed_clips_are_saved_and_older_files_have_none(folder):
    path = folder / "p.json"
    project = build(folder / "media" / "source.mp4")
    project.clips[1].reviewed = True
    save_project(project, path)
    assert load_project(path) == project
    data = json.loads(path.read_text())
    for clip in data["clips"]:
        del clip["reviewed"]
    path.write_text(json.dumps(data))
    project.clips[1].reviewed = False
    assert load_project(path) == project


def test_german_labels_of_older_files_become_english(folder):
    path = folder / "p.json"
    project = build(folder / "media" / "source.mp4")
    names = [*LEGACY_LABELS, "My club"]
    project.clips = [Clip(n / 4, (n + 1) / 4, name) for n, name in enumerate(names)]
    save_project(project, path)
    labels = [clip.label for clip in load_project(path).clips]
    assert labels == [SUGGESTED, REVIEW, FOLLOWED, CAMERA, UNPLANNED, "My club"]


def test_truncated_file_is_reported_as_damaged(folder):
    path = folder / "p.json"
    path.write_text('{"source": "x"')
    with pytest.raises(ValueError, match="damaged"):
        load_project(path)


def test_failed_save_keeps_previous_file(folder, monkeypatch):
    path = folder / "p.json"
    project = build(folder / "media" / "source.mp4")
    save_project(project, path)
    before = path.read_bytes()
    project.clips[0].enabled = False

    def full_disk(*args):
        raise OSError("disk full")

    monkeypatch.setattr("orbicut.project.storage.shutil.copy2", full_disk)
    with pytest.raises(OSError, match="disk full"):
        save_project(project, path)
    assert path.read_bytes() == before
    assert sorted(p.name for p in folder.iterdir()) == ["media", "p.json"]


def test_source_is_protected_under_another_spelling(folder):
    source = folder / "media" / "source.mp4"
    alias = folder / "media" / "alias.mp4"
    os.link(source, alias)
    before = source.read_bytes()
    with pytest.raises(ValueError, match="source video"):
        save_project(build(source), alias)
    assert alias.read_bytes() == before


def test_other_video_is_rejected(folder, capsys):
    other = folder / "other.mp4"
    create_demo(other, seconds=3, fps=6)
    project = build(other)
    with pytest.raises(ValueError, match="does not match"):
        check_source(project)
    save_project(project, folder / "p.json")
    with pytest.raises(SystemExit) as exit_info:
        main(["export", str(folder / "p.json"), str(folder / "cut.mp4")])
    assert exit_info.value.code == 1
    assert "does not match" in capsys.readouterr().err
    assert not (folder / "cut.mp4").exists()


@pytest.mark.parametrize(
    ("transitions", "enabled", "opening"),
    [
        (("planet", "whip"), (True, True), "planet"),
        (("planet", "whip"), (False, True), "planet"),  # lost by removing the beginning
        (("cut", "fade"), (False, True), "fade"),
        (("fade", "whip"), (False, True), "cut"),
        (("planet", "cut"), (False, False), "planet"),
    ],
)
def test_older_files_keep_how_their_film_begins(folder, transitions, enabled, opening):
    project = build(folder / "media" / "source.mp4")
    for clip, transition, shown in zip(project.clips, transitions, enabled, strict=True):
        clip.transition, clip.enabled = transition, shown
    path = folder / "p.json"
    save_project(project, path)
    data = json.loads(path.read_text())
    for name in (
        "opening",
        "prefer_front",
        "skip_empty",
        "show_visitors",
        "max_zoom",
        "usual_zoom",
    ):
        del data["rules"][name]
    path.write_text(json.dumps(data))
    rules = load_project(path).rules
    assert (rules.opening, rules.prefer_front, rules.skip_empty) == (opening, True, True)
    assert rules.show_visitors is False and rules.max_zoom == 1.4 and rules.usual_zoom == 1


@pytest.mark.parametrize(
    "change",
    [
        {"opening": "whip"},
        {"prefer_front": 1},
        {"skip_empty": 0},
        {"show_visitors": 1},
        {"max_zoom": 0.9},
        {"max_zoom": 2.1},
        {"usual_zoom": 0.55},
        {"usual_zoom": 1.1},
    ],
)
def test_invalid_opening_and_analysis_choices_are_rejected(change):
    with pytest.raises(ValueError, match="opening|true or false|maximum zoom|usual zoom"):
        Rules(**change).validate()
