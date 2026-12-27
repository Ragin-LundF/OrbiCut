"""Short messages over the picture that go away by themselves."""

from PySide6.QtCore import QEvent, QRect, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent, QGuiApplication
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel

from orbicut.gui.theme import BORDER, RAISED
from orbicut.gui.widgets import text_button

SECONDS = 4
MARGIN = 12
SLIDE = 8  # pixels it moves up while it appears


class Toast(QFrame):
    """Used like a label: ``setText()`` shows a message, ``text()`` is the last one."""

    def __init__(self, window):
        # Not a child of the picture: the start page has messages too.
        super().__init__(window.pages)
        self.preview = window.preview
        self.message = ""
        self.edited = False  # the next message belongs to an edit
        self.lift = 0  # height of what floats over the bottom of the picture
        self.setObjectName("toast")
        self.setStyleSheet(
            f"QFrame#toast {{ background: {RAISED}; border: 1px solid {BORDER};"
            " border-radius: 12px; }"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 6, 6, 6)
        row.setSpacing(12)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        self.label.setMinimumHeight(36)
        row.addWidget(self.label)
        self.undo = text_button(window.texts, "Undo", window.history.undo)
        self.undo.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        row.addWidget(self.undo)
        row.addSpacing(4)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(SECONDS * 1000)
        self.timer.timeout.connect(self.hide)
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(160)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.valueChanged.connect(self.appear)
        self.motion.finished.connect(lambda: self.setGraphicsEffect(None))
        self.preview.resized.connect(self.place)
        window.pages.installEventFilter(self)
        self.hide()

    def text(self):
        return self.message

    def setText(self, text, stay=False):
        """Show a message for a while; a warning can ``stay`` until the next one."""
        self.message = text
        self.label.setText(text.replace("/", "/\u200b"))  # long paths may be divided there
        self.label.setAccessibleName(text)
        self.undo.setVisible(self.edited)
        self.place()
        hints = QGuiApplication.styleHints()
        calm = hints.accessibility().motionPreference() == Qt.MotionPreference.ReducedMotion
        if self.isHidden() and not calm:
            self.setGraphicsEffect(QGraphicsOpacityEffect(self))
            self.motion.start()
        self.show()
        self.raise_()
        self.timer.stop() if stay else self.timer.start()
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self, text))

    def after_edit(self, goes_on=False):
        """Offer undo with the message about the edit that is being made, if there is one."""
        if not goes_on:
            self.hide()  # its undo would now take back another edit
        self.edited = True
        QTimer.singleShot(0, self, self.edit_ended)

    def edit_ended(self):
        self.edited = False

    def place(self):
        """At the bottom of the picture, or of the start page."""
        area = self.parentWidget().rect()
        if self.preview.isVisible():
            corner = self.preview.mapTo(self.parentWidget(), self.preview.rect().topLeft())
            area = QRect(corner, self.preview.size()).adjusted(0, 0, 0, -self.lift)
        self.label.ensurePolished()
        self.label.setFixedWidth(self.label.fontMetrics().horizontalAdvance(self.message) + 2)
        too_wide = self.sizeHint().width() - (area.width() - 2 * MARGIN)
        if too_wide > 0:
            self.label.setFixedWidth(max(80, self.label.width() - too_wide))
        self.label.setFixedHeight(max(36, self.label.heightForWidth(self.label.width())))
        self.adjustSize()
        self.move(area.center().x() - self.width() // 2, area.bottom() - MARGIN - self.height() + 1)
        self.bottom = self.y()

    def appear(self, share):
        if effect := self.graphicsEffect():
            effect.setOpacity(share)
        self.move(self.x(), self.bottom + round(SLIDE * (1 - share)))

    def eventFilter(self, pages, event):
        if event.type() == QEvent.Type.Resize and not self.isHidden():
            self.place()
        return super().eventFilter(pages, event)
