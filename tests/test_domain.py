import json
import math
from itertools import pairwise

import pytest

from faschingcut.domain import Clip, Keyframe, Project, Rules, angle_delta
from faschingcut.pipeline import plan
from faschingcut.vision import group_angles, mean_angle


@pytest.mark.parametrize(
    "rules",
    [
        Rules(sample_seconds=0),
        Rules(min_clip_seconds=9),
        Rules(fov=180),
        Rules(smoothing=0),
        Rules(group_gap_degrees=0),
        Rules(fov=math.nan),
    ],
)
def test_invalid_rules(rules):
    with pytest.raises(ValueError):
        rules.validate()


def test_seam_grouping_and_interpolation():
    groups = group_angles([179, -179, 0], 5)
    assert sorted(map(len, groups)) == [1, 2]
    assert abs(abs(mean_angle([179, -179])) - 180) < 1e-6
    clip = Clip(0, 2, "seam", [Keyframe(0, 179), Keyframe(2, -179)])
    assert abs(angle_delta(clip.yaw_at(1), 180)) < 1e-6
    assert clip.yaw_at(-1) == 179


def test_roundtrip_and_disabled_clip(tmp_path):
    project = Project(
        "/tmp/test.mp4", 9, 12, Rules(), [Clip(0, 9, "test", [Keyframe(0, 0)], False)]
    )
    path = tmp_path / "project.json"
    project.save(path)
    assert Project.load(path) == project
    data = json.loads(path.read_text())
    data["schema_version"] = 999
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Projektversion"):
        Project.load(path)


@pytest.mark.parametrize(
    "clips",
    [
        [Clip(1, 0, "bad")],
        [Clip(0, 20, "bad")],
        [Clip(0, 3, "a"), Clip(2, 4, "b")],
        [Clip(0, 4, "bad", [Keyframe(3, 0), Keyframe(2, 1)])],
        [Clip(0, 4, "bad", [Keyframe(0, float("inf"))])],
    ],
)
def test_invalid_timeline(clips):
    with pytest.raises(ValueError):
        Project("video", 10, 25, Rules(), clips).validate()


@pytest.mark.parametrize("duration", [0.1, 1, 9, 16, 17, 100])
def test_plan_covers_source_with_bounded_segments(duration):
    rules = Rules()
    clips = plan([(0, 0, False)], duration, rules)
    assert clips[0].start == 0
    assert clips[-1].end == pytest.approx(duration)
    assert all(0 < c.end - c.start <= rules.max_clip_seconds for c in clips)
    assert all(a.end == b.start for a, b in pairwise(clips))
    assert all(c.label == "Manuell prüfen" for c in clips)
    Project("video", duration, 25, rules, clips).validate()


def test_project_cannot_replace_source(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"original")
    project = Project(str(source), 1, 12, Rules(), [])
    with pytest.raises(ValueError, match="Quellvideo"):
        project.save(source)
    assert source.read_bytes() == b"original"


def test_non_object_project_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("[]")
    with pytest.raises(ValueError, match="JSON-Objekt"):
        Project.load(path)
