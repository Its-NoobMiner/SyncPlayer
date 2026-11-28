"""Chromium's WebRTC engine, isolated from the movie and YouTube renderers."""
import json,secrets,threading,os
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from PySide6.QtCore import QObject,Signal,Slot,QUrl
from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile,QWebEngineSettings,QWebEnginePermission,QWebEngineUrlRequestInterceptor
from PySide6.QtWebChannel import QWebChannel

class VoicePage(QWebEnginePage):
    def javaScriptConsoleMessage(self,*args):pass  # Chromium can include access tokens in socket error URLs.

class VoiceRequests(QWebEngineUrlRequestInterceptor):
    def __init__(self,parent):super().__init__(parent);self.origins=set();self.blocked=0
    def interceptRequest(self,request):
        url=request.requestUrl()
        if url.scheme()=='qrc':return
        if (url.scheme(),url.host(),url.port()) not in self.origins:
            self.blocked+=1;request.block(True)

class VoiceBridge(QObject):
    event=Signal(object)
    @Slot(str)
    def publish(self,payload):
        try:self.event.emit(json.loads(payload))
        except (ValueError,TypeError):pass

class WebRtcVoice(QObject):
    failed=Signal(str);captureFailed=Signal();status=Signal(bool,str);microphone=Signal(bool)
    def __init__(self,root,parent=None):
        super().__init__(parent);self.root=Path(root);self.input=self.output=None;self.enabled=False;self.deafened=False
        self.input_device=self.output_device='';self.devices=[];self.stats={};self.peer_gains={};self.pending=[];self.loaded=False;self.closed=False
        self.nonce=secrets.token_urlsafe(24);prefix='/'+self.nonce+'/'
        paths={'':('Voice.html','text/html'),'VoicePolicy.js':('VoicePolicy.js','application/javascript'),'Voice.js':('Voice.js','application/javascript'),'livekit-client.js':('livekit-client.js','application/javascript')}
        assets=self.root/'assets'
        class Handler(BaseHTTPRequestHandler):
            def do_GET(handler):
                target=paths.get(handler.path[len(prefix):]) if handler.path.startswith(prefix) else None
                if not target:handler.send_error(404);return
                data=(assets/target[0]).read_bytes();handler.send_response(200);handler.send_header('Content-Type',target[1]);handler.send_header('Content-Length',str(len(data)));handler.send_header('Cache-Control','no-store');handler.end_headers();handler.wfile.write(data)
            def log_message(self,*args):pass
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=self.server.serve_forever,daemon=True,name='SyncPlayer-VoiceAssets').start()
        self.origin=f'http://127.0.0.1:{self.server.server_port}';self.url=self.origin+prefix
        self.profile=QWebEngineProfile(self);self.requests=VoiceRequests(self.profile)
        self.requests.origins.add(('http','127.0.0.1',self.server.server_port));self.profile.setUrlRequestInterceptor(self.requests)
        self.page=VoicePage(self.profile,self)
        self.page.settings().setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture,False)
        self.page.permissionRequested.connect(self.permission)
        self.channel=QWebChannel(self.page);self.bridge=VoiceBridge(self.channel);self.channel.registerObject('voiceBridge',self.bridge);self.page.setWebChannel(self.channel)
        self.bridge.event.connect(self.on_bridge_event);self.page.load(QUrl(self.url))
    def permission(self,permission):
        allowed=permission.permissionType()==QWebEnginePermission.PermissionType.MediaAudioCapture and self.enabled and permission.origin().toString().rstrip('/')==self.origin
        permission.grant() if allowed else permission.deny()
    def send(self,command):
        if self.closed:return
        if not self.loaded:self.pending.append(command);return
        self.page.runJavaScript('window.voice.command('+json.dumps(command)+')')
    @Slot(object)
    def on_bridge_event(self,event):
        kind=event.get('type')
        if kind=='ready':
            self.loaded=True
            for command in self.pending:self.send(command)
            self.pending.clear()
        elif kind=='status':
            ready=bool(event.get('ready'));self.output=True if ready else None;self.status.emit(ready,'Reconnecting voice' if event.get('reconnecting') else '')
        elif kind=='devices':self.devices=event.get('devices',[])
        elif kind=='microphone':
            self.enabled=bool(event.get('active'));self.input=True if self.enabled else None;self.microphone.emit(self.enabled)
        elif kind=='stats':self.stats=event.get('stats',{})
        elif kind=='error':self.failed.emit(event.get('message','Voice unavailable'));self.captureFailed.emit()
    def connect(self,config):
        self.reset();target=urlsplit(config['url'])
        if target.scheme not in ('ws','wss') or not target.hostname:raise ValueError('Invalid voice endpoint')
        port=target.port or (443 if target.scheme=='wss' else 80)
        self.requests.origins={('http','127.0.0.1',self.server.server_port),(target.scheme,target.hostname,port),(target.scheme.replace('ws','http'),target.hostname,port),
                              (target.scheme,target.hostname,-1),(target.scheme.replace('ws','http'),target.hostname,-1)}
        self.send(dict(type='connect',url=config['url'],token=config['token'],iceServers=config.get('ice_servers',[]),iceHosts=config.get('ice_hosts',[]),qa=(os.environ.get('SYNCPLAYER_RTC_QA')=='1' and target.hostname=='127.0.0.1')))
    def configure(self,*,input_device=None,output_device=None,**ignored):
        self.input_device='' if input_device is None or str(input_device).isdigit() else str(input_device)
        self.output_device='' if output_device is None or str(output_device).isdigit() else str(output_device)
        self.send(dict(type='devices',input=self.input_device,output=self.output_device))
    def unmute(self):self.enabled=True;self.send(dict(type='mic',active=True));return True
    def mute(self):self.enabled=False;self.input=None;self.send(dict(type='mic',active=False))
    def set_deafened(self,value):self.deafened=bool(value);self.send(dict(type='deafen',value=self.deafened))
    def set_peer_gain(self,member,value):
        self.peer_gains[member]=max(0,min(100,value))
        self.send(dict(type='gain',member=member,value=self.peer_gains[member]))
    def set_members(self,members):pass  # SFU applies publication permissions; no local packet filter.
    def reset(self):
        self.enabled=False;self.input=self.output=None;self.send(dict(type='disconnect'))
    def close(self):
        if self.closed:return
        self.reset();self.closed=True;self.page.triggerAction(QWebEnginePage.Stop);self.page.deleteLater();self.server.shutdown();self.server.server_close()
