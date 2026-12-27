import json
import time
from datetime import date, timedelta

import numpy as np
import pytest
from helpers import wait_until
from PySide6.QtCore import QLocale, QMimeData, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbicut.gui import start_page
from orbicut.gui.recent import KEY, RecentProjects
from orbicut.gui.start_page import StartPage
from orbicut.gui.texts import Texts
from orbicut.i18n import set_language

LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def page(tmp_path, monkeypatch):
    monkeypatch.setattr("orbicut.i18n._texts", {})  # restores the language afterwards
    app = QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    page = StartPage(Texts(), RecentProjects(settings))
    page.resize(1256, 732)
    page.show()
    yield page
    page.close()
    app.processEvents()


def rows(page):
    return [page.rows.itemAt(n).widget() for n in range(page.rows.count())]


def reports(signal):
    seen = []
    signal.connect(lambda *values: seen.append(values))
    return seen


def drag(kind, page, urls, action=Qt.DropAction.CopyAction):
    data = QMimeData()
    data.setUrls(urls)
    event = kind(QPointF(9, 9), action, data, LEFT, Qt.KeyboardModifier.NoModifier)
    event.ignore()
    QApplication.sendEvent(page, event)
    return event.isAccepted()


def test_buttons_work_by_mouse_and_by_enter(page):
    video, project = reports(page.video_wanted), reports(page.project_wanted)
    QTest.mouseClick(page.card.video, LEFT)
    QTest.keyClick(page.card.project, Qt.Key.Key_Return)
    assert (video, project) == ([()], [()])


@pytest.mark.parametrize("name", ["film.MP4", "film.mov", "film.mkv", "film.avi", "a b&#1.json"])
def test_a_video_or_project_can_be_dropped(page, tmp_path, name):
    path = tmp_path / name
    path.touch()
    seen = reports(page.dropped)
    urls = [QUrl.fromLocalFile(str(path))]
    assert drag(QDragEnterEvent, page, urls)
    assert page.card.target
    assert drag(QDropEvent, page, urls)
    assert not page.card.target
    assert not seen  # the program the file comes from does not have to wait
    wait_until(lambda: seen)
    assert seen == [(str(path),)]


def test_anything_else_is_refused_from_the_start(page, tmp_path):
    film, text, folder = tmp_path / "film.mp4", tmp_path / "film.txt", tmp_path / "folder.mp4"
    film.touch()
    text.touch()
    folder.mkdir()
    local = QUrl.fromLocalFile
    seen = reports(page.dropped)
    for urls in (
        [],
        [local(str(text))],
        [local(str(folder))],
        [local(str(tmp_path / "missing.mp4"))],
        [local(str(film)), local(str(film))],
        [QUrl("https://example.com/film.mp4")],
        [QUrl(f"file://elsewhere{film.as_posix()}")],
    ):
        assert not drag(QDragEnterEvent, page, urls), urls
        assert not drag(QDropEvent, page, urls), urls
    assert not drag(QDragEnterEvent, page, [local(str(film))], Qt.DropAction.MoveAction)
    QApplication.processEvents()
    assert not seen
    assert not page.card.target


def test_a_recent_project_is_chosen_by_its_path(page, tmp_path):
    assert page.empty.isVisible()
    path = tmp_path / "Parade & <b>more<b>.orbicut.json"
    path.write_text("{}")
    page.recent.remember(path, 5700, np.zeros((90, 160, 3), np.uint8))
    page.show_recent()
    assert not page.empty.isVisible()
    (row,) = rows(page)
    assert row.accessibleName() == "Parade & <b>more<b>, 1:35:00 of film, opened today"
    assert not row.picture.isNull()
    seen = reports(page.recent_chosen)
    QTest.mouseClick(row, LEFT)
    assert seen == [(str(path),)]


def test_a_file_that_went_away_is_gone_when_the_page_comes_back(page, tmp_path):
    path = tmp_path / "a.json"
    path.write_text("{}")
    page.recent.remember(path, 1)
    page.show_recent()
    assert rows(page)[0].picture.isNull()  # nothing but the placeholder
    page.hide()
    path.unlink()
    page.show()
    assert not rows(page)
    assert page.empty.isVisible()


def test_texts_and_dates_follow_the_language(page, tmp_path):
    entries = []
    for days in (0, 1, 2):
        path = tmp_path / f"{days}.json"
        path.write_text("{}")
        noon = time.mktime((date.today() - timedelta(days)).timetuple()) + 12 * 3600
        entries.append({"path": str(path), "seconds": 60, "opened": noon})
    page.recent.settings.setValue(KEY, json.dumps(entries))
    set_language("de")
    page.setLocale(QLocale("de"))
    page.show_recent()
    today, yesterday, older = (row.lines[1] for row in rows(page))
    assert (today, yesterday) == ("geöffnet heute", "geöffnet gestern")
    day = QLocale("de").toString(date.today() - timedelta(2), "d. MMM yyyy")
    assert older == f"geöffnet {day}"
    for text in [text for step in start_page.STEPS for text in step] + ["Recent projects"]:
        assert start_page.tr(text) != text or text == "Export"


def test_the_picture_is_painted_once_per_size(page, monkeypatch):
    painted = []
    paint = start_page.hero
    monkeypatch.setattr(start_page, "hero", lambda *a: painted.append(a) or paint(*a))
    page.grab()
    page.grab()
    assert len(painted) <= 1  # the first one may have been painted by show()
    painted.clear()
    page.resize(1400, 800)
    page.grab()
    page.grab()
    assert len(painted) == 1


def test_everything_fits_a_small_window_and_eight_rows_fill_the_column(page, tmp_path):
    for n in range(8):
        path = tmp_path / f"{n} {'long ' * 30}.json"
        path.write_text("{}")
        page.recent.remember(path, 5700)
    set_language("de")
    page.card.headline.setText(start_page.tr("Open a 360° video to begin"))
    page.show_recent()
    QApplication.processEvents()
    assert (page.width(), page.height()) == (1256, 732)
    assert {row.height() for row in rows(page)} == {80}
    assert {row.width() for row in rows(page)} == {328}
    assert page.card.headline.width() >= page.card.headline.sizeHint().width()
