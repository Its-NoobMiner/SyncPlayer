"""Names of the current publishable client artifacts."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from syncplayer import __version__

WINDOWS_PORTABLE = f"SyncPlayer-{__version__}-portable-x64.exe"
WINDOWS_SETUP = f"SyncPlayer-{__version__}-setup-x64.exe"


def android_apk():
    report = ROOT / "qa/android-release.json"
    name = json.loads(report.read_text(encoding="utf-8")).get("artifact") if report.is_file() else None
    if name and Path(name).name == name and name.endswith(".apk"):
        return ROOT / "dist" / name
    return None


if __name__ == "__main__":
    print(json.dumps({"version": __version__, "portable": WINDOWS_PORTABLE, "setup": Path(WINDOWS_SETUP).stem}))
