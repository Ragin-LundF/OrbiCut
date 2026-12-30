"""How the timeline is painted: ruler, a filmstrip of the clips, and marks upon it."""

from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

from orbicut.gui.theme import ACCENT, BORDER, CHECK, MUTED, RAISED, REMOVED, TEXT, YOURS
from orbicut.gui.widgets import clip_state, clock
from orbicut.project.editing import film_time
from orbicut.project.model import Clip

RULER = 22
TOP, HEIGHT = RULER + 4, 66
TILE = round(HEIGHT * 16 / 9)  # width of one picture
# Nobody could recognize a picture or read a number in a narrower block.
SMALLEST_BLOCK = 24
STRIPE = 5


class Block(NamedTuple):
    """A clip of the film in view; ``x`` and ``width`` include the gap to its neighbours."""

    row: int
    clip: Clip
    x: float
    width: float

    def rect(self):
        gap = 1 if self.width > 6 else 0
        return QRectF(self.x + gap, TOP, max(1, self.width - 2 * gap), HEIGHT)


def blocks_in_view(clips, left, scale, width):
    """The blocks from the film time ``left`` on, and the positions of removed clips."""
    blocks, joins, x = [], set(), -left * scale
    for row, clip in enumerate(clips):
        if x > width + 4:
            break
        length = (clip.end - clip.start) * scale if clip.enabled else 0
        if not clip.enabled:
            if x >= -4:
                joins.add(round(x))
        elif x + length >= 0:
            blocks.append(Block(row, clip, x, length))
        x += length
    return blocks, joins


def tiles_in_view(clips, left, scale, width):
    """Places for pictures over clips too narrow for their own, each with the clip in its middle.

    They are fixed to the film, so they move along when the timeline is scrolled.
    """
    # Also clips just outside, or a tile at the edge would change its picture while scrolling.
    blocks, _ = blocks_in_view(clips, left - TILE / scale, scale, width + 2 * TILE)
    tiles = {}
    for block in blocks:
        if block.width >= SMALLEST_BLOCK:
            continue
        start = block.x - TILE + left * scale  # from the beginning of the film
        for n in range(int(start // TILE), int((start + block.width) // TILE) + 1):
            # The nearest one, because the middle itself may belong to a wide clip.
            distance = abs(start + block.width / 2 - (n + 0.5) * TILE)
            if n not in tiles or distance < tiles[n][0]:
                tiles[n] = distance, block.clip
    places = [(n * TILE - left * scale, clip) for n, (_, clip) in tiles.items()]
    return [(x, clip) for x, clip in places if -TILE < x < width]


def paint_film(painter, line, clips, duration):
    """Paint the part of the film that the timeline shows."""
    left, scale = line.view()
    paint_ruler(painter, left, scale, line.width(), duration)
    blocks, joins = blocks_in_view(clips, left, scale, line.width())
    large = [block for block in blocks if block.width >= SMALLEST_BLOCK]
    small = [block for block in blocks if block.width < SMALLEST_BLOCK]
    tiles = tiles_in_view(clips, left, scale, line.width()) if small else []
    shown = [block.clip for block in large] + [clip for _, clip in tiles]
    if line.draft:
        shown = [as_before(clip, line.project.clips) for clip in shown]
    thumbnails, rules = line.editor.thumbnails, line.editor.rules()
    # Also without any, to give up the pictures asked for before zooming.
    thumbnails.announce("timeline", shown, rules)
    pictures = [thumbnails.picture(clip, rules) for clip in shown]
    paint_small(painter, small, zip((x for x, _ in tiles), pictures[len(large) :], strict=True))
    for block, picture in zip(large, pictures[: len(large)], strict=True):
        paint_block(painter, block, picture, line)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(ACCENT), 2))
    for block in blocks:
        if block.row == line.selected:
            inset = 1 if block.width > 6 else 0
            ring = block.rect().adjusted(inset, inset, -inset, -inset)
            painter.drawRoundedRect(ring, 5 * inset, 5 * inset)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(REMOVED))
    for x in joins:
        top = RULER - 2
        painter.drawPolygon([QPointF(x - 4, top), QPointF(x + 4, top), QPointF(x, top + 6)])
    paint_position(painter, line, clips, left, scale)


def as_before(clip, clips):
    """The clip as it was before an edge was taken, or every move would ask for a new picture."""
    return next((c for c in clips if c.start == clip.start or c.end == clip.end), clip)


def paint_ruler(painter, left, scale, width, duration):
    steps = (1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600)
    step = next((n for n in steps if n * scale >= 70), steps[-1])
    # One more, because the text of a line stands before it.
    last = min(int(duration), int(left + width / scale) + step)
    for second in range(max(1, int(left // step)) * step, last + 1, step):
        x = (second - left) * scale
        painter.setPen(QColor(BORDER))
        painter.drawLine(QPointF(x, 14), QPointF(x, RULER))
        painter.setPen(QColor(MUTED))
        label = QRectF(x - 60, 3, 56, 16)
        painter.drawText(label, Qt.AlignmentFlag.AlignRight, clock(second)[:-3])


def paint_small(painter, blocks, tiles):
    """A band with a picture here and there; what needs a look or is the user's own is marked."""
    # Whole pixels, or the many edges would shine through.
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    marks = {YOURS: [], CHECK: []}
    band = QPainterPath()
    for block in blocks:
        painter.fillRect(block.rect(), QColor(RAISED))
        band.addRect(block.rect())
        color = clip_state(block.clip)[1]
        if color in marks:
            marks[color].append(block.rect())
    painter.save()
    painter.setClipPath(band)
    for x, picture in tiles:
        if picture:
            painter.drawPixmap(QRectF(x, TOP, TILE, HEIGHT), picture, QRectF(picture.rect()))
    painter.restore()
    for color, rects in marks.items():
        for rect in rects:
            # Also a short clip in a long film must be seen.
            mark = QRectF(rect.x(), TOP, max(2, rect.width()), STRIPE)
            painter.fillRect(mark, QColor(color))
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)


def paint_block(painter, block, picture, line):
    clip, rect = block.clip, block.rect()
    shape = QPainterPath()
    shape.addRoundedRect(rect, 6, 6)
    painter.save()
    painter.setClipPath(shape)
    painter.fillRect(rect, QColor(RAISED))
    if picture:
        paint_pictures(painter, rect, picture, line.width())
        shade = QLinearGradient(0, rect.bottom() - 40, 0, rect.bottom() - 16)
        shade.setColorAt(0, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor(0, 0, 0, 200))
        painter.fillRect(rect, shade)
    symbol, color = clip_state(clip)
    stripe = QRectF(rect)
    stripe.setHeight(STRIPE if color in (CHECK, YOURS) else 2)
    painter.fillRect(stripe, QColor(color))
    paint_label(painter, rect, line, symbol, color, block)
    painter.setPen(QPen(QColor(0, 0, 0, 160), 1.5))
    painter.setBrush(QColor(TEXT))
    for key in clip.keyframes:
        if key.user:
            share = (key.time - clip.start) / (clip.end - clip.start)
            painter.drawEllipse(QPointF(block.x + share * block.width, TOP + 14), 4, 4)
    painter.restore()


def paint_pictures(painter, rect, picture, width):
    """Repeat the picture over a wide block; a narrow one shows the middle of it."""
    if rect.width() <= TILE:
        x = rect.center().x() - TILE / 2
        painter.drawPixmap(QRectF(x, TOP, TILE, HEIGHT), picture, QRectF(picture.rect()))
        return
    left = round(rect.left())  # whole pixels, or a line would show between the pictures
    x = left + max(0, -left // TILE) * TILE
    while x < min(rect.right(), width):
        painter.drawPixmap(QRectF(x, TOP, TILE, HEIGHT), picture, QRectF(picture.rect()))
        x += TILE


def paint_label(painter, rect, line, symbol, color, block):
    """Symbol and number, and the duration if there is room; they stay in view."""
    font = painter.font()
    font.setPixelSize(11)
    painter.setFont(font)
    metrics = painter.fontMetrics()
    room = QRectF(max(0, rect.left()) + 6, rect.bottom() - 18, 0, 15)
    room.setRight(min(line.width(), rect.right()) - 6)
    number = str(block.row + 1)
    first = metrics.horizontalAdvance(symbol) + 4
    used = first + metrics.horizontalAdvance(number)
    if used > room.width():
        return
    painter.setPen(QColor(color))
    painter.drawText(room, Qt.AlignmentFlag.AlignVCenter, symbol)
    painter.setPen(QColor(TEXT))
    painter.drawText(room.adjusted(first, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, number)
    seconds = float(block.clip.end - block.clip.start)
    length = f"{line.locale().toString(seconds, 'f', 1)} s"
    if used + 10 + metrics.horizontalAdvance(length) <= room.width():
        flags = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
        painter.drawText(room, flags, length)


def paint_position(painter, line, clips, left, scale):
    """The current position, and the part from the mark to it that is to be removed."""
    x = (film_time(clips, line.time) - left) * scale
    if line.mark is not None:
        start = (film_time(clips, line.mark) - left) * scale
        color = QColor(REMOVED)
        color.setAlpha(190)
        painter.fillRect(QRectF(min(x, start), TOP, max(2, abs(x - start)), HEIGHT), color)
    # The dark edge keeps it visible on a bright picture.
    for color, width in ((QColor(0, 0, 0, 140), 4), (QColor(TEXT), 2)):
        painter.setPen(QPen(color, width))
        painter.drawLine(QPointF(x, 4), QPointF(x, TOP + HEIGHT + 1))
