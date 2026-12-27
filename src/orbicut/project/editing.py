"""Changes to a list of clips; independent of the user interface."""

import math
from dataclasses import replace

from orbicut.i18n import tr
from orbicut.project.model import UNPLANNED, Clip, Keyframe, angle_delta


def split(clips: list[Clip], time: float, tolerance: float = 0.05) -> float:
    """Divide the clip at ``time`` in place; return the boundary, reusing one close by."""
    for index, clip in enumerate(clips):
        for edge in (clip.start, clip.end):
            if abs(edge - time) < tolerance:
                return edge
        if clip.start < time < clip.end:
            left = [key for key in clip.keyframes if key.time < time]
            right = [key for key in clip.keyframes if key.time > time]
            if clip.keyframes:
                edge = Keyframe(time, clip.yaw_at(time), clip.pitch_at(time))
                left, right = [*left, edge], [replace(edge), *right]
            clips[index : index + 1] = [
                replace(clip, end=time, keyframes=left),
                replace(clip, start=time, keyframes=right, transition="cut"),
            ]
            break
    return time


def between(clips: list[Clip], start: float, end: float) -> list[Clip]:
    return [clip for clip in clips if start <= (clip.start + clip.end) / 2 < end]


def insert(clips: list[Clip], new: Clip) -> None:
    """Put a clip in place of whatever lies in its time range."""
    split(clips, new.start, 0)
    split(clips, new.end, 0)
    covered = between(clips, new.start, new.end)
    clips[:] = sorted([c for c in clips if c not in covered] + [new], key=lambda c: c.start)


def resize(clip: Clip, start: float, end: float) -> Clip:
    """The clip with a new range: its camera is cut off there, or holds its first or last view."""
    parts = [clip]
    split(parts, start, 0)
    split(parts, end, 0)
    part = between(parts, start, end)[0]
    return replace(part, start=start, end=end, transition=clip.transition)


def move_edge(clips: list[Clip], index: int, at_end: bool, time: float, fps: float) -> int:
    """Move the start or end of a clip in the film in place; return the new index of the clip.

    No footage is lost: what the clip gives up goes to the clip beside it or becomes a removed
    part. It grows over removed parts, or into the next clip as long as that keeps a frame.
    """
    clip, frame = clips[index], 1 / fps
    # Times multiplied by ``sign`` grow outwards, so both edges follow the same rules.
    sign = 1 if at_end else -1
    outside = clips[index + 1 :] if at_end else clips[:index][::-1]

    def inner(c):
        return sign * (c.start if at_end else c.end)

    def outer(c):
        return sign * (c.end if at_end else c.start)

    edge = limit = outer(clip)
    beside = None
    for other in outside:
        if abs(inner(other) - limit) > 1e-6 or (beside and other.enabled):
            break
        beside = beside or other
        if other.enabled:
            limit = max(edge, outer(other) - frame)
            break
        limit = outer(other)
    shared = beside is not None and beside.enabled
    new = sign * math.floor(time * fps + 0.5) / fps
    new = min(max(new, inner(clip) + frame), limit)
    if not shared and limit - new < frame - 1e-6:
        new = limit  # leave no removed rest that is shorter than a frame
    if abs(new - edge) < 1e-6:
        return index

    def until(c, end):
        """A clip that reaches from the new edge outwards to ``end``."""
        return resize(c, *sorted((sign * new, sign * end)))

    rest = [c for c in outside if outer(c) > new]
    if beside is None:
        rest.insert(0, replace(until(clip, edge), enabled=False, pinned=True))
    elif rest and (rest[0] is beside or inner(rest[0]) < new):
        rest[0] = until(rest[0], outer(rest[0]))
    moved = resize(clip, *sorted((sign * new, sign * inner(clip))))
    # Beside a removed part that part is the wish; a new analysis may still plan this clip.
    if shared and clip.label != UNPLANNED:
        moved.pinned = True
    if at_end:
        clips[index:] = [moved, *rest]
        return index
    clips[: index + 1] = [*rest[::-1], moved]
    return len(rest)


def film_time(clips: list[Clip], time: float) -> float:
    """Where a source time lies in the film; a removed part lies where its neighbours meet."""
    return sum(min(c.end, time) - c.start for c in clips if c.enabled and c.start < time)


def source_time(clips: list[Clip], time: float) -> float | None:
    """The opposite: what the film shows at a time; None if every clip is removed."""
    end = None
    for clip in clips:
        if clip.enabled:
            end = clip.end
            if time < clip.end - clip.start:
                return clip.start + max(0, time)
            time -= clip.end - clip.start
    return end


def film_duration(clips: list[Clip]) -> float:
    return sum(clip.end - clip.start for clip in clips if clip.enabled)


# Jumps in the film: they take and return source times, never one in a removed clip. The result
# is None if every clip is removed.

# Deeper in a clip than this, the previous chapter is the beginning of the clip itself.
CHAPTER_SECONDS = 1.0
# The player counts whole milliseconds, so the start of a clip may be read a little too early.
ROUNDING = 0.002


def film_start(clips: list[Clip]) -> float | None:
    return source_time(clips, 0)


def film_end(clips: list[Clip], fps: float) -> float | None:
    """The last frame of the film."""
    return jump(clips, 0, math.inf, fps)


def jump(clips: list[Clip], time: float, seconds: float, fps: float) -> float | None:
    """Move by ``seconds`` of the film, at most to its first or last frame."""
    target = min(film_time(clips, time) + seconds, film_duration(clips) - 1 / fps)
    # A sum a trace too small would end behind a clip, where a removed one may begin.
    return source_time(clips, max(0, target) + 1e-9)


def previous_chapter(clips: list[Clip], time: float) -> float | None:
    """The start of this clip or, close to it, of the clip before; at first the film start."""
    starts = [
        clip.start
        for clip in clips
        if clip.enabled and (clip.end <= time + ROUNDING or clip.start < time - CHAPTER_SECONDS)
    ]
    return starts[-1] if starts else film_start(clips)


def next_chapter(clips: list[Clip], time: float) -> float | None:
    """The start of the next clip in the film; None in the last one, there is nothing to go to."""
    return next((c.start for c in clips if c.enabled and c.start > time + ROUNDING), None)


# Keyframes set by hand within this time belong to one camera move.
LINK_SECONDS = 30


# How fast the automatic camera turns towards the first keyframe set by hand.
TURN_SECONDS, TURN_SPEED = 1.5, 20


def add_key(clips: list[Clip], time: float, yaw: float, pitch: float, default: float) -> Clip:
    """Let the camera look at ``yaw`` and ``pitch`` at a time and plan the way there.

    It links to the previous keyframe set by hand if that is close. Otherwise the clip keeps its
    camera until there is just enough time to turn, or shows the new view from its start.
    ``default`` is the pitch of clips without their own. Raises ValueError outside of clips.
    """
    # A clip of a film that is not analyzed yet would otherwise fix the camera for all of it.
    for edge in (time - LINK_SECONDS, time + LINK_SECONDS):
        if any(
            c.start < edge < c.end
            and c.start <= time < c.end
            and not any(key.user for key in c.keyframes)
            for c in clips
        ):
            split(clips, edge)
    index = next((n for n, c in enumerate(clips) if c.start <= time < c.end), None)
    if index is None:
        raise ValueError(tr("There is no clip at this position"))
    clip, first = clips[index], index
    if not clip.pinned:
        # Go back over automatic clips to a camera move that this keyframe continues.
        while first and not clips[first].pinned and clips[first - 1].enabled:
            first -= 1
            if any(k.user and k.time >= time - LINK_SECONDS for k in clips[first].keyframes):
                break
        else:
            first = index
    base = clips[first]
    keys = base.keyframes or [Keyframe(base.start, 0.0)]
    keys = [replace(k, pitch=default if k.pitch is None else k.pitch) for k in keys]
    offset = max(
        abs(angle_delta(yaw, base.yaw_at(time))),
        abs(pitch - (default if base.pitch_at(time) is None else base.pitch_at(time))),
    )
    turn = time - max(TURN_SECONDS, offset / TURN_SPEED)
    keys = [k for k in keys if (k.user and abs(k.time - time) > 0.02) or k.time <= turn]
    keys = sorted([*keys, Keyframe(time, yaw, pitch, True)], key=lambda k: k.time)
    # Joined clips are reviewed only if all of them were.
    reviewed = all(c.reviewed for c in clips[first : index + 1])
    result = replace(base, end=clip.end, keyframes=keys, pinned=True, reviewed=reviewed)
    clips[first : index + 1] = [result]
    return result
