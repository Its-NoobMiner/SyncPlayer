"""Build-time only: verified official OCI images into offline Docker load archives.

No Docker daemon, public registry or package download is needed at installation.
Tags are resolved once to immutable digests in images.lock.json; subsequent
builds use that lock, never a moving tag.
"""
import concurrent.futures,gzip,hashlib,io,json,os,shutil,tarfile,time,urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DIRECTORY=ROOT/'deploy/voice'
CACHE=ROOT/'.tools/voice-images'
REFS={'livekit':('livekit/livekit-server','v1.13.11'),
      'turn':('coturn/coturn','4.18.0'),
      'router':('library/haproxy','3.2-alpine'),
      'certbot':('certbot/certbot','latest')}
ACCEPT=', '.join(('application/vnd.oci.image.index.v1+json','application/vnd.docker.distribution.manifest.list.v2+json','application/vnd.oci.image.manifest.v1+json','application/vnd.docker.distribution.manifest.v2+json'))

def digest(path):
    with path.open('rb') as stream:return 'sha256:'+hashlib.file_digest(stream,'sha256').hexdigest()

class Registry:
    def __init__(self,repo):
        self.repo=repo
        url='https://auth.docker.io/token?service=registry.docker.io&scope=repository:'+repo+':pull'
        self.token=json.load(urllib.request.urlopen(url,timeout=30))['token']
    def request(self,path):
        return urllib.request.Request('https://registry-1.docker.io/v2/'+self.repo+'/'+path,headers={'Authorization':'Bearer '+self.token,'Accept':ACCEPT,'User-Agent':'SyncPlayer-Offline-Build'})
    def manifest(self,reference):
        raw=urllib.request.urlopen(self.request('manifests/'+reference),timeout=60).read()
        actual='sha256:'+hashlib.sha256(raw).hexdigest()
        if reference.startswith('sha256:') and reference!=actual:raise ValueError('Registry manifest hash mismatch')
        data=json.loads(raw)
        if 'manifests' in data:
            target=next(entry for entry in data['manifests'] if entry.get('platform',{}).get('os')=='linux' and entry['platform'].get('architecture')=='amd64')
            return self.manifest(target['digest'])
        return actual,data
    def blob(self,entry):
        expected=entry['digest'];path=CACHE/expected.replace(':','-')
        if path.exists() and path.stat().st_size==entry['size'] and digest(path)==expected:return path
        partial=path.with_suffix('.partial')
        for attempt in range(3):
            try:
                with urllib.request.urlopen(self.request('blobs/'+expected),timeout=90) as response,partial.open('wb') as output:shutil.copyfileobj(response,output,1024*1024)
                if partial.stat().st_size!=entry['size'] or digest(partial)!=expected:raise ValueError('Registry blob hash mismatch')
                os.replace(partial,path);return path
            except Exception:
                partial.unlink(missing_ok=True)
                if attempt==2:raise
                time.sleep(1)

def build(name,repo,tag,locked=None):
    registry=Registry(repo)
    ref,manifest=registry.manifest(locked['digest'] if locked else tag)
    filename=name+'.tar.gz';target=DIRECTORY/'offline'/filename
    record=dict(repository=repo,tag=tag,digest=ref,archive=filename)
    if locked and target.exists() and digest(target)==locked['archive_digest']:
        print(name+': verified cached archive',flush=True);return locked
    print(name+': fetching pinned linux/amd64 image',flush=True)
    config=registry.blob(manifest['config']);config_data=json.loads(config.read_bytes())
    if config_data.get('os')!='linux' or config_data.get('architecture')!='amd64':raise ValueError('Wrong image platform')
    layers=manifest['layers'];diffs=config_data['rootfs']['diff_ids']
    if len(layers)!=len(diffs):raise ValueError('Wrong layer metadata')
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:blobs=list(pool.map(registry.blob,layers))
    partial=target.with_suffix('.partial')
    image_tag=repo+':'+tag
    def text_entry(archive,path,data):
        encoded=data.encode();info=tarfile.TarInfo(path);info.size=len(encoded);info.mtime=0;archive.addfile(info,io.BytesIO(encoded))
    with tarfile.open(partial,'w:gz',compresslevel=3) as archive:
        archive.add(config,arcname=config.name+'.json')
        paths=[]
        for blob,diff,metadata in zip(blobs,diffs,layers):
            layer=CACHE/'expanded-layer.tar'
            opener=gzip.open if metadata.get('mediaType','').endswith(('+gzip','.gzip')) else open
            with opener(blob,'rb') as source,layer.open('wb') as output:shutil.copyfileobj(source,output,1024*1024)
            if digest(layer)!=diff:raise ValueError('Expanded OCI layer hash mismatch')
            path=diff.split(':')[1]+'/layer.tar';paths.append(path);archive.add(layer,arcname=path);layer.unlink()
        text_entry(archive,'manifest.json',json.dumps([dict(Config=config.name+'.json',RepoTags=[image_tag],Layers=paths)]))
    os.replace(partial,target);record['archive_digest']=digest(target);record['image_id']=manifest['config']['digest'];record['bytes']=target.stat().st_size
    print(name+': offline archive verified ('+str(record['bytes'])+' bytes)',flush=True)
    return record

def main():
    DIRECTORY.mkdir(parents=True,exist_ok=True);CACHE.mkdir(parents=True,exist_ok=True);(DIRECTORY/'offline').mkdir(exist_ok=True)
    path=DIRECTORY/'images.lock.json';old=json.loads(path.read_text()) if path.exists() else {}
    for name,(repo,tag) in REFS.items():
        old[name]=build(name,repo,tag,old.get(name))
        path.write_text(json.dumps(old,indent=2)+'\n',encoding='utf-8')
    print('All offline images are pinned and verified.',flush=True)

if __name__=='__main__':main()
