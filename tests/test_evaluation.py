import json

import pytest

from orbicut.analysis.evaluation import (
    AnnotatedGroup,
    Annotation,
    GroupPoint,
    evaluate,
    evaluate_camera,
    match_count,
)
from orbicut.cli import main
from orbicut.demo import create_demo
from orbicut.project.model import Clip, Keyframe, Project, Rules
from orbicut.project.storage import save_project


def track(name, *points):
    return AnnotatedGroup(name, "music", [GroupPoint(*p) for p in points])


def annotation(*groups, end=2):
    return Annotation("source.mp4", "tuning", 0, end, list(groups))


def test_group_interpolates_across_seam_and_is_absent_outside():
    group = track("g1", (1, 170, 10), (2, -170, 20))
    yaw, half_width = group.at(1.5)
    assert abs(yaw) == pytest.approx(180)
    assert half_width == 15
    assert group.at(0.9) is None and group.at(2.1) is None


@pytest.mark.parametrize(
    "proposed, truth, expected",
    [
        ([179], [(-179, 5)], 1),
        ([20], [(0, 10)], 0),
        ([0, 1], [(0, 10)], 1),
        ([5], [(0, 10), (8, 10)], 1),
        ([], [(0, 10)], 0),
    ],
)
def test_matching_is_one_to_one_on_the_circle(proposed, truth, expected):
    assert match_count(proposed, truth) == expected


def test_camera_ignores_disabled_clips_and_time_without_groups():
    clips = [
        Clip(0, 1, "in view", [Keyframe(0, 0)]),
        Clip(1, 2, "looks away", [Keyframe(1, 180)]),
        Clip(2, 3, "disabled", [Keyframe(2, 180)], enabled=False),
        Clip(3, 4, "no group", [Keyframe(3, 180)]),
    ]
    project = Project("source.mp4", 4, 10, Rules(fov=90), clips)
    truth = annotation(track("g1", (0, 40, 5), (2.95, 40, 5)), end=4)
    assert evaluate_camera(truth, project) == {"relevant_samples": 20, "any_group_visible": 0.5}


def test_evaluate_counts_false_positives_and_misses(tmp_path):
    source = tmp_path / "source.mp4"
    create_demo(source, seconds=2, fps=6)

    class TwoClusters:
        def detect(self, frame):
            return [0, 5, 120]

    project = Project(str(source), 2, 6, Rules(), [Clip(0, 2, "a", [Keyframe(0, 0)])])
    # Two frames: one of two clusters matches g1; g2 is never proposed.
    truth = annotation(track("g1", (0, 0, 10), (2, 0, 10)), track("g2", (0, -90, 10), (2, -90, 10)))
    groups = evaluate(project, truth, TwoClusters())["groups"]
    assert (groups["matched"], groups["proposed"], groups["expected"]) == (2, 4, 4)
    assert groups["precision"] == groups["recall"] == groups["f1"] == 0.5
    truth.source = "other.mp4"
    with pytest.raises(ValueError, match="different source video"):
        evaluate(project, truth, TwoClusters())


VALID = {
    "annotation_version": 1,
    "source": "source.mp4",
    "split": "tuning",
    "start": 0,
    "end": 2,
    "groups": [
        {
            "id": "g1",
            "kind": "music",
            "points": [
                {"time": 0, "yaw": 0, "half_width": 9},
                {"time": 2, "yaw": 9, "half_width": 9},
            ],
        }
    ],
}


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d.update(annotation_version=2), "annotation version"),
        (lambda d: d.update(split="test"), "split"),
        (lambda d: d.update(end=1), "outside"),
        (lambda d: d["groups"].append(d["groups"][0]), "unique"),
        (lambda d: d["groups"][0].update(kind="band"), "kind"),
        (lambda d: d["groups"][0]["points"].pop(), "two"),
        (lambda d: d["groups"][0]["points"][0].pop("yaw"), "yaw"),
    ],
)
def test_invalid_annotation_is_rejected(tmp_path, change, message):
    data = json.loads(json.dumps(VALID))
    change(data)
    path = tmp_path / "a.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=message):
        Annotation.load(path)


def test_cli_evaluate_prints_report(tmp_path, capsys):
    source = tmp_path / "source.mp4"
    create_demo(source, seconds=2, fps=6)
    save_project(
        Project(str(source), 2, 6, Rules(), [Clip(0, 2, "a", [Keyframe(0, 0)])]), tmp_path / "p"
    )
    (tmp_path / "a.json").write_text(json.dumps(VALID))
    main(["evaluate", str(tmp_path / "p"), str(tmp_path / "a.json")])
    report = json.loads(capsys.readouterr().out)
    assert report["detector"] == "PeopleDetector"
    assert report["groups"]["expected"] == 2
    assert report["camera"]["any_group_visible"] == 1
