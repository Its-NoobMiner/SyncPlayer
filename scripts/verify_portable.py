"""Test the single-file payload in isolation, including bootloader cleanup."""
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile
from http_fixture import MediaOrigin
from release_names import WINDOWS_PORTABLE

root = Path(__file__).resolve().parents[1]
source = Path(os.environ.get("SYNCPLAYER_PORTABLE", root/"dist"/WINDOWS_PORTABLE))
report = dict(passed=False, checks=[])
with tempfile.TemporaryDirectory(prefix="syncplayer-onefile-") as directory:
    base=Path(directory)
    portable=base/"portable"; portable.mkdir()
    work=base/"work"; work.mkdir()
    unpack=base/"unpack"; unpack.mkdir()
    exe=portable/source.name
    shutil.copy2(source,exe)
    env=dict(os.environ)
    for key in list(env):
        if key.startswith(("PYTHON", "QT_", "QML", "VIRTUAL_ENV")): env.pop(key)
    env["PATH"]=env.get("SystemRoot","C:/Windows")+";"+env.get("SystemRoot","C:/Windows")+"/System32"
    env["TEMP"]=env["TMP"]=str(unpack)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1",0)); port=probe.getsockname()[1]
    media=next((root/"qa").glob("*.avi"))
    origin=MediaOrigin(media)
    scenarios=[("tls",["--check-runtime"]),("audio",["--check-audio"]),
               ("lan",["--verify-lan",str(port)]),("media",["--verify-media",str(media)]),
               ("youtube",["--verify-youtube","M7lc1UVf-VE"]),('stream',['--verify-stream',origin.url])]
    report['youtube_live_skipped']=os.environ.get('SYNCPLAYER_SKIP_YOUTUBE_NETWORK')=='1'
    if report['youtube_live_skipped']: scenarios=[(label,flags) for label,flags in scenarios if label!='youtube']
    for label, flags in scenarios:
        output=base/(label+".json")
        result=subprocess.run([str(exe),*flags,"--report",str(output)],cwd=work,env=env,
                              timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        data=json.loads(output.read_text(encoding="utf-8"))
        assert result.returncode==0 and data["passed"],(label,data)
        if label=="tls":
            assert data["runtime"]["frozen"] and data["runtime"]["openssl"]==ssl.OPENSSL_VERSION
            assert data["certificate_verification"] and data["hostname_verification"]
        else:
            assert data["frozen"]
        if label in ("audio","lan"): assert not data["microphone_opened"]
        if label=="lan": assert data["voice_remote_only"] and data["embedded_host"]
        if label in ('media','stream'):
            assert Path(data["runtime_root"]).parent==unpack
            assert not Path(data["runtime_root"]).exists()
        assert not list(unpack.iterdir()),list(unpack.iterdir())
        assert [p.name for p in portable.iterdir()]==[source.name]
        report["checks"].append(label+": clean PATH, only the portable executable shipped, temporary extraction removed")
        print("PASS: single-file",label,flush=True)
    origin.close()
report["passed"]=True
(root/"qa/portable-single-file.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
