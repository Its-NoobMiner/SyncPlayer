"""Real Qt/mpv + embedded LAN acceptance; never opens a mic."""
import argparse
import json
from pathlib import Path
import socket
import sys
import tempfile
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPoint, QSettings, QTimer, QUrl
from PySide6.QtGui import QCursor, QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication
from syncplayer.app import Controller, ROOT

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--frozen", action="store_true")
    parser.add_argument("--continuity", action="store_true", help="Also exercise fixed 1x movie playback under injected clock spikes")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    QFontDatabase.addApplicationFont(str(ROOT / "assets/Vazirmatn.ttf"))
    qa = Path(__file__).resolve().parents[1] / "qa"
    media = next(qa.glob("*.avi"))
    windows, clients = [], []
    temp = tempfile.TemporaryDirectory()
    for index in range(2):
        window = QQuickView()
        window.setResizeMode(QQuickView.SizeRootObjectToView)
        window.resize(1100, 760)
        client = Controller(window, QSettings(str(Path(temp.name)/f"{index}.ini"), QSettings.IniFormat))
        client.setVolume(0)
        window.rootContext().setContextProperty("backend", client)
        window.setSource(QUrl.fromLocalFile(str(ROOT / "assets/Main.qml")))
        assert window.status() != QQuickView.Error, window.errors()
        window.show()
        windows.append(window); clients.append(client)
    a,b = clients
    with socket.socket() as probe:
        probe.bind(("127.0.0.1",0)); port = probe.getsockname()[1]
    a.joinLocal(str(port), "مدیر آزمون", True)
    started = phase_time = time.monotonic()
    phase = 0
    continuity_baseline = None
    report = dict(passed=False, checks=[], microphone_opened=False, video_uploaded=False)
    cursor_before = QCursor.pos()
    def advance(message):
        nonlocal phase, phase_time
        report["checks"].append(message)
        print("PASS:",message,flush=True)
        phase += 1; phase_time = time.monotonic()
    def check():
        nonlocal continuity_baseline
        try:
            elapsed = time.monotonic()-phase_time
            if time.monotonic()-started > 32: raise AssertionError(f"Timeout phase {phase}: {a.data['error']!r} {b.data['error']!r}")
            if phase == 0 and a.data["connected"] and a.data["isOwner"]:
                assert a.data["hosting"] and a.data["voiceMuted"] and a.voice.input is None
                b.joinLocal(f"127.0.0.1:{port}","دوست آزمون",False)
                advance("embedded LAN host and numeric IP:port join")
            elif phase == 1 and b.data["connected"] and not b.data["canControl"]:
                a.open_path(media); b.open_path(media)
                b.sendChat("سلام؛ چت فارسی و متن ساده <b>آزمون</b>")
                advance("guest is spectator and microphone starts closed")
            elif phase == 2 and a.data["playable"] and b.data["playable"] and a.chat:
                assert a.chat[-1]["text"].startswith("سلام")
                a.setPermissions(b.data["memberId"],True,True)
                advance("Persian chat delivered to room and matching local files ready")
            elif phase == 3 and b.data["canControl"] and b.data["clockReady"] and b.data["playable"]:
                b.seekTimeline(10.)
                advance("guest requests a shared timeline seek")
            elif phase == 4 and elapsed > 1:
                assert abs(a.player.position-10)<.12 and abs(b.player.position-10)<.12, (a.player.position,b.player.position,a.data["duration"],b.data["duration"])
                a.toggleFullscreen()
                a.cursor_position = lambda: windows[0].mapToGlobal(QPoint(windows[0].width()//2,100))
                advance("shared seek reaches both real mpv players; fullscreen opens")
            elif phase == 5 and elapsed > 1:
                assert a.data["fullscreen"] and not a.full_controls.isVisible()
                rectangle = a.player.surface.geometry()
                assert rectangle == windows[0].contentItem().boundingRect().toRect()
                assert windows[0].frameGeometry() == windows[0].screen().geometry(), f"frame={windows[0].frameGeometry()} screen={windows[0].screen().geometry()}"
                a.cursor_position = lambda: windows[0].mapToGlobal(QPoint(windows[0].width()//2,windows[0].height()-45))
                advance("borderless fullscreen video occupies the entire client area; controls hidden away from bottom")
            elif phase == 6 and elapsed > .3:
                assert a.full_controls.isVisible()
                a.full_controls.grabWindow().save(str(qa/"fullscreen-controls-1.1.png"))
                a.seekTimeline(25.)
                advance("bottom hover exposes native controls above mpv; host seeks in fullscreen")
            elif phase == 7 and elapsed > 1:
                assert abs(a.player.position-25)<.12 and abs(b.player.position-25)<.12
                a.cursor_position = lambda: windows[0].mapToGlobal(QPoint(100,100))
                advance("fullscreen seek reaches both players without resizing the video")
            elif phase == 8 and elapsed > 1:
                assert not a.full_controls.isVisible()
                a.toggleFullscreen()
                a.setPermissions(b.data["memberId"],False,False)
                advance("controls hide after pointer leaves bottom; exit restores window")
            elif phase == 9 and not b.data["canControl"] and not b.data["canSpeak"]:
                assert b.data["voiceMuted"] and b.voice.input is None
                windows[0].grabWindow().save(str(qa/"owner-room-1.1.png"))
                advance("individual control and voice revocation reflected in desktop")
                if args.continuity: a.control("play",0)
                else:
                    report["passed"] = True
                    finish()
            elif phase == 10 and args.continuity and elapsed > 1.3 and a.data["playing"] and b.data["playing"]:
                continuity_baseline = [client.player.seek_count for client in clients]
                advance("steady movie baseline before clock spikes")
            elif phase == 11 and args.continuity:
                offsets=(.03,-.05,.2,-.3,.8,1.5,-1.2,0.)
                b.clock.offset=a.clock.offset+offsets[int(elapsed/.25)%len(offsets)]
                assert all(abs(float(client.player.engine.speed)-1)<.000001 for client in clients)
                assert [client.player.seek_count for client in clients]==continuity_baseline
                if elapsed > 8:
                    report.update(steady_playback_seconds=round(elapsed,2),automatic_seeks_during_spikes=0,
                                  actual_rates=[float(client.player.engine.speed) for client in clients],
                                  position_difference_ms=round(abs(a.player.position-b.player.position)*1000,3))
                    b.clock.offset=a.clock.offset
                    b.resyncPlayback()
                    advance("eight seconds of clock spikes up to 1.5 s cause zero periodic seeks; both movie rates stay 1x")
            elif phase == 12 and args.continuity and elapsed > .8:
                assert b.player.seek_count==continuity_baseline[1]+1
                assert a.player.seek_count==continuity_baseline[0]
                a.control("pause",0)
                advance("explicit resync repositions only the requesting client once")
            elif phase == 13 and args.continuity and elapsed > 1.2:
                assert a.player.engine.pause and b.player.engine.pause
                continuity_baseline=[client.player.seek_count for client in clients]
                advance("shared pause after continuity test")
            elif phase == 14 and args.continuity and elapsed > 2:
                assert [client.player.seek_count for client in clients]==continuity_baseline
                advance("paused frame rounding causes no repeated seeks")
                report["passed"]=True
                finish()
        except Exception as exc:
            import traceback; traceback.print_exc()
            report["error"] = repr(exc)
            print("FAIL:",ascii(str(exc)),flush=True)
            finish()
    def finish():
        timer.stop()
        for client in clients: client.close()
        for window in windows: window.close()
        filename="movie-continuity-1.2.1.json" if args.continuity else "room-features-smoke.json"
        (qa/filename).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        app.quit()
    timer = QTimer(); timer.timeout.connect(check); timer.start(20)
    app.exec()
    for client in clients: client.settings.sync()
    # Explicitly dispose the Qt singleton while Python callbacks still exist.
    # This harness owns multiple QQuickViews and their native child windows.
    app.shutdown()
    temp.cleanup()
    print("Report passed:", report["passed"], flush=True)
    return 0 if report["passed"] else 1

if __name__ == "__main__": raise SystemExit(main())
