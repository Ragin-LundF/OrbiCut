import json

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QSettings

from orbicut.gui import recent
from orbicut.gui.recent import KEY, RecentProjects

PICTURE = np.full((90, 160, 3), (0, 0, 200), np.uint8)


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "config" / "settings.ini"), QSettings.Format.IniFormat)


def project(folder, name):
    path = folder / f"{name}.orbicut.json"
    path.write_text("{}")
    return path


def names(entries):
    return [entry.name for entry in entries]


def test_newest_first_without_duplicates_and_kept_in_the_file(settings, tmp_path, monkeypatch):
    now = iter((100.0, 200.0, 300.0))
    monkeypatch.setattr(recent.time, "time", lambda: next(now))
    projects = RecentProjects(settings)
    first, second = project(tmp_path, "Parade, 1"), project(tmp_path, "Ümzug")
    projects.remember(first, 10)
    projects.remember(second, 20)
    (tmp_path / "link.json").symlink_to(first)
    projects.remember(tmp_path / "link.json", 30)  # the same file by another name
    settings.sync()
    again = RecentProjects(QSettings(settings.fileName(), QSettings.Format.IniFormat)).shown()
    assert [(e.name, e.seconds, e.opened) for e in again] == [
        ("link", 30, 300),
        ("Ümzug", 20, 200),
    ]


def test_at_most_eight_and_the_picture_of_the_oldest_goes(settings, tmp_path):
    projects = RecentProjects(settings)
    paths = [project(tmp_path, str(n)) for n in range(9)]
    for path in paths:
        projects.remember(path, 1, PICTURE)
    assert names(projects.shown()) == list("87654321")
    assert not projects.thumbnail(str(paths[0])).exists()
    assert projects.thumbnail(str(paths[1])).exists()


def test_a_missing_file_is_skipped_but_comes_back_with_its_drive(settings, tmp_path):
    drive = tmp_path / "drive"
    drive.mkdir()
    projects = RecentProjects(settings)
    projects.remember(project(drive, "away"), 1, PICTURE)
    drive.rename(tmp_path / "unplugged")
    assert projects.shown() == []
    projects.remember(project(tmp_path, "here"), 1)
    assert names(projects.shown()) == ["here"]
    (tmp_path / "unplugged").rename(drive)
    here, away = projects.shown()
    assert (here.name, away.name) == ("here", "away")
    assert projects.thumbnail(away.path).exists()


def test_the_picture_is_small_and_stays_until_there_is_a_new_one(settings, tmp_path):
    projects = RecentProjects(settings)
    path = project(tmp_path, "a")
    projects.remember(path, 1, PICTURE)
    projects.remember(path, 1)
    stored = cv2.imread(str(projects.thumbnail(str(path))))
    assert stored.shape == (126, 224, 3)
    assert stored[60, 100, 2] > 150 > stored[60, 100, 0]


def test_a_picture_that_cannot_be_written_does_not_lose_the_project(settings, tmp_path):
    projects = RecentProjects(settings)
    path = project(tmp_path, "a")
    projects.thumbnail(str(path)).parent.parent.mkdir(exist_ok=True)
    projects.thumbnail(str(path)).parent.write_text("a file where the folder should be")
    projects.remember(path, 1, PICTURE)
    assert names(projects.shown()) == ["a"]


@pytest.mark.parametrize("stored", ["no JSON", "{}", "[" * 100_000, "7", ["a", "b"], None])
def test_unusable_settings_are_an_empty_list(settings, stored):
    settings.setValue(KEY, stored)
    assert RecentProjects(settings).shown() == []


def test_only_unusable_entries_are_left_out(settings, tmp_path):
    good = {"path": str(project(tmp_path, "good")), "seconds": 5, "opened": 1}
    bad = [
        3,
        {"path": good["path"]},
        good | {"path": "good.orbicut.json"},
        good | {"path": 5},
        good | {"seconds": "5"},
        good | {"seconds": -1},
        good | {"seconds": float("nan")},
        good | {"seconds": 10**400},
        good | {"opened": 1e300},
        good | {"more": 1},
        good | {"path": good["path"] + "\0"},
    ]
    settings.setValue(KEY, json.dumps([*bad, good]))
    assert names(RecentProjects(settings).shown()) == ["good"]


def test_without_settings_nothing_is_kept(tmp_path):
    projects = RecentProjects()
    projects.remember(project(tmp_path, "a"), 1, PICTURE)
    assert projects.shown() == []
