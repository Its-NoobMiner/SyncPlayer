"""mpv hosted in a native child window inside the Qt Quick video well."""
from pathlib import Path
import os
import sys
from PySide6.QtCore import QObject, Signal, QRect
from PySide6.QtGui import QWindow, QColor

class Player(QObject):
    inputRequested = Signal(str)
    loaded = Signal()
    failed = Signal(str)
    propertyEvent = Signal(str, object)

    def __init__(self, window, root):
        super().__init__()
        self.window = window
        self.surface = QWindow(window)
        self.surface.setObjectName("localVideoSurface")
        self.surface.create()
        self.engine = None
        self.root = Path(root)
        self.current_path = None
        self.seek_count = 0
        self.network=False; self.prefetch=None
        self.closed=False
        self.propertyEvent.connect(self._property)

    def initialize(self):
        if self.closed:return False
        if self.engine: return True
        try:
            runtime = self.root / "runtime"
            if sys.platform == "win32":
                os.environ["PATH"] = str(runtime) + os.pathsep + os.environ.get("PATH", "")
                self._dll_dir = os.add_dll_directory(str(runtime)) if runtime.exists() else None
            import mpv
            self.engine = mpv.MPV(wid=str(int(self.surface.winId())), vo="gpu", hwdec="auto-safe",
                                  input_default_bindings=False, input_vo_keyboard=True,
                                  osc=False, idle=True, keep_open=True, pause=True,
                                  hr_seek="yes", audio_pitch_correction=True,
                                  config=False, load_scripts=False, ytdl=False, osd_level=0,
                                  sub_font='Vazirmatn',sub_fonts_dir=str(self.root/'assets'),sub_ass_force_style='Encoding=-1',
                                  sub_use_margins=False,sub_ass_force_margins=False,stretch_image_subs_to_screen=False,
                                  access_references=False)
            # mpv creates a native video child inside the Qt host. Forward its
            # input to Qt so all playback commands still go through room permissions.
            self.engine.register_message_handler("syncplayer-input", lambda action: self.inputRequested.emit(action.decode("utf-8") if isinstance(action, bytes) else action))
            bindings = {"MBTN_LEFT_DBL": "play", "MBTN_RIGHT": "menu", "WHEEL_UP": "volume-up",
                        "WHEEL_DOWN": "volume-down", "SPACE": "play", "LEFT": "back", "RIGHT": "forward",
                        "UP": "volume-up", "DOWN": "volume-down", "f": "fullscreen", "F": "fullscreen",
                        "m": "mute", "M": "mute", "ESC": "escape", "Ctrl+o": "open", "Ctrl+l": "subtitle"}
            for key, action in bindings.items():
                self.engine.register_key_binding(key, "script-message syncplayer-input " + action)
            for name in ("duration", "paused-for-cache", "eof-reached", "track-list", "seeking", "aid", "sid",'sub-text'):
                self.engine.observe_property(name, self._notify)
            @self.engine.event_callback("file-loaded")
            def on_loaded(event): self._notify("loaded", True)
            @self.engine.event_callback("end-file")
            def on_end(event):
                data = event.data
                if data and (data.reason == data.ERROR or data.error < 0):
                    self._notify("error", "Cannot play this file")
            return True
        except Exception as exc:
            self.failed.emit("Player unavailable; check libmpv-2.dll in runtime. " + str(exc))
            return False

    def _property(self, name, value):
        if self.closed:return
        if name == "loaded": self.loaded.emit()
        if name == "error": self.failed.emit(str(value))

    def _notify(self,name,value):
        if not self.closed:self.propertyEvent.emit(name,value)

    def load(self, path, network=False):
        if not self.initialize(): return False
        self.current_path = path
        self.network=network; self.prefetch=None
        self.engine.pause = True
        self.engine.speed = 1.
        for option,value in {'cache':'yes' if network else 'auto','cache-on-disk':'no',
                             'cache-secs':'30','demuxer-max-bytes':'112MiB','demuxer-max-back-bytes':'16MiB',
                             'demuxer-readahead-secs':'30' if network else '1',
                             'cache-pause-wait':'3','cache-pause-initial':'yes' if network else 'no',
                             'network-timeout':'20','tls-verify':'yes'}.items():
            self.engine.command('set',option,value)
        if network:
            self.engine.command('set','demuxer-lavf-o','protocol_whitelist=[http,https,tcp,tls,httpproxy],reconnect=1,reconnect_streamed=1,reconnect_delay_max=4')
        else: self.engine.command('set','demuxer-lavf-o','')
        self.engine.command("loadfile", str(path), "replace")
        return True

    def set_prefetch(self,enabled,minimal=False):
        if not self.engine or not self.network:return
        seconds=3 if minimal and enabled else 30 if enabled else 0
        if self.prefetch==seconds:return
        self.engine.command('set','cache-secs',str(seconds))
        # Set the demuxer's direct limit too: after cached paused seeks,
        # cache-secs alone can leave an idle range with only one second ready.
        self.engine.command('set','demuxer-readahead-secs',str(seconds))
        self.prefetch=seconds

    def stream_ready(self, playing=False):
        if not self.engine: return False
        try:
            if playing:return not self.engine.paused_for_cache and not self.engine.seeking
            cache=self.engine.demuxer_cache_state or {}
            return not bool(self.engine.seeking) and (float(self.engine.demuxer_cache_duration or 0)>=2.9 or
                                                     bool(cache.get('eof')))
        except Exception: return False

    def details(self):
        if not self.engine:return {}
        try:
            params=self.engine.video_params or {};tracks=self.engine.track_list or []
            return dict(width=int(params.get('w',0)),height=int(params.get('h',0)),fps=float(self.engine.container_fps or 0),
                        codec=str(self.engine.video_codec or '')[:64],container=str(self.engine.file_format or '')[:64],
                        audioTracks=sum(t.get('type')=='audio' for t in tracks),subtitleTracks=sum(t.get('type')=='sub' for t in tracks))
        except Exception:return {}

    def picture_rect(self,viewport):
        """Map mpv's actual video margins from render pixels to Qt logical units."""
        if not self.engine:return QRect(viewport)
        try:
            dims=self.engine.osd_dimensions or {};w=float(dims.get('w',0));h=float(dims.get('h',0))
            if w>0 and h>0:
                left=max(0,float(dims.get('ml',0)))*viewport.width()/w
                right=max(0,float(dims.get('mr',0)))*viewport.width()/w
                top=max(0,float(dims.get('mt',0)))*viewport.height()/h
                bottom=max(0,float(dims.get('mb',0)))*viewport.height()/h
                result=QRect(viewport.x()+round(left),viewport.y()+round(top),round(viewport.width()-left-right),round(viewport.height()-top-bottom))
                if not result.isEmpty():return result.intersected(viewport)
            params=self.engine.video_out_params or self.engine.video_params or {}
            aspect=float(params.get('dw',0))/float(params.get('dh',1))
            if aspect>0:
                width=min(viewport.width(),viewport.height()*aspect);height=width/aspect
                return QRect(round(viewport.x()+(viewport.width()-width)/2),round(viewport.y()+(viewport.height()-height)/2),round(width),round(height))
        except Exception:pass
        return QRect(viewport)

    def geometry(self, x, y, w, h):
        self.surface.setGeometry(QRect(round(x), round(y), max(1, round(w)), max(1, round(h))))

    @property
    def position(self):
        try: return float(self.engine.time_pos or 0) if self.engine else 0.
        except Exception: return 0.

    @property
    def duration(self):
        try: return float(self.engine.duration or 0) if self.engine else 0.
        except Exception: return 0.

    def seek(self, position):
        if self.engine:
            self.seek_count += 1
            self.engine.command("seek", str(max(0., position)), "absolute+exact")

    def normal_speed(self):
        """Don't rewrite speed on every tick: doing so can disturb audio filters."""
        current = float(self.engine.speed) if self.engine else 1.
        if abs(current-1.) > .00001:
            self.engine.speed = 1.
            return current
        return None

    def pause(self):
        if self.engine:
            if not self.engine.pause: self.engine.pause = True
            self.normal_speed()

    def stop(self):
        if self.engine: self.engine.command('stop')

    def close(self):
        if self.closed:return
        self.closed=True
        engine,self.engine=self.engine,None
        if engine:engine.terminate()
        self.surface.hide()
