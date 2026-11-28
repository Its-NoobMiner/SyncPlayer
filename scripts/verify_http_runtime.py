"""Verify HTTP seek/playback in source or frozen player with a local origin."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
from http_fixture import MediaOrigin
root=Path(__file__).resolve().parents[1]
origin=MediaOrigin(root/'qa/ویدئوی آزمایشی.avi')
report=root/'qa/http-runtime.json'
try:
    executable=os.environ.get('SYNCPLAYER_EXE')
    command=[executable] if executable else [sys.executable,'-m','syncplayer.app']
    env=dict(os.environ)
    if executable:
        for key in list(env):
            if key.startswith(('PYTHON','QT','QML','VIRTUAL_ENV')): env.pop(key)
        env['PATH']=env.get('SystemRoot','C:/Windows')+';'+env.get('SystemRoot','C:/Windows')+'/System32'
    completed=subprocess.run(command+['--verify-stream',origin.url,'--report',str(report)],cwd=root,env=env,timeout=100)
    result=json.loads(report.read_text(encoding='utf-8'))
    assert completed.returncode==0 and result['passed'],(completed.returncode,result)
    assert origin.ranges>=2 and result['memory_cache'] and not result['file_downloaded']
    print('PASS: HTTP runtime playback, ranged seek and memory-only cache',flush=True)
finally: origin.close()
