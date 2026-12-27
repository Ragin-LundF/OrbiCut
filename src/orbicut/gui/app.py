"""Startup of the desktop application."""

import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QSettings, QStandardPaths
from PySide6.QtWidgets import QApplication

from orbicut.gui.theme import apply_theme
from orbicut.gui.window import Window
from orbicut.i18n import tr


def launch():
    app = QApplication(sys.argv)
    apply_theme(app)
    data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    folder = Path(data) / "Orbicut"
    folder.mkdir(parents=True, exist_ok=True)
    window = Window(QSettings(str(folder / "settings.ini"), QSettings.Format.IniFormat))
    window.show()
    lock = QLockFile(str(folder / "autosave.lock"))
    lock.setStaleLockTime(0)  # only a crashed owner makes it stale, not a long session
    if lock.tryLock(0):
        window.recovery.start(folder / "autosave.orbicut.json")
    else:
        window.status.setText(tr("Orbicut is already running · no automatic backup in this window"))
    sys.exit(app.exec())
