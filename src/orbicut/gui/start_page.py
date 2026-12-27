"""First page: open a video or a project, or go on with a recent one."""

import math
from datetime import date
from html import escape
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from orbicut.gui.icons import icon
from orbicut.gui.recent import THUMB_HEIGHT, THUMB_WIDTH
from orbicut.gui.theme import ACCENT, BORDER, HOVER, MUTED, RAISED, SURFACE, TEXT
from orbicut.gui.widgets import claim, clock
from orbicut.i18n import tr

VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv", ".avi")
RADIUS = 16
SHADE = 72  # how far the shade behind the texts begins above them
STEPS = (
    ("Analyze", "finds the clips"),
    ("Review", "keep, aim or remove"),
    ("Export", "one film as MP4 or MKV"),
)


class StartPage(QWidget):
    """Reports what to open; whether and how is up to the window."""

    video_wanted = Signal()
    project_wanted = Signal()
    recent_chosen = Signal(str)
    dropped = Signal(str)  # an existing video file or .json file

    def __init__(self, texts, recent):
        super().__init__()
        self.recent = recent
        self.setAcceptDrops(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.card = StartCard(texts)
        self.card.video.clicked.connect(self.video_wanted)
        self.card.project.clicked.connect(self.project_wanted)
        layout.addWidget(self.card, 1)
        layout.addWidget(self.build_recent(texts))

    def event(self, event):
        # These press the button with the focus; elsewhere they decide about a clip or play.
        keys = Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space
        return claim(event, *keys) or super().event(event)

    def build_recent(self, texts):
        panel = QFrame()
        panel.setObjectName("recent")
        panel.setStyleSheet(
            f"QFrame#recent {{ background: {SURFACE}; border-radius: {RADIUS}px; }}"
        )
        panel.setFixedWidth(360)
        column = QVBoxLayout(panel)
        column.setContentsMargins(16, 16, 16, 16)
        column.setSpacing(8)
        heading = QLabel()
        heading.setObjectName("heading")
        column.addWidget(heading)
        self.empty = QLabel()
        self.empty.setObjectName("muted")
        self.empty.setWordWrap(True)
        column.addWidget(self.empty)
        content = QWidget()
        self.rows = QVBoxLayout(content)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(4)
        self.rows.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        scroll.setWidget(content)
        for area in (scroll.viewport(), content):
            area.setAutoFillBackground(False)
        column.addWidget(scroll, 1)
        texts.text(heading.setText, "Recent projects")
        texts.text(self.empty.setText, "No recent projects yet. Projects you save appear here.")
        # The rows are put together from several texts.
        texts.text(lambda _: self.show_recent(), "Recent projects")
        return panel

    def show_recent(self):
        while self.rows.count():
            row = self.rows.takeAt(0).widget()
            row.hide()
            row.deleteLater()
        entries = self.recent.shown()
        for entry in entries:
            picture = QPixmap(str(self.recent.thumbnail(entry.path)))
            row = RecentRow(entry, picture, self)  # the parent decides the language of the date
            row.clicked.connect(lambda _=False, path=entry.path: self.recent_chosen.emit(path))
            self.rows.addWidget(row)
        self.empty.setVisible(not entries)

    def showEvent(self, event):
        super().showEvent(event)
        self.show_recent()  # files and the day may have changed meanwhile

    def dragEnterEvent(self, event):
        if dropped_file(event):
            event.setDropAction(Qt.DropAction.CopyAction)  # never moves the file away
            event.accept()
            self.card.set_target(True)
        else:
            event.ignore()  # the cursor shows that it cannot be dropped

    def dragLeaveEvent(self, event):
        self.card.set_target(False)

    def dropEvent(self, event):
        self.card.set_target(False)
        if path := dropped_file(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            # Afterwards, or the program the file comes from would wait until it is open.
            QTimer.singleShot(0, self, lambda: self.dropped.emit(path))
        else:
            event.ignore()


def dropped_file(event):
    """Path of the one video or project that is dragged; None for anything else."""
    urls = event.mimeData().urls()
    copied = event.possibleActions() & Qt.DropAction.CopyAction
    # A host means a file of another computer.
    if not copied or len(urls) != 1 or not urls[0].isLocalFile() or urls[0].host():
        return None
    path = Path(urls[0].toLocalFile())
    known = path.suffix.lower() in (*VIDEO_SUFFIXES, ".json")
    return str(path) if known and path.is_file() else None


class StartCard(QWidget):
    """Picture with the headline, the two buttons and the three steps on it."""

    def __init__(self, texts):
        super().__init__()
        self.target = False  # a file that can be opened is held over the page
        self.picture = QPixmap()
        self.painted_for = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 0, 40, 32)
        layout.setSpacing(0)
        layout.addStretch(1)
        self.headline = QLabel()
        self.headline.setStyleSheet("font-size: 34px; font-weight: 700;")
        texts.text(self.headline.setText, "Open a 360° video to begin")
        layout.addWidget(self.headline)
        layout.addSpacing(8)
        hint = QLabel()
        hint.setStyleSheet(f"font-size: 15px; color: {MUTED};")
        texts.text(hint.setText, "Drop a file anywhere in this area, or choose one.")
        layout.addWidget(hint)
        layout.addSpacing(24)
        self.video = QPushButton()
        self.video.setObjectName("primary")
        self.project = QPushButton()
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        for button, text in ((self.video, "Open video"), (self.project, "Open project")):
            button.setAutoDefault(True)  # the Enter key works as well as the space bar
            # 48 high with the border of 2.
            button.setStyleSheet(
                "QPushButton { min-height: 44px; padding: 0 24px; font-size: 15px; }"
                "QPushButton:pressed { padding: 1px 24px 0 24px; min-height: 43px; }"
            )
            texts.text(button.setText, text)
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addSpacing(32)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {BORDER};")
        layout.addWidget(line)
        layout.addSpacing(16)
        steps = QGridLayout()
        steps.setHorizontalSpacing(32)
        steps.setVerticalSpacing(2)
        for column, (name, text) in enumerate(STEPS):
            title, explanation = QLabel(), QLabel()
            title.setStyleSheet("font-weight: 700;")
            explanation.setObjectName("muted")
            texts.text(lambda t, n=column + 1, label=title: label.setText(f"{n} · {t}"), name)
            texts.text(explanation.setText, text)
            steps.addWidget(title, 0, column)
            steps.addWidget(explanation, 1, column)
        steps.setColumnStretch(len(STEPS), 1)
        layout.addLayout(steps)

    def set_target(self, target):
        self.target = target
        self.update()

    def paintEvent(self, event):
        state = (self.size(), self.devicePixelRatioF(), self.headline.y() - SHADE)
        if state != self.painted_for:
            self.picture, self.painted_for = hero(*state), state
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self.picture)
        if self.target:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(ACCENT), 2, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(10, 10, -10, -10), 8, 8)


def hero(size: QSize, ratio: float, shade: int) -> QPixmap:
    """A street seen as a tiny planet; from ``shade`` down it is dark enough for texts."""
    width, height = size.width(), size.height()
    pixmap = QPixmap(size * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    card = QPainterPath()
    card.addRoundedRect(QRectF(0, 0, width, height), RADIUS, RADIUS)
    sky = QLinearGradient(0, 0, width, height)
    sky.setColorAt(0, QColor("#0e2231"))
    sky.setColorAt(1, QColor("#090c11"))
    painter.fillPath(card, sky)
    middle, radius = QPointF(width / 2, height * 0.36), min(height, width) * 0.2
    glow = QRadialGradient(middle, radius * 2.1)
    glow.setColorAt(0.8 / 2.1, QColor(92, 194, 255, 89))
    glow.setColorAt(1, QColor(92, 194, 255, 0))
    painter.fillPath(card, glow)
    painter.save()
    painter.translate(middle)
    painter.scale(radius, radius)  # from here on the planet has a radius of 1
    painter.setPen(Qt.PenStyle.NoPen)
    paint_planet(painter)
    painter.restore()
    dark = QLinearGradient(0, shade, 0, height)
    dark.setColorAt(0, QColor(9, 12, 17, 0))
    dark.setColorAt(0.35, QColor(9, 12, 17, 224))
    dark.setColorAt(1, QColor(9, 12, 17, 247))
    painter.fillPath(card, dark)
    painter.end()
    return pixmap


def paint_planet(painter):
    houses = ("#2f6f73", "#3c5a80", "#4a4f7d", "#2b8a78", "#56708f")
    for n in range(48):
        painter.save()
        painter.rotate(n * 7.5)
        tall = 0.14 + n * 7 % 11 * 0.028
        painter.fillRect(QRectF(-0.058, -1 - tall, 0.11, tall + 0.03), QColor(houses[n % 5]))
        if n % 3:
            painter.fillRect(QRectF(-0.02, -1 - tall * 0.7, 0.035, 0.035), QColor("#ffd98a"))
        painter.restore()
    painter.setBrush(QColor("#1b2735"))
    painter.drawEllipse(QPointF(), 1, 1)
    groups = (ACCENT, "#ffc766", "#e4737c")
    for n in range(90):
        angle, away = math.radians(n * 4), 0.86 - n % 3 * 0.05
        walking = n % 30 < 9  # three groups between the people at the side of the street
        painter.setBrush(QColor(groups[n // 30] if walking else "#52657c"))
        size = 0.032 if walking else 0.018
        painter.drawEllipse(QPointF(math.sin(angle) * away, -math.cos(angle) * away), size, size)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    ring = QPen(QColor(ACCENT), 2)
    ring.setCosmetic(True)
    painter.setPen(ring)
    # Open at the upper right, like the logo.
    painter.drawArc(QRectF(-0.42, -0.42, 0.84, 0.84), round(math.degrees(0.6) * 16), -286 * 16)


class RecentRow(QPushButton):
    """One project: picture, name, length of the film and when it was opened."""

    def __init__(self, entry, picture, parent):
        super().__init__(parent)
        self.picture = picture
        self.name = entry.name
        self.lines = (
            tr("{length} of film", length=clock(entry.seconds)[:-3]),
            tr("opened {when}", when=self.day(date.fromtimestamp(entry.opened))),
        )
        self.setAutoDefault(True)
        # Not setFixedHeight(): the button height of the theme would win.
        self.setStyleSheet("min-height: 80px; max-height: 80px; padding: 0; border: none;")
        # Painted and not set as text: names may hold "&" or be too long.
        self.setAccessibleName(", ".join((self.name, *self.lines)))
        self.setToolTip(f"<qt>{escape(entry.path)}</qt>")  # a path is never markup

    def day(self, day):
        ago = (date.today() - day).days
        if ago <= 1:
            return tr("yesterday") if ago == 1 else tr("today")
        return self.locale().toString(day, tr("MMM d, yyyy"))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(ACCENT), 2) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(
            QColor(HOVER if self.isDown() else RAISED if self.underMouse() else SURFACE)
        )
        painter.drawRoundedRect(area, 12, 12)
        frame = QRectF(8, (self.height() - THUMB_HEIGHT) / 2, THUMB_WIDTH, THUMB_HEIGHT)
        shape = QPainterPath()
        shape.addRoundedRect(frame, 8, 8)
        if self.picture.isNull():
            painter.fillPath(shape, QColor(HOVER))
            symbol = QRectF(0, 0, 28, 28)
            symbol.moveCenter(frame.center())
            icon("logo", MUTED).paint(painter, symbol.toRect())
        else:
            painter.save()
            painter.setClipPath(shape)
            painter.drawPixmap(frame, self.picture, QRectF(self.picture.rect()))
            painter.restore()
        left = frame.right() + 12
        line = QRectF(left, self.height() / 2 - 29, self.width() - left - 8, 19)
        name = QFont(self.font())
        name.setWeight(QFont.Weight.DemiBold)
        for text, font, color in (
            (self.name, name, TEXT),
            *((text, self.font(), MUTED) for text in self.lines),
        ):
            painter.setFont(font)
            painter.setPen(QColor(color))
            text = painter.fontMetrics().elidedText(
                text, Qt.TextElideMode.ElideRight, int(line.width())
            )
            painter.drawText(line, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            line.translate(0, 19.5)
