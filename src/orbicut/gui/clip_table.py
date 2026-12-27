"""List of all clips below the timeline."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from orbicut.gui.sidebar import TRANSITION_TEXTS, VIEW_TEXTS
from orbicut.gui.widgets import clock
from orbicut.i18n import tr


class ClipTable(QTableWidget):
    toggled = Signal(int, bool)

    def __init__(self, texts):
        super().__init__(0, 6)
        for column, (text, width) in enumerate(
            (
                ("Export", 80),
                ("Start", 100),
                ("End", 100),
                ("Suggestion", 0),
                ("View", 150),
                ("Transition", 130),
            )
        ):
            item = QTableWidgetItem()
            self.setHorizontalHeaderItem(column, item)
            texts.text(item.setText, text)
            if width:
                self.setColumnWidth(column, width)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setHighlightSections(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(32)
        self.setShowGrid(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setFixedHeight(168)
        self.itemChanged.connect(self.report_toggle)

    def report_toggle(self, item):
        if item.column() == 0:
            self.toggled.emit(item.row(), item.checkState() == Qt.CheckState.Checked)

    def show_clips(self, clips):
        self.blockSignals(True)
        self.setRowCount(len(clips))
        for row, clip in enumerate(clips):
            check = QTableWidgetItem()
            check.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsSelectable
            )
            check.setCheckState(Qt.CheckState.Checked if clip.enabled else Qt.CheckState.Unchecked)
            self.setItem(row, 0, check)
            for column, value in enumerate(["", "", tr(clip.label)], 1):
                self.setItem(row, column, QTableWidgetItem(value))
            self.describe(row, clip)
        self.blockSignals(False)
        self.show_times(clips)

    def show_times(self, clips):
        """Start and end in the film; removed clips have none and close up."""
        self.blockSignals(True)
        time = 0.0
        for row, clip in enumerate(clips):
            start, end = "–", "–"
            if clip.enabled:
                start, time = clock(time), time + clip.end - clip.start
                end = clock(time)
            self.item(row, 1).setText(start)
            self.item(row, 2).setText(end)
        self.blockSignals(False)

    def describe(self, row, clip):
        view = tr(VIEW_TEXTS[clip.view])
        if clip.view == "normal" and clip.zoom != 1:
            view = f"Zoom {self.locale().toString(clip.zoom, 'f', 1)}×"
        self.setItem(row, 4, QTableWidgetItem(view))
        self.setItem(row, 5, QTableWidgetItem(tr(TRANSITION_TEXTS[clip.transition])))
