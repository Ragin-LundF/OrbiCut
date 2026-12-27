"""Settings beside the picture: analysis, camera and the selected clip."""

from dataclasses import replace
from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from orbicut.project.model import Rules, angle_delta

VIEW_TEXTS = {"normal": "Normal", "planet": "Tiny planet"}
TRANSITION_TEXTS = {
    "cut": "Cut",
    "fade": "Crossfade",
    "whip": "Whip pan",
    "planet": "Planet flight",
}
OPENING_TEXTS = {"planet": "Planet flight", "fade": "Fade in", "cut": "None"}


class Sidebar(QVBoxLayout):
    rules_changed = Signal()
    lens_changed = Signal()  # visible at once, without a new analysis
    opening_changed = Signal()
    yaw_chosen = Signal(float)
    trim_chosen = Signal(bool)  # the selected clip begins (False) or ends (True) here
    clip_changed = Signal(str, object)  # name and value of a setting of the selected clip

    def __init__(self, texts, window):
        super().__init__()
        self.setSpacing(12)
        self.texts = texts
        self.fields = {}
        form = self.card("Analysis")
        self.rule(form, "sample_seconds", "Sample every", " s", 0.1, 10)
        self.rule(form, "min_clip_seconds", "Min. clip length", " s", 0.1, 60)
        self.rule(form, "max_clip_seconds", "Max. clip length", " s", 0.1, 120)
        self.rule(form, "max_pan_speed", "Max. pan speed", " °/s", 0.5, 60)
        self.rule(form, "max_shot_seconds", "Cut after", " s", 1, 600)
        self.rule(form, "planet_every_seconds", "Tiny planet every", " s", 0, 3600)
        texts.text(self.fields["planet_every_seconds"].setSpecialValueText, "off")
        self.front = QCheckBox()
        texts.text(self.front.setText, "Prefer groups from the front")
        texts.text(
            self.front.setToolTip, "Finds out where groups come from and rarely shows their backs"
        )
        self.front.toggled.connect(lambda _: self.rules_changed.emit())
        form.addRow(self.front)
        form = self.card("Camera · all clips")
        for name, label, low, high in (
            ("fov", "Field of view", 20, 140),
            ("pitch", "Tilt", -60, 60),
        ):
            self.rule(form, name, label, " °", low, high)
            self.fields[name].valueChanged.connect(lambda _: self.lens_changed.emit())
        self.opening = QComboBox()
        for index, (key, text) in enumerate(OPENING_TEXTS.items()):
            self.opening.addItem("", key)
            texts.text(partial(self.opening.setItemText, index), text)
        texts.text(self.opening.setToolTip, "How the film begins, whichever clip comes first")
        self.opening.currentIndexChanged.connect(lambda _: self.opening_changed.emit())
        self.add_row(form, "Opening", self.opening)
        form = self.card("Selected clip")
        self.yaw = self.number(form, "Direction", " °", -180, 180, 0)
        self.apply = QPushButton()
        texts.text(self.apply.setText, "Apply direction")
        self.apply.clicked.connect(lambda: self.yaw_chosen.emit(self.yaw.value()))
        form.addRow(self.apply)
        self.zoom = self.number(form, "Zoom", " ×", 0.5, 4, 1)
        self.zoom.setSingleStep(0.1)
        self.zoom.valueChanged.connect(lambda value: self.clip_changed.emit("zoom", value))
        self.view = self.choice(form, "view", "View", VIEW_TEXTS)
        self.transition = self.choice(form, "transition", "Transition", TRANSITION_TEXTS)
        texts.text(self.transition.setToolTip, "How the selected clip begins")
        row = QHBoxLayout()
        self.trims = []
        for at_end, text, key, tip in (
            (False, "Begin here  (I)", "I", "The selected clip begins with the picture shown"),
            (True, "End here  (O)", "O", "The selected clip ends with the picture shown"),
        ):
            button = QPushButton()
            texts.text(button.setText, text)
            texts.text(button.setToolTip, tip)
            button.clicked.connect(lambda _, at_end=at_end: self.trim_chosen.emit(at_end))
            QShortcut(QKeySequence(key), window, button.click)
            row.addWidget(button)
            self.trims.append(button)
        form.addRow(row)
        self.show_rules(Rules())
        self.addStretch()

    def card(self, title):
        """Add a titled panel and return the form for its rows."""
        frame = QFrame()
        frame.setObjectName("card")
        frame.setFixedWidth(290)
        form = QFormLayout(frame)
        form.setContentsMargins(16, 14, 16, 16)
        form.setVerticalSpacing(9)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        heading = QLabel()
        heading.setObjectName("heading")
        self.texts.text(heading.setText, title)
        form.addRow(heading)
        self.addWidget(frame)
        return form

    def add_row(self, form, label, widget):
        name = QLabel()
        name.setBuddy(widget)
        self.texts.text(name.setText, label)
        widget.setMinimumHeight(28)
        form.addRow(name, widget)

    def number(self, form, label, unit, low, high, value):
        field = QDoubleSpinBox()
        field.setRange(low, high)
        field.setSuffix(unit)
        field.setValue(value)
        self.add_row(form, label, field)
        return field

    def rule(self, form, name, label, unit, low, high):
        field = self.number(form, label, unit, low, high, getattr(Rules(), name))
        field.valueChanged.connect(lambda _: self.rules_changed.emit())
        self.fields[name] = field

    def choice(self, form, name, label, options):
        box = QComboBox()
        for index, (key, text) in enumerate(options.items()):
            box.addItem("", key)
            self.texts.text(partial(box.setItemText, index), text)
        box.currentIndexChanged.connect(lambda _: self.clip_changed.emit(name, box.currentData()))
        self.add_row(form, label, box)
        return box

    def rules(self, current):
        values = {name: field.value() for name, field in self.fields.items()}
        return replace(
            current,
            **values,
            prefer_front=self.front.isChecked(),
            opening=self.opening.currentData(),
        )

    def show_rules(self, rules):
        for name, field in self.fields.items():
            field.blockSignals(True)
            field.setValue(getattr(rules, name))
            field.blockSignals(False)
        for widget in (self.front, self.opening):
            widget.blockSignals(True)
        self.front.setChecked(rules.prefer_front)
        self.opening.setCurrentIndex(self.opening.findData(rules.opening))
        for widget in (self.front, self.opening):
            widget.blockSignals(False)

    def show_clip(self, clip):
        self.yaw.setValue(angle_delta(clip.yaw_at(clip.start), 0))
        for widget in (self.zoom, self.view, self.transition):
            widget.blockSignals(True)
        self.zoom.setValue(clip.zoom)
        self.view.setCurrentIndex(self.view.findData(clip.view))
        self.transition.setCurrentIndex(self.transition.findData(clip.transition))
        for widget in (self.zoom, self.view, self.transition):
            widget.blockSignals(False)

    def set_enabled(self, rules, clip, first):
        for field in (*self.fields.values(), self.front, self.opening):
            field.setEnabled(rules)
        for widget in (self.yaw, self.apply, self.zoom, self.view, self.transition, *self.trims):
            widget.setEnabled(clip)
        if first:
            self.transition.setEnabled(False)  # the opening of the film takes its place
