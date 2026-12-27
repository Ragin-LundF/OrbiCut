"""List of all keys of the editor."""

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QDialogButtonBox, QGridLayout, QLabel

from orbicut.gui.dialog_parts import OptionsDialog, line
from orbicut.i18n import tr


def keys(*sequences):
    """As they are named on this system and in the chosen language."""
    form = QKeySequence.SequenceFormat.NativeText
    return "  /  ".join(QKeySequence(sequence).toString(form) for sequence in sequences)


class ShortcutsDialog(OptionsDialog):
    def __init__(self, window):
        super().__init__(window, tr("Keyboard shortcuts"), tr("Keyboard shortcuts"), 460)
        table = QGridLayout()
        table.setHorizontalSpacing(24)
        table.setVerticalSpacing(4)
        table.setColumnStretch(1, 1)
        for row, (pressed, effect) in enumerate(
            (
                (keys("Space"), tr("Play or pause")),
                (keys("S"), tr("Stop and return to where playing began")),
                (keys("Left", "Right"), tr("1 s back / forward (Shift: 5 s)")),
                (keys("J", "L"), tr("Back or forward 30 seconds")),
                (keys(",", "."), tr("Previous / next chapter")),
                (keys("Home", "Shift+J"), tr("Go to the start")),
                (keys("End", "Shift+L"), tr("Go to the end")),
                (keys("Up", "Down"), tr("Previous / next clip")),
                (keys("N"), tr("Next clip to check")),
                (keys("Return"), tr("Keep clip and go on")),
                (keys("E", "Backspace", "Delete"), tr("Remove or restore clip")),
                (keys("A"), tr("Settings of this clip (not in full screen)")),
                (keys("I", "O"), tr("Clip begins / ends here")),
                (keys("K"), tr("Set keyframe")),
                (keys("G"), tr("Follow group")),
                (keys("X"), tr("Cut out a part")),
                (keys("+", "-"), tr("Timeline larger / smaller")),
                (keys("F"), tr("Full screen on / off")),
                (keys("Esc"), tr("Cancel a cut or leave full screen")),
                (keys(QKeySequence.StandardKey.Undo), tr("Undo")),
                (keys(QKeySequence.StandardKey.Redo), tr("Redo")),
                (keys(QKeySequence.StandardKey.Save), tr("Save")),
                (keys("?"), tr("This help")),
            )
        ):
            name = QLabel(pressed)
            name.setStyleSheet("font-weight: 600;")
            table.addWidget(name, row, 0)
            table.addWidget(QLabel(effect), row, 1)
        self.body.addLayout(table)
        self.body.addStretch(1)
        buttons = QDialogButtonBox()
        buttons.setContentsMargins(24, 12, 24, 16)
        close = buttons.addButton(tr("Close"), QDialogButtonBox.ButtonRole.RejectRole)
        close.setDefault(True)
        buttons.rejected.connect(self.reject)
        self.layout().addWidget(line())
        self.layout().addWidget(buttons)
        self.fit()  # a dialog without a size would be shrunk again when it is shown
