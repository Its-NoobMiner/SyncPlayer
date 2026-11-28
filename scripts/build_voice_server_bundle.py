"""Publish the verified phase-1 server foundation, without replacing client releases."""
import hashlib,json,os,subprocess,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];SOURCE=ROOT/'deploy/voice'
def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def main():
    result=subprocess.run(['wsl','-d','Ubuntu-24.04','--exec','python3','/mnt/c/Users/AbtinZarrabian/SyncPlayer/SyncPlayer/scripts/verify_voice_installer.py'],capture_output=True,text=True,check=True,timeout=60)
    installer=json.loads(result.stdout)
    assert installer['passed'];(ROOT/'qa/voice-installer.json').write_text(json.dumps(installer,indent=2))
    reports={name:json.loads((ROOT/'qa'/name).read_text()) for name in ('voice-offline-images.json','voice-offline-images-29.json','voice-infrastructure.json','voice-infrastructure-29.json','voice-installer.json')}
    assert all(value['passed'] for value in reports.values())
    assert all(reports[name]['acme_public_webroot'] and reports[name]['private_state_remains_inaccessible'] and reports[name]['acme_graceful_reload'] for name in ('voice-infrastructure.json','voice-infrastructure-29.json'))
    assert all(reports[name]['delayed_router_health'] for name in ('voice-infrastructure.json','voice-infrastructure-29.json'))
    lock=json.loads((SOURCE/'images.lock.json').read_text())
    (SOURCE/'LICENSE').write_bytes((ROOT/'LICENSE').read_bytes())
    files=[SOURCE/name for name in ('manage.py','configuration.py','turn_check.py','image_identity.py','images.lock.json','INSTALL-COMMAND.txt','README.md','THIRD-PARTY-NOTICES.txt','LICENSE')]
    for name,entry in lock.items():
        path=SOURCE/'offline'/entry['archive']
        assert 'sha256:'+sha(path)==entry['archive_digest']
        assert reports['voice-offline-images.json']['images'][name]['image_id']==entry['image_id']
        assert reports['voice-offline-images-29.json']['images'][name]['image_id']==entry['image_id']
        assert reports['voice-offline-images-29.json']['images'][name]['verified_layers']
        files.append(path)
    metadata=dict(target_release='1.10.0',phase='voice-infrastructure',installer_revision=5,docker_stores_tested=['28.5.1-classic','29.1.3-containerd'],modifies_room_server=False,modifies_clients=False,production_server_tested=False,images={name:value['image_id'] for name,value in lock.items()})
    (SOURCE/'bundle.json').write_text(json.dumps(metadata,indent=2)+'\n');files.append(SOURCE/'bundle.json')
    destination=ROOT.parent/'SyncPlayer-Voice-Server.zip';partial=destination.with_suffix('.zip.partial')
    lines=[]
    with zipfile.ZipFile(partial,'w',compression=zipfile.ZIP_STORED) as archive:
        for path in files:
            relative=path.relative_to(SOURCE).as_posix();lines.append(sha(path)+'  '+relative)
            archive.write(path,'syncplayer-voice/'+relative)
        archive.writestr('syncplayer-voice/SHA256SUMS.txt','\n'.join(lines)+'\n')
    with zipfile.ZipFile(partial) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist())==len(files)+1
        assert not any(part in ('credentials.json','turn.pem','voice-service.json','privkey.pem') for name in archive.namelist() for part in name.split('/'))
        for path in files:
            relative=path.relative_to(SOURCE).as_posix()
            assert hashlib.sha256(archive.read('syncplayer-voice/'+relative)).hexdigest()==sha(path)
    os.replace(partial,destination);checksum=sha(destination)
    destination.with_suffix('.sha256').write_text(checksum+'  '+destination.name+'\n',encoding='ascii')
    (ROOT/'qa/voice-server-bundle.json').write_text(json.dumps(dict(passed=True,**metadata,bytes=destination.stat().st_size,sha256=checksum,files=len(files)+1),indent=2))
    print(str(destination));print('Bytes:',destination.stat().st_size);print('SHA256:',checksum)
    print((SOURCE/'INSTALL-COMMAND.txt').read_text().strip())
if __name__=='__main__':main()
