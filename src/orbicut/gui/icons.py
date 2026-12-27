"""Line icons as SVG, drawn in the colours of the theme."""

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from orbicut.gui.theme import ACCENT, DISABLED, TEXT

THIRTY = (
    '<text x="12" y="15.5" font-size="8" font-weight="700" text-anchor="middle" '
    'fill="currentColor" stroke="none">30</text>'
)
SHAPES = {
    "go_start": '<path d="M5 5v14M19 6l-9 6 9 6z"/>',
    "go_end": '<path d="M19 5v14M5 6l9 6-9 6z"/>',
    "back30": f'<path d="M4 12a8 8 0 1 0 3-6.2M4 3v4h4"/>{THIRTY}',
    "fwd30": f'<path d="M20 12a8 8 0 1 1-3-6.2M20 3v4h-4"/>{THIRTY}',
    "chap_prev": '<path d="M12 6l-7 6 7 6M19 6l-7 6 7 6"/>',
    "chap_next": '<path d="M5 6l7 6-7 6M12 6l7 6-7 6"/>',
    "play": '<path fill="currentColor" d="M8 5l12 7-12 7z"/>',
    "pause": '<path fill="currentColor" d="M7 5h3v14H7zM14 5h3v14h-3z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    "repeat": '<path d="M17 3l3 3-3 3M4 11V9a3 3 0 0 1 3-3h13M7 21l-3-3 3-3M20 13v2a3 3 0 0 1-3 3H4"/>',
    "fullscreen": '<path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5"/>',
    "adjust": (
        '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/>'
        '<circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>'
    ),
    "keyframe": '<path d="M12 3l8 9-8 9-8-9zM12 9v6M9 12h6"/>',
    "follow": (
        '<path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/>'
        '<circle cx="12" cy="10" r="2.5"/><path d="M8 17c1-4 7-4 8 0"/>'
    ),
    "cut": (
        '<circle cx="6" cy="7" r="2.5"/><circle cx="6" cy="17" r="2.5"/>'
        '<path d="M8 9l12 8M8 15l12-8"/>'
    ),
    "undo": '<path d="M9 5L4 10l5 5M4 10h10a6 6 0 0 1 0 12h-3"/>',
    "redo": '<path d="M15 5l5 5-5 5M20 10H10a6 6 0 0 0 0 12h3"/>',
    "all_clips": (
        '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>'
    ),
    "filter": '<path d="M4 6h16M7 12h10M10 18h4"/>',
    "remove": '<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "menu_down": '<path d="M7 10l5 5 5-5"/>',
    "minus": '<path d="M6 12h12"/>',
    "plus": '<path d="M6 12h12M12 6v12"/>',
    "logo": '<g stroke-width="2.4"><circle cx="12" cy="12" r="4"/><path d="M21 12a9 9 0 1 1-4-7.5"/></g>',
}
# Shown at 20, play at 28; twice that for screens with a higher resolution.
PIXELS = (20, 28, 40, 56)


def icon(name: str, color: str = TEXT) -> QIcon:
    """An icon in ``color``; in the accent colour while checked, and dimmed while disabled."""
    result = QIcon()
    for mode, state, tint in (
        (QIcon.Mode.Normal, QIcon.State.Off, color),
        (QIcon.Mode.Normal, QIcon.State.On, ACCENT),
        (QIcon.Mode.Disabled, QIcon.State.Off, DISABLED),
        (QIcon.Mode.Disabled, QIcon.State.On, DISABLED),
    ):
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round">{SHAPES[name]}</svg>'
        ).replace("currentColor", tint)
        renderer = QSvgRenderer(QByteArray(svg.encode()))
        for pixels in PIXELS:
            pixmap = QPixmap(pixels, pixels)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            result.addPixmap(pixmap, mode, state)
    return result
