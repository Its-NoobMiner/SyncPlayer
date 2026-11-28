"""Move private data into the installation; keep paths used by running containers."""
import os
from pathlib import Path
import sys


def relocate(old, new):
    if old.is_symlink():
        if old.resolve() != new or not new.is_dir():
            raise RuntimeError(f"Unexpected data link: {old}")
        return
    if not old.exists():
        return
    if not old.is_dir() or old.resolve() != old or new.exists() or new.is_symlink():
        raise RuntimeError(f"Cannot safely merge {old} and {new}")
    new.parent.mkdir(parents=True, exist_ok=True)
    if new.parent.resolve() != new.parent or old.stat().st_dev != new.parent.stat().st_dev:
        raise RuntimeError(f"Cannot atomically move {old} to {new}")
    old.rename(new)
    try:
        old.symlink_to(new, target_is_directory=True)
    except OSError:
        new.rename(old)
        raise


if __name__ == "__main__":
    install = Path(sys.argv[1]).resolve(strict=True)
    if install not in (Path("/opt/sync-player"), Path("/opt/syncplayer")):
        raise SystemExit(f"Unexpected SyncPlayer installation: {install}")
    voice = Path("/opt/sync-player/voice")
    for old, new in (
        (Path("/var/lib/syncplayer"), install / "state"),
        (Path("/etc/syncplayer-voice"), voice / "config"),
        (Path("/var/lib/syncplayer-voice"), voice / "state"),
        (Path("/var/backups/syncplayer-voice"), voice / "backups"),
    ):
        relocate(old, new)
