"""Changes to the clips: removing parts, trimming and the settings of a clip."""

from dataclasses import replace

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QKeySequence, QShortcut

from orbicut.i18n import tr
from orbicut.project.editing import between, move_edge, split
from orbicut.project.model import Keyframe


class ClipEditing(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        escape = QKeySequence(Qt.Key.Key_Escape)
        self.escape = QShortcut(escape, window, lambda: self.set_mark(None))
        self.escape.setEnabled(False)

    def set_mark(self, time):
        """Remember where the part to remove begins; None forgets it."""
        self.window.timeline.mark = time
        self.window.timeline.update()
        self.escape.setEnabled(time is not None)
        # Two shortcuts for one key would block each other: first the cut, then full screen.
        self.window.full_screen.escape.setEnabled(
            time is None and bool(self.window.full_screen.covered)
        )
        self.window.rail.remove.setChecked(time is not None)
        self.window.update_controls()

    def mark_removal(self):
        """First press starts the part to remove, the second one ends it; order is free."""
        window = self.window
        # Not the time of the picture: after a jump it arrives a moment later.
        time = window.player.position / 1000
        if window.timeline.mark is None:
            self.set_mark(time)  # the badge in the picture tells how to go on
            window.status.hide()  # its undo would now cancel the cut
            return
        start, end = sorted((window.timeline.mark, time))
        self.set_mark(None)
        if end - start < 1 / window.project.fps:
            window.status.setText(
                tr("Nothing removed · beginning and end are at the same position")
            )
            return
        self.remove_part(start, end)
        clip = window.camera.clip_at(time)
        if clip and not clip.enabled:
            window.viewer.show_frame()  # continue where the two ends meet
        window.viewer.select_here()

    def remove_part(self, start, end):
        clock, clips = self.window.viewer.film_clock, self.window.project.clips
        text = tr("Removed: {start} to {end}", start=clock(start), end=clock(end))
        self.window.history.remember()
        start, end = split(clips, start), split(clips, end)
        for clip in between(clips, start, end):
            clip.enabled, clip.pinned, clip.reviewed = False, True, True
        self.window.show_clips()
        self.window.status.setText(text)

    def trim_here(self, at_end):
        """Let the selected clip begin or end with the picture at the current position."""
        window, fps = self.window, self.window.project.fps
        row, time = window.clip_list.row, window.player.position / 1000
        if at_end:
            time += 1 / fps
        clips = list(window.project.clips)
        if not clips[row].enabled:
            window.status.setText(tr("This clip is removed · restore it first"))
            return
        clip = clips[move_edge(clips, row, at_end, time, fps)]
        # Unlike a drag this may come from far away; never move the edge only part of the way.
        if abs((clip.end if at_end else clip.start) - time) > 1 / fps:
            window.status.setText(tr("The selected clip cannot reach this position"))
            return
        self.trim(row, at_end, time)

    def trim(self, row, at_end, time):
        window = self.window
        if window.jobs.busy:
            return
        fps, clips = window.project.fps, list(window.project.clips)
        row = move_edge(clips, row, at_end, time, fps)
        if clips == window.project.clips:
            return
        window.history.remember()
        window.project.clips = clips
        window.show_clips()
        window.clip_list.select(row)
        clip = clips[row]
        window.viewer.peek(clip.end - 1 / fps if at_end else clip.start)
        start, end = window.viewer.film_clock(clip.start), window.viewer.film_clock(clip.end)
        window.status.setText(tr("Clip trimmed: {start} to {end}", start=start, end=end))

    def toggle(self, row, enabled):
        self.window.history.remember()
        clip = self.window.project.clips[row]
        clip.enabled, clip.pinned, clip.reviewed = enabled, True, True
        self.window.show_length()
        self.window.update_controls()
        self.window.viewer.show_view()

    def remove_or_restore(self):
        """Take the selected clip out of the film, or back in, and go on to the next one."""
        window, row = self.window, self.window.clip_list.row
        enabled = not window.project.clips[row].enabled
        self.toggle(row, enabled)
        window.clip_list.go_on()
        restored, removed = tr("Clip {number} restored"), tr("Clip {number} removed")
        window.status.setText((restored if enabled else removed).format(number=row + 1))

    def keep_and_next(self):
        """The selected clip is fine as it is; go on to the next one."""
        window = self.window
        clip = window.project.clips[window.clip_list.row]
        if not clip.reviewed:
            window.history.remember()
            clip.reviewed = True
            window.clip_list.refresh()
        window.clip_list.go_on()

    def change(self, name, value, continued=False):
        """Change a setting of the selected clip; a drag that goes on stays one undo step."""
        window, row = self.window, self.window.clip_list.row
        if not window.project or row < 0:
            return
        if continued:
            window.dirty = True
        else:
            window.history.remember()
        clip = window.project.clips[row]
        clip.pinned = True
        if name == "yaw":
            window.camera.look = None  # or the direction of the mouse would hide the new one
            # Turn the whole shot: its keyframes also compensate the panorama's own rotation.
            keys = clip.keyframes or [Keyframe(clip.start, 0.0)]
            change = value - keys[0].yaw
            clip.keyframes = [replace(key, yaw=key.yaw + change) for key in keys]
        else:
            setattr(clip, name, value)
        window.timeline.update()
        window.clip_list.refresh()
        window.viewer.show_view()
