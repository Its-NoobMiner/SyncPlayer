"""Deterministic UI fixtures, isolated from user settings and live networks."""
import argparse
from pathlib import Path
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSettings, QTimer, QUrl
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication
from syncplayer.app import Controller, ROOT

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=["welcome","local","owner","chat"])
parser.add_argument("output")
parser.add_argument("--size",default="980x680")
args = parser.parse_args()
app = QApplication([])
QFontDatabase.addApplicationFont(str(ROOT/"assets/Vazirmatn.ttf"))
window = QQuickView(); window.setResizeMode(QQuickView.SizeRootObjectToView)
window.resize(*map(int,args.size.split("x")))
with tempfile.TemporaryDirectory() as temp:
    controller = Controller(window,QSettings(str(Path(temp)/"fixture.ini"),QSettings.IniFormat))
    window.rootContext().setContextProperty("backend",controller)
    window.setSource(QUrl.fromLocalFile(str(ROOT/"assets/Main.qml")))
    assert window.status() != QQuickView.Error, window.errors()
    if args.mode in ("owner","chat"):
        controller.update(room="ABCD2345XY",connected=True,features=True,isOwner=True,canControl=True,canSpeak=True,
                          voiceSupported=True,voiceReady=True,voiceStatus="Opus • UDP • 64 kbps",memberId="1",duration=7200.,position=600.,clockReady=True,playable=True,
                          status="همه آماده‌اند؛ تماشای مشترک",
                          members=[dict(id="1",name="شما",owner=True,canControl=True,canSpeak=True,voiceActive=False,ready=True,mismatch=False),
                                   dict(id="2",name="دوست شما",owner=False,canControl=False,canSpeak=True,voiceActive=True,ready=True,mismatch=False)],
                          chat=[dict(id="m1",member="2",name="دوست شما",text="سلام! همه آماده‌ایم؟"),
                                dict(id="m2",member="1",name="شما",text="آره، بریم دقیقهٔ ده؛ روی نوار زمان کلیک می‌کنم."),
                                dict(id="m3",member="2",name="دوست شما",text="عالیه؛ صدای گفت‌وگو هم روشنه 🎬")])
    window.rootObject().setProperty("chatTab",args.mode=="chat")
    window.rootObject().setProperty("localMode",args.mode=="local")
    window.show()
    def capture():
        window.grabWindow().save(str(Path(args.output).resolve()))
        app.quit()
    QTimer.singleShot(650,capture)
    app.aboutToQuit.connect(controller.close)
    app.exec()
    app.shutdown()
