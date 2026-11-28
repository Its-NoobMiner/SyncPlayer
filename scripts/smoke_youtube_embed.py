"""Live acceptance for the official YouTube IFrame player; never downloads media."""
import sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWebEngineQuick import QtWebEngineQuick
QtWebEngineQuick.initialize()
from PySide6.QtCore import QSettings, QUrl
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from syncplayer.app import Controller, ROOT

app = QApplication([])
view = QQuickView(); view.setResizeMode(QQuickView.SizeRootObjectToView); view.resize(960, 620)
temporary = tempfile.TemporaryDirectory()
controller = Controller(view, QSettings(str(Path(temporary.name) / "s.ini"), QSettings.IniFormat))
import urllib.request
assert urllib.request.urlopen(controller.youtubePageUrl, timeout=2).status == 200
view.rootContext().setContextProperty("backend", controller)
view.setSource(QUrl.fromLocalFile(str(ROOT / "assets" / "Main.qml")))
assert view.status() != QQuickView.Error, view.errors()
view.show()
try:
    controller.update(room="YOUTUBE-TEST", connected=True, canControl=True, clockReady=True)
    controller.open_youtube("https://www.youtube.com/watch?v=M7lc1UVf-VE")
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not controller.data["fileLoaded"]:
        QTest.qWait(50)
    assert controller.data["mediaMode"] == "youtube"
    assert controller.youtube_page_ready, "YouTube page did not become ready"
    view.grabWindow().save(str(ROOT/'qa/youtube-live.png'))
    assert controller.data["fileLoaded"] and controller.data["duration"] > 0, controller.data
    assert controller.media == dict(source="youtube", videoId="M7lc1UVf-VE", duration=controller.data["duration"])
    print("YouTube IFrame embed, official stream and duration: PASS")
finally:
    controller.close(); view.close(); app.shutdown()
