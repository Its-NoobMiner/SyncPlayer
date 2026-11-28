"""Apply the Docker image-identity installer fix to the existing offline ZIP."""
import argparse,hashlib,json,os,subprocess,sys,tempfile,zipfile
from pathlib import Path

def digest(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        while block:=stream.read(1024*1024):value.update(block)
    return value.hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');parser.add_argument('--base',type=Path,default=Path('/root/SyncPlayer-Voice-Server.zip'));parser.add_argument('--public-ip');parser.add_argument('--bind-ip');parser.add_argument('--voice-domain');parser.add_argument('--turn-domain');args=parser.parse_args()
    payload=Path(__file__).resolve().parent;metadata=json.loads((payload/'fix.json').read_text())
    if set(metadata['files'])!={'manage.py','image_identity.py','configuration.py'}:raise RuntimeError('Unexpected installer patch content')
    if digest(args.base) not in metadata['base_sha256']:raise RuntimeError('The server ZIP differs from the verified base for this fix')
    for name,expected in metadata['files'].items():
        if digest(payload/'syncplayer-voice'/name)!=expected:raise RuntimeError('Installer patch checksum mismatch')
    work=None
    if os.name=='nt':
        work=Path.cwd()/'.tools';work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='syncplayer-voice-fixed-',dir=work) as temporary:
        stage=Path(temporary).resolve()
        if work is not None and not stage.is_relative_to(work.resolve()):raise RuntimeError('Invalid temporary staging directory')
        with zipfile.ZipFile(args.base) as archive:
            entries=[name for name in archive.namelist() if not args.check or not name.startswith('syncplayer-voice/offline/')]
            archive.extractall(stage,members=entries)
        target=stage/'syncplayer-voice'
        if not (target/'images.lock.json').is_file():raise RuntimeError('Invalid offline server ZIP')
        for name in metadata['files']:(target/name).write_bytes((payload/'syncplayer-voice'/name).read_bytes())
        if args.check:
            print('PASS: verified original ZIP and prepared patched installer. No server changes.');return
        if not all((args.public_ip,args.bind_ip,args.voice_domain,args.turn_domain)):parser.error('Supply your public IP, bind IP, voice domain and TURN domain')
        subprocess.run(['python3',str(target/'manage.py'),'install','--public-ip',args.public_ip,'--bind-ip',args.bind_ip,'--voice-domain',args.voice_domain,'--turn-domain',args.turn_domain],check=True)

if __name__=='__main__':
    try:main()
    except Exception as error:print('Voice installer fix: '+str(error),file=sys.stderr);sys.exit(1)
