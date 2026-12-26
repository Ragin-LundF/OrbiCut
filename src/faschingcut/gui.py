import sys

import cv2
from PySide6.QtCore import QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from faschingcut.domain import Clip, Keyframe, Project, Rules
from faschingcut.export import export
from faschingcut.pipeline import analyze, probe
from faschingcut.vision import perspective


class Worker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(int)

    def __init__(self, action):
        super().__init__()
        self.action = action

    def run(self):
        try:
            self.completed.emit(self.action(self.progress.emit))
        except Exception as exc:  # noqa: BLE001 - report unexpected failures across thread boundary
            self.failed.emit(str(exc))


class Timeline(QWidget):
    seek = Signal(float)

    def __init__(self):
        super().__init__()
        self.project = None
        self.setMinimumHeight(78)
        self.setToolTip("Klicken zum Suchen; Clips unten aktivieren oder deaktivieren")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#18202d"))
        if not self.project:
            painter.setPen(QColor("white"))
            painter.drawText(16, 40, "Timeline · zuerst ein 360°-Video öffnen")
            return
        for clip in self.project.clips:
            x = clip.start / self.project.duration * self.width()
            width = (clip.end - clip.start) / self.project.duration * self.width()
            painter.fillRect(
                QRectF(x + 1, 8, max(1, width - 2), 60),
                QColor("#237c76" if clip.enabled else "#454b55"),
            )
            painter.setPen(QColor("white"))
            painter.drawText(
                QRectF(x + 6, 12, max(1, width - 12), 50),
                Qt.AlignmentFlag.AlignLeft,
                f"{clip.start:.1f}–{clip.end:.1f}s",
            )

    def mousePressEvent(self, event):
        if self.project:
            self.seek.emit(event.position().x() / self.width() * self.project.duration)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.project = None
        self.worker = None
        self.cap = None
        self.dirty = False
        self.setWindowTitle("FaschingCut · lokaler 360°-Editor · Prototyp")
        self.resize(1100, 850)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        self.buttons = []
        for text, action in [
            ("Video öffnen", self.open_video),
            ("Projekt laden", self.load),
            ("Analysieren", self.analyze_video),
            ("Speichern", self.save),
            ("MP4 exportieren", self.render),
        ]:
            button = QPushButton(text)
            button.clicked.connect(action)
            toolbar.addWidget(button)
            self.buttons.append(button)
        layout.addWidget(
            QLabel(
                "1 Video öffnen   →   2 Regeln wählen / analysieren   →   "
                "3 Clips prüfen   →   4 Speichern / exportieren"
            )
        )
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        self.preview = QLabel("Gestitchtes 2:1-Panorama öffnen")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(640, 360)
        self.preview.setStyleSheet("background: #101723; color: #c9d6e8")
        body.addWidget(self.preview, 1)
        form = QFormLayout()
        body.addLayout(form)
        self.fields = {}
        specs = [
            ("sample_seconds", "Analyseintervall (s)", 0.1, 10, 1),
            ("min_clip_seconds", "Min. Clip (s)", 0.1, 60, 2),
            ("max_clip_seconds", "Max. Clip (s)", 0.1, 120, 8),
            ("group_gap_degrees", "Gruppendistanz (°)", 1, 180, 25),
            ("smoothing", "Kameraglättung (α)", 0.01, 1, 0.35),
            ("fov", "Sichtfeld (°)", 20, 140, 90),
        ]
        for key, label, low, high, value in specs:
            field = QDoubleSpinBox()
            field.setRange(low, high)
            field.setValue(value)
            field.valueChanged.connect(self.rules_changed)
            self.fields[key] = field
            form.addRow(label, field)
        self.yaw = QDoubleSpinBox()
        self.yaw.setRange(-180, 180)
        form.addRow("Manuelle Blickrichtung (°)", self.yaw)
        apply = QPushButton("Blickrichtung für gewählten Clip")
        apply.clicked.connect(self.apply_yaw)
        self.buttons.append(apply)
        form.addRow(apply)
        self.time_label = QLabel("0.00 s")
        layout.addWidget(self.time_label)
        playback = QHBoxLayout()
        self.play = QPushButton("▶ Vorschau (ohne Ton)")
        self.play.clicked.connect(self.toggle_play)
        self.buttons.append(self.play)
        playback.addWidget(self.play)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.valueChanged.connect(self.show_frame)
        playback.addWidget(self.slider, 1)
        layout.addLayout(playback)
        self.timeline = Timeline()
        self.timeline.seek.connect(lambda t: self.slider.setValue(int(t * 1000)))
        layout.addWidget(self.timeline)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Export", "Start (s)", "Ende (s)", "Vorschlag"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemChanged.connect(self.toggle_clip)
        self.table.cellClicked.connect(self.select_clip)
        self.table.setMaximumHeight(180)
        layout.addWidget(self.table)
        self.status = QLabel("Bereit · HOG-Gruppenvorschläge benötigen manuelle Prüfung")
        layout.addWidget(self.status)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)

    def rules(self):
        rules = Rules(**{key: field.value() for key, field in self.fields.items()})
        rules.validate()
        return rules

    def rules_changed(self):
        if self.project:
            self.dirty = True
            self.status.setText(
                "Regeln geändert · Schnittlängen erst nach erneuter Analyse wirksam"
            )

    def guard_discard(self):
        return (
            not self.dirty
            or QMessageBox.question(
                self, "Ungespeicherte Änderungen", "Ungespeicherte Änderungen verwerfen?"
            )
            == QMessageBox.StandardButton.Yes
        )

    def open_video(self):
        if not self.guard_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "360°-Video öffnen", "", "Video (*.mp4 *.mov *.mkv *.avi)"
        )
        if path:
            try:
                duration, fps = probe(path)
                project = Project(
                    path,
                    duration,
                    fps,
                    self.rules(),
                    [Clip(0, duration, "Noch nicht analysiert", [Keyframe(0, 0)])],
                )
                self.set_project(project)
                self.dirty = True
            except (ValueError, TypeError, KeyError, OSError, RuntimeError, cv2.error) as exc:
                self.error(str(exc))

    def set_project(self, project):
        self.timer.stop()
        self.play.setText("▶ Vorschau (ohne Ton)")
        self.project = project
        if self.cap:
            self.cap.release()
        self.cap = cv2.VideoCapture(project.source)
        for key, field in self.fields.items():
            field.blockSignals(True)
            field.setValue(getattr(project.rules, key))
            field.blockSignals(False)
        self.table.blockSignals(True)
        self.table.setRowCount(len(project.clips))
        for row, clip in enumerate(project.clips):
            check = QTableWidgetItem()
            check.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsSelectable
            )
            check.setCheckState(Qt.CheckState.Checked if clip.enabled else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, check)
            for col, value in enumerate([f"{clip.start:.2f}", f"{clip.end:.2f}", clip.label], 1):
                self.table.setItem(row, col, QTableWidgetItem(value))
        self.table.blockSignals(False)
        self.timeline.project = project
        self.timeline.update()
        self.slider.setRange(0, max(0, int((project.duration - 1 / project.fps) * 1000)))
        self.slider.setValue(0)
        self.show_frame()
        self.dirty = False
        self.status.setText(
            f"{len(project.clips)} Clips · {project.duration:.1f}s · {project.source}"
        )

    def show_frame(self):
        if not self.project or not self.cap:
            return
        time = self.slider.value() / 1000
        clip = next((c for c in self.project.clips if c.start <= time < c.end), None)
        self.cap.set(cv2.CAP_PROP_POS_MSEC, time * 1000)
        ok, frame = self.cap.read()
        if ok:
            view = perspective(frame, clip.yaw_at(time) if clip else 0, self.fields["fov"].value())
            rgb = cv2.cvtColor(view, cv2.COLOR_BGR2RGB)
            image = QImage(
                rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format.Format_RGB888
            ).copy()
            self.preview.setPixmap(QPixmap.fromImage(image))
            self.time_label.setText(f"{time:.2f} / {self.project.duration:.2f} s")

    def select_clip(self, row, column):
        self.slider.setValue(int(self.project.clips[row].start * 1000))

    def toggle_clip(self, item):
        if self.project and item.column() == 0:
            self.project.clips[item.row()].enabled = item.checkState() == Qt.CheckState.Checked
            self.timeline.update()
            self.dirty = True

    def apply_yaw(self):
        row = self.table.currentRow()
        if self.project and row >= 0:
            clip = self.project.clips[row]
            clip.keyframes = [Keyframe(clip.start, self.yaw.value())]
            self.dirty = True
            self.show_frame()

    def toggle_play(self):
        if not self.project:
            return
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText("▶ Vorschau (ohne Ton)")
        else:
            self.timer.start(max(1, round(1000 / self.project.fps)))
            self.play.setText("Ⅱ Pause")

    def advance(self):
        value = self.slider.value() + max(1, round(1000 / self.project.fps))
        if value > self.slider.maximum():
            self.toggle_play()
        else:
            self.slider.setValue(value)

    def run_job(self, action, callback):
        self.timer.stop()
        self.play.setText("▶ Vorschau (ohne Ton)")
        self.set_busy(True)
        self.worker = Worker(action)
        self.worker.completed.connect(callback)
        self.worker.failed.connect(self.error)
        self.worker.progress.connect(lambda n: self.status.setText(f"Analyse {n}%"))
        self.worker.finished.connect(lambda: self.set_busy(False))
        self.status.setText("Verarbeitung läuft …")
        self.worker.start()

    def set_busy(self, busy):
        for button in self.buttons:
            button.setEnabled(not busy)
        for field in self.fields.values():
            field.setEnabled(not busy)
        self.table.setEnabled(not busy)
        self.yaw.setEnabled(not busy)

    def analyze_video(self):
        if self.project:
            if not self.guard_discard():
                return
            try:
                source, rules = self.project.source, self.rules()
                self.run_job(
                    lambda progress: analyze(source, rules, progress=progress), self.analysis_done
                )
            except (ValueError, TypeError, KeyError, OSError, RuntimeError, cv2.error) as exc:
                self.error(str(exc))

    def analysis_done(self, project):
        self.set_project(project)
        self.dirty = True

    def save(self):
        if self.project:
            path, _ = QFileDialog.getSaveFileName(
                self, "Projekt speichern", "projekt.fc.json", "Projekt (*.json)"
            )
            if path:
                try:
                    self.project.rules = self.rules()
                    self.project.save(path)
                    self.dirty = False
                    self.status.setText(f"Gespeichert: {path}")
                except (ValueError, TypeError, KeyError, OSError, RuntimeError, cv2.error) as exc:
                    self.error(str(exc))

    def load(self):
        if not self.guard_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Projekt laden", "", "Projekt (*.json)")
        if path:
            try:
                project = Project.load(path)
                probe(project.source)
                self.set_project(project)
            except (ValueError, TypeError, KeyError, OSError, RuntimeError, cv2.error) as exc:
                self.error(str(exc))

    def render(self):
        if self.project:
            path, _ = QFileDialog.getSaveFileName(
                self, "MP4 exportieren (neuer Dateiname)", "schnitt.mp4", "Video (*.mp4)"
            )
            if path:
                try:
                    import copy

                    project = copy.deepcopy(self.project)
                    project.rules = self.rules()
                    self.run_job(
                        lambda progress: export(project, path),
                        lambda _: self.status.setText(f"Export abgeschlossen: {path}"),
                    )
                except (ValueError, TypeError, KeyError, OSError, RuntimeError, cv2.error) as exc:
                    self.error(str(exc))

    def error(self, message):
        self.status.setText(message)
        QMessageBox.warning(self, "FaschingCut", message)

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(
                self, "Verarbeitung läuft", "Bitte Verarbeitung vor dem Schließen abwarten."
            )
            event.ignore()
        elif not self.guard_discard():
            event.ignore()
        else:
            self.timer.stop()
            if self.cap:
                self.cap.release()
            event.accept()


def launch():
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())
