"""Everything about an export in one place: folder, name, format, encoding, size, quality."""

import os
import shutil
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
)

from orbicut.i18n import tr
from orbicut.media.export import CODECS, FORMATS, SIZES, available_codecs


def free_path(path: Path) -> Path:
    """The path itself, or with the first number that is not taken."""
    number, candidate = 2, path
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{number}{path.suffix}")
        number += 1
    return candidate


class ExportDialog(QDialog):
    def __init__(self, window, name, length, settings=None):
        super().__init__(window)
        self.settings = settings  # keeps the last choices; without it nothing is stored
        self.setWindowTitle(tr("Export"))
        self.setMinimumWidth(520)
        form = QFormLayout(self)
        form.setContentsMargins(20, 18, 20, 18)
        form.setVerticalSpacing(12)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        movies = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
        folder = self.stored("folder", movies)
        self.folder = QLineEdit(folder if Path(folder).is_dir() else movies)
        choose = QPushButton(tr("Choose …"))
        choose.setAutoDefault(False)  # Enter starts the export
        choose.clicked.connect(self.choose_folder)
        row = QHBoxLayout()
        row.addWidget(self.folder, 1)
        row.addWidget(choose)
        label = QLabel(tr("Folder"))
        label.setBuddy(self.folder)
        form.addRow(label, row)
        self.name = QLineEdit(name)
        form.addRow(tr("File name"), self.name)
        self.format = self.choice(
            form,
            "format",
            tr("Format"),
            {
                ".mp4": tr("MP4 · plays almost everywhere"),
                ".mkv": tr("MKV · for media players and archives"),
            },
        )
        self.codec = self.choice(
            form,
            "codec",
            tr("Encoding"),
            {
                "h264": tr("H.264 · fast, for every device"),
                "h265": tr("H.265 · smaller files, for newer devices"),
                "av1": tr("AV1 · smaller files, for recent devices only"),
            },
        )
        # Without FFmpeg the export itself explains what is missing.
        missing = CODECS.keys() - available_codecs() if shutil.which("ffmpeg") else ()
        for index in range(self.codec.count()):
            if self.codec.itemData(index) in missing:
                self.codec.model().item(index).setEnabled(False)
                text = tr("not in the installed FFmpeg")
                self.codec.setItemText(index, f"{self.codec.itemText(index)} ({text})")
        if self.codec.currentData() in missing:
            self.codec.setCurrentIndex(0)
        sizes = {"1080p": "Full HD · 1920 × 1080", "4k": "4K · 3840 × 2160"}
        self.resolution = self.choice(form, "resolution", tr("Resolution"), sizes)
        self.quality = self.choice(
            form,
            "quality",
            tr("Quality"),
            {"standard": tr("Standard"), "high": tr("High"), "small": tr("Small file")},
        )
        self.note = QLabel()
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        # Two lines at any time, so that the dialog does not jump while typing.
        self.note.setMinimumHeight(2 * self.note.fontMetrics().lineSpacing() + 4)
        self.length = length
        form.addRow(self.note)
        buttons = QDialogButtonBox()
        self.start = buttons.addButton(tr("Export"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.start.setObjectName("primary")
        self.start.setDefault(True)
        cancel = buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        cancel.setAutoDefault(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.folder.textChanged.connect(self.check)
        self.name.textChanged.connect(self.check)
        self.format.currentIndexChanged.connect(self.check)
        self.check()
        self.name.setFocus()
        self.name.selectAll()

    def stored(self, name, default):
        return self.settings.value(f"export/{name}", default) if self.settings else default

    def choice(self, form, name, label, options):
        box = QComboBox()
        for key, text in options.items():
            box.addItem(text, key)
        box.setCurrentIndex(max(0, box.findData(self.stored(name, None))))
        form.addRow(label, box)
        return box

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, tr("Folder"), self.folder.text())
        if folder:
            self.folder.setText(folder)

    def target(self):
        """A path that is still free; existing files are never overwritten."""
        name = self.name.text().strip()
        if Path(name).suffix.lower() in FORMATS:
            name = name[: -len(Path(name).suffix)]
        return free_path(Path(self.folder.text()).expanduser() / (name + self.format.currentData()))

    def check(self):
        """Explain what will be written, or why that is not possible yet."""
        folder, name = Path(self.folder.text()).expanduser(), self.name.text().strip()
        problem = None
        if not self.folder.text().strip() or not folder.is_dir():
            problem = tr("This folder does not exist")
        elif not os.access(folder, os.W_OK):
            problem = tr("No permission to write to this folder")
        elif not name or name.startswith(".") or set(name) & set('/\\:*?"<>|'):
            problem = tr("Please enter a file name without special characters")
        self.start.setEnabled(problem is None)
        if problem:
            self.note.setText(problem)
            return
        target = self.target()
        self.note.setText(
            tr("Film of {length} · will be saved as {name}", length=self.length, name=target.name)
        )

    def options(self):
        return (
            SIZES[self.resolution.currentData()],
            self.codec.currentData(),
            self.quality.currentData(),
        )

    def accept(self):
        self.check()  # the folder may be gone by now
        if not self.start.isEnabled():
            return
        if self.settings:
            self.settings.setValue("export/folder", self.folder.text())
            for name in ("format", "codec", "resolution", "quality"):
                self.settings.setValue(f"export/{name}", getattr(self, name).currentData())
        super().accept()
