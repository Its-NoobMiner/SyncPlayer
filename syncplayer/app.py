from __future__ import annotations
from . import __version__
from .i18n import tr,translate,error_text,set_language,install_dialog_language
from . import i18n
from .credentials import Tickets
from .notifications import Notification
from .settings_widgets import PanelDialog,PanelMenu,PanelTabs,SettingsCard,SettingsCombo,SettingsNumber
from .action_guard import ActionGuard
import argparse
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import math
from urllib.parse import urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
import threading
import time
import uuid
if sys.platform=='win32':
    # Native mpv plus QWidget subtitle/tool windows share the GUI thread.
    # Threaded Quick rendering can deadlock while exposing the child controls.
    os.environ.setdefault('QSG_RENDER_LOOP','basic')
from PySide6.QtCore import QObject, Signal, Slot, Property, QTimer, QSettings, QUrl, Qt, QRect, QSize, QEvent, QPoint, QMetaObject, Q_ARG, QFile, QIODevice, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QFontDatabase, QGuiApplication, QIcon, QCursor, QDesktopServices
from PySide6.QtQuick import QQuickView
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWidgets import (QApplication, QFileDialog, QInputDialog, QToolTip,
                               QMessageBox, QDialog, QVBoxLayout, QFormLayout,
                               QDialogButtonBox, QComboBox, QCheckBox, QSlider,
                               QLabel, QHBoxLayout, QWidget, QScrollArea, QDoubleSpinBox, QPushButton, QSizePolicy)
from .network import Network, validate_url
from .player import Player
from .protocol import ClockSync, State, stream_url, same_movie
from .playback import SmoothPlayback
from .diagnostics import Trace, log_path
from .desktop_updates import DesktopUpdates
from .lan import LocalHost, lan_url
from .webrtc_voice import WebRtcVoice
from .ui_theme import apply_theme, TimeHint
from .youtube_sync import YoutubeBridge,YoutubeSync
from .subtitles import SubtitleStyle,SubtitleLayer,SubtitleSettings,legacy_order

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
QQuickStyle.setStyle('Basic')

class Controller(QObject):
    changed = Signal()
    chatAccepted = Signal(str)
    membersChanged = Signal()
    audioTracksChanged = Signal()
    subtitleTracksChanged = Signal()
    chatChanged = Signal()
    activity = Signal()
    hashDone = Signal(int, object)
    hashProgress = Signal(int, int)
    streamProbeDone = Signal(int, object)
    def __init__(self, window, settings=None):
        super().__init__()
        self._closing=False;self.volume_wheel_remainder=0
        apply_theme(QApplication.instance())
        self.time_hint=TimeHint()
        self.window = window
        window.setFlags(window.flags() | Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint |
                        Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        if not window.title(): window.setTitle("Sync Player")
        window.setIcon(QIcon(str(ROOT / "assets" / "icon.ico")))
        self.settings = settings if settings is not None else QSettings("SyncPlayer", "SyncPlayer")
        self.updates = DesktopUpdates(self.settings, window)
        set_language(self.settings.value('ui/language',i18n.language));install_dialog_language()
        self.tickets=Tickets(self.settings);self.notification=Notification(window);self.admission=Notification(window);self.connection_notice=Notification(window,compact=True);self.notified_requests=set();self.admission_id="";self.pending_chat={}
        self.actions=ActionGuard(lambda:self.connection_notice.present(tr('action_cooldown'),buttons=[],title=tr('notice_info_title'),duration=6000))
        for notice in (self.notification,self.admission,self.connection_notice):notice.activeChanged.connect(self.notice_layout)
        self.join_timer=QTimer(self);self.join_timer.setSingleShot(True);self.join_timer.timeout.connect(self.expire_join)
        self.subtitle_layer=SubtitleLayer(window,SubtitleStyle.read(self.settings))
        self.subtitle_layer.moved.connect(self.subtitle_position_changed)
        self.subtitle_layer.editFinished.connect(self.subtitle_edit_finished)
        self.subtitle_codecs={};self.selected_subtitle_codec='';self._subtitle_custom=None
        self.subtitle_edit_snapshot=None
        self.subtitle_detected={};self.subtitle_external_keys={}
        self.data = dict(version=__version__,language=i18n.language,createCapacity=8,createPublic=False,publicRooms=[],directoryMore=False,directoryPage=0,recentRoom={},joinRequests=[],capacity=8,ownerReserved=False,replyTarget={},joining=False,pendingRoom="",chatSending=False,name=self.settings.value("name", ""), url=self.settings.value("url", "wss://"),
                         room="", connected=False, status=tr('ready_5fa7aa'), error="", members=[],
                         fileName="", fileLoaded=False, hashing=False, hashPercent=0, playable=False, mediaMode="local", youtubeSupported=False,
                         streamSupported=False, roomLink='', streamStatus='', streamAutoResume=False,hybridActive=False,hybridAvailable=False,
                         playing=False, position=0., timelinePosition=0., duration=0., volume=80, fullscreen=False,
                         rtt=0., drift=0., clockReady=False, tracks=[], subtitleTracks=[],
                         audioId="auto", subtitleId="auto", muted=False, subDelay=0., audioDelay=0., subSize=48,
                         memberId="", isOwner=False, canControl=True, canSpeak=False, voiceMuted=True, voiceDeafened=False,
                         voiceSupported=False, voiceReady=False, voiceStatus="", noiseSuppression=self.settings.value("noiseSuppression",True,type=bool),
                         voiceActivation=self.settings.value("voiceActivation",False,type=bool),
                         voiceGate=int(self.settings.value("voiceGate",-42)),
                         voiceMicGain=int(self.settings.value("voiceMicGain",120)),
                         voiceOutputGain=int(self.settings.value("voiceOutputGain",170)),
                         echoReduction=self.settings.value("echoReduction",False,type=bool),
                         features=False, chat=[], connectionMode="server", lanAddress="", hosting=False,
                         fullscreenControls=False,
                         syncNeedsAttention=False, playbackSpeed=1., playbackSeeks=0,
                         proxyMode=self.settings.value("proxyMode", "direct"), logFile=str(log_path()), connectionStage="")
        if self.data["proxyMode"] not in ("direct", "system"): self.data["proxyMode"] = "direct"
        self.net = Network()
        self.net.received.connect(self.packet)
        self.net.lobby.connect(self.lobby_packet)
        self.net.status.connect(self.connection_status)
        self.net.disconnected.connect(self.disconnected)
        self.voice = WebRtcVoice(ROOT,self)
        self.voice.configure(input_device=self.settings.value("rtcInputDevice",None),output_device=self.settings.value("rtcOutputDevice",None))
        self.voice.failed.connect(lambda message: self.update(error=message))
        self.voice.captureFailed.connect(self.voice_capture_failed)
        self.voice.status.connect(lambda ready,message:self.update(voiceReady=ready,voiceStatus=message))
        self.voice.microphone.connect(self.voice_microphone)
        self.local_host = LocalHost()
        self.player = Player(window, ROOT)
        self.player.surface.installEventFilter(self)
        self.player.inputRequested.connect(self.player_input)
        self.full_controls = QQuickView()
        self.full_controls.setParent(window)
        self.full_controls.setFlags(Qt.SubWindow | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        # Keep the native overlay exactly within the controls. Transparent
        # pixels in an oversized child QQuickView composite as a black band
        # above libmpv on some Windows drivers.
        self.full_controls.setColor(Qt.transparent)
        self.full_controls.setResizeMode(QQuickView.SizeRootObjectToView)
        self.full_controls.rootContext().setContextProperty("backend", self)
        self.full_controls.setSource(QUrl.fromLocalFile(str(ROOT / "assets" / "Fullscreen.qml")))
        self.full_controls.setOpacity(0.)
        self.full_controls.installEventFilter(self)
        self.controls_fade = QPropertyAnimation(self.full_controls, b"opacity", self)
        self.controls_fade.setDuration(150)
        self.controls_fade.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.controls_fade.finished.connect(self.finish_controls_fade)
        self.video_rect = QRect()
        self.track_menu_open = False
        self.context_menu_open = False
        self.member_menu = None
        self.saved_visibility = None
        window.widthChanged.connect(self.full_geometry)
        window.heightChanged.connect(self.full_geometry)
        self.player.loaded.connect(self.loaded)
        self.player.failed.connect(self.player_failed)
        self.player.propertyEvent.connect(self.player_event)
        self.hashDone.connect(self.hashed)
        self.hashProgress.connect(self.hash_progress)
        self.streamProbeDone.connect(self.stream_probed)
        self.clock = ClockSync()
        self.playback = SmoothPlayback()
        self.media = None
        self.file_generation = 0
        self.file_stamp = None
        self.path = None
        self.timeline = []
        self.revision = -1
        self.buffering = False
        self.seeking = False
        self.seek_started = 0.
        self.last_correct = 0.
        self.last_status = 0.
        self.last_diagnostics = 0.
        self.last_file_check = 0.
        self.last_resume_save = 0.
        self.last_voice_metrics=0.
        self.resume_offered_key = None
        self.last_timeline_hover = ""
        self.youtube_page_ready = False
        self.youtube_sync=YoutubeSync()
        self.youtube_bridge=YoutubeBridge(self)
        self.youtube_bridge.received.connect(self.youtubeEvent)
        self.youtube_bridge.connected.connect(self.youtubePageReady)
        self._youtube_channel=QWebChannel(self)
        self._youtube_channel.registerObject('syncbridge',self.youtube_bridge)
        self.youtube_position = 0.
        self.youtube_duration = 0.
        self.youtube_playing = False
        self.youtube_failed = False
        self.youtube_id = ""
        self.youtube_suppress_until = 0.
        self.last_youtube_load = 0.
        self.last_youtube_poll = 0.
        self.youtube_load_started = 0.
        self.youtube_http = self.start_youtube_http()
        self.stream_id=''; self.stream_link=''; self.stream_prepare=-1; self.stream_failed=False; self.http_retries=0
        self.stream_size=0; self.stream_started=0.; self.stream_loaded=False
        self.stream_aligned=False; self.stream_prepare_at=0.
        self.room_stream=None; self.stream_fingerprint=''; self.local_fingerprint=''
        self.stream_manual_pause=False; self.last_stream_state=None; self.pending_movie=False; self.selection_sent=None
        self.ready_sent = None
        self.last_cursor = QCursor.pos()
        self.cursor_idle_since = time.monotonic()
        self.cursor_hidden = False
        self.resume_target = None
        self.pending_seek = None
        self.seek_acknowledged = False
        self.skip_resume_offer=False
        self.cursor_position = QCursor.pos
        self.timer = QTimer(self)
        self.timer.setTimerType(__import__('PySide6.QtCore', fromlist=['Qt']).Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.full_controls.opacityChanged.connect(self.refresh_subtitles)
        self.timer.start(10)
        self.window.installEventFilter(self)

    @Property('QVariantMap', notify=changed)
    def state(self): return self.data

    @Property('QVariantList', notify=membersChanged)
    def members(self): return self.data["members"]

    @Property('QVariantList', notify=audioTracksChanged)
    def audioTracks(self): return self.data["tracks"]

    @Property('QVariantList', notify=subtitleTracksChanged)
    def subtitleTracks(self): return self.data["subtitleTracks"]

    @Property('QVariantList', notify=chatChanged)
    def chat(self): return self.data["chat"]

    @Property(str, constant=True)
    def youtubePageUrl(self):
        return f"http://127.0.0.1:{self.youtube_http.server_port}/Youtube.html"

    @Property(QObject,constant=True)
    def youtubeBridge(self):return self.youtube_bridge

    def start_youtube_http(self):
        page = (ROOT / "assets" / "Youtube.html").read_bytes()
        resource=QFile(':/qtwebchannel/qwebchannel.js')
        if not resource.open(QIODevice.ReadOnly):raise RuntimeError('Qt WebChannel runtime is missing')
        channel_script=bytes(resource.readAll()); resource.close()
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path=self.path.split('?',1)[0]
                if path not in ('/Youtube.html','/qtwebchannel.js'):
                    self.send_error(404); return
                body=page if path=='/Youtube.html' else channel_script
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8" if path=='/Youtube.html' else 'text/javascript; charset=utf-8')
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try: self.wfile.write(body)
                except (BrokenPipeError, ConnectionError): pass
            def log_message(self, *_): pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True, name="SyncPlayer-YouTubeLoopback").start()
        return server

    def update(self, **values):
        if self._closing:return
        changed_keys = {k for k, v in values.items() if self.data.get(k) != v}
        if changed_keys:
            self.data.update(values)
            # Hide the native layer before QML reveals the empty-page controls,
            # including the frame in which loading/unloading changes state.
            if (hasattr(self, 'controls_fade') and not self.data['fileLoaded'] and not self.data['fullscreen'] and
                (self.full_controls.isVisible() or self.data['fullscreenControls'])):
                self.hide_controls()
                self.data['fullscreenControls']=False
            if 'error' in changed_keys:
                if values.get('error'):
                    actions=[(translate('Dismiss'),self.clearError)]
                    if self.data.get('mediaMode')=='http':actions.insert(0,(translate('Retry'),self.retryStream))
                    self.notification.present(error_text(str(values['error']),values.get('errorCode','')),actions,kind='error',title=translate('Something went wrong'))
                else:self.notification.hide()
            self.changed.emit()
            for key, signal in (("members", self.membersChanged), ("tracks", self.audioTracksChanged),
                                ("subtitleTracks", self.subtitleTracksChanged), ("chat", self.chatChanged)):
                if key in changed_keys: signal.emit()

    @Slot(str,result=str)
    def tr(self,key):return tr(key)

    @Slot(str,result=bool)
    @Slot(str,bool,result=bool)
    def allowAction(self,key,bypass=False):return self.actions.allow(key,bypass)

    def notice_layout(self):
        for notice in (self.notification,self.admission,self.connection_notice):
            if notice.isVisible():notice.reposition()

    @Slot()
    def cancelJoin(self):
        self.join_timer.stop();self.net.stop();self.voice.reset()
        self.update(joining=False,pendingRoom="",connected=False,error="")

    def expire_join(self):
        if self.data['joining']:
            self.cancelJoin();self.update(error='Your join request timed out',errorCode='request_expired')

    @Slot(str)
    def setLanguage(self,value):
        set_language(value);self.settings.setValue('ui/language',i18n.language);self.settings.sync();self.update(language=i18n.language)

    @Slot(int,bool)
    def roomOptions(self,capacity,public):self.update(createCapacity=max(2,min(8,capacity)),createPublic=public)

    @Slot(str,int)
    def refreshRooms(self,url,page=0):
        self.query_rooms(url,page,True)

    @Slot(str,int)
    def pollRooms(self,url,page=0):
        self.query_rooms(url,page,False)

    def query_rooms(self,url,page,user_initiated):
        try:url=validate_url(url)
        except ValueError:return
        if user_initiated and not self.actions.allow('request:directory'):return
        self.update(directoryPage=page,directoryServer=url);self.net.query(url,dict(type='rooms',page=page),self.data['proxyMode'])
        code=self.settings.value('rooms/lastCode','')
        if code and url==self.settings.value('rooms/lastServer',''):
            self.net.query(url,dict(type='room_info',code=code,resume=self.tickets.get(url,code)),self.data['proxyMode'])

    @Slot(object)
    def lobby_packet(self,packet):
        if packet.get('_server')!=self.data.get('directoryServer'):return
        if packet.get('type')=='rooms':self.update(publicRooms=packet.get('rooms',[]),directoryMore=packet.get('more',False))
        elif packet.get('type')=='room_info':self.update(recentRoom=packet if packet.get('available') else {})

    @Slot()
    def rejoinRoom(self):
        code=self.settings.value('rooms/lastCode','');url=self.settings.value('rooms/lastServer','')
        if code and url:self.join(url,self.data['name'],code,False)

    @Slot(str,bool)
    def admitGuest(self,identifier,accept):
        if self.actions.allow('request:admission'):self.net.send(dict(type='admit',requestId=identifier,accept=accept))

    @Slot(str)
    def replyTo(self,identifier):
        item=next((m for m in self.data['chat'] if m['id']==identifier),None)
        if item:self.update(replyTarget=dict(id=item['id'],name=item['name'],text=item['text'][:120]))

    @Slot()
    def cancelReply(self):self.update(replyTarget={})

    @Slot(str)
    def showChatMenu(self,identifier):
        menu=PanelMenu();reply=menu.addAction(translate('Reply'));reply.triggered.connect(lambda:self.replyTo(identifier))
        menu.aboutToHide.connect(menu.deleteLater);self.chat_menu=menu;menu.popup(QCursor.pos())

    @Slot()
    def showJoinRequests(self):
        dialog=PanelDialog();dialog.setWindowTitle(translate('Join requests'));layout=QVBoxLayout(dialog)
        for request in self.data['joinRequests']:
            row=QHBoxLayout();row.addWidget(QLabel(request['name']))
            for label,accept in [('Accept',True),('Decline',False)]:
                button=__import__('PySide6.QtWidgets',fromlist=['QPushButton']).QPushButton(translate(label))
                button.clicked.connect(lambda checked=False,identifier=request['id'],accept=accept:(self.admitGuest(identifier,accept),dialog.accept()))
                row.addWidget(button)
            layout.addLayout(row)
        dialog.exec();dialog.deleteLater()

    @Slot()
    def toggleProxyMode(self):
        mode='direct' if self.data['proxyMode']=='system' else 'system'
        self.setProxyMode(mode)
        self.connection_notice.present(tr('network_system' if mode=='system' else 'network_direct'),buttons=[],duration=2200)

    @Slot()
    def openSettings(self):self.openVoiceSettings()

    @Slot(str)
    def connection_status(self, status): self.update(status=status)

    @Slot(str, str, str, bool)
    def join(self, url, name, code, create):
        try:
            url = validate_url(url)
            if not name.strip() or len(name.strip()) > 40: raise ValueError("Enter a display name (up to 40 characters)")
            if not create and not code.strip(): raise ValueError("Enter the room code")
            if not self.actions.allow('request:join'):return
            self.settings.setValue("name", name.strip())
            self.settings.setValue("url", url)
            self.update(name=name.strip(), url=url, error="", status=tr('connecting_72021e'))
            self.join_timer.stop()
            self.update(connectionMode="server", lanAddress="", hosting=False, chat=[],joining=False,pendingRoom=code.strip().upper())
            self.voice.reset()
            self.local_host.stop()
            self.net.start(url, name.strip(), code.strip().upper(), create, self.data["proxyMode"],options=dict(capacity=self.data["createCapacity"],public=self.data["createPublic"],resume=self.tickets.get(url,code.strip().upper())))
        except ValueError as exc:
            trace = Trace()
            trace.redactor.remember(name, code)
            trace.redactor.remember_url(url)
            trace.phase("url")
            failure = trace.failure(exc)
            self.update(error=failure["message"], connectionStage=failure["stage"])

    @Slot(str, str, bool)
    def joinLocal(self, address, name, host):
        try:
            if not name.strip() or len(name.strip()) > 40: raise ValueError("Enter a display name (up to 40 characters)")
            if host:
                if not address.isascii() or not address.isdecimal(): raise ValueError("Enter a numeric port")
                port = int(address)
                if not 1 <= port <= 65535: raise ValueError("Port must be between 1 and 65535")
            else: url = lan_url(address)
            if not self.actions.allow('request:join'):return
            self.net.stop()
            self.voice.reset()
            self.local_host.stop()
            if host:
                addresses = self.local_host.start(port)
                url = f"ws://127.0.0.1:{port}"
                display = " • ".join(addresses)
            else: display = address
            self.settings.setValue("name", name.strip())
            self.update(name=name.strip(), error="", connectionMode="lan", lanAddress=display,
                        hosting=host, chat=[], status="Connecting locally…")
            self.net.start(url, name.strip(), "", host, "direct", lan=True,options=dict(capacity=self.data["createCapacity"],public=False))
        except ValueError as exc: self.update(error=str(exc))

    @Slot(str, bool, bool)
    def setPermissions(self, member, control, speak):
        if self.data["isOwner"] and self.data["features"]:
            if not self.actions.allow('request:permissions'):return
            self.net.send(dict(type="permissions", member=member, control=control, speak=speak))

    @Slot(str)
    def sendChat(self, value):
        if self.data["connected"] and self.data["features"] and value.strip():
            if self.data['chatSending'] or not self.actions.allow('request:chat'):return
            value=value.strip()[:500]
            nonce=next((key for key,item in self.pending_chat.items() if item['text']==value and item['reply']==self.data['replyTarget'].get('id')),uuid.uuid4().hex)
            self.pending_chat[nonce]=dict(text=value,reply=self.data['replyTarget'].get('id'))
            self.update(chatSending=True)
            packet=dict(type='chat',text=value,id=nonce)
            if self.data['replyTarget']:packet['replyTo']=self.data['replyTarget']['id']
            self.net.send(packet)

    @Slot()
    def toggleDeafen(self):
        value=not self.data["voiceDeafened"]
        self.voice.set_deafened(value);self.update(voiceDeafened=value)

    @Slot()
    def toggleVoice(self):
        if not self.data["connected"] or not self.data["voiceSupported"]: return
        if not self.data["voiceMuted"]:
            self.net.send(dict(type="voice", active=False))
            self.voice.mute()
            self.update(voiceMuted=True)
        elif self.data["canSpeak"] and self.data["voiceReady"]:
            if not self.actions.allow('request:voice'):return
            # The active command is queued before capture starts.
            self.net.send(dict(type="voice", active=True))
            if self.voice.unmute(): self.update(voiceMuted=False)
            else: self.net.send(dict(type="voice", active=False))

    @Slot(bool)
    def voice_microphone(self,active):
        self.update(voiceMuted=not active)
        if self.data['connected']:self.net.send(dict(type='voice',active=active))

    @Slot()
    def voice_capture_failed(self):
        self.voice.mute()
        self.net.send(dict(type="voice",active=False))
        self.update(voiceMuted=True)

    @Slot()
    def toggleNoiseSuppression(self):
        enabled = not self.data["noiseSuppression"]
        self.voice.noise_suppression = enabled
        self.settings.setValue("noiseSuppression",enabled)
        self.update(noiseSuppression=enabled)

    @Slot()
    def openVoiceSettings(self, initial_tab="audio"):
        dialog = PanelDialog()
        dialog.setObjectName('voiceSettingsDialog')
        dialog.setWindowTitle(tr('settings_74a883'))
        dialog.setWindowIcon(self.window.icon())
        dialog.setLayoutDirection(QApplication.layoutDirection())
        dialog.winId()
        dialog.windowHandle().setTransientParent(self.window)
        outer=QVBoxLayout(dialog);outer.setContentsMargins(18,18,18,18);outer.setSpacing(14)
        hero=SettingsCard(tr('settings_74a883'),'settings');hero.findChild(QLabel,'sectionHeading').setObjectName('settingsHeading');outer.addWidget(hero)
        tabs=PanelTabs();tabs.setObjectName('settingsTabs');outer.addWidget(tabs,1)
        tabs.tabBar().setExpanding(True)
        tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        audio_page=QWidget();tabs.addTab(audio_page,tr('audio_settings_419a6c'))
        layout=QVBoxLayout(audio_page)
        layout.setContentsMargins(0,0,0,0);layout.setSpacing(12)
        scroll=QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setObjectName('settingsScroll')
        contents=QWidget();contents.setObjectName('settingsScrollBody'); scroll.setWidget(contents); layout.addWidget(scroll,1)
        content_layout=QVBoxLayout(contents); content_layout.setContentsMargins(0,0,0,0)
        devices_card=SettingsCard(tr('audio_devices_02f3a8'),'microphone',tr('settings_devices_hint'))
        content_layout.addWidget(devices_card)
        input_box, output_box = SettingsCombo(), SettingsCombo()
        input_box.setObjectName('rtcInputDevice');output_box.setObjectName('rtcOutputDevice')
        for box in (input_box,output_box):
            box.setMinimumContentsLength(12)
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        input_box.setLayoutDirection(Qt.LeftToRight); output_box.setLayoutDirection(Qt.LeftToRight)
        input_box.addItem(tr('system_default_device_7ff4ad'), None)
        output_box.addItem(tr('system_default_device_7ff4ad'), None)
        for device in self.voice.devices:
            box=input_box if device.get('kind')=='audioinput' else output_box
            box.addItem(device.get('label') or tr('system_default_device_7ff4ad'),device['id'])
        def select(box,value):
            for index in range(box.count()):
                if str(box.itemData(index))==str(value):box.setCurrentIndex(index);break
        select(input_box,self.voice.input_device);select(output_box,self.voice.output_device)
        devices_card.field(tr('microphone_186352'),input_box)
        devices_card.field(tr('output_headphones_cb8195'),output_box)
        content_layout.addStretch()
        previous_style=self.subtitle_layer.style
        editors=[]
        def subtitle_editor(style):
            editor=SubtitleSettings(style)
            editor.preview.setFixedHeight(86)
            def preview(changed):self.subtitle_layer.style=changed;self.subtitle_layer.relayout()
            editor.changed.connect(preview);return editor
        editors.append(subtitle_editor(previous_style));tabs.addTab(editors[0],tr('subtitles_0ee695'))
        playback=QWidget();playback_layout=QVBoxLayout(playback);playback_layout.setContentsMargins(0,0,0,0)
        playback_card=SettingsCard(tr('settings_playback'),'play',tr('settings_playback_hint') if not self.data['fileLoaded'] else '')
        playback_layout.addWidget(playback_card)
        playback_layout.addWidget(self.updates.controls())
        playback_layout.addStretch()
        tabs.addTab(playback,tr('settings_playback'))
        for index,icon in enumerate(('audio','subtitles','play')):tabs.setTabIcon(index,QIcon(str(ROOT/'assets/icons'/f'{icon}.svg')))
        aspect=SettingsCombo();aspect.setObjectName('settingsAspect')
        ratios=[('Original','no'),('16:9','16:9'),('4:3','4:3'),('2.35:1','2.35:1')]
        for title,ratio in ratios:aspect.addItem(translate(title),ratio)
        current_aspect=float(self.player.engine.video_aspect_override or -1) if self.player.engine else -1
        for index,(_,ratio) in enumerate(ratios[1:],1):
            left,right=ratio.split(':')
            if abs(float(left)/float(right)-current_aspect)<.001:aspect.setCurrentIndex(index)
        aspect.setEnabled(self.data['fileLoaded'] and self.data['mediaMode']!='youtube')
        playback_card.field(tr('aspect_ratio_d7ad33'),aspect)
        audio_delay,sub_delay=SettingsNumber(),SettingsNumber()
        for control,limit,key in ((audio_delay,60,'audioDelay'),(sub_delay,600,'subDelay')):
            control.setRange(-limit,limit);control.setDecimals(2);control.setSingleStep(.05);control.setValue(self.data[key])
            control.setObjectName('settings-'+key)
            control.setEnabled(self.data['fileLoaded'] and self.data['mediaMode']!='youtube')
        playback_card.field(tr('audio_delay_f1f2f5'),audio_delay);playback_card.field(tr('subtitle_delay_825119'),sub_delay)
        sub_actions=QHBoxLayout();move=QPushButton(tr('move_mouse'));reset=QPushButton(tr('reset_subtitles'))
        sub_actions.addWidget(move);sub_actions.addWidget(reset);outer.addLayout(sub_actions)
        move.setEnabled(self.data['fileLoaded'] and self.data['mediaMode']!='youtube' and self.data['subtitleId']!='no')
        move.clicked.connect(lambda:(dialog.accept(),QTimer.singleShot(0,self.editSubtitlePosition)))
        def reset_style():
            old=editors.pop();tabs.removeTab(1);old.deleteLater()
            editors.append(subtitle_editor(SubtitleStyle()));tabs.insertTab(1,editors[0],tr('subtitles_0ee695'));tabs.setCurrentIndex(1)
            self.subtitle_layer.style=editors[0].style;self.subtitle_layer.relayout()
        reset.clicked.connect(reset_style)
        def selected(index):move.setVisible(index==1);reset.setVisible(index==1)
        tabs.currentChanged.connect(selected);tabs.setCurrentIndex(1 if initial_tab=='subtitles' else 0);selected(tabs.currentIndex())
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);buttons.setObjectName('settingsButtons')
        buttons.button(QDialogButtonBox.Ok).setText(tr('save_changes_dd0ae7'));buttons.button(QDialogButtonBox.Cancel).setText(tr('cancel_19766e'))
        buttons.button(QDialogButtonBox.Ok).setDefault(True)
        for button in buttons.buttons():button.setMinimumHeight(42)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);outer.addWidget(buttons)
        geometry_key = 'ui/settingsWindow'
        saved = self.settings.value(geometry_key)
        owner_screen = self.window.screen() or QGuiApplication.primaryScreen()
        saved_screen = QGuiApplication.screenAt(saved.center()) if isinstance(saved, QRect) and saved.isValid() else None
        screen = saved_screen or owner_screen
        dialog.windowHandle().setScreen(screen)
        bounds = screen.availableGeometry()
        dialog.ensurePolished()
        outer.activate()
        def place_dialog():
            # Include the native title bar and borders when fitting the dialog.
            borders = dialog.frameGeometry().size() - dialog.size()
            preferred = saved.size() - borders if saved_screen else QSize(680, 640)
            dialog.resize(preferred.boundedTo(bounds.size() - borders))
            frame = dialog.frameGeometry()
            position = saved.topLeft() if saved_screen else bounds.center() - QPoint(frame.width() // 2, frame.height() // 2)
            dialog.move(max(bounds.left(), min(position.x(), bounds.right() - frame.width() + 1)),
                        max(bounds.top(), min(position.y(), bounds.bottom() - frame.height() + 1)))

        place_dialog()

        def save_placement(_result):
            self.settings.setValue(geometry_key, dialog.frameGeometry())
            self.settings.sync()

        def correct_native_resize():
            # A relayout can resize and move the native dialog after its show event.
            if dialog.isVisible() and not dialog.screen().availableGeometry().contains(dialog.frameGeometry()):
                place_dialog()

        placement_check = QTimer(dialog)
        placement_check.setSingleShot(True)
        placement_check.timeout.connect(correct_native_resize)
        dialog.windowHandle().heightChanged.connect(lambda _: placement_check.start(0))
        QTimer.singleShot(0, dialog, place_dialog)
        dialog.finished.connect(save_placement)
        if dialog.exec()!=QDialog.Accepted:
            self.subtitle_layer.style=previous_style;self.subtitle_layer.relayout();dialog.deleteLater();return
        self.subtitle_layer.style=editors[0].style;self.subtitle_layer.style.save(self.settings)
        key=self.subtitle_key()
        if key:self.settings.setValue('subtitleOrder/'+key,self.subtitle_layer.style.textOrder)
        self.update(subSize=self.subtitle_layer.style.size);self.subtitle_layer.relayout()
        if aspect.isEnabled():self.player.engine.command('set','video-aspect-override',aspect.currentData())
        if audio_delay.isEnabled():
            self.setMediaOption('audioDelay',audio_delay.value());self.setMediaOption('subDelay',sub_delay.value())
        self.voice.configure(input_device=input_box.currentData(),output_device=output_box.currentData())
        self.settings.setValue('rtcInputDevice',input_box.currentData())
        self.settings.setValue('rtcOutputDevice',output_box.currentData())
        dialog.deleteLater()

    @Slot(str, str)
    def showMemberAudioMenu(self, member, name):
        # Never enter a nested event loop in a ListView delegate's QML signal.
        # Room updates may destroy that delegate while the handler is running.
        if member == self.data["memberId"]:
            QTimer.singleShot(0,self.openVoiceSettings)
            return
        if self.member_menu is not None:
            self.member_menu.close()
        key = f"memberGain/{member}"
        gain = min(100,int(self.settings.value(key,100)))
        menu = PanelMenu()
        self.member_menu = menu
        menu.setTitle(name)
        action = menu.addAction(tr('volume_for_0_1_ce9519',name,gain))
        action.triggered.connect(lambda: QTimer.singleShot(0,lambda:self.setMemberGain(member,name)))
        plus = menu.addAction(tr('louder_25_142be6'))
        plus.triggered.connect(lambda: self.setMemberGainValue(member, min(100, gain + 25)))
        minus = menu.addAction(tr('quieter_25_36bcc5'))
        minus.triggered.connect(lambda: self.setMemberGainValue(member, max(0, gain - 25)))
        menu.addSeparator()
        settings = menu.addAction(tr('microphone_and_headphones_6c0b35'))
        settings.triggered.connect(lambda:QTimer.singleShot(0,self.openVoiceSettings))
        def cleanup():
            if self.member_menu is menu: self.member_menu=None
            menu.deleteLater()
        menu.aboutToHide.connect(cleanup)
        menu.popup(QCursor.pos())

    @Slot(str, str)
    def setMemberGain(self, member, name):
        current = int(self.settings.value(f"memberGain/{member}",100))
        value, ok = QInputDialog.getInt(None, tr('member_volume_5cf9a5'), tr('volume_for_0_4f5c32',name), min(100,current), 0, 100, 5)
        if ok: self.setMemberGainValue(member, value)

    def setMemberGainValue(self, member, value):
        value = max(0, min(100, int(value)))
        self.settings.setValue(f"memberGain/{member}", value)
        self.voice.set_peer_gain(member, value)

    @Slot(str)
    def setProxyMode(self, mode):
        if mode in ("direct", "system"):
            self.settings.setValue("proxyMode", mode)
            self.update(proxyMode=mode)

    @Slot()
    def openLogs(self):
        path = log_path().parent
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    @Slot()
    def leave(self):
        self.save_resume();self.resume_target=None;self.connection_notice.hide()
        if self.data["mediaMode"] == "youtube": self.youtube_apply(dict(type="pause"))
        if self.data['mediaMode']=='http':
            self.player.stop(); self.file_generation+=1; self.stream_link=''; self.stream_id=''; self.media=None
            self.update(mediaMode='local',fileLoaded=False)
        self.voice.reset()
        self.net.stop()
        self.stream_id=''; self.room_stream=None; self.last_stream_state=None
        self.pending_movie=False; self.youtube_id=''
        self.local_host.stop()
        self.player.pause()
        self.timeline = []
        self.playback.reset()
        self.clock = ClockSync()
        self.ready_sent = None
        self.update(room="", roomLink='', connected=False, playable=False, playing=False, members=[], chat=[], error="",
                    voiceMuted=True, hosting=False, isOwner=False,joining=False,pendingRoom="",joinRequests=[], status="Left the room")
        self.join_timer.stop();self.admission.hide();self.admission_id=""
        self.player.surface.hide()
        if self.data["fullscreen"]: self.toggleFullscreen()

    @Slot()
    def disconnected(self):
        if self.data["mediaMode"] == "youtube": self.youtube_apply(dict(type="pause"))
        self.voice.reset()
        self.player.pause()
        self.clock = ClockSync()
        self.timeline = []
        self.playback.reset()
        self.ready_sent = None
        self.update(connected=False, playable=False, playing=False, clockReady=False, voiceMuted=True, voiceReady=False,chatSending=False,joining=False)
        self.admission.hide();self.admission_id=""
        if self.data['room']:self.connection_notice.present(tr('connection_interrupted'),buttons=[],sticky=True)

    @Slot(object)
    def packet(self, msg):
        if self._closing:return
        kind = msg.get("type")
        if kind == "pong":
            self.clock.add(msg["t0"], msg.get("_received_at",time.monotonic()), msg["t1"], msg["t2"])
        elif kind == 'join_pending':
            self.update(joining=True,status=translate('Waiting for approval'))
            self.join_timer.start((max(1,min(60,msg.get('expiresIn',60)))+5)*1000)
        elif kind == "joined":
            self.connection_notice.hide()
            self.join_timer.stop();self.update(joining=False,pendingRoom="")
            if self.data['connectionMode']=='server' and msg.get('resume'):
                self.tickets.save(self.data['url'],msg['room'],msg['resume'])
            self.clock = ClockSync()
            self.playback.reset()
            self.revision = -1
            self.ready_sent = None
            features = all(c in msg.get("capabilities", []) for c in ("permissions", "chat"))
            voice_supported = "webrtc-voice-v1" in msg.get("capabilities", [])
            self.update(room=msg["room"], memberId=msg["id"], connected=True, features=features,
                        youtubeSupported="youtube-iframe" in msg.get("capabilities", []),
                        streamSupported='http-stream-sync' in msg.get('capabilities',[]),
                        voiceSupported=voice_supported, voiceReady=False, voiceStatus="Connecting voice…" if voice_supported else "Update the server to enable room voice",
                        canControl=not features, canSpeak=False, isOwner=False, voiceMuted=True,
                        error="" if features else "The server needs an update")
            self.publish_media()
            if self.data["fileLoaded"] and self.data["mediaMode"] != "youtube": self.player.surface.show()
        elif kind == "state":
            if not self.data["connected"]: return
            self.update(capacity=msg.get('capacity',8),ownerReserved=bool(msg.get('ownerReserved')),joinRequests=msg.get('joinRequests',[]))
            requests=msg.get('joinRequests',[])
            if self.admission_id not in {request['id'] for request in requests}:
                self.admission.hide();self.admission_id=""
            if requests and not self.admission_id:
                request=requests[0];self.admission_id=request['id']
                self.admission.present(tr('join_request_message',request['name']),[(translate('Accept'),lambda identifier=request['id']:self.admitGuest(identifier,True)),(translate('Decline'),lambda identifier=request['id']:self.admitGuest(identifier,False))],sticky=True,title=tr('request_to_join_dc80ec'),kind='request')
            remote_stream=msg.get('stream')
            if remote_stream and not remote_stream.get('url') and self.room_stream and remote_stream['id']==self.room_stream['id']:
                remote_stream['url']=self.room_stream.get('url','')
            self.room_stream=remote_stream
            self.stream_manual_pause=bool(msg.get('manualPause'))
            self.update(roomLink=(remote_stream or {}).get('url') or '',hybridActive=bool(remote_stream and remote_stream.get('hybrid')),hybridAvailable=bool(msg.get('hybridAvailable')))
            if remote_stream:
                if self.stream_id!=remote_stream['id']:
                    identity=remote_stream.get('identity') or {}
                    self.player.pause()
                    self.stream_id=remote_stream['id']; self.stream_loaded=False
                    self.stream_prepare=-1; self.last_stream_state=None; self.revision=-1
                    fingerprint=self.local_fingerprint if self.path else self.stream_fingerprint
                    if self.data['fileLoaded'] and fingerprint and identity and same_movie(dict(duration=self.player.duration),identity):
                        self.stream_loaded=True
                        self.publish_media()
                prepare=msg.get('prepare',0)
                if prepare!=self.stream_prepare:
                    self.stream_prepare=prepare; self.ready_sent=None
                    self.stream_aligned=False; self.stream_prepare_at=time.monotonic()
                    if self.stream_loaded and self.data['fileLoaded']:
                        self.player.pause()
                        if abs(self.player.position-msg['timeline'][0]['position'])>.35:self.player.seek(msg['timeline'][0]['position'])
            elif self.stream_id:
                self.player.pause(); self.stream_id=''; self.stream_loaded=False
                self.ready_sent=None
            remote_id = msg.get("youtubeId", "")
            if remote_id and self.youtube_id != remote_id:
                self.open_youtube(remote_id)
            elif "youtubeId" in msg and not remote_id and self.youtube_id:
                self.youtube_apply(dict(type="pause"))
                self.youtube_id = ""
                if self.data["mediaMode"] == "youtube":
                    self.media = None
                    self.update(mediaMode="local", fileLoaded=False, hashing=False, position=0., duration=0.)
            self.timeline = [State(**s) for s in msg["timeline"]]
            self.update(members=msg["members"], playable=msg["playable"],streamAutoResume=bool(remote_stream and msg.get('autoResume')))
            own = next((p for p in msg["members"] if p["id"] == self.data["memberId"]), {})
            self.update(isOwner=msg.get("owner") == self.data["memberId"],
                        canControl=own.get("canControl", True), canSpeak=own.get("canSpeak", False))
            self.voice.set_members(msg["members"])
            for member in msg["members"]:
                self.voice.set_peer_gain(member["id"], int(self.settings.value(f"memberGain/{member['id']}",100)))
            if not self.data["canSpeak"] and not self.data["voiceMuted"]:
                self.voice.mute()
                self.update(voiceMuted=True)
            if not msg["playable"]:
                if self.data["mediaMode"] == "youtube": self.youtube_apply(dict(type="pause"))
                else: self.player.pause()
                self.update(playing=False, status="Buffering; waiting for everyone" if remote_stream else "Waiting for everyone to be ready")
            else: self.update(status="Everyone is ready")
        elif kind == "chat_history":
            previous = self.data["chat"] if msg.get("append") else []
            self.update(chat=(previous+msg.get("messages", []))[-100:])
        elif kind == "voice_config":
            if msg.get("transport")=="livekit":self.voice.connect(msg)
            else:self.update(voiceReady=False,voiceStatus="Update the server to enable room voice")
        elif kind == "voice_status":
            ready = bool(msg.get("ready"))
            self.update(voiceReady=ready,voiceStatus=msg.get("message",""))
            if not ready and not self.data["voiceMuted"]: self.voice_capture_failed()
        elif kind == "chat":
            pending=self.pending_chat.pop(msg.get('clientId',''),None)
            if pending:
                self.chatAccepted.emit(pending['text']);self.update(chatSending=False,replyTarget={} if self.data['replyTarget'].get('id')==pending['reply'] else self.data['replyTarget'])
            if not any(m["id"] == msg["id"] for m in self.data["chat"]):
                self.update(chat=(self.data["chat"]+[msg])[-100:])
        elif kind == "error": self.update(error=msg.get("message", "Connection error"),errorCode=msg.get("code",""),joining=False,chatSending=False)
        elif kind == "connection_error":
            self.update(error=msg.get("message", "Connection failed; see the log"),errorCode=msg.get("code",""),joining=False,chatSending=False, connectionStage=msg.get("stage", "client"))

    @Slot()
    def browse(self):
        path, _ = QFileDialog.getOpenFileName(None, tr('label_d14cb320a4'), "", "Media (*.mkv *.mp4 *.avi *.mov *.webm *.m4v *.ts *.m2ts *.mpeg *.mpg *.wmv *.flv *.ogv *.3gp *.mp3 *.flac *.wav *.ogg *.opus *.m4a *.aac *.wma *.aiff);;All files (*)")
        if path: self.choose_path(path)

    @Slot()
    def browseStream(self):
        if not self.data['connected'] or not self.data['streamSupported']:
            return self.update(error='Update the room server for direct links')
        value,ok=QInputDialog.getText(None,tr('play_direct_link_0d9859'),tr('direct_http_https_video_url_ec4a73'))
        if ok and value.strip():
            try: link=stream_url(value.strip())
            except ValueError as exc: return self.update(error=str(exc))
            personal=self.movie_source_scope()
            if personal is None:return
            if personal:self.open_stream(link,self.stream_id)
            else:self.share_stream(link)

    def open_stream(self, link, identifier, shared=False, retry=False):
        try: stream_url(link)
        except ValueError: return self.update(error='Invalid room stream URL')
        if self.data['mediaMode']=='youtube': self.youtube_apply(dict(type='pause'))
        self.save_resume(); self.file_generation+=1; generation=self.file_generation
        if not retry:self.http_retries=0
        self.skip_resume_offer=retry or (not shared and self.data["connected"] and bool(self.room_stream))
        self.resume_offered_key=None;self.resume_target=None
        self.stream_id=identifier; self.stream_link=link; self.stream_prepare=-1
        self.pending_movie=shared
        self.stream_fingerprint=''; self.last_stream_state=None
        self.stream_failed=False; self.stream_loaded=False; self.stream_size=0
        self.stream_aligned=False; self.stream_prepare_at=time.monotonic()
        self.stream_started=time.monotonic(); self.path=None; self.media=None; self.file_stamp=None
        self.ready_sent=None; self.buffering=False; self.seeking=False
        self.timeline=[]; self.revision=-1; self.playback.reset(); self.player.pause()
        self.player.surface.hide()
        self.update(mediaMode='http',fileName='Online stream',fileLoaded=False,hashing=False,
                    position=0.,duration=0.,playing=False,playable=False,error='',streamStatus='Connecting to the video host',
                    tracks=[],subtitleTracks=[],audioId='auto',subtitleId='auto')
        def worker():
            from .http_stream import probe
            result=probe(link)
            if not result.get('error') and (shared or self.room_stream and self.room_stream.get('hybrid')):
                try:
                    from .content_id import remote
                    result['fingerprint']=remote(link,result['size'])
                except ValueError as exc:result=dict(error=str(exc))
            self.streamProbeDone.emit(generation,result)
        threading.Thread(target=worker,daemon=True,name='SyncPlayer-HTTP-Probe').start()

    @Slot(int, object)
    def stream_probed(self, generation, result):
        if generation!=self.file_generation or self.data['mediaMode']!='http': return
        if result.get('error'): return self.stream_error(result['error'])
        self.stream_size=result['size']
        self.stream_fingerprint=result.get('fingerprint','')
        self.update(streamStatus='Preparing and buffering video')
        try: loaded=self.player.load(self.stream_link,network=True)
        except Exception: loaded=False
        if not loaded: self.stream_error('The streaming player could not start')

    def stream_error(self, message):
        self.stream_failed=True; self.player.pause(); self.player.surface.hide()
        self.update(fileLoaded=False,error=message,streamStatus='Streaming stopped',playing=False)
        self.ready_sent=None

    @Slot()
    def retryStream(self):
        if self.data['mediaMode']=='http' and self.stream_link:
            prepare=self.stream_prepare
            self.open_stream(self.stream_link,self.stream_id,retry=True)
            self.stream_prepare=prepare

    def movie_source_scope(self):
        if not self.data['canControl']:
            return True
        if not (self.room_stream or self.youtube_id or any(member.get('mediaInfo') for member in self.data['members'])):
            return False
        room=self.data['room']
        dialog=QMessageBox()
        dialog.setWindowTitle(tr('movie_source_scope'))
        dialog.setText(tr('movie_source_scope'))
        personal=dialog.addButton(tr('movie_source_personal'),QMessageBox.AcceptRole)
        shared=dialog.addButton(tr('movie_source_shared'),QMessageBox.ActionRole)
        dialog.addButton(tr('cancel_19766e'),QMessageBox.RejectRole)
        dialog.setDefaultButton(personal)
        dialog.exec()
        if not self.data['connected'] or self.data['room']!=room:return None
        if dialog.clickedButton()==personal:return True
        if dialog.clickedButton()==shared and self.data['canControl']:return False
        return None

    def share_stream(self, link):
        if self.data['canControl'] and self.actions.allow('request:media'):
            self.open_stream(link,self.stream_id,shared=True)

    @Slot()
    def openRoomLink(self):
        if self.room_stream and self.room_stream.get('url'):
            self.open_stream(self.room_stream['url'],self.room_stream['id'])

    @Slot()
    def browseYoutube(self):
        if self.data["connected"] and not self.data["youtubeSupported"]:
            return self.update(error="Update the server for YouTube")
        if self.data["connected"] and not self.data["canControl"]:
            return self.update(error="Ask the host for playback control to choose a video")
        link, accepted = QInputDialog.getText(None, tr('play_from_youtube_ab8db5'), tr('youtube_video_url_fb5020'))
        if accepted and link.strip():
            video_id = self.youtube_video_id(link.strip())
            if not video_id: return self.update(error="Enter a valid YouTube URL")
            if self.data["connected"]:
                if self.actions.allow('request:media'):self.net.send(dict(type="youtube", videoId=video_id))
            else: self.open_youtube(video_id)

    @staticmethod
    def youtube_video_id(value):
        # Official share/watch/embed/shorts forms; arbitrary remote URLs are
        # deliberately rejected so this path remains an official YouTube embed.
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", value): return value
        try:
            parsed = urlsplit(value if "://" in value else "https://"+value)
            if parsed.scheme not in ("https", "http") or parsed.username or parsed.password: return ""
            host, parts = parsed.hostname, parsed.path.strip("/").split("/")
            if host in ("youtu.be", "www.youtu.be"): candidate = parts[0]
            elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com"):
                candidate = parse_qs(parsed.query).get("v", [""])[0] if parsed.path == "/watch" else (parts[1] if len(parts)==2 and parts[0] in ("embed", "shorts", "live") else "")
            else: return ""
            return candidate if re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate) else ""
        except ValueError: return ""

    def youtube_send(self, payload):
        if self._closing:return
        payload=self.youtube_sync.command(payload,time.monotonic())
        if payload is None:return
        self.youtube_bridge.command.emit(json.dumps(payload,separators=(',',':')))

    def youtube_poll(self):
        pass  # Position samples are pushed by the dedicated WebChannel.

    @Slot()
    def youtubePageReady(self):
        self.youtube_page_ready = True
        if self.youtube_id: self.youtube_send(dict(type="load", videoId=self.youtube_id))

    @Slot(str)
    def youtubeEvent(self, serialized):
        try: event = json.loads(serialized)
        except (TypeError, ValueError): return
        if not isinstance(event, dict): return
        if self.data["mediaMode"] != "youtube" or event.get("videoId", self.youtube_id) != self.youtube_id: return
        kind = event.get("kind")
        if kind == "error":
            self.youtube_failed = True
            self.net.send(dict(type="status", ready=False, rtt=self.clock.rtt))
            return self.update(error="YouTube playback failed: " + str(event.get("message", "Unknown error")), hashing=False, fileLoaded=False)
        if self.youtube_failed: return
        if kind == "position":
            try:
                position = float(event.get("position", 0))
                duration = max(0., float(event.get("duration", 0)))
                state = int(event.get("state", -1))
            except (TypeError, ValueError): return
            if not math.isfinite(position) or not math.isfinite(duration): return
            now=time.monotonic()
            try:
                if not self.youtube_sync.sample(event,now):return
            except (ValueError,TypeError):return
            self.youtube_position = self.youtube_sync.actual(now)
            self.youtube_playing = state == 1
            # YouTube buffers during every initial play/seek. Its iframe keeps
            # control of buffering; immediately marking the room unready here
            # would cancel the play command before any frame can be streamed.
            self.youtube_state = state
            for intent in event.get("intents", [])[:3]:
                if not isinstance(intent, dict): continue
                action = intent.get("action")
                if action in ("play", "pause", "seek") and self.data["canControl"] and self.data["playable"] and self.clock.ready:
                    self.youtube_sync.provisional(self.timeline[-1].revision if self.timeline else -1,now)
                    self.control(action, float(intent.get("position", 0)))
                elif action == "seek" and not self.data["canControl"]:
                    self.resyncPlayback()
            if duration > .01:
                self.youtube_duration = duration
                if self.data["mediaMode"] == "youtube" and not self.data["fileLoaded"]:
                    self.media = dict(source="youtube", videoId=self.youtube_id, duration=duration)
                    self.update(fileName="YouTube • " + self.youtube_id, fileLoaded=True, hashing=False,
                                duration=duration, position=self.youtube_position, mediaMode="youtube", error="")
                    self.player.surface.hide()
                    self.publish_media()

    def open_youtube(self, link):
        video_id = self.youtube_video_id(link)
        if not video_id: return self.update(error="Enter a valid YouTube URL")
        self.save_resume()
        self.file_generation += 1
        self.path = self.file_stamp = None
        self.media = None
        self.youtube_id, self.youtube_duration, self.youtube_position, self.youtube_playing = video_id, 0., 0., False
        self.youtube_sync.reset()
        self.stream_id=''; self.room_stream=None; self.last_stream_state=None
        self.youtube_failed = False
        self.stream_id=''; self.room_stream=None; self.last_stream_state=None
        self.last_youtube_load = 0.
        self.youtube_load_started = time.monotonic()
        self.buffering = False; self.seeking = False
        self.playback.reset(); self.timeline = []; self.revision = -1; self.ready_sent = None
        self.net.send(dict(type="media", media=None))
        self.player.pause(); self.player.surface.hide()
        self.update(fileName="YouTube • " + video_id, fileLoaded=False, hashing=True, hashPercent=0,
                    duration=0., position=0., error="", playing=False, playable=False,
                    syncNeedsAttention=False, tracks=[], subtitleTracks=[], mediaMode="youtube")
        self.youtube_send(dict(type="load", videoId=video_id))

    @Slot(str)
    def dropFile(self, url):
        value = QUrl(url)
        if value.isLocalFile(): self.choose_path(value.toLocalFile())
        else: self.update(error="Choose a local file")

    def choose_path(self, path):
        if Path(path).suffix.lower() in (".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".sup", ".smi"):
            return self.open_path(path)
        personal=self.movie_source_scope() if self.data['connected'] else False
        if personal is not None:self.open_path(path,personal=personal)

    def open_path(self, path,personal=False):
        path = Path(path)
        if not path.is_file(): return self.update(error="File not found")
        if path.suffix.lower() in (".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".sup", ".smi"):
            return self.load_subtitle(path)
        if self.data['connected'] and not personal and not self.actions.allow('request:media'):return
        modern=bool(self.data['connected'] and self.data['hybridAvailable'])
        if self.data['mediaMode']=='http' and self.data['connected'] and not personal and not modern:
            if not self.data['canControl']: return self.update(error='Playback control is required to change media')
            self.net.send(dict(type='stream',url=''))
        if self.data["mediaMode"] == "youtube" and self.data["connected"] and not personal:
            if not self.data["canControl"]: return self.update(error="Ask the host for playback control to change media")
            self.net.send(dict(type="youtube", videoId=""))
        if self.data["mediaMode"] == "youtube": self.youtube_apply(dict(type="pause"))
        self.save_resume()
        self.file_generation += 1
        self.skip_resume_offer=personal and bool(self.room_stream)
        self.resume_offered_key = None
        self.resume_target = None
        generation = self.file_generation
        self.path, self.media, self.file_stamp = path, None, None
        self.local_fingerprint=''; self.stream_loaded=False; self.stream_failed=False; self.selection_sent=None
        self.last_stream_state=None; self.stream_aligned=False; self.stream_prepare_at=time.monotonic()
        self.pending_movie=modern and not personal and self.data['canControl']
        self.playback.reset()
        if not personal:self.timeline = []
        self.revision = -1
        self.buffering = False
        self.ready_sent = None
        self.net.send(dict(type="media", media=None))
        self.player.pause()
        self.update(fileName=path.name, fileLoaded=False, hashing=True, hashPercent=0, duration=0., position=0., error="", playing=False,
                    playable=False, syncNeedsAttention=False, tracks=[], subtitleTracks=[], audioId="auto", subtitleId="auto")
        self.update(mediaMode="local")
        if not self.player.load(path):
            self.update(hashing=False)
            return
        def hash_file():
            try:
                before = path.stat()
                from .content_id import local
                fingerprint=local(path)
                digest = hashlib.sha256()
                done, last_percent = 0, -1
                with path.open("rb") as stream:
                    while chunk := stream.read(4 * 1024 * 1024):
                        if generation != self.file_generation: return
                        digest.update(chunk)
                        done += len(chunk)
                        percent = int(done * 100 / max(before.st_size, 1))
                        if percent != last_percent:
                            self.hashProgress.emit(generation, percent)
                            last_percent = percent
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise ValueError("The file changed during verification; open it again")
                self.hashDone.emit(generation, dict(sha256=digest.hexdigest(), size=before.st_size,
                                                  fingerprint=fingerprint,
                                                  stamp=(before.st_size, before.st_mtime_ns)))
            except Exception as exc: self.hashDone.emit(generation, str(exc))
        threading.Thread(target=hash_file, daemon=True).start()

    @Slot(int, int)
    def hash_progress(self, generation, percent):
        if generation == self.file_generation: self.update(hashPercent=percent)

    @Slot(int, object)
    def hashed(self, generation, result):
        if generation != self.file_generation: return
        if isinstance(result, str): return self.player_failed(result)
        self.file_stamp = result.pop("stamp")
        self.media = result
        self.local_fingerprint=result.get('fingerprint','')
        self.update(hashing=False)
        self.publish_media()
        self.offer_resume()

    @Slot()
    def loaded(self):
        if self.data['mediaMode']=='youtube': return
        if self.data['mediaMode']=='http':
            formats=set(str(self.player.engine.file_format or '').split(','))
            supported={'mkv','matroska','webm','mov','mp4','m4a','3gp','3g2','mj2','avi','flv','mpeg','mpegts','mp3','flac','ogg','wav'}
            if not formats.intersection(supported) or not self.player.engine.seekable or self.player.duration<=0:
                return self.stream_error('This source is not seekable; choose a direct MKV/MP4 link')
            self.stream_loaded=True
        self.player.pause()
        if self.stream_id and self.data['mediaMode']=='local':self.stream_loaded=True
        self.update(fileLoaded=True, duration=self.player.duration)
        self.player.engine.volume = self.data["volume"]
        self.player.engine.mute = self.data["muted"]
        self.player.surface.setVisible(bool(self.data["room"]))
        self.publish_media()
        if self.data['mediaMode']=='http' and self.stream_loaded and not self.pending_movie and self.timeline:
            self.player.seek(self.timeline[0].position)
        self.offer_resume()

    def resume_key(self):
        digest=self.local_fingerprint if self.path else self.stream_fingerprint if self.data['mediaMode']=='http' else None
        return 'resume/'+digest if digest else None

    def save_resume(self):
        key = self.resume_key()
        if not key or not self.data["fileLoaded"] or self.player.duration < 30: return
        position = float(self.player.position)
        # Do not offer an almost-finished movie as a continuation.
        if position < 10 or self.resume_target is not None:return
        if position >= self.player.duration - 15:
            self.settings.remove(key)
            return
        self.settings.setValue(key, dict(name=self.data['fileName'], size=(self.media or {}).get('size', 0),
                                         duration=round(self.player.duration, 3), position=round(position, 3),
                                         savedAt=int(time.time())))

    def offer_resume(self):
        key = self.resume_key()
        if self.skip_resume_offer or not key or key == self.resume_offered_key or not self.data["fileLoaded"] or self.data["hashing"]: return
        entry = self.settings.value(key, None)
        if entry is None and self.path and self.media and self.media.get('sha256'):
            old='resume/'+self.media['sha256']
            entry=self.settings.value(old,None)
            if isinstance(entry,dict):self.settings.setValue(key,entry);self.settings.remove(old)
        if not isinstance(entry, dict): return
        position = float(entry.get("position", 0))
        if not 10 <= position < self.player.duration - 15: return
        if self.data['connected'] and not self.data['canControl']:return
        self.resume_offered_key = key
        choice = QMessageBox.question(None, tr('resume_watching_e836ee'),
                                      tr('label_e92d0efc6e',self.data['fileName'],self.format_time(position)),
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if choice == QMessageBox.Yes:
            if self.data['connected'] and self.data['canControl']:
                self.resume_target=(key,position)
            elif not self.data['connected']:self.player.seek(position)
        else:
            self.settings.remove(key)

    @staticmethod
    def format_time(value):
        value = max(0, int(value))
        return f"{value//3600:02}:{value%3600//60:02}:{value%60:02}"

    def publish_media(self):
        details=self.player.details() if self.data['fileLoaded'] and self.data['mediaMode']!='youtube' else {}
        if self.path and self.media and self.data['fileLoaded']:
            self.media['duration']=self.player.duration;self.media['details']=details
        if self.pending_movie and self.data['mediaMode']=='http':
            if self.data['fileLoaded'] and self.stream_fingerprint and self.player.duration>0:
                self.pending_movie=False
                if self.data['canControl']:
                    identity=dict(size=self.stream_size,duration=self.player.duration,fingerprint=self.stream_fingerprint,details=details)
                    self.net.send(dict(type='movie',identity=identity,url=self.stream_link))
            return
        if self.data['fileLoaded'] and self.path and self.media and self.local_fingerprint and self.pending_movie:
            self.pending_movie=False; self.selection_sent=self.local_fingerprint
            if not self.data['canControl']:return
            self.net.send(dict(type='movie',identity=dict(size=self.media['size'],duration=self.player.duration,fingerprint=self.local_fingerprint,details=details),url=''))
            return
        if self.room_stream and self.room_stream.get('hybrid'):
            fp=self.local_fingerprint if self.data['mediaMode']=='local' else self.stream_fingerprint
            if not self.room_stream.get('identity') and self.stream_link!=self.room_stream.get('url'):
                self.stream_loaded=False
                return
            if fp and self.data['fileLoaded']:
                size=self.path.stat().st_size if self.data['mediaMode']=='local' else self.stream_size
                outgoing=dict(source='http',streamId=self.stream_id,size=size,duration=self.player.duration,fingerprint=fp,details=details)
                identity=self.room_stream.get('identity')
                if identity and not same_movie(identity,outgoing):
                    self.stream_loaded=False
                    self.update(error=tr('movie_source_mismatch'))
                    return
                self.stream_loaded=True
                if self.data['mediaMode']=='http':self.media=outgoing
                self.net.send(dict(type='media',media=outgoing)); self.ready_sent=None
            return
        if not self.room_stream and self.data['hybridAvailable'] and self.data['mediaMode']!='youtube':return
        if self.data['mediaMode']=='http':
            if self.stream_loaded and self.stream_size and self.player.duration>0:
                self.media=dict(source='http',streamId=self.stream_id,size=self.stream_size,duration=self.player.duration)
                self.net.send(dict(type='media',media=self.media)); self.ready_sent=None
            return
        valid_duration = self.youtube_duration if self.data["mediaMode"] == "youtube" else self.player.duration
        if self.media and self.data["fileLoaded"] and valid_duration > 0:
            if self.data["mediaMode"] == "youtube":
                self.media["duration"] = self.youtube_duration
                self.net.send(dict(type="media", media=self.media))
            else:
                self.media["duration"] = self.player.duration
                outgoing={k:self.media[k] for k in ('sha256','size','duration')}
                if self.data['hybridAvailable']:outgoing['details']=details
                self.net.send(dict(type='media',media=outgoing))
            self.ready_sent = None

    @Slot(str)
    def player_failed(self, message):
        if self.data['mediaMode']=='http':
            if self.http_retries<3 and self.data['fileLoaded']:
                generation=self.file_generation
                self.http_retries+=1
                self.stream_loaded=False;self.ready_sent=None
                QTimer.singleShot(1000*2**(self.http_retries-1),lambda:self.retryStream() if not self._closing and self.file_generation==generation else None)
                return
            return self.stream_error('Streaming interrupted; check the link and your connection')
        if self.data['mediaMode']=='youtube': return
        self.player.pause()
        self.player.surface.hide()
        self.media = None
        self.file_generation += 1
        self.update(fileLoaded=False, hashing=False, error=message, mediaMode="local")
        self.net.send(dict(type="media", media=None))

    @Slot(str, object)
    def player_event(self, name, value):
        if self._closing:return
        if name=='sub-text':
            self.subtitle_text(str(value or ''));return
        if name == "paused-for-cache": self.buffering = bool(value)
        elif name == "seeking":
            self.seeking = bool(value)
            if value: self.seek_started = time.monotonic()
        elif name in ("aid", "sid"):
            self.update(**{"audioId" if name == "aid" else "subtitleId": str(value) if value is not False else "no"})
        elif name == "track-list":
            self.subtitle_codecs={str(t['id']):str(t.get('codec','')).lower() for t in value if t.get('type')=='sub'}
            self.selected_subtitle_codec=next((str(t.get('codec','')).lower() for t in value if t.get('type')=='sub' and t.get('selected')),'')
            value = value or []
            def describe(t):
                languages={'fa':tr('persian_742890'),'fas':tr('persian_742890'),'per':tr('persian_742890'),'en':'English','eng':'English','ar':tr('arabic_bafb66'),'ara':tr('arabic_bafb66')}
                language=languages.get(t.get('lang'),t.get('lang',''))
                identifier=str(t['id'])
                title=t.get('title') or language or (tr('audio_track_5bec1e') if t['type']=='audio' else tr('subtitle_6512f0'))+identifier
                details=[]
                if language and language!=title: details.append(language)
                if t.get('codec'): details.append(str(t['codec']).upper())
                if t.get('demux-samplerate'): details.append(f"{int(t['demux-samplerate']):,} Hz")
                channels=t.get('audio-channels') or t.get('demux-channel-count')
                if channels: details.append(str(channels)+' ch' if isinstance(channels,int) else str(channels))
                if t.get('external'): details.append(tr('external_68c114'))
                return dict(id=str(t['id']),title=title,details=' · '.join(details))
            audio = [describe(t) for t in value if t["type"] == "audio"]
            subs = [dict(id="no", title=tr('subtitles_off_6a5216'),details='')] + [describe(t) for t in value if t["type"] == "sub"]
            self.update(tracks=audio, subtitleTracks=subs)
        

    @Slot(str, float)
    def control(self, action, position=0., *, continuous=False):
        if not self.data["canControl"]:
            return self.update(error="You are a viewer; ask the host for playback control")
        if not self.clock.ready:
            return self.update(status=tr('sync_clock_wait'))
        if not self.data["playable"] and not self.stream_id:
            self.update(error="Everyone must prepare a compatible copy first")
            return
        if not self.actions.allow('request:seek' if action=='seek' else 'request:transport',bypass=continuous):return
        self.update(error="")
        target = max(0., min(position, self.data["duration"]))
        self.net.send(dict(type="control", id=uuid.uuid4().hex, action=action, position=target))
        if action == "seek" and self.data["connected"] and self.data["fileLoaded"]:
            revision = self.timeline[-1].revision if self.timeline else -1
            self.pending_seek = (target, revision, time.monotonic()+15, self.file_generation)
            self.seek_acknowledged = False
            self.update(timelinePosition=target)

    @Slot(float)
    def seekTimeline(self,position):self.control('seek',position,continuous=True)

    @Slot()
    def togglePlay(self):
        playing = self.timeline[-1].playing if self.timeline else self.data["playing"]
        if self.stream_id and self.data['streamAutoResume']: playing=True
        self.control("pause" if playing else "play", 0.)

    @Slot(float)
    def skip(self, delta):
        position = self.youtube_position if self.data["mediaMode"] == "youtube" else self.player.position
        self.control("seek", max(0., position + delta))

    def playback_event(self, event, **values):
        # Diagnostics contain correction reasons and deltas, never a path,
        # filename, room code, chat, microphone samples or movie timestamps.
        try: Trace().event(event, **values)
        except OSError: pass

    @Slot()
    def resyncPlayback(self):
        if not (self.data["connected"] and self.data["playable"] and self.data["fileLoaded"] and self.clock.ready): return
        now = time.monotonic()+self.clock.offset
        state = next((item for item in reversed(self.timeline) if item.at <= now),None)
        if state is None: return
        target = state.position_at(now,self.data["duration"])
        actual = self.youtube_position if self.data["mediaMode"] == "youtube" else self.player.position
        error = target-actual
        if self.data["mediaMode"] == "youtube": self.youtube_apply(dict(type="seek", position=target))
        else:
            self.player.normal_speed()
            self.player.seek(target)
        self.playback.aligned()
        self.update(syncNeedsAttention=False)
        self.playback_event("movie_seek",reason="user_resync",drift_ms=round(error*1000,1))

    @Slot(float)
    def setVolume(self, value):
        value = max(0, min(100, int(value)))
        self.update(volume=value, muted=False)
        if self.player.engine:
            self.player.engine.volume = value
            self.player.engine.mute = False
        if self.data["mediaMode"] == "youtube": self.youtube_send(dict(type="volume", value=value))

    @Slot(float)
    def timelineHover(self, value):
        """Native tooltip avoids reserving/compositing any video overlay area."""
        self.last_timeline_hover = self.format_time(value)
        self.time_hint.show_above(self.last_timeline_hover,QCursor.pos())

    @Slot()
    def hideTimelineHover(self):
        self.time_hint.hide()

    @Slot()
    def toggleMute(self):
        self.update(muted=not self.data["muted"])
        if self.player.engine: self.player.engine.mute = self.data["muted"]
        if self.data["mediaMode"] == "youtube": self.youtube_send(dict(type="mute" if self.data["muted"] else "unmute"))

    def youtube_apply(self, payload):
        self.youtube_suppress_until = time.monotonic() + .8
        self.youtube_send(payload)

    @Slot(str, str)
    def selectTrack(self, kind, identifier):
        if self.player.engine:
            if kind == "audio": self.player.engine.aid = identifier
            elif kind == "sub": self.player.engine.sid = identifier
            else: return
            self.update(**{"audioId" if kind == "audio" else "subtitleId": identifier})

    @Slot()
    def showAudioTracks(self): self.show_track_menu('audio')

    @Slot()
    def showSubtitleTracks(self): self.show_track_menu('sub')

    def show_track_menu(self, kind):
        if not self.data['fileLoaded'] or self.data['mediaMode']=='youtube': return
        menu=PanelMenu()
        menu.setLayoutDirection(QApplication.layoutDirection())
        self.populate_track_menu(menu, kind)
        self.track_menu_open=True; self.time_hint.hide()
        try: menu.exec(QCursor.pos())
        finally: self.track_menu_open=False; menu.deleteLater()

    def populate_track_menu(self, menu, kind):
        current=self.data['audioId' if kind=='audio' else 'subtitleId']
        def entry(title,callback,checked=None):
            item=menu.addAction(title.replace('&','&&'))
            if checked is not None: item.setCheckable(True); item.setChecked(checked)
            item.triggered.connect(lambda _=False:callback())
        if kind=='audio':
            entry(tr('automatic_d461a4'),lambda:self.selectTrack(kind,'auto'),current=='auto')
            entry(tr('no_audio_907f6d'),lambda:self.selectTrack(kind,'no'),current=='no')
            tracks=self.data['tracks']
        else:
            entry(tr('open_external_subtitle_0833f3'),self.browseSubtitle)
            entry(tr('subtitles_off_6a5216'),lambda:self.selectTrack(kind,'no'),current=='no')
            entry(tr('subtitle_settings_b3ad33'),lambda:QTimer.singleShot(0,self.openSubtitleSettings))
            tracks=[t for t in self.data['subtitleTracks'] if t['id']!='no']
        menu.addSeparator()
        for track in tracks:
            title=track['title']+('   ·   '+track.get('details','') if track.get('details') else '')
            entry(title,lambda t=track:self.selectTrack(kind,t['id']),current==track['id'])
        if not tracks:
            item=menu.addAction(tr('no_tracks_in_this_file_c33bb5')); item.setEnabled(False)

    @Slot(str)
    def player_input(self, action):
        callbacks = {"play": self.togglePlay, "menu": self.showContextMenu, "back": lambda: self.skip(-10),
                     "forward": lambda: self.skip(10), "volume-up": lambda: self.setVolume(self.data["volume"]+5),
                     "volume-down": lambda: self.setVolume(self.data["volume"]-5), "fullscreen": self.toggleFullscreen,
                     "mute": self.toggleMute, "open": self.browse, "subtitle": self.browseSubtitle,
                     "escape": lambda: self.toggleFullscreen() if self.data["fullscreen"] else None}
        if action in callbacks: callbacks[action]()

    def eventFilter(self, watched, event):
        if watched is self.window and event.type()==QEvent.Close:
            self.close()
            QTimer.singleShot(0,QApplication.instance().quit)
            return False
        if self._closing:return False
        kind = event.type()
        if (watched is self.player.surface or watched is self.full_controls) and kind == QEvent.MouseButtonRelease and event.button() == Qt.RightButton:
            self.showContextMenu()
            return True
        if watched is self.player.surface:
            if kind == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
                self.togglePlay()
                return True
            if kind == QEvent.Wheel:
                self.volume_wheel_remainder+=event.angleDelta().y()
                ticks=math.trunc(self.volume_wheel_remainder/120)
                if ticks:self.setVolume(self.data["volume"]+ticks*5);self.volume_wheel_remainder-=ticks*120
                return True
        return super().eventFilter(watched, event)

    @Slot(str, float)
    def setMediaOption(self, option, value):
        mapping = {"subDelay": ("sub_delay", -600, 600), "audioDelay": ("audio_delay", -60, 60),
                   "subSize": ("sub_font_size", 12, 100)}
        if option not in mapping or not self.player.engine: return
        if option=='subSize':
            self.subtitle_layer.style.size=max(12,min(100,int(value)));self.subtitle_layer.style.save(self.settings);self.subtitle_layer.relayout()
        prop, low, high = mapping[option]
        value = max(low, min(high, value))
        try:
            setattr(self.player.engine, prop, value)
            self.update(**{option: value})
        except Exception:
            self.update(error="Could not change media settings")

    @Slot()
    def showContextMenu(self):
        if self.context_menu_open:return
        menu = PanelMenu()
        def action(title, callback):
            item = menu.addAction(title)
            item.triggered.connect(lambda _=False: callback())
        menu.setObjectName('mediaMenu');menu.setLayoutDirection(QApplication.layoutDirection())
        action(tr('open_file_ctrl_o_15febf'),self.browse)
        action(tr('open_direct_link_a98b9f'),self.browseStream)
        action(tr('youtube_link_80ef81'),self.browseYoutube)
        menu.addSeparator()
        tracks_available = self.data['fileLoaded'] and self.data['mediaMode'] != 'youtube'
        for kind, label in (('sub', 'subtitle_tracks_fff273'), ('audio', 'audio_tracks_59d03b')):
            tracks_menu = PanelMenu(menu)
            tracks_menu.setTitle(tr(label))
            menu.addMenu(tracks_menu)
            tracks_menu.setEnabled(tracks_available)
            if tracks_available:
                self.populate_track_menu(tracks_menu, kind)
        action(tr('subtitle_settings_b3ad33'),lambda:QTimer.singleShot(0,self.openSubtitleSettings))
        action(tr('audio_settings_419a6c'),lambda:QTimer.singleShot(0,self.openVoiceSettings))
        self.context_menu_open = True
        self.refresh_controls()
        try: menu.exec(QCursor.pos())
        finally:
            self.context_menu_open = False
            menu.deleteLater()
            self.refresh_controls()

    @Slot()
    def browseSubtitle(self):
        if not self.data["fileLoaded"]: return
        path, _ = QFileDialog.getOpenFileName(None, tr('external_subtitle_d5b32b'), "", "Subtitles (*.srt *.ass *.ssa *.vtt *.sub *.idx *.sup *.smi)")
        if path: self.load_subtitle(Path(path))

    def load_subtitle(self, path):
        if self.player.engine and self.data["fileLoaded"]:
            try:
                raw=path.read_bytes()
                identity=hashlib.sha256(raw).hexdigest()
                self.subtitle_external_keys[str(path)]=identity
                if path.suffix.lower() in ('.srt','.vtt','.ass','.ssa'):
                    encoding='utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
                    try:sample=raw[:262144].decode(encoding)
                    except UnicodeError:sample=raw[:262144].decode('cp1256',errors='replace')
                    key=hashlib.sha256(identity.encode()).hexdigest()
                    self.subtitle_detected[key]='legacy' if legacy_order(sample) else 'standard'
                self.player.engine.command("sub-add", str(path), "select")
            except Exception: self.update(error="Could not read subtitle")

    @Slot()
    def toggleFullscreen(self):
        self.hide_controls()
        full = not self.data["fullscreen"]
        # Let Qt preserve the native frame and normal geometry across window states.
        if full:
            self.saved_visibility = self.window.visibility()
            self.window.showFullScreen()
        elif self.saved_visibility == self.window.Visibility.Maximized:
            self.window.showMaximized()
        else:
            self.window.showNormal()
        self.update(fullscreen=full, fullscreenControls=False)
        self.full_geometry()
        self.window.requestActivate()

    def full_geometry(self):
        if self._closing:return
        if self.data["fullscreen"]:
            rectangle = QRect(0, 0, self.window.width(), self.window.height())
            self.player.geometry(0, 0, rectangle.width(), rectangle.height())
        else:
            rectangle = self.video_rect
        if not rectangle.isEmpty():
            self.full_controls.setGeometry(QRect(rectangle.x(), rectangle.bottom()+1-104,
                                                 rectangle.width(), 104))
            if self.full_controls.isVisible(): self.full_controls.raise_()

    def refresh_controls(self):
        if self._closing:return
        for notice in (self.notification,self.admission,self.connection_notice):
            if notice.isVisible():notice.reposition();notice.raise_()
        if self.data['fullscreen'] and not self.data['fileLoaded']:self.player.surface.hide()
        rectangle = (QRect(0, 0, self.window.width(), self.window.height())
                     if self.data["fullscreen"] else self.video_rect)
        local = self.window.mapFromGlobal(self.cursor_position())
        over_bottom = (rectangle.contains(local) and local.y() >= rectangle.bottom()+1-104)
        controls = self.full_controls.rootObject()
        dragging = bool(controls and controls.property("interacting"))
        available = ((self.data["fileLoaded"] or self.data["fullscreen"]) and self.data["room"] and
                     self.data["mediaMode"] != "youtube" and not self.context_menu_open and
                     self.window.isVisible() and self.window.visibility() != self.window.Visibility.Minimized)
        shown = self.data["fullscreenControls"]
        if not available:
            if shown or self.full_controls.isVisible():
                self.hide_controls()
                self.update(fullscreenControls=False)
        else:
            wanted = not self.data["fileLoaded"] or over_bottom or dragging or (shown and self.track_menu_open)
            if wanted != shown:
                self.controls_fade.stop()
                if wanted:
                    self.full_controls.show()
                    self.full_controls.raise_()
                else:
                    self.time_hint.hide()
                self.update(fullscreenControls=wanted)
                self.controls_fade.setStartValue(self.full_controls.opacity())
                self.controls_fade.setEndValue(1. if wanted else 0.)
                self.controls_fade.start()
        if self.data['playing'] and self.subtitle_layer.editing:self.subtitle_layer.finish(True)
        self.refresh_subtitles()

    def hide_controls(self):
        self.controls_fade.stop()
        self.full_controls.hide()
        self.full_controls.setOpacity(0.)
        self.time_hint.hide()

    def finish_controls_fade(self):
        if not self.data["fullscreenControls"]:
            self.full_controls.hide()

    def refresh_subtitles(self):
        if self._closing:return
        engine=self.player.engine
        codec=self.subtitle_codecs.get(self.data['subtitleId'],self.selected_subtitle_codec)
        image=codec in ('hdmv_pgs_subtitle','dvd_subtitle','dvb_subtitle','xsub','pgs')
        custom=not image and not (codec in ('ass','ssa') and self.subtitle_layer.style.nativeAss)
        if engine and custom!=self._subtitle_custom:
            try:engine.sub_visibility=not custom;self._subtitle_custom=custom
            except Exception:pass
        rect=QRect(0,0,self.window.width(),self.window.height()) if self.data['fullscreen'] else self.video_rect
        picture=self.player.picture_rect(rect)
        global_rect=QRect(self.window.mapToGlobal(picture.topLeft()),picture.size())
        obstruction=None
        progress=0.
        if self.full_controls.isVisible():
            obstruction=QRect(self.full_controls.mapToGlobal(QPoint(0,0)),self.full_controls.size())
            progress=self.full_controls.opacity()

        if engine and not custom:
            lift=max(0,global_rect.bottom()+1-obstruction.top()+12) if obstruction is not None and global_rect.intersects(obstruction) else 0
            position=round(max(0,100-lift/max(1,rect.height())*100*progress),1)
            if getattr(self,'_native_sub_position',None)!=position:
                try:engine.sub_pos=position;self._native_sub_position=position
                except Exception:pass
        visible=bool(custom and self.data['fileLoaded'] and self.data['room'] and self.data['mediaMode']!='youtube' and self.data['subtitleId']!='no' and self.window.isVisible() and self.window.visibility()!=self.window.Visibility.Minimized and QApplication.activeModalWidget() is None)
        self.subtitle_layer.configure(global_rect,visible,obstruction,progress)

    @Slot(float,float)
    def subtitle_position_changed(self,x,y):
        if not self.subtitle_layer.editing:self.subtitle_layer.style.save(self.settings)

    @Slot(bool)
    def subtitle_edit_finished(self,save):
        if self._closing:return
        if not save and self.subtitle_edit_snapshot:
            self.subtitle_layer.style=self.subtitle_edit_snapshot;self.subtitle_layer.relayout()
        if save:self.subtitle_layer.style.save(self.settings)
        self.subtitle_edit_snapshot=None
        self.window.requestActivate()

    @Slot()
    def editSubtitlePosition(self):
        if self.data['playing']:
            return self.update(error=tr('pause_before_subtitle_drag'))
        codec=self.subtitle_codecs.get(self.data['subtitleId'],self.selected_subtitle_codec)
        if codec in ('hdmv_pgs_subtitle','dvd_subtitle','dvb_subtitle','xsub','pgs'):
            return self.update(error='This is an image subtitle; text styling and dragging are unavailable')
        if not self.data['fileLoaded'] or self.data['subtitleId']=='no':return self.update(error='Enable a text subtitle first')
        self.subtitle_edit_snapshot=SubtitleStyle(**vars(self.subtitle_layer.style))
        self.subtitle_layer.style.nativeAss=False;self.refresh_subtitles();self.subtitle_layer.edit()

    def subtitle_key(self):
        track=next((t for t in (self.player.engine.track_list or []) if t.get('type')=='sub' and t.get('selected')),None) if self.player.engine else None
        if not track:return None
        external=track.get('external-filename','')
        if external:
            identity=self.subtitle_external_keys.get(str(Path(external)))
            if not identity:return None
        else:
            fingerprint=self.local_fingerprint or self.stream_fingerprint
            if not fingerprint:return None
            identity=fingerprint+':'+str(track.get('id'))+':'+str(track.get('codec'))+':'+str(track.get('lang',''))
        return hashlib.sha256(identity.encode()).hexdigest()

    def subtitle_text(self,text):
        key=self.subtitle_key()
        mode=self.settings.value('subtitleOrder/'+key,'') if key else ''
        previous=self.subtitle_layer.style.textOrder
        if key and key not in self.subtitle_detected and legacy_order(text):self.subtitle_detected[key]='legacy'
        self.subtitle_layer.style.textOrder=mode or self.subtitle_detected.get(key,'standard')
        self.subtitle_layer.setText(text)
        if previous!=self.subtitle_layer.style.textOrder:self.subtitle_layer.relayout()

    @Slot()
    def openSubtitleSettings(self):self.openVoiceSettings('subtitles')

    @Slot()
    def copyCode(self):
        QGuiApplication.clipboard().setText(self.data["lanAddress"].split(" • ")[0] if self.data["connectionMode"] == "lan" else self.data["room"])

    @Slot(float, float, float, float)
    def videoGeometry(self, x, y, w, h):
        if self._closing:return
        self.video_rect = QRect(round(x), round(y), max(1, round(w)), max(1, round(h)))
        if not self.data["fullscreen"]: self.player.geometry(x, y, w, h)
        self.full_geometry()

    @Slot(str)
    def saveName(self, value):
        value=value[:40]
        self.settings.setValue('name',value)
        self.settings.sync()
        self.data['name']=value

    @Slot()
    def clearError(self): self.update(error="")

    @Slot(bool)
    def overlayVisible(self, visible):
        self.player.surface.setVisible(not visible and bool(self.data["room"]) and self.data["fileLoaded"] and self.data["mediaMode"] != "youtube")

    def tick_stream(self, now):
        if not self.data['fileLoaded']:
            if self.data['mediaMode']=='http' and not self.stream_failed and now-self.stream_started>45:
                self.stream_error('Video host timed out; retry or choose a new link')
            return
        if self.pending_movie or not self.stream_loaded or not self.timeline or not self.clock.ready or not self.data['connected']: return
        server_now=now+self.clock.offset
        state=next((s for s in reversed(self.timeline) if s.at<=server_now),None)
        if not state: return
        target=state.position_at(server_now,self.data['duration'])
        if state.revision!=self.revision:
            previous=self.last_stream_state
            jump=previous is None or (state.playing==previous.playing and abs(state.position-previous.position_at(state.at,self.data['duration']))>.005)
            if jump and abs(target-self.player.position)>.10:self.player.seek(target)
            self.last_stream_state=state
            self.revision=state.revision
        if not self.stream_aligned and now-self.stream_prepare_at>.25 and not self.player.engine.seeking and abs(target-self.player.position)<.35:
            self.stream_aligned=True
        self.player.normal_speed()
        self.player.set_prefetch(not self.stream_manual_pause or not self.stream_aligned,minimal=self.stream_manual_pause)
        paused=not (state.playing and self.data['playable'])
        if bool(self.player.engine.pause)!=paused: self.player.engine.pause=paused
        self.data['playing']=not paused
        self.data['drift']=round((target-self.player.position)*1000,1)
        self.data['streamStatus']='Ready to stream' if self.data['playable'] else 'Buffering; waiting for everyone'

    def tick(self):
        if self._closing:return
        now = time.monotonic()
        self.refresh_controls()
        engine = self.player.engine
        if self.data["mediaMode"] == "youtube" and not self.data["fileLoaded"] and not self.youtube_failed and now-self.youtube_load_started > 35:
            self.youtube_failed = True
            self.update(hashing=False, error="YouTube timed out; check your connection or VPN and reopen the link")
        if self.data["mediaMode"] == "youtube" and not self.youtube_failed and not self.data["fileLoaded"] and now-self.last_youtube_load > 1:
            self.last_youtube_load = now
            self.youtube_send(dict(type="load", videoId=self.youtube_id))
        if self.data["mediaMode"] == "youtube" and now-self.last_youtube_poll > .25:
            self.last_youtube_poll = now
            self.youtube_poll()
        if self.stream_id: self.tick_stream(now)
        elif self.data["mediaMode"] == "youtube" and self.timeline and self.clock.ready and self.data["connected"] and self.data["fileLoaded"] and self.data["playable"]:
            server_now = now + self.clock.offset
            state = next((s for s in reversed(self.timeline) if s.at <= server_now),None)
            if state:
                target = state.position_at(server_now, self.data["duration"])
                self.youtube_position=self.youtube_sync.actual(now)
                commands,error=self.youtube_sync.decisions(state,server_now,self.data['duration'],self.data['playable'],now)
                for command in commands:self.youtube_apply(command)
                self.revision=state.revision
                self.data["playing"] = state.playing and self.data["playable"]
                self.data["drift"] = round(error * 1000, 1)
        elif engine and self.timeline and self.clock.ready and self.data["connected"] and self.data["fileLoaded"] and self.data["playable"]:
            server_now = now + self.clock.offset
            state = next((s for s in reversed(self.timeline) if s.at <= server_now), None)
            if state:
                target = state.position_at(server_now, self.data["duration"])
                actual = self.player.position
                error = target - actual
                try:
                    if state.revision != self.revision or now-self.last_correct >= .5:
                        decision = self.playback.evaluate(state,server_now,actual,self.data["duration"],
                                                          self.data["playable"],settling=self.seeking or self.buffering)
                        self.revision = state.revision
                        self.last_correct = now
                        previous_speed = self.player.normal_speed()
                        if previous_speed is not None:
                            self.playback_event("movie_speed_reset",observed_speed=previous_speed,speed=1.)
                        if decision.position is not None:
                            self.player.seek(decision.position)
                            self.playback_event("movie_seek",reason=decision.reason,drift_ms=round(error*1000,1),revision=state.revision)
                        if bool(engine.pause) != decision.paused: engine.pause = decision.paused
                        self.data["syncNeedsAttention"] = decision.needs_attention
                    self.data["playing"] = state.playing and self.data["playable"]
                    self.data["drift"] = round(error * 1000, 1)
                except Exception:
                    self.player_failed("Playback failed; reopen the file")
        ready = bool(self.media and "duration" in self.media and self.data["fileLoaded"] and not self.data["hashing"]
                     and not self.buffering and not (self.seeking and now - self.seek_started > 1.) and self.clock.ready)
        if self.stream_id:
            ready=bool(not self.pending_movie and self.stream_loaded and self.media and self.data['fileLoaded'] and not self.data['hashing'] and not self.stream_failed and self.stream_aligned and self.clock.ready and (self.data['mediaMode']=='local' or self.stream_manual_pause or self.player.stream_ready(playing=self.data['playing'])))
        if self.resume_target and ready and self.clock.ready and self.data['playable'] and self.data['canControl']:
            key,position=self.resume_target
            self.resume_target=None
            if key==self.resume_key():self.control('seek',position,continuous=True)
        if self.data["connected"] and (ready != self.ready_sent or now - self.last_status > 1.):
            packet=dict(type='status',ready=ready,rtt=self.clock.rtt)
            if self.stream_id: packet.update(streamId=self.stream_id,prepare=self.stream_prepare,failed=self.stream_failed)
            self.net.send(packet)
            self.ready_sent, self.last_status = ready, now
        if self.file_stamp and self.path and now - self.last_file_check > 2:
            self.last_file_check = now
            try:
                stat = self.path.stat()
                if (stat.st_size, stat.st_mtime_ns) != self.file_stamp:
                    self.file_stamp = None
                    self.player_failed("The file changed; reopen it")
            except OSError:
                self.file_stamp = None
                self.player_failed("The file is no longer accessible")
        if now - self.last_diagnostics > .1:
            self.last_diagnostics = now
            cursor = self.cursor_position()
            if cursor != self.last_cursor:
                self.cursor_idle_since = now
                self.last_cursor = cursor
                self.activity.emit()
            hide = bool(self.data['playing'] and self.player.surface.isVisible() and not self.full_controls.isVisible()
                        and self.video_rect.contains(self.window.mapFromGlobal(cursor)) and now-self.cursor_idle_since>2.5)
            if hide != self.cursor_hidden:
                self.cursor_hidden=hide
                self.player.surface.setCursor(QCursor(Qt.BlankCursor if hide else Qt.ArrowCursor))
            position = self.youtube_position if self.data["mediaMode"] == "youtube" else self.player.position
            timeline_position = position
            if self.pending_seek:
                requested, revision, deadline, generation = self.pending_seek
                self.seek_acknowledged |= any(state.revision > revision and abs(state.position-requested) <= .45 for state in self.timeline)
                server_now = now + self.clock.offset
                active = next((state for state in reversed(self.timeline) if state.at <= server_now), None)
                arrived = (active is not None and active.revision > revision and not self.seeking and
                           abs(position-active.position_at(server_now, self.data["duration"])) <= .45 and
                           (self.seek_acknowledged or abs(position-requested) <= .45))
                expired = now >= deadline and not self.seek_acknowledged
                if arrived or expired or not self.data["connected"] or not self.data["fileLoaded"] or self.file_generation != generation:
                    self.pending_seek = None
                else:
                    timeline_position = requested
            self.data.update(position=position, timelinePosition=timeline_position, rtt=round(self.clock.rtt * 1000), clockReady=self.clock.ready,
                             playbackSeeks=self.player.seek_count, playbackSpeed=1.)
            self.changed.emit()
        if now - self.last_resume_save > 5:
            self.last_resume_save = now
            self.save_resume()
        if now-self.last_voice_metrics>5 and (self.voice.input is not None or self.voice.output is not None):
            self.last_voice_metrics=now
            self.playback_event('voice_quality',**dict(self.voice.stats))

    def close(self):
        if self._closing:return
        self._closing=True
        self.timer.stop()
        self.controls_fade.stop()
        self.save_resume();self.settings.sync()
        self.notification.close();self.admission.close();self.connection_notice.close()
        self.file_generation += 1
        root=self.window.rootObject()
        if root:root.setProperty('shuttingDown',True)
        if self.member_menu is not None:self.member_menu.close()
        for cleanup in (self.voice.mute,self.net.stop,self.voice.close,self.local_host.stop,self.full_controls.close,
                        self.time_hint.close,self.subtitle_layer.close,self.player.close,self.youtube_http.shutdown,self.youtube_http.server_close):
            try:cleanup()
            except Exception as exc:self.playback_event('shutdown_cleanup_error',component=getattr(cleanup,'__name__','cleanup'),error_type=type(exc).__name__)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshot")
    parser.add_argument("--screen", choices=["welcome", "room"], default="welcome")
    parser.add_argument("--size", default="1440x920")
    parser.add_argument("--verify-media", help="Local media used for packaged-runtime acceptance")
    parser.add_argument("--verify-youtube", metavar="VIDEO_ID", help="Exercise official YouTube embed and playback in bundled WebEngine")
    parser.add_argument('--verify-stream',metavar='HTTP_URL',help='Verify ranged HTTP playback and seeking without a saved video file')
    parser.add_argument("--report", help="Write runtime acceptance JSON")
    parser.add_argument("--diagnose", metavar="WSS_URL", help="Test transport, room creation and protocol ping; no media")
    parser.add_argument("--verify-room", metavar="WSS_URL", help="Exercise the Qt network worker and room response in the packaged app")
    parser.add_argument("--check-runtime", action="store_true", help="Offline packaged TLS and API acceptance")
    parser.add_argument("--check-audio", action="store_true", help="Check bundled voice codec and PortAudio without microphone capture")
    parser.add_argument("--verify-lan", type=int, metavar="PORT", help="Exercise the bundled embedded LAN host and Qt network worker")
    parser.add_argument("--proxy-mode", choices=["direct", "system"], default=None)
    args = parser.parse_args()
    if args.check_audio:
        from PySide6.QtWebEngineQuick import QtWebEngineQuick
        QtWebEngineQuick.initialize()
        audio_app=QApplication(sys.argv[:1]);voice=WebRtcVoice(ROOT)
        started=time.monotonic();timer=QTimer()
        def audio_check():
            if not voice.loaded and time.monotonic()-started<20:return
            result=dict(passed=voice.loaded,frozen=bool(getattr(sys,'frozen',False)),engine='webrtc',microphone_opened=voice.input is not None)
            if args.report:
                Path(args.report).parent.mkdir(parents=True,exist_ok=True)
                Path(args.report).write_text(json.dumps(result,indent=2),encoding='utf-8')
            timer.stop();audio_app.exit(0 if result['passed'] else 2)
        timer.timeout.connect(audio_check);timer.start(100)
        code=audio_app.exec();voice.close();audio_app.processEvents();return code
    if args.diagnose or args.check_runtime:
        import asyncio
        from .connection import diagnose,check_runtime
        result=check_runtime() if args.check_runtime else asyncio.run(diagnose(args.diagnose,args.proxy_mode or 'direct'))
        if args.report:
            report=Path(args.report);report.parent.mkdir(parents=True,exist_ok=True)
            report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        if sys.stdout is not None:print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0 if result['passed'] else 2
    # WebEngine must be initialized before QApplication for the official
    # YouTube IFrame player. Keep normal diagnostic modes dependency-light.
    try:
        from PySide6.QtWebEngineQuick import QtWebEngineQuick
        QtWebEngineQuick.initialize()
    except Exception:
        pass
    app = QApplication(sys.argv[:1])
    app.setOrganizationName("SyncPlayer")
    app.setApplicationName("Sync Player")
    app.setWindowIcon(QIcon(str(ROOT / "assets" / "icon.svg")))
    QFontDatabase.addApplicationFont(str(ROOT / "assets" / "Vazirmatn.ttf"))
    QFontDatabase.addApplicationFont(str(ROOT / "assets" / "Lalezar-Regular.ttf"))
    QFontDatabase.addApplicationFont(str(ROOT / "assets" / "Vazirmatn-RD-Regular.ttf"))
    window = QQuickView()
    window.setTitle("Sync Player")
    window.setColor("#0b111c")
    window.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    window.setMinimumWidth(980)
    window.setMinimumHeight(680)
    width, height = map(int, args.size.split("x"))
    window.resize(width, height)
    temporary_settings = None
    if args.verify_room or args.verify_lan or args.verify_youtube or args.verify_stream:
        import tempfile
        temporary_settings = tempfile.TemporaryDirectory(prefix="syncplayer-room-check-")
        isolated_settings = QSettings(str(Path(temporary_settings.name) / "settings.ini"), QSettings.IniFormat)
    else: isolated_settings = None
    controller = Controller(window, isolated_settings)
    if args.proxy_mode: controller.setProxyMode(args.proxy_mode)
    window.rootContext().setContextProperty("backend", controller)
    window.setSource(QUrl.fromLocalFile(str(ROOT / "assets" / "Main.qml")))
    if window.status() == QQuickView.Status.Error:
        for error in window.errors(): print(error.toString(), file=sys.stderr)
        return 1
    if args.screenshot and args.screen == "room":
        controller.update(room="M7KP3W9X2N", connected=True, fileName="Interstellar.2014.1080p.mkv", duration=10140.,
                          members=[dict(id="1", name="You", ready=True, mismatch=False), dict(id="2", name="Your friend", ready=False, mismatch=False)],
                          status="Waiting for everyone to be ready")
    window.show()
    app.aboutToQuit.connect(controller.close)
    if not any((args.screenshot, args.verify_room, args.verify_lan, args.verify_youtube, args.verify_stream, args.verify_media)):
        QTimer.singleShot(1200, controller.updates.check)
    if args.verify_room or args.verify_lan:
        started = time.monotonic()
        room_timer = QTimer()
        def verify_room():
            success = controller.data["connected"] and controller.clock.ready and bool(controller.members)
            failure = bool(controller.data["error"])
            if not success and not failure and time.monotonic()-started < 35: return
            import websockets
            result = dict(passed=bool(success), frozen=bool(getattr(sys, "frozen", False)),
                          websockets=websockets.__version__, proxy_mode=controller.data["proxyMode"],
                          stage="complete" if success else controller.data["connectionStage"] or "timeout",
                          error=controller.data["error"], clock_ready=controller.clock.ready,
                          log_file=str(log_path()))
            if args.verify_lan:
                result.update(embedded_host=controller.data["hosting"], features=controller.data["features"],
                              owner=controller.data["isOwner"], microphone_opened=controller.voice.input is not None,
                              voice_remote_only=True)
            if args.report:
                Path(args.report).parent.mkdir(parents=True, exist_ok=True)
                Path(args.report).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            room_timer.stop()
            app.exit(0 if success else 2)
        room_timer.timeout.connect(verify_room)
        room_timer.start(100)
        if args.verify_lan: QTimer.singleShot(50, lambda: controller.joinLocal(str(args.verify_lan), "SyncPlayerUiProbe", True))
        else: QTimer.singleShot(50, lambda: controller.join(args.verify_room, "SyncPlayerUiProbe", "", True))
    elif args.verify_stream:
        controller.update(room='HTTP-RUNTIME',connected=True)
        controller.clock.samples=[(0.,0.)]*3
        QTimer.singleShot(50,lambda:controller.open_stream(args.verify_stream,uuid.uuid4().hex))
        stream_check=dict(start=time.monotonic(),phase=0)
        stream_timer=QTimer()
        def verify_stream():
            success=False; error=controller.data['error']
            if controller.data['fileLoaded'] and controller.player.stream_ready():
                if not stream_check['phase']:
                    target=min(8.,controller.player.duration/3)
                    controller.timeline=[State(time.monotonic(),target,True,1)]
                    controller.update(playable=True); stream_check['phase']=1; stream_check['target']=target
                elif controller.player.position>stream_check['target']+1:
                    success=True
            if not success and not error and time.monotonic()-stream_check['start']<50: return
            result=dict(passed=success,frozen=bool(getattr(sys,'frozen',False)),error=error or ('' if success else 'HTTP playback timed out'),
                        duration=controller.player.duration,position=controller.player.position,runtime_root=str(ROOT),
                        file_downloaded=False,memory_cache=True,
                        format=str(controller.player.engine.file_format or '') if controller.player.engine else '',
                        seekable=bool(controller.player.engine.seekable) if controller.player.engine else False)
            if args.report: Path(args.report).write_text(json.dumps(result,indent=2),encoding='utf-8')
            stream_timer.stop(); app.exit(0 if success else 2)
        stream_timer.timeout.connect(verify_stream); stream_timer.start(100)
    elif args.verify_youtube:
        controller.update(room="YOUTUBE-RUNTIME")
        QTimer.singleShot(50, lambda: controller.open_youtube(args.verify_youtube))
        youtube_check = dict(start=time.monotonic(), phase=0)
        youtube_timer = QTimer()
        def verify_youtube():
            success = False
            error = controller.data["error"]
            if not error and controller.data["fileLoaded"]:
                if youtube_check["phase"] == 0:
                    controller.youtube_apply(dict(type="play"))
                    youtube_check["phase"] = 1
                elif controller.youtube_playing and controller.youtube_position > 1:
                    success = True
            if not success and not error and time.monotonic()-youtube_check["start"] < 45: return
            result = dict(passed=success, frozen=bool(getattr(sys,"frozen",False)),
                          error=error or ("" if success else "YouTube streaming timed out"),
                          duration=controller.youtube_duration, position=controller.youtube_position,
                          runtime_root=str(ROOT), official_iframe=True, file_downloaded=False)
            if args.report: Path(args.report).write_text(json.dumps(result,indent=2),encoding="utf-8")
            youtube_timer.stop(); app.exit(0 if success else 2)
        youtube_timer.timeout.connect(verify_youtube); youtube_timer.start(100)
    elif args.verify_media:
        controller.update(room="LOCAL-CHECK")
        QTimer.singleShot(50, lambda: controller.open_path(args.verify_media))
        verification = dict(start=time.monotonic(), playing_at=None, start_pos=0.)
        verification_timer = QTimer()
        def verify():
            error = controller.data["error"]
            success = False
            elapsed = time.monotonic()-verification["start"]
            if not error and controller.data["fileLoaded"] and not controller.data["hashing"]:
                if verification["playing_at"] is None:
                    verification["start_pos"] = controller.player.duration / 2
                    controller.player.seek(verification["start_pos"])
                    controller.player.engine.pause = False
                    verification["playing_at"] = time.monotonic()
                    return
                if time.monotonic()-verification["playing_at"] < 1.2: return
                success = controller.player.position > verification["start_pos"]+.2
                error = "" if success else "Playback did not advance"
            elif not error and elapsed < 20: return
            result = dict(passed=success, error=error or ("" if success else "Timed out"),
                          frozen=bool(getattr(sys, "frozen", False)), python_runtime=sys.prefix,
                          duration=controller.player.duration, position=controller.player.position,
                          runtime_root=str(ROOT), video_uploaded=False)
            if args.report:
                Path(args.report).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            if args.screenshot:
                window.grabWindow().save(args.screenshot)
                if controller.player.engine and success:
                    controller.player.engine.screenshot_to_file(str(Path(args.screenshot).with_name("packaged-video-frame.png")))
            verification_timer.stop()
            app.exit(0 if success else 1)
        verification_timer.timeout.connect(verify)
        verification_timer.start(100)
    elif args.screenshot:
        def capture():
            window.grabWindow().save(args.screenshot)
            app.quit()
        QTimer.singleShot(1800, capture)
    exit_code = app.exec()
    if temporary_settings:
        controller.settings.sync()
        temporary_settings.cleanup()
    app.shutdown()
    return exit_code

if __name__ == "__main__": sys.exit(main())
