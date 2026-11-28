"""Launch the packaged app from an unrelated directory with Python/Qt env cleared."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
executable = Path(os.environ.get("SYNCPLAYER_EXE", str(root / "dist/SyncPlayer-1.10.0/SyncPlayer/SyncPlayer.exe")))
env = dict(os.environ)
for key in list(env):
    if key.startswith(("PYTHON", "QT_", "QML", "VIRTUAL_ENV")): env.pop(key)
env["PATH"] = env.get("SystemRoot", "C:/Windows") + ";" + env.get("SystemRoot", "C:/Windows") + "/System32"
media = next((root / "qa").glob("*.avi"))
with tempfile.TemporaryDirectory(prefix="syncplayer-acceptance-") as workdir:
    result = subprocess.run([str(executable),
           "--verify-media", str(media), "--report", str(root / "qa/package-smoke.json"),
           "--screenshot", str(root / "qa/packaged-room.png")],
           cwd=workdir, env=env, timeout=40, creationflags=subprocess.CREATE_NO_WINDOW)
report = json.loads((root / "qa/package-smoke.json").read_text(encoding="utf-8"))
print(json.dumps(report, ensure_ascii=True, indent=2))
assert result.returncode == 0 and report["passed"] and report["frozen"]
assert "_internal" in report["runtime_root"]
