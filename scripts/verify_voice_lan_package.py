"""Exercise frozen PortAudio/codec and the embedded coordinator with a clean PATH."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
executable = Path(os.environ.get("SYNCPLAYER_EXE", str(root / "dist/SyncPlayer-1.10.0/SyncPlayer/SyncPlayer.exe")))
env = dict(os.environ)
for key in list(env):
    if key.startswith(("PYTHON", "QT_", "QML", "VIRTUAL_ENV")): env.pop(key)
env["PATH"] = env.get("SystemRoot", "C:/Windows")+";"+env.get("SystemRoot", "C:/Windows")+"/System32"
with socket.socket() as probe:
    probe.bind(("127.0.0.1",0)); port = probe.getsockname()[1]
with tempfile.TemporaryDirectory(prefix="syncplayer-voice-lan-") as workdir:
    for flags, name in ((["--check-audio"],"audio-runtime"),(["--verify-lan",str(port)],"lan-runtime")):
        path = root/"qa"/f"{name}-frozen.json"
        if path.exists(): path.unlink()
        completed = subprocess.run([str(executable),*flags,"--report",str(path)],
                                   cwd=workdir, env=env, timeout=35, creationflags=subprocess.CREATE_NO_WINDOW)
        data = json.loads(path.read_text(encoding="utf-8"))
        assert completed.returncode == 0 and data["passed"] and data["frozen"], (completed.returncode,data)
        assert not data["microphone_opened"]
        if name == "lan-runtime": assert data["embedded_host"] and data["features"] and data["owner"] and data["voice_remote_only"]
        print(f"Frozen {name}, clean PATH, microphone unopened: PASS")
