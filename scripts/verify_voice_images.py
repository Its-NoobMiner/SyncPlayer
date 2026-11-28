"""Load the actual offline archives into an isolated WSL Docker QA daemon."""
import hashlib,json,subprocess,sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
LINUX='/mnt/c/Users/AbtinZarrabian/SyncPlayer/SyncPlayer'
CLI=LINUX+'/.tools/docker-qa-bin/docker/docker'
sys.path.insert(0,str(ROOT/'deploy/voice'))
from image_identity import image_reference,verify_loaded_image
def docker(*args,timeout=240,include_stderr=False):
    result=subprocess.run(['wsl','-d','Ubuntu-24.04','--exec',CLI,'--host',os.environ.get('SYNCPLAYER_DOCKER_QA_SOCKET','unix:///run/syncplayer-docker-qa.sock'),*args],capture_output=True,timeout=timeout)
    if result.returncode:raise RuntimeError(result.stdout.decode(errors='replace')[-1500:]+result.stderr.decode(errors='replace')[-1500:])
    return result.stdout.decode(errors='replace')+(result.stderr.decode(errors='replace').replace('\x00','') if include_stderr else '')
def main():
    lock=json.loads((ROOT/'deploy/voice/images.lock.json').read_text());results={}
    for name,entry in lock.items():
        archive=ROOT/'deploy/voice/offline'/entry['archive']
        with archive.open('rb') as stream:assert 'sha256:'+hashlib.file_digest(stream,'sha256').hexdigest()==entry['archive_digest']
        print('Loading verified offline '+name,flush=True)
        docker('load','--input',LINUX+'/deploy/voice/offline/'+entry['archive'])
        metadata=json.loads(docker('image','inspect',image_reference(entry)))[0]
        identity=verify_loaded_image(archive,entry,metadata)
        option='-v' if name=='router' else '--version'
        result=docker('run','--rm','--pull=never','--network=none',identity,option)
        results[name]=dict(passed=True,image_id=entry['image_id'],runtime_id=identity,verified_layers=True,verified_runtime_config=True,version_output=result[:1000])
        print(name+': executable verified without a network',flush=True)
    name='voice-offline-images-29.json' if '29' in os.environ.get('SYNCPLAYER_DOCKER_QA_SOCKET','') else 'voice-offline-images.json'
    (ROOT/'qa'/name).write_text(json.dumps(dict(passed=True,images=results),indent=2))
if __name__=='__main__':main()
