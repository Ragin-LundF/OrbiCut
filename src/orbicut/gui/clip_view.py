"""The scrolling part of the clip list: how a row is painted and that there is more below."""

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractItemView, QListView, QStyle, QStyledItemDelegate, QWidget

from orbicut.gui.theme import ACCENT, MUTED, RAISED, SURFACE, TEXT

ROW_HEIGHT = 72
FADE_HEIGHT = 28


class Fade(QWidget):
    """Lets the lowest row fade out while more follows below; the mouse reaches what is under it."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        shade = QLinearGradient(0, 0, 0, self.height())
        clear = QColor(SURFACE)
        clear.setAlpha(0)
        shade.setColorAt(0, clear)
        shade.setColorAt(1, QColor(SURFACE))
        QPainter(self).fillRect(self.rect(), shade)


class ClipRow(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(0, ROW_HEIGHT)

    def paint(self, painter, option, index):
        view = self.parent()
        model, row = view.model().sourceModel(), view.source_row(index)
        clip, card = model.clips[row], option.rect.adjusted(3, 2, -3, -2)
        painter.save()
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        selected = row == view.selected
        if selected or option.state & QStyle.StateFlag.State_MouseOver:
            painter.setPen(QPen(QColor(ACCENT), 2) if selected else Qt.PenStyle.NoPen)
            painter.setBrush(QColor(RAISED))
            painter.drawRoundedRect(QRectF(card).adjusted(1, 1, -1, -1), 12, 12)
        picture = QRect(card.left() + 8, card.top() + 7, 96, 54)
        self.paint_picture(painter, picture, clip, row)
        text = QRect(picture.right() + 9, card.top() + 7, 0, 18)
        text.setRight(card.right() - 4)
        font = QFont(option.font)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(text, Qt.AlignmentFlag.AlignVCenter, index.data())
        painter.setFont(option.font)
        symbol, color, word = model.state(row)
        metrics, right = option.fontMetrics, Qt.TextElideMode.ElideRight
        for line, shade in ((model.details(row), MUTED), (word, TEXT)):
            text.translate(0, 18)
            if shade == TEXT:
                painter.setPen(QColor(color))
                painter.drawText(text, Qt.AlignmentFlag.AlignVCenter, symbol)
                text.setLeft(text.left() + 16)
            painter.setPen(QColor(shade))
            line = metrics.elidedText(line, right, text.width())
            painter.drawText(text, Qt.AlignmentFlag.AlignVCenter, line)
        painter.restore()

    def paint_picture(self, painter, rect, clip, row):
        view = self.parent()
        painter.save()
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(rect), 8, 8)
        painter.setClipPath(shape)
        painter.fillRect(rect, QColor(RAISED).lighter(125))
        picture = view.editor.thumbnails.picture(clip, view.rules)
        if picture and clip.enabled:
            painter.drawPixmap(rect, picture)
        elif picture:
            painter.drawImage(
                rect, picture.toImage().convertToFormat(QImage.Format.Format_Grayscale8)
            )
            painter.fillRect(rect, QColor(0, 0, 0, 128))
        else:
            painter.setPen(QColor(MUTED))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(row + 1))
        painter.restore()
        font = painter.font()
        font.setPixelSize(11)
        painter.setFont(font)
        length = f"{view.locale().toString(float(clip.end - clip.start), 'f', 1)} s"
        badge = QRect(0, 0, painter.fontMetrics().horizontalAdvance(length) + 8, 16)
        badge.moveBottomRight(rect.bottomRight() - QPoint(3, 3))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 191))
        painter.drawRoundedRect(badge, 4, 4)
        painter.setPen(QColor(TEXT))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, length)


class ClipView(QListView):
    """``selected`` is the current clip of the editor; the filter may leave it out."""

    picked = Signal(int)  # row of the clip that the user clicked or reached with the arrow keys

    def __init__(self, window, clips):
        super().__init__()
        self.editor = window
        self.selected = -1
        self.updating = False  # Qt moves its current row when rows disappear; nobody picked that
        self.rules = None
        self.empty_text = ""
        self.setObjectName("clips")
        self.setModel(clips)
        self.setItemDelegate(ClipRow(self))
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.selectionModel().currentChanged.connect(self.report)
        window.thumbnails.changed.connect(self.viewport().update)
        self.fade = Fade(self)
        bar = self.verticalScrollBar()
        bar.setSingleStep(ROW_HEIGHT // 3)
        bar.valueChanged.connect(self.show_fade)
        bar.rangeChanged.connect(self.show_fade)
        self.show_fade()

    def source_row(self, index):
        return self.model().mapToSource(index).row()

    def report(self, index, _):
        if index.isValid() and not self.updating:
            self.picked.emit(self.source_row(index))

    def follow(self, row):
        """Mark a clip and scroll to it, without reporting it as picked."""
        self.selected = row
        self.updating = True
        source = self.model().sourceModel()
        self.setCurrentIndex(self.model().mapFromSource(source.index(row)))
        self.updating = False
        self.viewport().update()

    def show_fade(self, *_):
        bar = self.verticalScrollBar()
        self.fade.setVisible(bar.value() < bar.maximum())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        area = self.viewport().geometry()
        self.fade.setGeometry(
            area.left(), area.bottom() + 1 - FADE_HEIGHT, area.width(), FADE_HEIGHT
        )
        self.show_fade()

    def paintEvent(self, event):
        if self.model().rowCount():
            clips = self.model().sourceModel().clips
            first = self.verticalScrollBar().value() // ROW_HEIGHT
            last = min(first + self.viewport().height() // ROW_HEIGHT + 2, self.model().rowCount())
            rows = (self.source_row(self.model().index(n, 0)) for n in range(first, last))
            self.rules = self.editor.rules()
            shown = [clips[row] for row in rows]
            self.editor.thumbnails.announce("list", shown, self.rules)
            super().paintEvent(event)
            return
        painter = QPainter(self.viewport())
        painter.setPen(QColor(MUTED))
        area = self.viewport().rect().adjusted(16, 24, -16, 0)
        flags = Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap
        painter.drawText(area, flags, self.empty_text)

    def focusInEvent(self, event):
        """The list has the focus most of the time; frame it only for who comes by keyboard."""
        super().focusInEvent(event)
        reasons = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        self.show_frame(event.reason() in reasons)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.show_frame(False)

    def show_frame(self, shown):
        self.setProperty("framed", shown)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event):
        before = self.selected
        super().mousePressEvent(event)
        index = self.indexAt(event.position().toPoint())
        # Clicking the current clip goes to its beginning again; Qt reports no change for that.
        if index.isValid() and self.source_row(index) == before == self.selected:
            self.picked.emit(before)

    def moveCursor(self, action, modifiers):
        step = {self.CursorAction.MoveDown: 1, self.CursorAction.MoveUp: -1}.get(action)
        if step and self.selected >= 0 and not self.currentIndex().isValid():
            # The current clip is not in this filter: go on from where it would be.
            row = self.model().beside(self.selected, step)
            if row is not None:
                return self.model().mapFromSource(self.model().sourceModel().index(row))
        return super().moveCursor(action, modifiers)

    def keyboardSearch(self, text):
        """Letters are commands of the editor, not the beginning of a name to look for."""
