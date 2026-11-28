"""Verify offline image content without assuming a Docker storage backend's ID.

Classic Docker exposes the image config digest as .Id. The containerd image
store may expose an imported manifest digest instead. Resolve the local ID only
after verifying all layer digests and runtime configuration against the pinned
archive; never run an unchecked mutable tag.
"""
import hashlib,json,re,tarfile

def image_reference(entry):return entry['repository']+':'+entry['tag']
def runtime_id(entry):return entry.get('runtime_id',entry['image_id'])

def verify_loaded_image(source,entry,item):
    with tarfile.open(source,'r:gz') as archive:
        manifest=json.load(archive.extractfile('manifest.json'))
        if len(manifest)!=1 or manifest[0].get('RepoTags')!=[image_reference(entry)]:raise RuntimeError('Unexpected offline image tag')
        raw=archive.extractfile(manifest[0]['Config']).read()
    if 'sha256:'+hashlib.sha256(raw).hexdigest()!=entry['image_id']:raise RuntimeError('Offline image configuration digest mismatch')
    expected=json.loads(raw)
    if item.get('Architecture')!=expected.get('architecture') or item.get('Os')!=expected.get('os') or item.get('Architecture')!='amd64' or item.get('Os')!='linux':raise RuntimeError('Wrong image platform')
    if item.get('RootFS',{}).get('Type')!='layers' or expected['rootfs'].get('type')!='layers' or item.get('RootFS',{}).get('Layers')!=expected['rootfs']['diff_ids']:raise RuntimeError('Loaded image layers do not match the pinned archive')
    wanted=expected.get('config',{});actual=item.get('Config') or {}
    for field in ('User','WorkingDir','Env','Entrypoint','Cmd','Shell','Labels','Volumes','ExposedPorts','Healthcheck','StopSignal','OnBuild'):
        # Engines normalize absent/empty optional settings differently.
        if (wanted.get(field) or None)!=(actual.get(field) or None):raise RuntimeError('Loaded image runtime configuration mismatch: '+field)
    identity=item.get('Id','')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}',identity):raise RuntimeError('Invalid local Docker image identity')
    return identity
