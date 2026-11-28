if __name__ == "__main__":
    try:
        from syncplayer.app import main
        raise SystemExit(main())
    except Exception:
        import os
        from pathlib import Path
        import traceback
        folder = Path(os.environ.get("LOCALAPPDATA", ".")) / "SyncPlayer" / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        log = folder / "startup.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"برنامه اجرا نشد. گزارش خطا:\n{log}", "Sync Player", 0x10)
        raise
