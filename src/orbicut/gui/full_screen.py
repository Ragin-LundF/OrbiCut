"""Full screen: only the picture, with the deck as a card that hides while nothing is done."""

from PySide6.QtCore import QEvent, QMargins, QObject, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget

QUIET = 2500  # milliseconds without mouse or key until deck and pointer hide
WIDEST, SHARE = 880, 0.94  # of the deck; the share is that of the screen
BELOW = 24
STIRS = (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel)


class FullScreen(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.covered = []  # what the full-screen preview hides; empty outside of it
        self.focus = None  # what had the keyboard before
        self.tabbed = False  # the focus was moved with the Tab key, not with the mouse
        self.position = None  # where the mouse was last
        self.cursor = None  # that of the picture while it is hidden
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(QUIET)
        self.timer.timeout.connect(self.rest)
        self.escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), window, self.escape_pressed)
        self.escape.setEnabled(False)

    def toggle(self):
        if self.covered:
            self.leave()
            return
        window = self.window
        if not window.project:
            return
        keep = (window.preview, window.deck)
        page = window.editor
        parts = page.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
        parts.append(window.header)
        self.covered = [part for part in parts if part not in keep and not part.isHidden()]
        self.margins = page.layout().contentsMargins()
        self.was_full = window.isFullScreen()  # the whole editor may already fill the screen
        self.arrange(True)
        window.viewer.select_here()
        window.setWindowState(window.windowState() | Qt.WindowState.WindowFullScreen)

    def escape_pressed(self):
        # The button that cancels a job is hidden here.
        if self.window.jobs.busy:
            self.window.jobs.cancel()
        else:
            self.leave()

    def leave(self):
        window = self.window
        if window.isFullScreen() and not self.was_full:
            window.setWindowState(window.windowState() & ~Qt.WindowState.WindowFullScreen)
        else:
            self.uncover()

    def uncover(self):
        if self.covered:
            self.arrange(False)
            self.covered = []
            self.window.deck.name_buttons()

    def arrange(self, full):
        """Leave only the picture with the deck over it, or bring everything back."""
        window = self.window
        self.wake()
        if full:
            self.focus, self.tabbed = window.focusWidget(), False
            if not (self.focus and window.preview.isAncestorOf(self.focus)):
                window.preview.setFocus()  # else hiding the list hands the focus to any button
        for part in self.covered:
            part.setVisible(not full)
        window.editor.layout().setContentsMargins(QMargins() if full else self.margins)
        window.deck.set_floating(full)
        # The window sees every key first, its handle every move of the mouse over any part.
        for source in (window, window.windowHandle(), window.deck, window.preview):
            if full:
                source.installEventFilter(self)
            else:
                source.removeEventFilter(self)
        # While a cut is open Esc cancels it; two active shortcuts would block each other.
        self.escape.setEnabled(full and window.timeline.mark is None)
        window.deck.name_buttons()
        if full:
            self.place()
            return
        self.timer.stop()
        window.status.lift = 0
        window.status.place()
        if self.focus and window.focusWidget() in (None, window.preview):
            self.focus.setFocus()

    def place(self):
        """Put the deck near the bottom of the screen, and messages above it."""
        deck, area = self.window.deck, self.window.editor.rect()
        width, height = min(WIDEST, round(area.width() * SHARE)), deck.sizeHint().height()
        top = area.height() - BELOW - height
        deck.setGeometry((area.width() - width) // 2, top, width, height)
        self.window.status.lift = height + BELOW
        self.window.status.place()

    def wake(self):
        """Show deck, badge and pointer again, for a while."""
        self.window.deck.show()
        self.window.badge.rest(False)
        preview = self.window.preview
        # Something else may have changed it meanwhile, such as choosing a group.
        if preview.cursor().shape() == Qt.CursorShape.BlankCursor:
            preview.setCursor(self.cursor)
        self.timer.start()

    def rest(self):
        """Hide deck, badge and pointer, unless the deck is being used."""
        deck, preview = self.window.deck, self.window.preview
        over = deck.rect().contains(deck.mapFromGlobal(QCursor.pos()))
        focus = self.window.focusWidget()
        focused = focus is not None and deck.isAncestorOf(focus)
        if over or (focused and self.tabbed) or QGuiApplication.mouseButtons():
            self.timer.start()
            return
        if focused:
            preview.setFocus()
        deck.hide()
        self.window.badge.rest(True)
        self.cursor = preview.cursor()
        preview.setCursor(Qt.CursorShape.BlankCursor)

    def eventFilter(self, source, event):
        kind = event.type()
        if source is self.window:
            if kind == QEvent.Type.ShortcutOverride:
                if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                    self.tabbed = True
                self.wake()
        elif source is self.window.deck:
            if kind == QEvent.Type.LayoutRequest:
                self.place()
        elif source is self.window.preview:
            if kind == QEvent.Type.Resize:
                self.place()
        elif kind in STIRS:
            position = event.globalPosition()
            # A pointer that rests is sometimes reported again.
            if kind != QEvent.Type.MouseMove or position != self.position:
                self.position = position
                self.wake()
            if kind == QEvent.Type.MouseButtonPress:
                self.tabbed = False
        return False
