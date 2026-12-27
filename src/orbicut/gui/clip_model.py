"""The clips as a Qt model, and the filters of the clip list."""

from PySide6.QtCore import QAbstractListModel, QModelIndex, QSortFilterProxyModel, Qt

from orbicut.gui.widgets import clip_state, clock, state_text
from orbicut.i18n import tr
from orbicut.project.model import needs_check

FILTERS = {
    "all": lambda clip: True,
    "check": needs_check,
    "mine": lambda clip: clip.enabled and clip.pinned,
    "removed": lambda clip: not clip.enabled,
}


class ClipModel(QAbstractListModel):
    """One row per clip of the project, in the same order."""

    def __init__(self, parent):
        super().__init__(parent)
        self.clips = []
        self.starts = []  # film time at which each clip begins

    def show(self, clips):
        """Take over the clips, or what has changed in them."""
        clips = list(clips)  # edits change the list of the project in place
        same = len(clips) == len(self.clips)
        if not same:
            self.beginResetModel()
        self.clips, self.starts, time = clips, [], 0.0
        for clip in clips:
            self.starts.append(time)
            if clip.enabled:
                time += clip.end - clip.start
        if not same:
            self.endResetModel()
        elif clips:
            self.dataChanged.emit(self.index(0), self.index(len(clips) - 1))

    def rowCount(self, parent=QModelIndex()):  # noqa: B008 - the signature of Qt
        return 0 if parent.isValid() else len(self.clips)

    def details(self, row):
        """Second line of a row: start in the film, none if removed, and whether it is reviewed."""
        clip = self.clips[row]
        start = clock(self.starts[row])[:-3] if clip.enabled else "–"
        return f"{start} · ✓ {tr('reviewed')}" if clip.reviewed else start

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        row = index.row()
        name = tr("Clip {number}", number=row + 1)
        if role == Qt.ItemDataRole.DisplayRole:
            return name
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return ", ".join((name, self.details(row), state_text(self.clips[row])))
        return None

    def state(self, row):
        """Symbol, colour and word for the state of a clip."""
        clip = self.clips[row]
        return *clip_state(clip), state_text(clip)


class ClipFilter(QSortFilterProxyModel):
    def __init__(self, model):
        super().__init__(model)
        self.name = "all"
        self.setSourceModel(model)

    def choose(self, name):
        self.name = name
        self.invalidate()

    def accepts(self, row):
        return FILTERS[self.name](self.sourceModel().clips[row])

    def filterAcceptsRow(self, row, parent):
        return self.accepts(row)

    def beside(self, row, step):
        """The next row of the filter after (1) or before (-1) a row that it may leave out."""
        rows = range(row + 1, len(self.sourceModel().clips)) if step > 0 else range(row - 1, -1, -1)
        return next((n for n in rows if self.accepts(n)), None)
