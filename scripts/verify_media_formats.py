"""Generate silent media and verify the packaged decoder with a clean environment."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
executable = Path(os.environ.get('SYNCPLAYER_EXE', root/'dist/SyncPlayer-1.10.0/SyncPlayer/SyncPlayer.exe'))
env = dict(os.environ)
for key in list(env):
    if key.startswith(('PYTHON', 'QT_', 'QML', 'VIRTUAL_ENV')): env.pop(key)
env['PATH'] = env.get('SystemRoot','C:/Windows')+';'+env.get('SystemRoot','C:/Windows')+'/System32'
checks=[]
with tempfile.TemporaryDirectory(prefix='syncplayer-formats-') as temp:
    temp=Path(temp)
    mp4=temp/'sample.mp4'
    mkv=temp/'sample.mkv'
    mp3=temp/'sample.mp3'
    sub=temp/'sample.srt'
    sub.write_text('1\n00:00:00,000 --> 00:00:05,500\nزیرنویس فارسی\n',encoding='utf-8')
    def ffmpeg(*args):
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y',*map(str,args)],check=True)
    ffmpeg('-f','lavfi','-i','color=c=0x191620:s=640x360:r=24:d=6','-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
           '-t','6','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',mp4)
    ffmpeg('-i',mp4,'-i',sub,'-map','0:v','-map','0:a','-map','0:a','-map','1:0',
           '-c:v','copy','-c:a','copy','-c:s','ass',mkv)
    ffmpeg('-i',mp4,'-vn','-c:a','libmp3lame',mp3)
    for media in (mp4,mkv,mp3):
        target=root/'qa'/f'format-{media.suffix[1:]}-frozen-1.3.json'
        result=subprocess.run([str(executable),'--verify-media',str(media),'--report',str(target)],
                              cwd=temp,env=env,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
        data=json.loads(target.read_text(encoding='utf-8'))
        assert result.returncode==0 and data['passed'] and data['frozen'],data
        checks.append(media.suffix)
        print('PASS: packaged playback, clean PATH:',media.suffix,flush=True)
(root/'qa/media-formats-1.3.json').write_text(json.dumps(dict(passed=True,formats=checks,
    scope='Synthetic H.264/AAC MP4, H.264/two AAC tracks/ASS MKV and MP3; real decode, seek and playback; not all possible codecs'),indent=2),encoding='utf-8')
