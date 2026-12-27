"""Undo and redo of changes to the clips."""

import copy

from PySide6.QtCore import QObject

LIMIT = 50


class History(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.done = []  # clips before each edit, newest last
        self.undone = []  # what redo brings back, newest last

    def clear(self):
        self.done.clear()
        self.undone.clear()

    def remember(self):
        """Keep the clips as they are now for undo; call before every edit."""
        self.done.append(copy.deepcopy(self.window.project.clips))
        del self.done[:-LIMIT]
        self.undone.clear()
        self.window.rail.redo_button.setEnabled(False)
        self.window.dirty = True
        self.window.status.after_edit()
        self.window.rail.undo_button.setEnabled(True)

    def undo(self):
        if self.window.timeline.mark is not None:
            self.window.editing.set_mark(None)
        elif self.done:
            self.exchange(self.done, self.undone)
        self.window.update_controls()

    def redo(self):
        if self.undone:
            self.exchange(self.undone, self.done)

    def exchange(self, source, target):
        """Take the clips from one end of the history and keep the current ones at the other."""
        self.window.status.hide()  # its undo would now take back another edit
        window, before = self.window, self.window.project.clips
        target.append(before)
        clips = window.project.clips = source.pop()
        window.camera.look = None
        window.dirty = True
        window.show_clips()
        if len(clips) == len(before):
            self.show_changed(next((n for n, c in enumerate(clips) if c != before[n]), -1))
        else:
            window.viewer.select_here()
        window.viewer.show_view()

    def show_changed(self, row):
        """Go back to the clip that is as it was; deciding about a clip has left it."""
        if row >= 0:
            window, clip = self.window, self.window.project.clips[row]
            window.clip_list.select(row)
            if not clip.start <= window.player.position / 1000 < clip.end:
                window.viewer.go_to(clip.start)
