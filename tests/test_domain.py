import json
import math
from dataclasses import replace
from itertools import pairwise

import numpy as np
import pytest

from orbicut.analysis.motion import BINS, Motion
from orbicut.analysis.people import group_angles, mean_angle
from orbicut.analysis.planner import plan
from orbicut.project.editing import (
    add_key,
    film_duration,
    film_end,
    film_start,
    film_time,
    insert,
    jump,
    move_edge,
    next_chapter,
    previous_chapter,
    source_time,
    split,
)
from orbicut.project.model import (
    REVIEW,
    UNPLANNED,
    Clip,
    Keyframe,
    Project,
    Rules,
    angle_delta,
    needs_check,
)
from orbicut.project.storage import load_project, save_project


@pytest.mark.parametrize(
    "rules",
    [
        Rules(sample_seconds=0),
        Rules(min_clip_seconds=9),
        Rules(fov=180),
        Rules(max_pan_speed=0),
        Rules(group_gap_degrees=0),
        Rules(pitch=90),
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
    save_project(project, path)
    assert load_project(path) == project
    data = json.loads(path.read_text())
    data["schema_version"] = 999
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="project version"):
        load_project(path)


@pytest.mark.parametrize(
    "clips",
    [
        [Clip(1, 0, "bad")],
        [Clip(0, 20, "bad")],
        [Clip(0, 3, "a"), Clip(2, 4, "b")],
        [Clip(0, 4, "bad", [Keyframe(3, 0), Keyframe(2, 1)])],
        [Clip(0, 4, "bad", [Keyframe(0, float("inf"))])],
        [Clip(0, 4, "bad", view="fisheye")],
        [Clip(0, 4, "bad", transition="wipe")],
        [Clip(0, 4, "bad", zoom=0)],
    ],
)
def test_invalid_timeline(clips):
    with pytest.raises(ValueError):
        Project("video", 10, 25, Rules(), clips).validate()


def still(duration):
    count = math.ceil(duration)
    return Motion(1.0, np.zeros(count), np.zeros((count, BINS)))


@pytest.mark.parametrize("duration", [0.1, 1, 9, 16, 17, 100])
def test_plan_covers_source_with_bounded_segments(duration):
    rules = Rules()
    clips = plan(still(duration), duration, rules)
    assert clips[0].start == 0
    assert clips[-1].end == pytest.approx(duration)
    assert all(0 < c.end - c.start <= rules.max_clip_seconds for c in clips)
    assert all(a.end == b.start for a, b in pairwise(clips))
    assert all(c.label == REVIEW for c in clips)
    Project("video", duration, 25, rules, clips).validate()


def test_project_cannot_replace_source(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"original")
    project = Project(str(source), 1, 12, Rules(), [])
    with pytest.raises(ValueError, match="source video"):
        save_project(project, source)
    assert source.read_bytes() == b"original"


def test_non_object_project_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("[]")
    with pytest.raises(ValueError, match="JSON object"):
        load_project(path)


def test_inserted_clip_replaces_its_range_and_keeps_the_camera_around_it():
    clips = [
        Clip(0, 4, "a", [Keyframe(0, 0), Keyframe(4, 40)], transition="fade"),
        Clip(4, 6, "b"),
        Clip(6, 10, "c", [Keyframe(6, 0), Keyframe(10, 40)], transition="whip"),
    ]
    insert(clips, Clip(3, 7, "new", pinned=True))
    assert [(c.label, c.start, c.end) for c in clips] == [("a", 0, 3), ("new", 3, 7), ("c", 7, 10)]
    assert clips[0].yaw_at(3) == 30 and clips[2].yaw_at(7) == 10
    assert (clips[0].transition, clips[2].transition) == ("fade", "cut")
    Project("x.mp4", 10, 25, Rules(), clips).validate()


def test_split_reuses_a_boundary_close_by():
    clips = [Clip(0, 4, "a"), Clip(4, 8, "b")]
    assert split(clips, 4.01) == 4 and len(clips) == 2
    assert split(clips, 5) == 5 and [c.start for c in clips] == [0, 4, 5]


def film():
    return [
        Clip(n * 8, n * 8 + 8, "auto", [Keyframe(n * 8, 0), Keyframe(n * 8 + 8, 0)])
        for n in range(8)
    ]


def test_first_manual_keyframe_turns_the_automatic_camera_in_time():
    clips = film()
    clip = add_key(clips, 13, 40, 5, -12)
    assert len(clips) == 8 and clip is clips[1] and clip.pinned
    # 40 degrees at 20 degrees/s: the automatic camera ends two seconds earlier.
    assert (clip.yaw_at(8), clip.pitch_at(8)) == (0, -12)
    assert (clip.yaw_at(13), clip.pitch_at(13)) == (40, 5)
    assert (clip.yaw_at(16), clip.pitch_at(16)) == (40, 5)
    # Too close to the start of the clip to turn there: it shows the new view at once.
    assert add_key(film(), 25, 90, 0, -12).yaw_at(24) == 90


def test_keyframes_nearby_link_to_one_smooth_move_without_overshoot():
    clips = film()
    add_key(clips, 2, 170, 0, -12)
    add_key(clips, 12, -170, 0, -12)
    clip = add_key(clips, 20, -100, 10, -12)
    assert (clip.start, clip.end, len(clips)) == (0, 24, 6)
    # Across the seam: 170, 190, 260.
    path = [clip.yaw_at(2 + n / 10) % 360 for n in range(181)]
    assert path[0] == 170 and path[-1] == 260 and abs(path[100] - 190) < 1e-6
    steps = [b - a for a, b in zip(path, path[1:], strict=False)]
    assert min(steps) >= -1e-9
    # No jerk at the middle keyframe.
    assert abs(steps[100] - steps[99]) < 0.1 and steps[99] > 0.1
    Project("x.mp4", 64, 24, Rules(), clips).validate()


def test_reviewed_stays_with_the_footage_that_was_reviewed():
    clips = film()
    clips[0].reviewed = clips[1].reviewed = True
    split(clips, 4)
    assert [c.reviewed for c in clips[:4]] == [True, True, True, False]
    # A camera move over reviewed clips is reviewed, but not one that takes in another clip.
    add_key(clips, 9, 50, 0, -12)
    assert add_key(clips, 15, 80, 0, -12).reviewed
    joined = add_key(clips, 20, 90, 0, -12)
    assert (joined.start, joined.end, joined.reviewed) == (8, 24, False)


def test_only_undecided_clips_of_the_film_need_a_check():
    clip = Clip(0, 8, REVIEW)
    assert needs_check(clip) and not needs_check(replace(clip, label="auto"))
    for change in ({"enabled": False}, {"pinned": True}, {"reviewed": True}):
        assert not needs_check(replace(clip, **change))


def test_keyframes_do_not_link_over_long_gaps_or_removed_parts():
    clips = film()
    add_key(clips, 2, 50, 0, -12)
    assert add_key(clips, 41, 80, 0, -12).start == 40
    clips = film()
    add_key(clips, 2, 50, 0, -12)
    clips[1].enabled = False
    assert add_key(clips, 18, 80, 0, -12).start == 16


def test_keyframe_before_the_analysis_does_not_claim_the_whole_film():
    clips = [Clip(0, 5000, UNPLANNED, [Keyframe(0, 0)])]
    clip = add_key(clips, 1000, 50, 0, -12)
    assert (clip.start, clip.end) == (970, 1030) and len(clips) == 3


def test_keyframe_pitch_survives_saving_and_is_validated(tmp_path):
    clips = film()
    add_key(clips, 13, 40, 5, -12)
    save_project(Project("x.mp4", 64, 24, Rules(), clips), tmp_path / "p.json")
    assert load_project(tmp_path / "p.json").clips == clips
    for pitch in (None, 95, "0"):
        clips[1].keyframes[-1].pitch = pitch
        with pytest.raises(ValueError, match="tilt"):
            Project("x.mp4", 64, 24, Rules(), clips).validate()


def test_film_time_leaves_out_removed_parts_and_gaps():
    clips = [Clip(1, 3, "a"), Clip(3, 6, "b", enabled=False), Clip(6, 8, "c"), Clip(9, 10, "d")]
    assert film_duration(clips) == 5
    assert [film_time(clips, t) for t in (0, 1, 2, 3, 5, 6, 7, 8.5, 9.5)] == [
        *(0, 0, 1, 2, 2, 2, 3, 4, 4.5)
    ]
    assert [source_time(clips, t) for t in (0, 1, 2, 3, 4, 5)] == [1, 2, 6, 7, 9, 10]
    assert source_time([Clip(0, 1, "a", enabled=False)], 0) is None


def spans(clips):
    return [(c.label, round(c.start, 3), round(c.end, 3), c.enabled) for c in clips]


@pytest.mark.parametrize(
    ("index", "at_end", "time", "expected"),
    [
        # a and b share a cut: it rolls, but neither clip disappears.
        (0, True, 3, [("a", 0, 3, 1), ("b", 3, 4, 1), ("x", 4, 6, 0), ("y", 6, 8, 0), "c"]),
        (0, True, 9, [("a", 0, 3.9, 1), ("b", 3.9, 4, 1), ("x", 4, 6, 0), ("y", 6, 8, 0), "c"]),
        (1, False, -5, [("a", 0, 0.1, 1), ("b", 0.1, 4, 1), ("x", 4, 6, 0), ("y", 6, 8, 0), "c"]),
        # Beside removed parts the clip shrinks, grows, and swallows them up to the next clip.
        (1, True, 3, [("a", 0, 2, 1), ("b", 2, 3, 1), ("x", 3, 6, 0), ("y", 6, 8, 0), "c"]),
        (1, True, 7, [("a", 0, 2, 1), ("b", 2, 7, 1), ("y", 7, 8, 0), "c"]),
        (1, True, 7.93, [("a", 0, 2, 1), ("b", 2, 7.9, 1), ("y", 7.9, 8, 0), "c"]),
        (1, True, 99, [("a", 0, 2, 1), ("b", 2, 8, 1), "c"]),
        (4, False, 0, [("a", 0, 2, 1), ("b", 2, 4, 1), ("c", 4, 10, 1)]),
        # At the ends of the film the cut-off part is kept as a removed clip.
        (
            0,
            False,
            1,
            [("a", 0, 1, 0), ("a", 1, 2, 1), ("b", 2, 4, 1), ("x", 4, 6, 0), ("y", 6, 8, 0), "c"],
        ),
        (
            4,
            True,
            1,
            [
                ("a", 0, 2, 1),
                ("b", 2, 4, 1),
                ("x", 4, 6, 0),
                ("y", 6, 8, 0),
                ("c", 8, 8.1, 1),
                ("c", 8.1, 10, 0),
            ],
        ),
    ],
)
def test_moving_an_edge_keeps_all_footage(index, at_end, time, expected):
    clips = [
        Clip(0, 2, "a", [Keyframe(0, 0), Keyframe(2, 20)]),
        Clip(2, 4, "b", [Keyframe(2, 50), Keyframe(4, 70)], transition="fade"),
        Clip(4, 6, "x", enabled=False, pinned=True),
        Clip(6, 8, "y", enabled=False, pinned=True),
        Clip(8, 10, "c", [Keyframe(8, 0), Keyframe(10, 20)], transition="whip"),
    ]
    label = clips[index].label
    row = move_edge(clips, index, at_end, time, 10)
    assert spans(clips) == [("c", 8, 10, True) if e == "c" else e for e in expected]
    assert clips[row].label == label and clips[row].enabled
    Project("x.mp4", 10, 10, Rules(), clips).validate()
    kept = {c.label: c.transition for c in clips if c.enabled}
    assert kept == {"a": "cut", "b": "fade", "c": "whip"}


def test_moving_an_edge_does_not_change_the_camera_inside_the_clip():
    clips = [Clip(0, 4, "a", [Keyframe(0, 0), Keyframe(4, 40)], enabled=True)]
    row = move_edge(clips, 0, False, 1, 10)
    assert row == 1 and [clips[row].yaw_at(t) for t in (1, 2, 4)] == [10, 20, 40]
    # Only the removed part is a wish; the clip itself may still be planned.
    assert [c.pinned for c in clips] == [True, False]
    move_edge(clips, row, False, 0, 10)
    assert spans(clips) == [("a", 0, 4, True)]
    assert clips[0].yaw_at(0.5) == 10  # the first view is held


def test_moving_an_edge_stops_at_a_gap_and_ignores_no_change():
    clips = [Clip(0, 1, "a"), Clip(2, 3, "b")]
    before = list(clips)
    assert move_edge(clips, 1, False, 1.5, 10) == 1
    assert move_edge(clips, 0, True, 2.5, 10) == 0
    assert clips == before


def test_a_moved_cut_is_kept_by_a_new_analysis_unless_nothing_was_planned():
    clips = [Clip(0, 2, "a"), Clip(2, 4, "b")]
    move_edge(clips, 0, True, 3, 10)
    assert [c.pinned for c in clips] == [True, False]
    clips = [Clip(0, 2, UNPLANNED), Clip(2, 4, UNPLANNED)]
    move_edge(clips, 0, True, 3, 10)
    assert not any(c.pinned for c in clips)


def film_with_removed_parts():
    """Removed at both ends and between b and c; the film is 60 s long."""
    return [
        Clip(0, 10, "x", enabled=False),
        Clip(10, 30, "a"),
        Clip(30, 50, "b"),
        Clip(50, 80, "y", enabled=False),
        Clip(80, 90, "z", enabled=False),
        Clip(90, 110, "c"),
        Clip(110, 120, "w", enabled=False),
    ]


def test_film_start_and_end_skip_removed_clips():
    clips = film_with_removed_parts()
    assert film_start(clips) == 10
    assert film_end(clips, 25) == pytest.approx(110 - 1 / 25)


@pytest.mark.parametrize(
    "time, seconds, expected",
    [
        (15, 30, 45),
        (35, 30, 105),  # over the removed clips
        (105, -30, 35),
        (20, 30, 90),  # exactly where two clips meet: the one that begins there
        (60, 30, 109.96),  # from inside a removed part it counts from where its neighbours meet
        (60, -30, 20),
        (95, 30, 109.96),
        (15, -30, 10),
        (5, -30, 10),
        (115, 30, 109.96),
    ],
)
def test_jump_counts_film_time_and_stops_at_the_ends(time, seconds, expected):
    assert jump(film_with_removed_parts(), time, seconds, 25) == pytest.approx(expected)


def test_jump_never_ends_in_a_removed_clip_because_of_rounding():
    for first in range(1, 200):
        start = first / 30
        cuts = [start + n * 0.1 for n in range(5)]
        clips = [Clip(a, b, "on") for a, b in pairwise(cuts)]
        clips += [Clip(cuts[-1], cuts[-1] + 5, "off", enabled=False)]
        clips += [Clip(cuts[-1] + 5, cuts[-1] + 9, "on")]
        assert jump(clips, start, 0.4, 30) == pytest.approx(cuts[-1] + 5)


@pytest.mark.parametrize(
    "time, previous, following",
    [
        (5, 10, 10),  # in the removed beginning
        (10.5, 10, 30),
        (25, 10, 30),
        (30, 10, 90),
        (31, 10, 90),  # not more than a second into the clip
        (31.1, 30, 90),
        (60, 30, 90),  # in a removed part
        (89.999, 30, None),  # the start of a clip, rounded down to milliseconds
        (90.5, 30, None),
        (100, 90, None),
        (115, 90, None),
    ],
)
def test_chapters_are_the_clips_of_the_film(time, previous, following):
    clips = film_with_removed_parts()
    assert previous_chapter(clips, time) == previous
    assert next_chapter(clips, time) == following


def test_chapters_shorter_than_a_second_are_not_skipped():
    clips = [Clip(0, 0.5, "a"), Clip(0.5, 0.9, "b"), Clip(0.9, 5, "c")]
    assert previous_chapter(clips, 1) == 0.5
    assert previous_chapter(clips, 0.6) == 0


def test_there_is_nowhere_to_go_when_every_clip_is_removed():
    for clips in ([], [Clip(0, 5, "x", enabled=False)]):
        assert film_start(clips) is None and film_end(clips, 25) is None
        assert jump(clips, 2, 30, 25) is None and jump(clips, 2, -30, 25) is None
        assert previous_chapter(clips, 2) is None and next_chapter(clips, 2) is None
