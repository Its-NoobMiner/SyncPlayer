"""Exercise two real mpv/Qt clients against a local WebSocket server.

Records engine timestamps, not physical display timing. Run from project root.
"""
import asyncio
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QTimer, QUrl, QSettings
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed
from syncplayer.app import Controller, ROOT
from syncplayer.server import SyncServer

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jitter", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    qa = root / "qa"
    file = next(qa.glob("*.avi"))
    started = threading.Event()
    info = {}
    async def server_main():
        server = SyncServer()
        await server.start_voice("127.0.0.1",0)
        info["server"], info["loop"] = server, asyncio.get_running_loop()
        async with serve(server.handler, "127.0.0.1", 0, max_size=8192) as listener:
            upstream_url = f"ws://127.0.0.1:{listener.sockets[0].getsockname()[1]}"
            async def proxy(downstream):
                async with connect(upstream_url, proxy=None) as upstream:
                    async def pump(source, destination):
                        count = 0
                        try:
                            async for raw in source:
                                await asyncio.sleep((.01,.02,.04)[count % 3])
                                count += 1
                                await destination.send(raw)
                        except ConnectionClosed: pass
                    tasks = [asyncio.create_task(pump(downstream, upstream)), asyncio.create_task(pump(upstream, downstream))]
                    try: await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    finally:
                        for task in tasks: task.cancel()
                        await asyncio.gather(*tasks, return_exceptions=True)
                        await downstream.close()
            async with serve(proxy, "127.0.0.1", 0) as proxy_listener:
                info["url"] = f"ws://127.0.0.1:{proxy_listener.sockets[0].getsockname()[1]}" if args.jitter else upstream_url
                started.set()
                await server.heartbeat()
    threading.Thread(target=lambda: asyncio.run(server_main()), daemon=True).start()
    assert started.wait(5)
    app = QApplication([])
    QFontDatabase.addApplicationFont(str(ROOT / "assets/Vazirmatn.ttf"))
    windows, clients = [], []
    for index in range(2):
        w = QQuickView(); w.setResizeMode(QQuickView.SizeRootObjectToView)
        w.resize(1100,760)
        c = Controller(w, QSettings(str(qa / f"smoke-settings-{index}.ini"), QSettings.IniFormat))
        c.setVolume(0)
        w.rootContext().setContextProperty("backend", c)
        w.setSource(QUrl.fromLocalFile(str(ROOT / "assets/Main.qml")))
        assert w.status() != QQuickView.Error
        w.setTitle(f"Sync Player local acceptance {index+1}")
        w.show()
        windows.append(w); clients.append(c)
    a, b = clients
    a.join(info["url"], "آزمون اول", "", True)
    phase = 0
    phase_time = begin = time.monotonic()
    samples = []
    report = dict(checks=[], network="10/20/40 ms per-message proxy jitter each direction" if args.jitter else "loopback",
                  timing_scope="mpv engine positions on one Windows machine; not physical display timing", passed=False)
    def advance(label):
        nonlocal phase, phase_time
        report["checks"].append(label)
        phase += 1; phase_time = time.monotonic()
        print("PASS:", label, flush=True)
    def check():
        nonlocal phase_time
        try:
            elapsed = time.monotonic()-phase_time
            if time.monotonic()-begin > 50: raise AssertionError(f"Timeout at phase {phase}; errors: {a.data['error']!r}, {b.data['error']!r}")
            if phase == 0 and a.data["connected"]:
                b.join(info["url"], "آزمون دوم", a.data["room"], False)
                advance("create room")
            elif phase == 1 and b.data["connected"]:
                a.setPermissions(b.data["memberId"], True, True)
                a.open_path(file); b.open_path(file)
                advance("join from second client")
            elif phase == 2:
                if a.data["error"] or b.data["error"]:
                    raise AssertionError(a.data["error"]+b.data["error"])
                if a.data["playable"] and b.data["playable"] and a.clock.ready and b.clock.ready:
                    assert a.media["sha256"] == b.media["sha256"]
                    assert abs(a.player.duration-40)<.1
                    a.load_subtitle(file.with_suffix(".srt"))
                    assert len(a.data["tracks"]) == 2
                    a.selectTrack("audio", a.data["tracks"][1]["id"])
                    b.selectTrack("audio", b.data["tracks"][0]["id"])
                    a.control("play",0)
                    advance("Unicode local path, full hash, duration, clocks and independent audio tracks")
            elif phase == 3 and elapsed > 2:
                assert a.data["playing"] and b.data["playing"]
                assert a.player.position > .5 and b.player.position > .5
                assert len(a.data["subtitleTracks"]) > 1
                a.player.engine.screenshot_to_file(str(qa / "numbered-frame.png"))
                b.control("pause",0)
                advance("real playback and Persian SRT; pause requested by second client")
            elif phase == 4 and elapsed > 1:
                assert a.player.engine.pause and b.player.engine.pause
                assert abs(a.player.position-b.player.position) < .12
                b.control("seek",18.)
                advance("shared pause")
            elif phase == 5 and elapsed > 1.4:
                assert abs(a.player.position-18)<.1 and abs(b.player.position-18)<.1
                assert a.player.engine.pause and b.player.engine.pause
                a.control("play",0)
                advance("exact seek requested by second client while paused")
            elif phase == 6:
                if elapsed > 1.0:
                    samples.append(abs(a.player.position-b.player.position)*1000)
                if elapsed > 6:
                    a.control("seek",4.)
                    advance("resumed synchronized playback samples")
            elif phase == 7 and elapsed > 1.5:
                assert 4 < a.player.position < 7 and 4 < b.player.position < 7
                assert a.data["playing"] and b.data["playing"]
                b.control("stop",0)
                advance("backward seek while playing")
            elif phase == 8 and elapsed > 1.4:
                assert a.player.engine.pause and b.player.engine.pause
                assert a.player.position < .1 and b.player.position < .1
                a.control("play",0)
                advance("shared stop returns both to start")
            elif phase == 9 and elapsed > 1.3:
                async def drop_peer():
                    for room in info["server"].rooms.values():
                        for p in list(room.peers.values()):
                            if p.name == "آزمون دوم": await p.ws.close(code=1012, reason="acceptance reconnect")
                asyncio.run_coroutine_threadsafe(drop_peer(), info["loop"])
                advance("network connection interrupted during playback")
            elif phase == 10 and elapsed > .5:
                assert a.player.engine.pause and not a.data["playing"]
                advance("remaining peer paused on disconnect")
            elif phase == 11 and elapsed > 1 and b.data["playable"]:
                assert a.player.engine.pause and b.player.engine.pause
                a.control("seek",39.)
                a.control("play",0)
                advance("automatic reconnect stays paused until explicit play")
            elif phase == 12 and elapsed > 2.5:
                assert a.player.engine.pause and b.player.engine.pause
                assert a.player.position > 39 and b.player.position > 39
                bad = qa / "broken.mp4"; bad.write_bytes(b"invalid video")
                b.open_path(bad)
                advance("end of file pauses the room")
            elif phase == 13 and elapsed > 1:
                assert b.data["error"] and not b.data["fileLoaded"]
                assert not a.data["playable"]
                advance("invalid media is reported and blocks shared playback")
                report["passed"] = True
                sorted_samples = sorted(samples)
                report["engine_difference_ms"] = dict(samples=len(samples), median=round(statistics.median(samples),3),
                      p95=round(sorted_samples[math.ceil(len(samples)*.95)-1],3), maximum=round(max(samples),3))
                finish()
        except Exception as exc:
            report["error"] = repr(exc)
            print("FAIL:", ascii(str(exc)), flush=True)
            finish()
    def finish():
        timer.stop()
        (qa / ("desktop-smoke-jitter.json" if args.jitter else "desktop-smoke.json")).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        for c in clients: c.close()
        for w in windows: w.close()
        app.quit()
    timer = QTimer(); timer.timeout.connect(check); timer.start(50)
    app.exec()
    return 0 if report["passed"] else 1

if __name__ == "__main__": raise SystemExit(main())
