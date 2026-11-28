"""Install and uninstall the actual setup in an isolated app directory."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import winreg
import ctypes
from ctypes import wintypes
from release_names import WINDOWS_SETUP

root=Path(__file__).resolve().parents[1]
setup=Path(os.environ.get("SYNCPLAYER_SETUP",root/"dist"/WINDOWS_SETUP))
key=r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{10B4D660-1508-49FA-9100-3D00F622E25D}_is1"
try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key):
        raise RuntimeError("An existing Sync Player installation is registered; do not replace it during acceptance")
except FileNotFoundError: pass
report=dict(passed=False,checks=[])
with tempfile.TemporaryDirectory(prefix="syncplayer-install-") as directory:
    base=Path(directory)
    target=base/"app"
    unrelated=base/"unrelated.txt"; unrelated.write_text("preserve",encoding="utf-8")
    result=subprocess.run([str(setup),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/SP-","/NOICONS",
                           "/TASKS=","/DIR="+str(target),"/LOG="+str(base/"install.log")],
                          timeout=180,creationflags=subprocess.CREATE_NO_WINDOW)
    assert result.returncode==0,result.returncode
    exe=target/"SyncPlayer.exe"
    uninstall=target/"uninstall/unins000.exe"
    assert exe.is_file() and uninstall.is_file()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as registered:
        location=winreg.QueryValueEx(registered,"InstallLocation")[0]
        assert Path(location)==target
    report["checks"].append("Installed payload and internal uninstaller; registered in Windows Apps")
    output=base/"runtime.json"
    result=subprocess.run([str(exe),"--check-runtime","--report",str(output)],cwd=base,
                          timeout=40,creationflags=subprocess.CREATE_NO_WINDOW)
    data=json.loads(output.read_text(encoding="utf-8"))
    assert result.returncode==0 and data["passed"] and data["runtime"]["frozen"],data
    report["checks"].append("Installed executable starts and TLS runtime passes")
    # All installed files are tracked by Inno; no recursive wildcard deletion.
    payload=[p.relative_to(target) for p in target.rglob("*") if p.is_file()]
    result=subprocess.run([str(uninstall),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART",
                           "/LOG="+str(base/"uninstall.log")],cwd=base,timeout=120,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    assert result.returncode==0,result.returncode
    deadline=time.monotonic()+20
    while target.exists() and time.monotonic()<deadline: time.sleep(.2)
    assert not target.exists(),[str(p) for p in target.rglob("*")]
    assert unrelated.read_text(encoding="utf-8")=="preserve"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key): raise AssertionError("Uninstall registry entry remains")
    except FileNotFoundError: pass
    report["checks"].append(f"Uninstall removed {len(payload)} installed files, internal uninstaller and registration; unrelated sibling preserved")
    # Inno's self-delete helper may outlive its parent and briefly retain its log.
    # Wait for that actual handle to close before TemporaryDirectory cleanup.
    create=ctypes.windll.kernel32.CreateFileW
    create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    create.restype=wintypes.HANDLE
    deadline=time.monotonic()+20
    while True:
        handle=create(str(base/'uninstall.log'),0,0,None,3,0x80,None)
        if handle!=ctypes.c_void_p(-1).value:
            ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(handle));break
        assert time.monotonic()<deadline,'Uninstaller retained its QA log handle'
        time.sleep(.1)
    report["passed"]=True
(root/"qa/installer-lifecycle.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
for check in report["checks"]: print("PASS:",check,flush=True)
