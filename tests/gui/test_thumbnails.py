from threading import Event

import numpy as np
import pytest
from helpers import wait_until
from PySide6.QtWidgets import QApplication

from orbicut.gui import thumbnails as module
from orbicut.gui.thumbnails import Thumbnails
from orbicut.media.panoramas import Album
from orbicut.project.model import Clip, Keyframe, Rules

RULES = Rules()


class SlowAlbum(Album):
    """Notes what is made; the first picture waits until the test lets it go."""

    def __init__(self):
        super().__init__(None, 1.0, 1000)
        made, busy, go = [], Event(), Event()
        for name, value in (("made", made), ("busy", busy), ("go", go)):
            object.__setattr__(self, name, value)

    def thumbnail(self, number, camera):
        self.made.append(number)
        self.busy.set()
        assert self.go.wait(5)
        return None if number == 5 else np.full((108, 192, 3), (0, 0, number), np.uint8)


def clip(number, yaw=0):
    """A clip whose middle is shown by this panorama."""
    return Clip(number - 1.5, number - 0.5, "", [Keyframe(number - 1.5, yaw)])


@pytest.fixture
def thumbnails():
    QApplication.instance() or QApplication([])
    thumbnails = Thumbnails()
    yield thumbnails
    thumbnails.close()


def test_newest_requests_come_first_and_hidden_clips_are_dropped(thumbnails):
    album = SlowAlbum()
    thumbnails.open(album)
    assert thumbnails.picture(clip(2), RULES) is None
    assert album.busy.wait(5)
    for number in (3, 4, 5, 6, 3):
        assert thumbnails.picture(clip(number), RULES) is None
    thumbnails.keep([clip(3), clip(5), clip(6)], RULES)
    album.go.set()
    wait_until(lambda: len(thumbnails.pictures) == 4)
    assert album.made == [2, 3, 6, 5]
    picture = thumbnails.picture(clip(6), RULES)
    assert (picture.width(), picture.height()) == (192, 108)
    assert picture.toImage().pixelColor(0, 0).red() == 6
    # An unreadable picture stays a placeholder and is not tried again with every paint.
    assert thumbnails.picture(clip(5), RULES) is None
    assert not thumbnails.loader.requests
    # The same panorama is projected again for another camera.
    assert thumbnails.picture(clip(6, yaw=40), RULES) is None
    wait_until(lambda: thumbnails.picture(clip(6, yaw=40), RULES))


def test_list_and_timeline_do_not_drop_the_requests_of_each_other(thumbnails):
    album = SlowAlbum()
    thumbnails.open(album)
    thumbnails.picture(clip(2), RULES)
    assert album.busy.wait(5)
    for place, numbers in (("list", (3, 4)), ("timeline", (4, 6)), ("list", (3,))):
        thumbnails.announce(place, [clip(number) for number in numbers], RULES)
        for number in numbers:
            thumbnails.picture(clip(number), RULES)
    assert {request[1] for request in thumbnails.loader.requests} == {3, 4, 6}
    thumbnails.announce("timeline", [], RULES)
    assert {request[1] for request in thumbnails.loader.requests} == {3}
    album.go.set()


def test_another_project_drops_everything_of_the_one_before(thumbnails):
    old, new = SlowAlbum(), SlowAlbum()
    thumbnails.open(old)
    for number in (2, 3, 4):
        thumbnails.picture(clip(number), RULES)
    assert old.busy.wait(5)
    old.go.set()
    thumbnails.open(new)
    made = len(old.made)
    new.go.set()
    thumbnails.picture(clip(7), RULES)
    wait_until(lambda: thumbnails.picture(clip(7), RULES))
    assert len(thumbnails.pictures) == 1 and len(old.made) == made
    thumbnails.open(None)
    assert thumbnails.picture(clip(7), RULES) is None
    assert not thumbnails.loader.isRunning()


def test_only_the_last_used_pictures_stay_in_memory(thumbnails, monkeypatch):
    monkeypatch.setattr(module, "MOST_PICTURES", 2)
    album = SlowAlbum()
    album.go.set()
    thumbnails.open(album)
    for number in (2, 3):
        thumbnails.picture(clip(number), RULES)
    wait_until(lambda: len(thumbnails.pictures) == 2)
    assert thumbnails.picture(clip(2), RULES)
    thumbnails.picture(clip(4), RULES)
    wait_until(lambda: thumbnails.picture(clip(4), RULES))
    assert [request[1] for request in thumbnails.pictures] == [2, 4]
