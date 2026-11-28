"""Real 720p/1080p mpv clients: duration-only acceptance and source retention."""
import json,socket,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PySide6.QtWebEngineQuick import QtWebEngineQuick
QtWebEngineQuick.initialize()
from PySide6.QtCore import QSettings,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from syncplayer.app import Controller

paths=[]
for label,dimensions,duration in [('720','1280x720','4'),('1080','1920x1080','4'),('different-duration','640x360','6')]:
    path=ROOT/f'qa/quality-{label}.mp4';paths.append(path)
    subprocess.run(['C:/FFmpeg/bin/ffmpeg.exe','-y','-hide_banner','-loglevel','error','-f','lavfi','-i',f'testsrc2=size={dimensions}:rate=24','-t',duration,'-an','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',str(path)],check=True)
assert paths[0].stat().st_size!=paths[1].stat().st_size
app=QApplication([]);temp=tempfile.TemporaryDirectory();windows=[];clients=[]
report=dict(passed=False,checks=[])
def wait(predicate):
    until=time.monotonic()+20
    while not predicate() and time.monotonic()<until:QTest.qWait(30)
    assert predicate(),[{k:c.data[k] for k in ('fileLoaded','hashing','playable','mediaMode','error')} for c in clients]
try:
    for i in range(2):
        w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1000,760)
        c=Controller(w,QSettings(str(Path(temp.name)/f'{i}.ini'),QSettings.IniFormat))
        w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
        windows.append(w);clients.append(c)
    host,guest=clients
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    host.joinLocal(str(port),'720p host',True);wait(lambda:host.data['connected'])
    guest.joinLocal(f'127.0.0.1:{port}','1080p guest',False);wait(lambda:guest.data['connected'])
    host.open_path(paths[0]);wait(lambda:host.data['fileLoaded'] and not host.data['hashing'] and guest.room_stream)
    guest.open_path(paths[1],personal=True);wait(lambda:all(c.data['playable'] for c in clients))
    assert host.local_fingerprint!=guest.local_fingerprint
    assert host.media['size']!=guest.media['size']
    host.control('play',0);wait(lambda:all(c.data['playing'] and c.player.position>1 for c in clients))
    assert abs(host.player.position-guest.player.position)<.4
    report['checks'].append('Different names, file sizes, hashes and 720p/1080p resolutions play in sync at equal duration')
    host.control('pause',0);wait(lambda:all(not c.data['playing'] for c in clients))
    previous=guest.stream_id;host.open_path(paths[0])
    wait(lambda:guest.stream_id!=previous and all(c.data['playable'] for c in clients))
    assert guest.path==paths[1] and guest.data['fileLoaded']
    report['checks'].append('New shared selection retains the guest local 1080p copy by duration, without fingerprint equality')
    guest.open_path(paths[2],personal=True)
    wait(lambda:guest.data['fileLoaded'] and not guest.data['hashing'] and not host.data['playable'])
    assert not guest.data['playable']
    report['checks'].append('A genuinely different displayed duration blocks group playback')
    report['passed']=True
finally:
    for c in clients:c.close()
    for w in windows:w.close()
    app.shutdown()
    (ROOT/'qa/quality-variants.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
