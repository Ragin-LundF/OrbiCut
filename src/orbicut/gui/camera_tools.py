"""Steering the camera in the picture: turning it, setting keyframes and following a group."""

import math
from dataclasses import replace

import cv2
from PySide6.QtCore import QObject, Qt, QTimer

from orbicut.analysis.motion import HEIGHT, WIDTH
from orbicut.analysis.tracking import follow
from orbicut.camera.shots import in_opening, in_transition, shot, yaw_of
from orbicut.gui.analysis_job import planned
from orbicut.gui.widgets import TRACKED
from orbicut.i18n import tr
from orbicut.project.editing import add_key, film_time, insert
from orbicut.project.model import (
    CAMERA,
    FOLLOWED,
    LEAST_ZOOM,
    MOST_ZOOM,
    Clip,
    Keyframe,
    angle_delta,
)

FOCUS_SECONDS = 12
# Turn to a new focus this near instead of cutting to it, within this time.
FOCUS_TURN_DEGREES, FOCUS_TURN_SECONDS = 60, 1.5
ZOOM_PAUSE = 700  # milliseconds without the wheel after which zooming is a new undo step


class CameraTools(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.look = None  # direction chosen with the mouse, not yet a keyframe
        self.target = None  # where in the picture a group was clicked, while it is followed
        self.measured = self.lost = 0
        self.zooming = QTimer(self)  # runs while the wheel keeps turning
        self.zooming.setSingleShot(True)
        self.zooming.setInterval(ZOOM_PAUSE)
        self.zoomed = None  # the clips and the row changed by it

    def zoom(self, factor):
        """Change the zoom of the clip in the picture, like the slider in its settings."""
        window = self.window
        if window.jobs.busy or window.viewer.frame is None or not planned(window.project):
            return
        window.viewer.select_here()
        row = window.clip_list.row
        if row < 0:
            return
        clip = window.project.clips[row]
        # Not rounded to the steps of the slider: a trackpad sends very small ones.
        value = round(min(MOST_ZOOM, max(LEAST_ZOOM, clip.zoom * factor)), 4)
        if value == clip.zoom:
            return
        # Any other edit in between has made a new undo step.
        edit = clip, len(window.history.done)
        goes_on = self.zooming.isActive() and edit == self.zoomed
        window.editing.change("zoom", value, goes_on)
        window.status.after_edit(goes_on)
        self.zoomed = clip, len(window.history.done)
        self.zooming.start()
        window.panel.show_clip(clip)
        text = window.locale().toString(value, "f", 1)
        window.status.setText(tr("Clip {number} · zoom {zoom} ×", number=row + 1, zoom=text))

    def drag(self, x, y):
        """Turn the camera as if the scene itself were pulled along with the mouse."""
        if self.window.jobs.busy or self.window.viewer.frame is None:
            return
        rules, clip, _ = self.current_shot()
        if clip.view == "planet" or (not self.look and self.moving(rules, clip)):
            self.window.status.setText(
                tr("The camera cannot be turned in a tiny planet or a transition")
            )
            return
        if self.window.player.playing():
            self.window.player.pause()
        camera = shot(self.looking(clip), rules, self.window.viewer.time)
        # The picture is 2 * scale wide at distance 1; near the poles a turn moves it less.
        yaw = math.degrees(2 * camera.scale * x) / max(0.3, math.cos(math.radians(camera.pitch)))
        pitch = math.degrees(2 * camera.scale * y * 9 / 16)
        self.look = (camera.yaw - yaw, max(-85.0, min(85.0, camera.pitch + pitch)))
        self.window.status.setText(tr("Camera turned · press K to keep it as a keyframe"))
        self.window.viewer.show_view()

    def looking(self, clip):
        """The clip as shown: with the direction that was chosen with the mouse, if any."""
        if not self.look:
            return clip
        return replace(clip, keyframes=[Keyframe(clip.start, *self.look)], transition="cut")

    def film_time(self, clip):
        """Where the picture lies in the film; endless where no opening effect belongs."""
        if self.look or not clip.enabled:
            return math.inf
        return film_time(self.window.project.clips, self.window.viewer.time)

    def moving(self, rules, clip):
        """Whether an effect moves the camera at the moment."""
        time = self.window.viewer.time
        return in_opening(rules, self.film_time(clip)) or in_transition(clip, time)

    def set_key(self):
        if self.window.jobs.busy or self.window.viewer.frame is None:
            return
        rules, clip, _ = self.current_shot()
        if clip.view == "planet" or (not self.look and self.moving(rules, clip)):
            self.window.status.setText(
                tr("No keyframe is possible in a tiny planet or a transition")
            )
            return
        if not clip.enabled:
            self.window.status.setText(tr("This part is removed · no keyframe is possible"))
            return
        time = self.window.viewer.time
        camera = shot(self.looking(clip), rules, time)
        self.window.history.remember()
        try:
            clip = add_key(self.window.project.clips, time, camera.yaw, camera.pitch, rules.pitch)
        except ValueError as exc:
            self.window.status.setText(str(exc))
            return
        clip.label = CAMERA
        self.look = None
        self.window.show_clips()
        self.window.viewer.select_here()
        self.window.viewer.show_view()
        count = sum(key.user for key in clip.keyframes)
        text = tr("Keyframe set at {time}", time=self.window.viewer.film_clock(time))
        if count > 1:
            text += " · " + tr("one move through {count} keyframes", count=count)
        self.window.status.setText(text)

    def pick(self, active):
        """While active, the next click in the picture chooses the group to follow."""
        self.window.preview.picking = active
        shape = Qt.CursorShape.CrossCursor if active else Qt.CursorShape.OpenHandCursor
        self.window.preview.setCursor(shape)
        if self.window.project:
            self.window.viewer.show_view()

    def follow(self, x, y):
        """Follow what was clicked in the picture from this moment on."""
        if self.window.jobs.busy or self.window.viewer.frame is None:
            return
        rules, clip, _ = self.current_shot()
        time = self.window.viewer.time
        if self.moving(rules, clip):
            self.window.status.setText(tr("Please click the group after the transition"))
            return
        yaw, before = yaw_of(shot(self.looking(clip), rules, time), x, y), clip
        self.look = None
        clips = self.window.project.clips
        end = min(time + FOCUS_SECONDS, self.window.project.duration)
        # Leave no tiny rest of a clip behind, but respect the wishes that follow.
        last = self.clip_at(end)
        if last and last.end - end < rules.min_clip_seconds:
            end = last.end
        end = min([end, *(c.start for c in clips if c.pinned and c.start > time)])
        if end - time < 0.5:
            self.window.status.setText(tr("There is not enough room here to follow a group"))
            return
        source, fps, size = (
            self.window.project.source,
            self.window.project.fps,
            self.window.player.size,
        )
        self.target, self.measured, self.lost = (x, y), 0, 0

        def done(keys):
            self.target = None
            offset = angle_delta(before.yaw_at(time), yaw)
            turn = before.view == "normal" and abs(offset) < FOCUS_TURN_DEGREES
            if turn:
                for key in keys:
                    share = min(1, (key.time - time) / FOCUS_TURN_SECONDS)
                    key.yaw += offset * (1 - share * share * (3 - 2 * share))
            self.window.history.remember()
            zoom = before.zoom if turn else self.window.project.rules.usual_zoom
            insert(clips, Clip(time, end, FOLLOWED, keys, zoom=zoom, pinned=True))
            self.window.show_clips()
            self.window.viewer.select_here()
            self.window.viewer.show_view()
            text = tr(
                "The camera follows the group until {time}", time=self.window.viewer.film_clock(end)
            )
            if self.lost > self.measured / 4:
                text += " · " + tr("it was often hidden, please check")
            self.window.status.setText(text)
            self.window.jobs.play_after = True  # show the result right away

        self.window.jobs.run(
            tr("Following"),
            lambda progress, cancel: follow(
                source,
                fps,
                size,
                time,
                end,
                yaw,
                progress,
                cancel,
                self.window.jobs.worker.picture.emit,
            ),
            done,
        )
        self.window.viewer.show_view()

    def clip_at(self, time):
        return next((c for c in self.window.project.clips if c.start <= time < c.end), None)

    def current_shot(self):
        """Rules and clip on screen, and the clip that the export shows before it."""
        time = self.window.viewer.time
        clip = self.clip_at(time) or Clip(time, time + 1, "")
        earlier = (
            c for c in reversed(self.window.project.clips) if c.enabled and c.start < clip.start
        )
        fields = self.window.panel.fields
        rules = replace(
            self.window.project.rules,
            fov=fields["fov"].value(),
            pitch=fields["pitch"].value(),
            opening=self.window.panel.opening.currentData(),
        )
        previous = next(earlier, None)
        if previous is None:
            clip = replace(clip, transition="cut")  # the opening takes its place
        return rules, clip, previous

    def show_tracking(self, time, view, points):
        """Let the user watch how a group is being followed."""
        if self.window.jobs.worker.cancel.is_set():
            return
        self.measured += 1
        self.lost += not len(points)
        ratio = self.window.preview.devicePixelRatioF()
        width = round(
            min(self.window.preview.width(), self.window.preview.height() * 16 / 9) * ratio
        )
        view = cv2.resize(view, (width, round(width * 9 / 16)))
        note = tr("Learning the path of the group") if len(points) else tr("The group is hidden")
        points = points / (WIDTH, HEIGHT)
        self.window.preview.show_picture(
            view, f"{note} · {self.window.viewer.film_clock(time)}", TRACKED, points
        )
        self.window.viewer.show_position(time)

    def end_tracking(self):
        """Return from the followed group to the current frame, if one was being followed."""
        if self.measured or self.target:
            self.target, self.measured = None, 0
            self.window.viewer.show_position(self.window.player.position / 1000)
            self.window.viewer.show_view()

    def notes(self, clip):
        """What to paint over the picture: a text and the frame around a group."""
        if self.target:
            return tr("Looking for the group …"), self.target
        if self.window.preview.picking:
            return tr("Click the group that the camera should follow"), None
        if not clip.enabled:
            return tr("Removed · not in the film"), None
        if clip.label != FOLLOWED or self.look:
            return None, None
        time = self.window.viewer.time
        left = f"{max(0, clip.end - time):.0f}"
        note = tr("The camera follows the group · {seconds} s left", seconds=left)
        return note, TRACKED if time - clip.start >= FOCUS_TURN_SECONDS else None
