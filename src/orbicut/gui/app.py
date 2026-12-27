"""Startup of the desktop application."""

import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QSettings, QStandardPaths
from PySide6.QtWidgets import QApplication

from orbicut.gui.theme import apply_theme
from orbicut.gui.window import Window
from orbicut.i18n import tr
from orbicut.media.panoramas import PanoramaCache


def launch():
    app = QApplication(sys.argv)
    apply_theme(app)
    data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    folder = Path(data) / "Orbicut"
    folder.mkdir(parents=True, exist_ok=True)
    settings = QSettings(str(folder / "settings.ini"), QSettings.Format.IniFormat)
    data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericCacheLocation)
    window = Window(settings, PanoramaCache(Path(data) / "Orbicut" / "thumbs"))
    window.show()
    lock = QLockFile(str(folder / "autosave.lock"))
    lock.setStaleLockTime(0)  # only a crashed owner makes it stale, not a long session
    if lock.tryLock(0):
        window.recovery.start(folder / "autosave.orbicut.json")
    else:
        text = tr("Orbicut is already running · no automatic backup in this window")
        window.status.setText(text, stay=True)
    sys.exit(app.exec())
