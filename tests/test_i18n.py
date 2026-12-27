import ast
from pathlib import Path
from string import Formatter

import pytest

import orbicut
from orbicut.i18n import set_language, tr
from orbicut.i18n.de import TEXTS
from orbicut.project import model

PACKAGE = Path(orbicut.__file__).parent


def placeholders(text):
    return {name for _, name, _, _ in Formatter().parse(text) if name is not None}


def test_language_switches_and_falls_back_to_english(monkeypatch):
    monkeypatch.setattr("orbicut.i18n._texts", {})  # restores the language afterwards
    set_language("de")
    assert tr("Clip {number}", number=2) == "Clip 2"
    assert tr("No active clips") == "Keine aktiven Clips"
    assert tr("Not in the {place}", place="list") == "Not in the list"
    for code in ("en", "xx"):
        set_language(code)
        assert tr("No active clips") == "No active clips"


def test_clip_labels_have_german_names():
    labels = {model.SUGGESTED, model.REVIEW, model.FOLLOWED, model.CAMERA, model.UNPLANNED}
    assert labels <= TEXTS.keys()


@pytest.mark.parametrize(
    "path", sorted(PACKAGE.rglob("*.py")), ids=lambda path: path.relative_to(PACKAGE).as_posix()
)
def test_every_text_has_a_german_translation(path):
    texts = {
        argument.value
        for call in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(call, ast.Call)
        and getattr(call.func, "id", getattr(call.func, "attr", None)) in ("tr", "text")
        for argument in call.args
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
    }
    assert not texts - TEXTS.keys()
    for text in texts:
        assert placeholders(TEXTS[text]) == placeholders(text), text
