"""Small installer-only correction; reuses the already uploaded offline images."""
import hashlib,json,os,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];SOURCE=ROOT/'deploy/voice'
def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def main():
    base=ROOT.parent/'SyncPlayer-Voice-Server.zip';base_hash=sha(base)
    accepted=['39d5e842f04a47af30de0b67f08265a7fe7046879ea92fecb33eb0a1b64be923','d089cc6c73ea84f9f34affb8d59f517a43803880fed3f34bdf4ff6d70a07c5f0',base_hash]
    payload=ROOT/'.tools/voice-fix-payload';(payload/'syncplayer-voice').mkdir(parents=True,exist_ok=True)
    if (payload/'fix.json').exists():accepted+=json.loads((payload/'fix.json').read_text())['base_sha256']
    names=('manage.py','image_identity.py','configuration.py')
    metadata=dict(revision=5,base_sha256=sorted(set(accepted)),files={name:sha(SOURCE/name) for name in names})
    for name in names:(payload/'syncplayer-voice'/name).write_bytes((SOURCE/name).read_bytes())
    (payload/'fix.json').write_text(json.dumps(metadata,indent=2)+'\n')
    (payload/'apply_fix.py').write_bytes((SOURCE/'apply_fix.py').read_bytes())
    subprocess.run([sys.executable,str(payload/'apply_fix.py'),'--check','--base',str(base)],cwd=ROOT,check=True)
    target=ROOT.parent/'SyncPlayer-Voice-Fix.zip';partial=target.with_suffix('.zip.partial')
    with zipfile.ZipFile(partial,'w',zipfile.ZIP_DEFLATED) as archive:
        for name in ('apply_fix.py','fix.json'):archive.write(payload/name,name)
        for name in names:archive.write(SOURCE/name,'syncplayer-voice/'+name)
        archive.write(SOURCE/'FIX-COMMAND.txt','FIX-COMMAND.txt');archive.write(ROOT/'LICENSE','LICENSE')
    with zipfile.ZipFile(partial) as archive:assert archive.testzip() is None
    os.replace(partial,target);checksum=sha(target)
    target.with_suffix('.sha256').write_text(checksum+'  '+target.name+'\n',encoding='ascii')
    (ROOT/'qa/voice-installer-fix.json').write_text(json.dumps(dict(passed=True,revision=5,sha256=checksum,bytes=target.stat().st_size,verified_base=base_hash),indent=2))
    print(str(target));print('Bytes:',target.stat().st_size);print('SHA256:',checksum)
if __name__=='__main__':main()
