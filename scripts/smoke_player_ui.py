"""Real mpv, native input routing, fullscreen and local media settings acceptance."""
import json
from pathlib import Path
import sys
import tempfile
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSettings, QTimer, QUrl, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication, QMenu
from syncplayer.app import Controller, ROOT

app = QApplication([])
QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
window = QQuickView()
window.setResizeMode(QQuickView.SizeRootObjectToView)
window.resize(1100, 760)
window.setTitle('Sync Player 1.3.0')
temp = tempfile.TemporaryDirectory()
c = Controller(window, QSettings(str(Path(temp.name)/'settings.ini'), QSettings.IniFormat))
window.rootContext().setContextProperty('backend', c)
window.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')))
assert window.status() != QQuickView.Error, window.errors()
window.show()
report = dict(passed=False, checks=[])
phase = 0
started = time.monotonic()
engine_id = None
play_commands = []
# Capture shared control requests, rather than bypassing server sync in the engine.
c.net.send = lambda packet: play_commands.append(packet)
c.update(room='UI-TEST', connected=False)
c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')

def passed(label):
    report['checks'].append(label)
    print('PASS:', label, flush=True)

def menu_check():
    menu = app.activePopupWidget()
    assert isinstance(menu, QMenu)
    titles = [a.text() for a in menu.actions()]
    assert any('Subtitles' in title for title in titles)
    assert any('Audio' in title for title in titles)
    menu.grab().save(str(ROOT/'qa/menu-1.3.png'))
    menu.close()
    passed('Native context menu opened from mpv mouse binding')

def check():
    global phase, engine_id
    try:
        if time.monotonic()-started > 25: raise AssertionError('UI test timed out')
        if c.data['error']: raise AssertionError(c.data['error'])
        if phase == 0 and c.data['fileLoaded'] and not c.data['hashing']:
            assert not window.flags() & Qt.FramelessWindowHint
            engine_id = int(c.player.surface.winId())
            passed('Native Windows frame and real mpv video surface')
            assert len(c.data['tracks']) == 2
            c.selectTrack('audio', c.data['tracks'][1]['id'])
            c.load_subtitle(ROOT/'qa/ویدئوی آزمایشی.srt')
            c.setMediaOption('subDelay', .75)
            c.setMediaOption('audioDelay', -.2)
            c.setMediaOption('subSize', 56)
            c.player.engine.command('set', 'video-aspect-override', '16:9')
            assert abs(c.player.engine.sub_delay-.75)<.001
            assert abs(c.player.engine.audio_delay+.2)<.001
            assert c.player.engine.sub_font_size == 56
            passed('Audio selection, external subtitle, subtitle size and audio/subtitle delay')
            c.update(playable=True, clockReady=True, canControl=True)
            c.clock.samples = [(0., 0.)] * 8 if hasattr(c.clock, 'samples') else []
            c.player.engine.command('keypress', 'WHEEL_UP')
            phase = 1
        elif phase == 1 and c.data['volume'] == 85:
            passed('Native mpv mouse wheel forwarded to local volume control')
            c.player.engine.command('keypress', 'm')
            c.player.engine.command('keypress', 'MBTN_LEFT_DBL')
            phase = 2
        elif phase == 2 and c.data['muted']:
            assert any(p.get('type') == 'control' for p in play_commands), play_commands
            assert c.player.engine.pause
            passed('Native double click uses shared control; mute remains local')
            c.player.engine.command('keypress', 'f')
            phase = 3
        elif phase == 3 and c.data['fullscreen']:
            assert int(c.player.surface.winId()) == engine_id
            assert c.player.surface.width() == window.width()
            assert window.frameGeometry() == window.screen().geometry(), (window.frameGeometry(), window.screen().geometry())
            c.player.engine.pause = False
            passed('Fullscreen preserves video HWND and uses whole window')
            QTimer.singleShot(200, menu_check)
            c.player.engine.command('keypress', 'MBTN_RIGHT')
            phase = 4
        elif phase == 4 and any('context menu' in x for x in report['checks']):
            c.player.engine.command('keypress', 'ESC')
            phase = 5
        elif phase == 5 and not c.data['fullscreen']:
            assert not window.flags() & Qt.FramelessWindowHint
            assert int(c.player.surface.winId()) == engine_id
            assert c.player.position > 0
            assert not c.player.engine.pause
            passed('Exit fullscreen restores native frame and keeps playback advancing')
            c.selectTrack('sub', 'no')
            c.setVolume(1000)
            assert c.data['volume'] == 100
            c.setVolume(-10)
            assert c.data['volume'] == 0
            passed('Subtitle off and bounded volume')
            report['passed'] = True
            finish()
    except Exception as exc:
        report['error'] = repr(exc)
        print('FAIL:', repr(exc), flush=True)
        finish()

def finish():
    timer.stop()
    (ROOT/'qa/player-ui-1.3.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    c.close()
    window.close()
    app.exit(0 if report['passed'] else 1)

timer=QTimer()
timer.timeout.connect(check)
timer.start(100)
code=app.exec()
app.shutdown()
raise SystemExit(code)
