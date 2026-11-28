"""Offline build guard for missing TLS resources and DLLs from an unrelated PATH."""
import _ssl
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
report = root / "qa/tls-runtime.json"
report.parent.mkdir(exist_ok=True)
if report.exists(): report.unlink()
executable = Path(os.environ.get("SYNCPLAYER_EXE", str(root / "dist/SyncPlayer-1.10.0/SyncPlayer/SyncPlayer.exe")))
env = dict(os.environ)
for key in list(env):
    if key.startswith(("PYTHON", "QT_", "QML", "VIRTUAL_ENV")): env.pop(key)
env["PATH"] = env.get("SystemRoot", "C:/Windows") + ";" + env.get("SystemRoot", "C:/Windows") + "/System32"
with tempfile.TemporaryDirectory(prefix="syncplayer-tls-check-") as workdir:
    result = subprocess.run([str(executable), "--check-runtime", "--report", str(report)],
                            cwd=workdir, env=env, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
data = json.loads(report.read_text(encoding="utf-8"))
assert result.returncode == 0 and data["passed"] and data["runtime"]["frozen"], data
assert data["certificate_verification"] and data["hostname_verification"]
assert data["runtime"]["openssl"] == ssl.OPENSSL_VERSION, "Packaged OpenSSL differs from the build Python"
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
for pattern in ("libssl*.dll", "libcrypto*.dll"):
    for source in Path(_ssl.__file__).parent.glob(pattern):
        assert digest(source) == digest(executable.parent / "_internal" / source.name), "Wrong OpenSSL DLL was bundled"
resource = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
if resource.exists():
    assert digest(resource) == digest(executable.parent / "_internal" / resource.name), "Python TLS resource is missing or changed"
print("Frozen TLS context, certificate verification, Python resources and OpenSSL DLL hashes: PASS")
