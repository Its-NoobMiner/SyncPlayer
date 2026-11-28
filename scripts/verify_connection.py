"""Run the real frozen binary, including its Qt network worker, without Python in PATH."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    args = parser.parse_args()
    env = dict(os.environ)
    for key in list(env):
        if key.startswith(("PYTHON", "QT_", "QML", "VIRTUAL_ENV")): env.pop(key)
    env["PATH"] = env.get("SystemRoot", "C:/Windows") + ";" + env.get("SystemRoot", "C:/Windows") + "/System32"
    executable = ROOT / "dist/SyncPlayer-1.2.1/SyncPlayer/SyncPlayer.exe"
    passed = True
    with tempfile.TemporaryDirectory(prefix="syncplayer-frozen-network-") as workdir:
        for mode in ("direct", "system"):
            for flag, label in (("--diagnose", "transport"), ("--verify-room", "qt-worker")):
                report_path = ROOT / "qa" / f"connection-frozen-{mode}-{label}.json"
                # A stale report must never make a failed/crashed binary look successful.
                if report_path.exists(): report_path.unlink()
                result = subprocess.run([str(executable), flag, args.url, "--proxy-mode", mode,
                                         "--report", str(report_path)], cwd=workdir, env=env, timeout=50,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
                report = json.loads(report_path.read_text(encoding="utf-8"))
                good = result.returncode == 0 and report["passed"] and report.get("frozen", report.get("runtime", {}).get("frozen"))
                passed = passed and bool(good)
                print(json.dumps(dict(test=label, mode=mode, exit_code=result.returncode, **report), ensure_ascii=True), flush=True)
    return 0 if passed else 1

if __name__ == "__main__": raise SystemExit(main())
