"""What is on screen: the current frame, its position in the film, and moving through it."""

import math

import cv2
from PySide6.QtCore import QObject

from orbicut.camera.shots import render
from orbicut.gui.widgets import clock
from orbicut.project.editing import (
    film_duration,
    film_end,
    film_start,
    film_time,
    jump,
    next_chapter,
    previous_chapter,
    source_time,
)

# Widest picture rendered while playing; more would only cost time.
PLAYING_WIDTH = 1600


class Viewer(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.frame = None
        self.view = None  # the picture on screen, without the notes
        self.time = 0.0  # source time of the frame on screen
        self.began = 0.0  # source time at which playing was started
        window.player.ended.connect(self.finish)

    def toggle_play(self):
        if self.window.player.playing():
            self.window.player.pause()
        elif self.window.project:
            self.window.camera.look = None
            self.began = self.position()
            row = self.row_at(self.began)
            # A removed clip is only played if it was selected itself.
            if row >= 0 and self.window.project.clips[row].enabled:
                self.select(row)
            self.window.player.play()

    def stop(self):
        """End playing and return to where it began."""
        if self.window.player.playing():
            self.window.player.stop()
            self.jump_to(self.began)

    def position(self):
        """Source time wanted last; after a jump its picture arrives a moment later."""
        return self.window.player.position / 1000

    def row_at(self, time):
        """Row of the clip that a source time belongs to; -1 if there is none."""
        # Half a frame on: the export assigns frames to clips the same way.
        time += 0.5 / self.window.project.fps
        clips = enumerate(self.window.project.clips)
        return next((row for row, clip in clips if clip.start <= time < clip.end), -1)

    def select(self, row):
        if row >= 0 and row != self.window.clip_list.row:
            self.window.clip_list.select(row)

    def select_here(self):
        """Select the clip at the position, for example after an edit has made new clips."""
        self.select(self.row_at(self.position()))

    def film_clock(self, time):
        return clock(film_time(self.window.project.clips, time))

    def show_position(self, time):
        """Move all displays to a source time; they count in the time of the film."""
        self.window.timeline.set_time(time)
        clips = self.window.project.clips
        self.window.deck.show_position(film_time(clips, time), film_duration(clips))

    def show_frame(self):
        """Show what lies at the position of the slider."""
        if self.window.project:
            position = self.window.deck.slider.value() / 1000
            time = source_time(self.window.project.clips, position)
            if time is not None:
                self.go_to(time)

    def go_to(self, time):
        """Show a source time, also one that is removed from the film."""
        self.window.result.dismiss()
        self.show_position(time)
        self.window.timeline.reveal()
        self.window.camera.look = None
        # Round up, or the start of a clip could still show the one before.
        self.window.player.seek(math.ceil(time * 1000 - 1e-6))
        # At rest the selection stays, so that a clip can be trimmed to a position outside of it.
        # In full screen only the badge names a clip: decide about that one.
        if self.window.player.playing() or self.window.full_screen.covered:
            self.select(self.row_at(time))

    def jump_to(self, time):
        """Go to a source time and select the clip there; None stays where it is."""
        if time is not None:
            self.go_to(time)
            self.select(self.row_at(time))

    def jump_start(self):
        self.jump_to(film_start(self.window.project.clips))

    def jump_end(self):
        self.jump_to(film_end(self.window.project.clips, self.window.project.fps))

    def jump_by(self, seconds):
        project = self.window.project
        self.jump_to(jump(project.clips, self.position(), seconds, project.fps))

    def jump_previous(self):
        self.jump_to(previous_chapter(self.window.project.clips, self.position()))

    def jump_next(self):
        self.jump_to(next_chapter(self.window.project.clips, self.position()))

    def step(self, seconds):
        """Move the position like the scrubber does."""
        project = self.window.project
        time = jump(project.clips, self.position(), seconds, project.fps)
        if time is not None:
            self.go_to(time)

    def peek(self, time):
        """Show where a dragged edge would lie."""
        if self.window.player.playing():
            self.window.player.pause()
        self.go_to(time)

    def show_loaded(self, frame, time):
        self.frame, self.time = frame, time
        self.show_view()

    def show_played(self, frame, time):
        project, player = self.window.project, self.window.player
        row, repeated = self.row_at(time), self.repeated()
        clip = project.clips[row] if row >= 0 else None
        if repeated:
            if clip is not repeated:
                player.jump(self.first_frame(repeated))
                return
        elif clip and not clip.enabled:
            following = (c for c in project.clips if c.enabled and c.start >= clip.end)
            if target := next(following, None):
                player.jump(self.first_frame(target))
            else:
                player.position = round(self.time * 1000)
                player.pause()
            return
        self.select(row)
        self.frame, self.time = frame, time
        self.show_position(time)
        self.show_view()

    def repeated(self):
        """The clip that is played again and again, if any."""
        row = self.window.clip_list.row
        return (
            self.window.project.clips[row]
            if self.window.deck.repeat.isChecked() and row >= 0
            else None
        )

    def first_frame(self, clip):
        return math.floor(clip.start * self.window.project.fps + 0.5)

    def finish(self):
        """The video has ended: repeat the last clip, or stop there."""
        repeated, player = self.repeated(), self.window.player
        # Without a single picture since its start the clip would begin again for ever.
        if repeated and player.upcoming > self.first_frame(repeated):
            player.jump(self.first_frame(repeated))
        else:
            player.pause()

    def show_view(self):
        """Project the current frame to the largest 16:9 picture that fits the preview."""
        if self.frame is None:
            return
        camera, preview = self.window.camera, self.window.preview
        rules, clip, previous = camera.current_shot()
        ratio = preview.devicePixelRatioF()
        shown = min(preview.width(), preview.height() * 16 / 9)
        full = max(16, round(shown * ratio))
        width = min(full, PLAYING_WIDTH) if self.window.player.timer.isActive() else full
        view = render(
            self.frame,
            rules,
            camera.looking(clip),
            previous,
            self.time,
            width,
            round(width * 9 / 16),
            1 / self.window.project.fps,
            camera.film_time(clip),
        )
        if width < full:
            view = cv2.resize(view, (full, round(full * 9 / 16)))
        self.view = view
        preview.show_picture(view, *camera.notes(clip))
