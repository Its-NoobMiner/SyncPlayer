"""Two real embedded YouTube players against the real LAN coordinator."""
import json
import os
import socket
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWebEngineQuick import QtWebEngineQuick
QtWebEngineQuick.initialize()
from PySide6.QtCore import QObject, QSettings, QUrl, QMetaObject, Q_ARG
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from syncplayer.app import Controller, ROOT

app = QApplication([])
temporary = tempfile.TemporaryDirectory()
views, clients = [], []
report = dict(passed=False, checks=[])
def wait(predicate, seconds=15):
    deadline = time.monotonic()+seconds
    while not predicate() and time.monotonic()<deadline: QTest.qWait(50)
    assert predicate(), [(c.data['status'], c.data['error'], c.youtube_position, getattr(c,'youtube_state',None), c.timeline) for c in clients]
def passed(label):
    report['checks'].append(label); print('PASS:', label, flush=True)
try:
    for i in range(2):
        w=QQuickView(); w.setResizeMode(QQuickView.SizeRootObjectToView); w.resize(1000,700)
        c=Controller(w,QSettings(str(Path(temporary.name)/f'{i}.ini'),QSettings.IniFormat))
        w.rootContext().setContextProperty('backend',c)
        w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml'))); w.show()
        views.append(w); clients.append(c)
    a,b=clients
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',0)); port=probe.getsockname()[1]
    a.joinLocal(str(port),'Host',True)
    wait(lambda:a.data['connected'] and a.data['isOwner'])
    b.joinLocal(f'127.0.0.1:{port}','Guest',False)
    wait(lambda:b.data['connected'])
    a.net.send(dict(type='youtube',videoId=os.environ.get('SYNCPLAYER_YOUTUBE_TEST_ID','M7lc1UVf-VE')))
    wait(lambda:all(c.data['fileLoaded'] and c.data['playable'] and c.clock.ready for c in clients),40)
    assert all(not c.player.surface.isVisible() for c in clients)
    passed('One selected YouTube ID loads automatically in both official embeds')
    a.control('play',0)
    wait(lambda:all(c.youtube_playing and c.youtube_position>2 for c in clients),20)
    assert abs(a.youtube_position-b.youtube_position)<1.5
    passed('Both official players stream and play on the shared timeline')
    a.control('seek',40)
    wait(lambda:all(38<c.youtube_position<50 for c in clients))
    a.control('pause',0)
    wait(lambda:all(not c.youtube_playing and not c.data['playing'] for c in clients))
    assert abs(a.youtube_position-b.youtube_position)<1.5
    passed('Shared seek and pause align both streaming players')
    a.setPermissions(b.data['memberId'],True,True)
    wait(lambda:b.data['canControl'])
    # Invoke the official API without the app command wrapper: this exercises
    # the same onStateChange path used by YouTube's visible play button.
    web=views[1].rootObject().findChild(QObject,'youtubeWebView')
    QTest.qWait(1500)
    QMetaObject.invokeMethod(web,'runJavaScript',Q_ARG(str,'player.playVideo();'))
    wait(lambda:all(c.youtube_playing and c.data['playing'] for c in clients),20)
    passed('YouTube native control event from permitted guest propagates to host')
    QTest.qWait(1600)
    QMetaObject.invokeMethod(web,'runJavaScript',Q_ARG(str,'player.seekTo(70,true);'))
    wait(lambda:all(68<c.youtube_position<82 for c in clients),20)
    passed('Seek through the official YouTube control path synchronizes both peers')
    a.toggleFullscreen(); QTest.qWait(200)
    web=views[0].rootObject().findChild(QObject,'youtubeWebView')
    assert web.width()>=views[0].width()-2 and web.height()>=views[0].height()-2
    a.toggleFullscreen()
    passed('YouTube view fills app fullscreen and restores room view')
    a.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')
    wait(lambda:a.data['mediaMode']=='local' and b.data['mediaMode']=='local')
    wait(lambda:a.data['fileLoaded'] and not a.data['hashing'])
    passed('Switching back to local media unloads both YouTube players')
    report['passed']=True
except Exception as exc:
    report['error']=str(exc)
    raise
finally:
    (ROOT/'qa/youtube-room.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    for c in clients: c.close()
    for w in views: w.close()
    app.shutdown()
