"""Texts in the user's language; the English text itself is the key."""

from orbicut.i18n.de import TEXTS as GERMAN

LANGUAGES = {"en": "English", "de": "Deutsch"}

_texts: dict[str, str] = {}


def set_language(code: str) -> None:
    global _texts
    _texts = GERMAN if code == "de" else {}


def tr(text: str, **values) -> str:
    text = _texts.get(text, text)
    return text.format(**values) if values else text
