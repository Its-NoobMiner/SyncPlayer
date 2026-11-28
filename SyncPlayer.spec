# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import _ssl
import ssl
import os
import sysconfig
from scripts.release_names import WINDOWS_PORTABLE, __version__
from PyInstaller.utils.win32.versioninfo import (
    VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct,
    VarFileInfo, VarStruct,
)

if sysconfig.get_platform() != "win-amd64":
    raise RuntimeError("Sync Player Windows x64 requires an x64 Windows Python interpreter.")

file_version = (*map(int, __version__.split("-", 1)[0].split(".")), 0)
onefile = os.environ.get("SYNCPLAYER_ONEFILE") == "1"

# Match the OpenSSL DLLs to the actual Python used to build the app, rather than
# allowing unrelated developer PATH entries (e.g. Poppler) to win resolution.
python_dll_dir = Path(_ssl.__file__).parent
openssl_dlls = {p.name.lower(): p for pattern in ('libssl*.dll', 'libcrypto*.dll')
                for p in python_dll_dir.glob(pattern)}
ssl_data = []
# Some managed Python runtimes load this public CA resource from ssl.py's directory.
# Preserve that runtime's trust policy intact; never bypass or patch SSLContext.
ca_resource = Path(ssl.__file__).with_name('codex-rejected-cas.pem')
if ca_resource.exists(): ssl_data.append((str(ca_resource), '.'))


a = Analysis(
    ['run_player.py'],
    pathex=[],
    binaries=[('runtime/libmpv-2.dll', 'runtime')] + [(str(p), '.') for p in openssl_dlls.values()],
    datas=[('assets', 'assets'), ('licenses', 'licenses'), ('LICENSE', '.'), ('README.fa.md', '.'), (f'qa/RELEASE-{__import__("syncplayer").__version__}.fa.md', 'qa')] + ssl_data,
    hiddenimports=['mpv', 'websockets.asyncio.client', 'PySide6.QtQuickControls2', 'PySide6.QtWebEngineQuick',
                   'PySide6.QtWebEngineCore', 'python_socks.async_.asyncio'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'pytest', 'numpy', 'PIL'],
    noarchive=False,
    optimize=0,
)
# Qt 6.10 uses the Windows ICU API shim. A developer PATH may also contain
# Poppler's incompatible, versioned icuuc.dll; never redistribute that DLL.
a.binaries = [entry for entry in a.binaries
              if not (Path(entry[0]).name.lower() == 'icuuc.dll'
                      or Path(entry[0]).name.lower().startswith('icudt'))]
a.binaries = [(dest, str(openssl_dlls.get(Path(dest).name.lower(), source)), kind)
              for dest, source, kind in a.binaries]
pyz = PYZ(a.pure)

exe_name = Path(WINDOWS_PORTABLE).stem if onefile else "SyncPlayer"
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=file_version, prodvers=file_version),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "Sync Player"),
            StringStruct("ProductName", "Sync Player"),
            StringStruct("FileVersion", __version__),
            StringStruct("ProductVersion", __version__),
            StringStruct("OriginalFilename", exe_name + ".exe"),
        ])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

if onefile:
    exe = EXE(
        pyz, a.scripts, a.binaries, a.datas,
        name=exe_name, version=version_info, debug=False, strip=False, upx=True, console=False,
        disable_windowed_traceback=False, icon=['assets/icon.ico'],
    )
else:
    exe = EXE(
        pyz, a.scripts, [], exclude_binaries=True,
        name=exe_name, version=version_info, debug=False, strip=False, upx=True, console=False,
        disable_windowed_traceback=False, icon=['assets/icon.ico'],
    )
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, name='SyncPlayer')
