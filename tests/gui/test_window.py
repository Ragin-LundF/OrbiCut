import pytest
from helpers import wait_until, wheel
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbicut.demo import create_demo
from orbicut.gui.icons import SHAPES, icon
from orbicut.gui.theme import ACCENT, DISABLED, TEXT, apply_theme
from orbicut.gui.widgets import clock
from orbicut.gui.window import Window
from orbicut.i18n.de import TEXTS
from orbicut.project.model import FOLLOWED, Clip, Keyframe, Project, Rules
from orbicut.project.storage import load_project, save_project


def test_gui_project_seek_toggle_and_manual_camera(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "demo.mp4"
    create_demo(source, seconds=1, fps=6)
    window = Window()
    window.show()
    app.processEvents()
    assert window.project is None
    window.set_project(Project(str(source), 1, 6, Rules(), [Clip(0, 1, "test", [Keyframe(0, 0)])]))
    wait_until(lambda: window.viewer.frame is not None)
    assert window.clip_list.clips.rowCount() == 1
    assert not window.preview.pixmap().isNull()
    window.deck.slider.setValue(500)
    assert "0.50" in window.deck.time_label.text()
    window.editing.toggle(0, False)
    assert not window.project.clips[0].enabled
    window.clip_list.select(0)
    window.panel.yaw.setValue(90)
    assert window.project.clips[0].yaw_at(0.5) == 90
    window.jobs.set_busy(True)
    assert not window.buttons[0].isEnabled()
    window.jobs.set_busy(False)
    window.dirty = False
    window.close()
    app.processEvents()


def test_actions_needing_a_project_are_disabled_when_empty():
    app = QApplication.instance() or QApplication([])
    empty = Window()
    enabled = [b.text() for b in empty.buttons if b.isEnabled()]
    assert enabled == ["Project"]
    assert not empty.deck.slider.isEnabled()
    empty.close()
    app.processEvents()


def test_preview_follows_field_of_view_and_window_size(window):
    before = window.preview.pixmap().toImage()
    window.panel.fields["fov"].setValue(40)
    assert window.preview.pixmap().toImage() != before
    width = window.preview.pixmap().width()
    window.resize(window.width() + 300, window.height() + 300)
    wait_until(lambda: window.preview.pixmap().width() > width)


def test_clip_settings_change_the_selected_clip_and_survive_saving(window, tmp_path):
    assert not window.panel.view.isEnabled()
    window.clip_list.select(0)
    assert window.panel.view.isEnabled() and not window.dirty
    before = window.preview.pixmap().toImage()
    window.panel.view.choose("planet")
    assert window.preview.pixmap().toImage() != before
    window.panel.transition.choose("fade")
    window.panel.zoom.setValue(1.5)
    assert window.dirty
    assert window.panel.view.chosen() == "planet"
    assert window.panel.transition.chosen() == "fade"
    assert window.clip_list.clips.state(0)[2] == "Your camera"
    save_project(window.project, tmp_path / "p.json")
    clip = load_project(tmp_path / "p.json").clips[0]
    assert (clip.view, clip.transition, clip.zoom) == ("planet", "fade", 1.5)


def test_shortcuts_survive_a_changing_button_text(window):
    window.activateWindow()
    QTest.keyClick(window, Qt.Key.Key_X)
    window.deck.slider.setValue(500)
    QTest.keyClick(window, Qt.Key.Key_X)
    assert [clip.enabled for clip in window.project.clips] == [False, True]


def test_language_changes_at_once_and_is_remembered(window, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    window.settings = settings
    window.project.clips[0].label = FOLLOWED
    window.project.clips[0].zoom = 1.5
    window.clip_list.select(0)
    next(a for a in window.header.languages.actions() if a.data() == "de").trigger()
    try:
        assert not [text for _, text in window.texts.entries if text not in TEXTS]
        assert window.header.open_video.text() == "Video öffnen"
        assert window.deck.play.accessibleName() == "Abspielen"
        assert window.panel.zoom.text() == "1,50 ×" and window.clip_list.row == 0
        assert window.clip_list.clips.state(0)[2] == "Folgt einer Gruppe"
        assert window.clip_list.filters["check"].text() == "Zu prüfen 0"
        assert window.panel.transition.buttons["cut"].text() == "Schnitt"
        assert window.project.clips[0].label == FOLLOWED and not window.dirty
        assert QApplication.translate("QPlatformTheme", "&No") == "&Nein"
        restarted = Window(settings)
        assert restarted.header.open_video.text() == "Video öffnen"
        restarted.close()
    finally:
        window.change_language("en")
    assert window.header.open_video.text() == "Open video"


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "00:00.00"),
        (59.999, "01:00.00"),
        (3599.99, "59:59.99"),
        (3599.999, "1:00:00.00"),
        (5524.25, "1:32:04.25"),
        (36000, "10:00:00.00"),
    ],
)
def test_times_show_hours_from_one_hour_on(seconds, text):
    assert clock(seconds) == text


def test_every_icon_is_drawn_in_the_colour_of_its_state():
    app = QApplication.instance() or QApplication([])
    states = {
        TEXT: (QIcon.Mode.Normal, QIcon.State.Off),
        ACCENT: (QIcon.Mode.Normal, QIcon.State.On),
        DISABLED: (QIcon.Mode.Disabled, QIcon.State.Off),
    }
    for name in SHAPES:
        drawn = icon(name)
        for color, state in states.items():
            image = drawn.pixmap(56, *state).toImage()
            pixels = [image.pixelColor(x, y) for x in range(56) for y in range(56)]
            assert {p.rgb() for p in pixels if p.alpha() == 255} == {QColor(color).rgb()}, name
    app.processEvents()


@pytest.fixture
def theme():
    app = QApplication.instance() or QApplication([])
    before = app.style().objectName(), app.palette(), app.font()
    apply_theme(app)
    yield
    app.setStyleSheet("")
    app.setStyle(before[0])
    app.setPalette(before[1])
    app.setFont(before[2])
    app.styleHints().unsetColorScheme()


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_window_fits_on_a_small_screen(theme, window, language):
    window.change_language(language)
    window.editing.set_mark(0.5)
    window.resize(1280, 800)
    QApplication.processEvents()
    assert window.width() == 1280 and window.height() == 800
    metrics = window.deck.time_label.fontMetrics()
    assert metrics.horizontalAdvance("1:11:11.11") == metrics.horizontalAdvance("0:00:00.00")
    window.change_language("en")


def test_the_wheel_over_a_setting_does_not_change_it(window):
    window.clip_list.select(0)
    panel = window.panel
    for field in (panel.fields["fov"].slider, panel.zoom.slider, panel.opening, panel.view):
        wheel(field, 5, -120)
    assert panel.opening.currentData() == "cut"
    assert window.panel.fields["fov"].value() == Rules().fov
    assert window.project.clips[0].zoom == 1 and window.project.clips[0].view == "normal"
    assert not window.dirty
