"""What the analysis should do, asked right before it starts."""

from dataclasses import replace

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QCheckBox, QDoubleSpinBox, QFormLayout, QWidget

from orbicut.gui.controls import ValueSlider, muted
from orbicut.gui.dialog_parts import OptionsDialog
from orbicut.i18n import tr


class AnalysisDialog(OptionsDialog):
    def __init__(self, window, rules, again=False):
        super().__init__(window, tr("Analysis"), tr("Analysis"), 480)
        self.before = rules
        self.front = self.option(
            rules.prefer_front,
            tr("Prefer groups from the front"),
            tr("Finds out where groups come from and rarely shows their backs"),
        )
        self.skip_empty = self.option(
            rules.skip_empty,
            tr("Leave out empty scenes"),
            tr(
                "Removes stretches of 12 seconds or more in which nothing happens; "
                "they stay in the list"
            ),
        )
        self.visitors = self.option(
            rules.show_visitors,
            tr("Show people who come up to the camera"),
            tr("Looks down at performers who stop close by, for example to greet your group"),
        )
        self.zoom = ValueSlider(" ×", 1, 2, rules.max_zoom, step=0.05, decimals=2)
        self.zoom.name(tr("Max. zoom"))
        self.zoom.slider.installEventFilter(self)
        self.body.addWidget(self.zoom)
        self.body.addWidget(muted(tr("More zoom looks less sharp; at 1 there are no close-ups")))
        numbers = QWidget()
        numbers.setStyleSheet("QLabel { min-height: 36px; }")  # centred beside the fields
        form = QFormLayout(numbers)
        form.setContentsMargins(0, 8, 0, 0)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.fields = {}
        for name, label, unit, low, high in (
            ("min_clip_seconds", tr("Min. clip length"), " s", 0.1, 60),
            ("max_clip_seconds", tr("Max. clip length"), " s", 0.1, 120),
            ("max_shot_seconds", tr("Cut after"), " s", 1, 600),
            ("max_pan_speed", tr("Max. pan speed"), " °/s", 0.5, 60),
            ("planet_every_seconds", tr("Tiny planet every"), " s", 0, 3600),
            ("sample_seconds", tr("Sample every"), " s", 0.1, 10),
        ):
            field = QDoubleSpinBox()
            field.setRange(low, high)
            field.setSuffix(unit)
            field.setValue(getattr(rules, name))
            field.valueChanged.connect(self.check)
            field.installEventFilter(self)
            form.addRow(label, field)
            self.fields[name] = field
        self.fields["planet_every_seconds"].setSpecialValueText(tr("off"))
        self.hint = tr("Your own edits are kept.") if again else ""
        self.disclosure = self.add_disclosure(numbers)
        self.disclosure.describe(tr("Fine tuning"))
        self.add_note()
        self.add_buttons(tr("Start analysis"))
        self.check()
        self.start.setFocus()

    def option(self, checked, text, explanation):
        box = QCheckBox(text)
        box.setChecked(checked)
        box.setAccessibleDescription(explanation)
        self.body.addWidget(box)
        hint = muted(explanation)
        hint.setContentsMargins(24, 0, 0, 8)  # below the text of the box
        self.body.addWidget(hint)
        return box

    def eventFilter(self, field, event):
        """The wheel scrolls the settings; it must not change one on the way."""
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return super().eventFilter(field, event)

    def rules(self):
        return replace(
            self.before,
            prefer_front=self.front.isChecked(),
            skip_empty=self.skip_empty.isChecked(),
            show_visitors=self.visitors.isChecked(),
            max_zoom=self.zoom.value(),
            **{name: field.value() for name, field in self.fields.items()},
        )

    def check(self):
        try:
            self.rules().validate()
            problem = ""
        except ValueError as exc:
            problem = str(exc)
        self.explain(problem, self.hint)
        if problem:
            self.disclosure.setChecked(True)
