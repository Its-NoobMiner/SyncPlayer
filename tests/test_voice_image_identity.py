import copy,hashlib,importlib.util,io,json,tarfile
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('image_identity',ROOT/'deploy/voice/image_identity.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

@pytest.fixture
def image(tmp_path):
    config=dict(architecture='amd64',os='linux',config=dict(Env=['PATH=/usr/bin'],Entrypoint=['/service'],Cmd=['--serve'],User=''),rootfs=dict(type='layers',diff_ids=['sha256:'+'a'*64,'sha256:'+'b'*64]))
    raw=json.dumps(config).encode();expected='sha256:'+hashlib.sha256(raw).hexdigest()
    entry=dict(image_id=expected,repository='qa/service',tag='1')
    source=tmp_path/'image.tar.gz'
    with tarfile.open(source,'w:gz') as archive:
        for name,data in [('config.json',raw),('manifest.json',json.dumps([dict(Config='config.json',RepoTags=['qa/service:1'],Layers=[])]).encode())]:
            info=tarfile.TarInfo(name);info.size=len(data);archive.addfile(info,io.BytesIO(data))
    item=dict(Id=expected,Architecture='amd64',Os='linux',Config=copy.deepcopy(config['config']),RootFS=dict(Type='layers',Layers=config['rootfs']['diff_ids'].copy()))
    return source,entry,item

def test_accepts_classic_and_containerd_ids_only_with_matching_content(image):
    source,entry,item=image
    assert module.verify_loaded_image(source,entry,item)==entry['image_id']
    item['Id']='sha256:'+'c'*64
    assert module.verify_loaded_image(source,entry,item)==item['Id']

@pytest.mark.parametrize('change',[
    lambda item:item['RootFS']['Layers'].reverse(),
    lambda item:item['Config'].update(Env=['PATH=/unexpected']),
    lambda item:item['Config'].update(Entrypoint=['/different']),
    lambda item:item.update(Architecture='arm64'),
    lambda item:item.update(Id='arbitrary-tag'),
])
def test_rejects_mismatched_loaded_image(image,change):
    source,entry,item=image;change(item)
    with pytest.raises(RuntimeError):module.verify_loaded_image(source,entry,item)

def test_rejects_wrong_pinned_configuration(image):
    source,entry,item=image;entry['image_id']='sha256:'+'f'*64
    with pytest.raises(RuntimeError):module.verify_loaded_image(source,entry,item)
