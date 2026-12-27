"""Widget texts that follow the chosen language."""

from orbicut.i18n import tr


class Texts:
    def __init__(self):
        self.entries = []

    def text(self, setter, text):
        """Give a widget its text now and again after every change of the language."""
        self.entries.append((setter, text))
        setter(tr(text))

    def refresh(self):
        for setter, text in self.entries:
            setter(tr(text))
