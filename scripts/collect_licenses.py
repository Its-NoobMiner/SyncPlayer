import importlib.metadata
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
target = root / "licenses" / "python-dependencies"
target.mkdir(parents=True, exist_ok=True)
for name in ("PySide6-Essentials", "shiboken6", "python-mpv", "websockets", "python-socks", "cffi", "pycparser", "cryptography"):
    dist = importlib.metadata.distribution(name)
    folder = target / name
    folder.mkdir(exist_ok=True)
    (folder / "METADATA.txt").write_text(dist.read_text("METADATA") or "", encoding="utf-8")
    for entry in dist.files or []:
        if any(s in str(entry).lower() for s in ("license", "copying", "notice")):
            src = Path(dist.locate_file(entry))
            if src.is_file():
                relative = Path(*entry.parts)
                safe = folder / relative
                if ".." not in relative.parts:
                    safe.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, safe)
print("Dependency notices collected:", target)
