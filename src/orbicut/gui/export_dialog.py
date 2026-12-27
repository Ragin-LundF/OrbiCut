"""Everything about an export in one place: folder, name, format, encoding, size, quality."""

import os
import shutil
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from orbicut.gui.controls import ButtonRow, muted
from orbicut.gui.dialog_parts import OptionsDialog
from orbicut.gui.widgets import clock
from orbicut.i18n import tr
from orbicut.media.export import (
    CODECS,
    FORMATS,
    SIZES,
    SOUND_BITRATE,
    available_codecs,
    usual_bitrate,
)


def free_path(path: Path) -> Path:
    """The path itself, or with the first number that is not taken."""
    number, candidate = 2, path
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{number}{path.suffix}")
        number += 1
    return candidate


FORMAT_TEXTS = {
    ".mp4": "MP4 · plays almost everywhere",
    ".mkv": "MKV · for media players and archives",
}
CODEC_TEXTS = {
    "h264": "H.264 · fast, for every device",
    "h265": "H.265 · smaller files, for newer devices",
    "av1": "AV1 · smaller files, for recent devices only",
}
SIZE_TEXTS = {"1080p": "Full HD · 1920 × 1080", "4k": "4K · 3840 × 2160"}
SIZE_NAMES = {"1080p": "1080p", "4k": "4K"}
QUALITY_TEXTS = {"standard": "Standard", "high": "High", "small": "Small file"}


def short(text: str) -> str:
    """The name of an option without its explanation."""
    return text.split(" · ")[0]


class ExportDialog(OptionsDialog):
    def __init__(self, window, name, length, settings=None, active=True, unchecked=0, fps=24):
        """``length``: seconds of film; ``active``: any clip is in the film; ``unchecked``: clips still to be looked at."""
        super().__init__(window, tr("Export"), tr("Export film"), 520)
        self.settings = settings  # keeps the last choices; without it nothing is stored
        self.length, self.fps = length, fps
        self.active = active
        movies = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
        folder = self.stored("folder", movies)
        self.folder = QLineEdit(folder if Path(folder).is_dir() else movies)
        choose = QPushButton(tr("Choose …"))
        choose.setAutoDefault(False)  # Enter starts the export
        choose.clicked.connect(self.choose_folder)
        self.add_pair(tr("Folder"), self.folder, choose)
        self.name = QLineEdit(name)
        self.ending = QLabel()
        self.add_pair(tr("File name"), self.name, self.ending)
        self.add_note()
        self.add_options()
        if unchecked:
            text = tr(
                "{count} clips have not been checked yet. You can export anyway.",
                count=unchecked,
            )
            warning = QLabel(f"!  {text}")
            warning.setObjectName("warning")
            warning.setWordWrap(True)
            self.body.addWidget(warning)
        self.add_buttons(tr("Export"))
        for field in (self.folder, self.name):
            field.textChanged.connect(self.check)
        self.format.changed.connect(self.check)
        for row in (self.codec, self.resolution, self.quality):
            row.changed.connect(self.suggest_bitrate)
        for button in self.quality.buttons.values():
            button.clicked.connect(self.suggest_bitrate)  # also back to the chosen one
        self.bitrate.valueChanged.connect(self.check)
        self.check()
        self.name.setFocus()
        self.name.selectAll()

    def add_pair(self, label, field, beside):
        self.add_label(label, field)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(field, 1)
        row.addWidget(beside)
        self.body.addLayout(row)

    def add_options(self):
        content = QWidget()
        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(4)
        self.format_hint, self.codec_hint = muted(), muted()
        self.format = self.choice(rows, "format", tr("Format"), FORMAT_TEXTS, short)
        rows.addWidget(self.format_hint)
        self.codec = self.choice(rows, "codec", tr("Encoding"), CODEC_TEXTS, short)
        rows.addWidget(self.codec_hint)
        self.resolution = self.choice(rows, "resolution", tr("Resolution"), SIZE_TEXTS)
        self.quality = self.choice(rows, "quality", tr("Quality"), QUALITY_TEXTS)
        heading = muted(tr("Bitrate"))
        heading.setContentsMargins(0, 8, 0, 0)
        rows.addWidget(heading)
        self.bitrate = QDoubleSpinBox()
        self.bitrate.setRange(0.5, 200)
        self.bitrate.setDecimals(1)
        self.bitrate.setSuffix(" Mbit/s")
        self.bitrate.setAccessibleName(tr("Bitrate"))
        self.bitrate.installEventFilter(self)
        rows.addWidget(self.bitrate)
        rows.addWidget(muted(tr("Set by the quality; more looks better and needs more space")))
        # Without FFmpeg the export itself explains what is missing.
        gone = CODECS.keys() - available_codecs() if shutil.which("ffmpeg") else ()
        self.missing = [key for key in CODEC_TEXTS if key in gone]
        for key in self.missing:
            self.codec.buttons[key].setEnabled(False)
        if self.codec.chosen() in self.missing:
            self.codec.choose("h264")
        own = self.settings.value("export/bitrate", 0.0, float) if self.settings else 0
        self.bitrate.setValue(own or self.usual())
        self.disclosure = self.add_disclosure(content)

    def usual(self):
        chosen = (row.chosen() for row in (self.resolution, self.codec, self.quality))
        return usual_bitrate(*chosen, self.fps)

    def suggest_bitrate(self):
        self.bitrate.setValue(self.usual())
        self.check()

    def number(self, value):
        """Without needless zeros."""
        return self.locale().toString(float(value), "g", 4)

    def size(self):
        """Of the finished file."""
        megabytes = (self.bitrate.value() + SOUND_BITRATE) * self.length / 8
        if megabytes < 1000:
            return f"{max(1, round(megabytes))} MB"
        return f"{self.number(round(megabytes / 1000, 1))} GB"

    def stored(self, name, default):
        return self.settings.value(f"export/{name}", default) if self.settings else default

    def choice(self, rows, name, label, options, shown=str):
        row = ButtonRow(
            {key: shown(tr(text)) for key, text in options.items()}, self.stored(name, None)
        )
        for button in row.buttons.values():
            button.setAccessibleDescription(label)
        heading = muted(label)
        heading.setContentsMargins(0, 8, 0, 0)
        rows.addWidget(heading)
        rows.addWidget(row)
        return row

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, tr("Folder"), self.folder.text())
        if folder:
            self.folder.setText(folder)

    def target(self):
        """A path that is still free; existing files are never overwritten."""
        name = self.name.text().strip()
        if Path(name).suffix.lower() in FORMATS:
            name = name[: -len(Path(name).suffix)]
        return free_path(Path(self.folder.text()).expanduser() / (name + self.format.chosen()))

    def check(self):
        """Explain what will be written, or why that is not possible yet."""
        ending, codec = self.format.chosen(), self.codec.chosen()
        self.ending.setText(ending)
        self.format_hint.setText(tr(FORMAT_TEXTS[ending]))
        hint = tr(CODEC_TEXTS[codec])
        if self.missing:
            names = ", ".join(short(CODEC_TEXTS[key]) for key in self.missing)
            hint += f"\n{names} · {tr('not in the installed FFmpeg')}"
        self.codec_hint.setText(hint)
        parts = [
            short(FORMAT_TEXTS[ending]),
            short(CODEC_TEXTS[codec]),
            SIZE_NAMES[self.resolution.chosen()],
        ]
        if self.bitrate.value() == self.usual():
            parts.append(tr(QUALITY_TEXTS[self.quality.chosen()]))
        parts.append(f"{self.number(self.bitrate.value())} Mbit/s")
        self.disclosure.describe(" · ".join(parts))
        folder, name = Path(self.folder.text()).expanduser(), self.name.text().strip()
        problem = saved = None
        if not self.active:
            problem = tr("No clips are active. Restore at least one clip.")
        elif not self.folder.text().strip() or not folder.is_dir():
            problem = tr("This folder does not exist")
        elif not os.access(folder, os.W_OK):
            problem = tr("No permission to write to this folder")
        elif not name or name.startswith(".") or set(name) & set('/\\:*?"<>|'):
            problem = tr("Please enter a file name without special characters")
        else:
            saved = tr(
                "Film of {length} · about {size} · will be saved as {name}",
                length=clock(self.length),
                size=self.size(),
                name=self.target().name,
            )
        self.explain(problem, saved)

    def options(self):
        return (
            SIZES[self.resolution.chosen()],
            self.codec.chosen(),
            self.bitrate.value(),
        )

    def accept(self):
        self.check()  # the folder may be gone by now
        if not self.start.isEnabled():
            return
        if self.settings:
            self.settings.setValue("export/folder", self.folder.text())
            for name in ("format", "codec", "resolution", "quality"):
                self.settings.setValue(f"export/{name}", getattr(self, name).chosen())
            # Only an own choice; otherwise the next film gets what suits it.
            own = self.bitrate.value() != self.usual()
            self.settings.setValue("export/bitrate", self.bitrate.value() if own else 0.0)
        super().accept()
