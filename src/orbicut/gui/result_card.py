"""Card over the picture after an analysis: what it has found and where to begin."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from orbicut.gui.analyze_card import PictureCard
from orbicut.gui.icons import icon
from orbicut.gui.theme import BORDER, SURFACE
from orbicut.gui.widgets import clock, text_button
from orbicut.i18n import tr
from orbicut.project.model import needs_check


class ResultCard(PictureCard):
    """``open`` shows it; ``dismiss`` closes it as soon as the user plays, moves on or edits."""

    def __init__(self, window):
        super().__init__(window)
        self.editor = window
        self.quiet_start = None  # where the film could begin instead
        middle = Qt.AlignmentFlag.AlignHCenter
        column = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addStretch()
        self.close_button = QPushButton(icon("close"), "")
        self.close_button.setObjectName("icon")
        for setter in (self.close_button.setToolTip, self.close_button.setAccessibleName):
            window.texts.text(setter, "Close")
        self.close_button.clicked.connect(self.dismiss)
        top.addWidget(self.close_button)
        column.addLayout(top)
        column.addStretch(1)
        self.title, self.advice = self.build_title(), QLabel()
        self.advice.setObjectName("muted")
        column.addWidget(self.title, 0, middle)
        column.addWidget(self.advice, 0, middle)
        column.addWidget(self.build_empty(), 0, middle)
        column.addSpacing(8)
        column.addWidget(self.build_quiet(), 0, middle)
        column.addSpacing(8)
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        self.check = QPushButton()
        self.check.clicked.connect(self.check_first)
        self.review = text_button(window.texts, "Review everything", self.review_all)
        for button in (self.check, self.review):
            self.enlarge(button)
            buttons.addWidget(button)
        column.addLayout(buttons)
        column.setAlignment(buttons, middle)
        column.addStretch(2)  # the messages at the bottom must not cover the buttons
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(True)  # the Enter key works as well as the space bar
        self.hide()
        window.texts.text(lambda _: self.isHidden() or self.fill(), "Review everything")
        window.player.state_changed.connect(lambda playing: playing and self.dismiss())
        window.rail.follow_button.toggled.connect(lambda on: on and self.dismiss())

    def build_empty(self):
        self.empty = QFrame()
        row = QHBoxLayout(self.empty)
        row.setContentsMargins(0, 0, 0, 0)
        self.empty_text = QLabel()
        self.empty_text.setObjectName("muted")
        self.show_empty = text_button(
            self.editor.texts, "Show them", lambda: self.leave_for("removed")
        )
        row.addWidget(self.empty_text)
        row.addWidget(self.show_empty)
        return self.empty

    def build_quiet(self):
        self.quiet = QFrame()
        self.quiet.setObjectName("quiet")
        self.quiet.setStyleSheet(
            f"QFrame#quiet {{ background: {SURFACE}; border: 1px solid {BORDER};"
            " border-radius: 12px; }"
        )
        column = QVBoxLayout(self.quiet)
        column.setContentsMargins(16, 12, 16, 12)
        column.setSpacing(12)
        self.question = QLabel()
        column.addWidget(self.question, 0, Qt.AlignmentFlag.AlignHCenter)
        row = QHBoxLayout()
        row.addStretch()
        self.begin_later = QPushButton()
        self.begin_later.clicked.connect(self.remove_beginning)
        self.keep_beginning = text_button(self.editor.texts, "Keep the beginning", self.open)
        for button in (self.begin_later, self.keep_beginning):
            row.addWidget(button)
        row.addStretch()
        column.addLayout(row)
        return self.quiet

    def open(self, quiet_start=None):
        self.quiet_start = quiet_start or None  # a click passes False
        self.fill()
        self.show()
        (self.review if self.check.isHidden() else self.check).setFocus()

    def fill(self):
        clips = self.editor.project.clips
        count = sum(clip.enabled and not clip.pinned for clip in clips)
        unsure = sum(map(needs_check, clips))
        empty = [c.end - c.start for c in clips if not c.enabled and not c.pinned]
        self.title.setText(tr("{n} clips suggested", n=count))
        if unsure == 1:
            self.advice.setText(tr("One of them shows little movement. Start with it."))
            self.check.setText(tr("Check this one"))
        else:
            self.advice.setText(tr("{n} of them show little movement. Start with those.", n=unsure))
            self.check.setText(tr("Check these {n}", n=unsure))
        for widget in (self.advice, self.check):
            widget.setVisible(unsure > 0)
        for button, primary in ((self.check, True), (self.review, not unsure)):
            button.setObjectName("primary" if primary else "")
            button.style().unpolish(button)
            button.style().polish(button)
        self.empty.setVisible(bool(empty))
        total = clock(sum(empty))[:-3]
        self.empty_text.setText(
            tr("1 empty scene left out, {time}", time=total)
            if len(empty) == 1
            else tr("{count} empty scenes left out, {time} in total", count=len(empty), time=total)
        )
        self.quiet.setVisible(self.quiet_start is not None)
        time = clock(self.quiet_start or 0)[:-3]
        self.question.setText(
            tr("Hardly anything happens before {time}. Let the film begin there?", time=time)
        )
        self.begin_later.setText(tr("Start at {time}", time=time))

    def dismiss(self):
        focus = self.editor.focusWidget()
        if not self.isHidden() and focus is not None and self.isAncestorOf(focus):
            self.editor.clip_list.view.setFocus()
        self.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
        else:
            super().keyPressEvent(event)

    def leave_for(self, name):
        """Show the first clip of a filter; without a current clip the list goes there itself."""
        self.dismiss()
        self.editor.clip_list.select(-1)
        self.editor.clip_list.choose(name)

    def check_first(self):
        self.leave_for("check")

    def review_all(self):
        self.leave_for("all")
        self.editor.viewer.jump_start()  # not to a beginning that has been left out

    def remove_beginning(self):
        self.editor.analysis.begin_at(self.quiet_start)
        self.open()
