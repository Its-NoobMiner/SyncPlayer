"""Offline real WebEngine/WebChannel regression; not a live YouTube test."""
import json,sys,tempfile,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWebEngineQuick import QtWebEngineQuick
QtWebEngineQuick.initialize()
from PySide6.QtCore import QFile,QIODevice,QObject,QSettings,QUrl,QMetaObject,Q_ARG
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from syncplayer.app import Controller,ROOT

MOCK='''<script>
window.YT={Player:function(id,options){
 this.s=-1;this.p=0;this.at=performance.now();this.video='';this.options=options;
 this.getCurrentTime=()=>this.p+(this.s===1?(performance.now()-this.at)/1000:0);
 this.setState=(s)=>{this.p=this.getCurrentTime();this.at=performance.now();this.s=s;options.events.onStateChange({data:s});};
 this.getPlayerState=()=>this.s;this.getDuration=()=>this.video?120:0;
 this.cueVideoById=(c)=>{this.video=c.videoId;this.p=0;this.setState(5);};
 this.playVideo=()=>this.setState(1);this.pauseVideo=()=>this.setState(2);
 this.seekTo=(p)=>{this.p=p;this.at=performance.now();};
 this.setVolume=()=>{};this.mute=()=>{};this.unMute=()=>{};
 setTimeout(()=>options.events.onReady(),0);
}};onYouTubeIframeAPIReady();</script>'''
def fixture_http(self):
    page=(ROOT/'assets/Youtube.html').read_text().replace('<script src="https://www.youtube.com/iframe_api"></script>',MOCK).encode()
    file=QFile(':/qtwebchannel/qwebchannel.js');assert file.open(QIODevice.ReadOnly)
    script=bytes(file.readAll());file.close()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body=script if self.path=='/qtwebchannel.js' else page
            self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start();return server

Controller.start_youtube_http=fixture_http
app=QApplication([]);temp=tempfile.TemporaryDirectory();w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1000,760)
c=Controller(w,QSettings(str(Path(temp.name)/'s.ini'),QSettings.IniFormat))
w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
report=dict(passed=False,live_youtube=False,checks=[])
def wait(condition):
    until=time.monotonic()+8
    while not condition() and time.monotonic()<until:QTest.qWait(20)
    assert condition(),(c.data['error'],c.youtube_sync.__dict__)
def passed(message):report['checks'].append(message);print('PASS:',message,flush=True)
try:
    commands=[];c.net.send=commands.append;c.update(room='BRIDGE-TEST');c.open_youtube('M7lc1UVf-VE')
    wait(lambda:c.data['fileLoaded'])
    passed('Actual WebEngine receives timestamped position samples through narrow WebChannel')
    c.youtube_apply(dict(type='play'));wait(lambda:c.youtube_playing and 'play' not in c.youtube_sync.pending)
    assert not any(m.get('type')=='control' for m in commands)
    c.youtube_apply(dict(type='pause'));wait(lambda:not c.youtube_playing and 'pause' not in c.youtube_sync.pending)
    passed('Programmatic play/pause are acknowledged without emitting room commands')
    c.clock.samples=[(0.,0.)]*8;c.update(playable=True)
    web=w.rootObject().findChild(QObject,'youtubeWebView');assert web
    QMetaObject.invokeMethod(web,'runJavaScript',Q_ARG(str,'player.playVideo()'))
    wait(lambda:any(m.get('type')=='control' and m.get('action')=='play' for m in commands))
    QTest.qWait(250)
    assert len([m for m in commands if m.get('type')=='control'])==1
    QMetaObject.invokeMethod(web,'runJavaScript',Q_ARG(str,'player.setState(3);setTimeout(()=>player.setState(1),100)'))
    QTest.qWait(350)
    assert len([m for m in commands if m.get('type')=='control'])==1
    passed('Native user play emits one intent; automatic buffering/resume emits none')
    report['passed']=True
finally:
    (ROOT/'qa/youtube-bridge.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    c.close();w.close();app.shutdown()
