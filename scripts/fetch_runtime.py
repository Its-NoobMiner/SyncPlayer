"""Download a pinned mpv build and font, verifying the mpv release digest.

Use --from-cache to extract downloads/mpv.7z without a network request.
"""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TAG = "20261021"
ASSET = "mpv-dev-x86_64-20261021-git-e471496c56.7z"
DIGEST = "efc719eff3dc5954b4a5efc800632808bcec01cc9034940dd14e5eb7fe9ea633"

def download(url, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=120) as response, destination.open("wb") as stream:
        shutil.copyfileobj(response, stream)

def main():
    import py7zr
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-cache", action="store_true")
    args = parser.parse_args()
    archive = ROOT / "downloads/mpv.7z"
    if not args.from_cache:
        download(f"https://github.com/shinchiro/mpv-winbuild-cmake/releases/download/{TAG}/{ASSET}", archive)
    with archive.open("rb") as stream:
        digest = hashlib.sha256()
        while block := stream.read(4*1024*1024): digest.update(block)
    actual = digest.hexdigest()
    if actual != DIGEST: raise SystemExit(f"mpv checksum mismatch: {actual}")
    target = ROOT / "runtime"
    target.mkdir(exist_ok=True)
    with py7zr.SevenZipFile(archive) as package:
        names = package.getnames()
        for name in names:
            p = Path(name)
            if p.is_absolute() or ".." in p.parts: raise SystemExit("Unsafe archive path")
        # The pinned archive uses BCJ2, which Python's lzma cannot decode.
        if shutil.which("tar"):
            subprocess.run(["tar", "-xf", str(archive), "-C", str(target)], check=True)
        else:
            package.extractall(target)
    dlls = list(target.rglob("libmpv-2.dll"))
    if not dlls:
        dlls = list(target.rglob("mpv-2.dll"))
    if not dlls: raise SystemExit("mpv DLL missing")
    if dlls[0] != target / "libmpv-2.dll": shutil.copy2(dlls[0], target / "libmpv-2.dll")
    (ROOT / "licenses").mkdir(exist_ok=True)
    for p in target.rglob("*"):
        if p.is_file() and ("copying" in p.name.lower() or "license" in p.name.lower()):
            shutil.copy2(p, ROOT / "licenses" / ("mpv-" + p.name))
    manifest = {"source": f"https://github.com/shinchiro/mpv-winbuild-cmake/releases/tag/{TAG}",
                "asset": ASSET, "sha256": DIGEST,
                "build_source": "https://github.com/shinchiro/mpv-winbuild-cmake/tree/1f8d2e7",
                "mpv_source": "https://github.com/mpv-player/mpv/tree/e471496c56"}
    (ROOT / "licenses/mpv-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Verified mpv runtime:", target / "libmpv-2.dll")

if __name__ == "__main__": main()
