"""Confirm the shipped browser subprocess/resources can stream official YouTube."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
root=Path(__file__).resolve().parents[1]
executable=Path(os.environ['SYNCPLAYER_EXE'])
env=dict(os.environ)
for key in list(env):
    if key.startswith(('PYTHON','QT','QML','VIRTUAL_ENV')): env.pop(key)
env['PATH']=env.get('SystemRoot','C:/Windows')+';'+env.get('SystemRoot','C:/Windows')+'/System32'
output=root/'qa/youtube-runtime-frozen.json'
with tempfile.TemporaryDirectory(prefix='syncplayer-youtube-check-') as work:
    result=subprocess.run([str(executable),'--verify-youtube','M7lc1UVf-VE','--report',str(output)],
                          cwd=work,env=env,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
    data=json.loads(output.read_text(encoding='utf-8'))
    assert result.returncode==0 and data['passed'] and data['frozen'], data
    assert data['official_iframe'] and not data['file_downloaded'] and data['position']>1
print('PASS: packaged official YouTube iframe streaming with clean PATH')
