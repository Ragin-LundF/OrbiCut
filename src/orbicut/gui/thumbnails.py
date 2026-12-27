"""Thumbnails of clips, made in the background from the panoramas of the last analysis."""

from collections import OrderedDict
from threading import Condition

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QImage, QPixmap

MOST_PICTURES = 300


class Loader(QThread):
    """Makes the newest request first. It never opens the source video."""

    loaded = Signal(object, object)  # request, QImage or None

    def __init__(self, parent):
        super().__init__(parent)
        self.requests = {}  # used as an ordered set, newest last
        self.changed = Condition()
        self.stopping = False

    def run(self):
        while True:
            with self.changed:
                self.changed.wait_for(lambda: self.requests or self.stopping)
                if self.stopping:
                    return
                request, _ = self.requests.popitem()
            album, number, camera = request
            picture = album.thumbnail(number, camera)
            if picture is not None:
                height, width = picture.shape[:2]
                # The copy owns its memory, unlike an image around the array.
                picture = QImage(
                    picture.data, width, height, picture.strides[0], QImage.Format.Format_BGR888
                ).copy()
            self.loaded.emit(request, picture)

    def ask(self, request):
        with self.changed:
            self.requests.pop(request, None)
            self.requests[request] = None
            self.changed.notify()

    def keep(self, wanted):
        with self.changed:
            self.requests = {r: None for r in self.requests if r in wanted}

    def stop(self):
        with self.changed:
            self.stopping = True
            self.requests.clear()
            self.changed.notify()
        self.wait()
        self.stopping = False


class Thumbnails(QObject):
    changed = Signal()  # a picture has arrived: paint again

    def __init__(self, parent=None):
        super().__init__(parent)
        self.album = None
        self.visible = {}  # clips by the part of the window that shows them
        self.pictures = OrderedDict()  # by request, last used at the end; None if unreadable
        self.loader = Loader(self)
        self.loader.loaded.connect(self.store)

    def open(self, album):
        """Show the clips of another project or analysis; without an album there are none."""
        self.close()
        self.album = album
        if album:
            self.loader.start()

    def close(self):
        self.loader.stop()
        self.album = None
        self.visible.clear()
        self.pictures.clear()

    def picture(self, clip, rules):
        """The pixmap of a clip, or None while it loads and if there is none."""
        if self.album is None:
            return None
        # The camera is part of the request, so an edited clip asks for a new picture by itself.
        request = (self.album, *self.album.view(clip, rules))
        if request not in self.pictures:
            self.loader.ask(request)
            return None
        self.pictures.move_to_end(request)
        return self.pictures[request]

    def announce(self, place, clips, rules):
        """Say which clips one part of the window shows; what no part shows is not made."""
        self.visible[place] = clips
        self.keep([clip for shown in self.visible.values() for clip in shown], rules)

    def keep(self, clips, rules):
        """Drop the requests of all clips but these, the visible ones."""
        if self.album:
            self.loader.keep({(self.album, *self.album.view(clip, rules)) for clip in clips})

    def store(self, request, image):
        if request[0] is not self.album:
            return  # from before the last change of project
        self.pictures[request] = image and QPixmap.fromImage(image)
        if len(self.pictures) > MOST_PICTURES:
            self.pictures.popitem(last=False)
        self.changed.emit()
