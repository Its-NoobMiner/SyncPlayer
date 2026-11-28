"""Install pinned SDK packages from Google's official alternate download CDN.

No TLS bypasses or third-party SDK binaries. Archive digests come from Google's
repository manifest; SDK files are installed outside the distributable source.
"""
import hashlib,os,shutil,sys,tempfile,urllib.request,xml.etree.ElementTree as ET,zipfile
from pathlib import Path

base='https://redirector.gvt1.com/edgedl/android/repository/'
root=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'Android/Sdk'
if '--sdk-root' in sys.argv:root=Path(sys.argv[sys.argv.index('--sdk-root')+1])
root.mkdir(parents=True,exist_ok=True)
def fetch(url,path):
    with urllib.request.urlopen(url,timeout=60) as response,path.open('wb') as output:shutil.copyfileobj(response,output,1024*1024)
def install(name,url,target,checksum=None,algorithm='sha1'):
    if (target/'source.properties').is_file():print('EXISTS',name,flush=True);return
    with tempfile.TemporaryDirectory(prefix='syncplayer-sdk-') as temp:
        temp=Path(temp); archive=temp/'sdk.zip'
        print('DOWNLOAD',name,flush=True);fetch(base+url,archive)
        if checksum:
            with archive.open('rb') as content:actual=hashlib.file_digest(content,algorithm).hexdigest()
            if actual.lower()!=checksum.strip().lower():raise RuntimeError('Official archive checksum mismatch: '+name)
        extracted=temp/'extracted'
        with zipfile.ZipFile(archive) as zipped:
            for item in zipped.infolist():
                dest=(extracted/item.filename).resolve()
                if not dest.is_relative_to(extracted.resolve()):raise RuntimeError('Invalid archive path')
            zipped.extractall(extracted)
        entries=list(extracted.iterdir()); source=entries[0] if len(entries)==1 and entries[0].is_dir() else extracted
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():raise RuntimeError('Refusing to overwrite incomplete SDK package: '+str(target))
        if not source.resolve().is_relative_to(temp.resolve()) or not target.resolve().is_relative_to(root.resolve()):raise RuntimeError('Unexpected SDK move paths')
        shutil.move(str(source),str(target))
        print('INSTALLED',name,flush=True)

manifest=ET.fromstring(urllib.request.urlopen(base+'repository2-3.xml',timeout=30).read())
def child(element,name):return next((c for c in element if c.tag.split('}')[-1]==name),None)
packages={element.attrib['path']:element for element in manifest if element.tag.split('}')[-1]=='remotePackage'}
requested=['cmdline-tools;latest','platform-tools','platforms;android-35','build-tools;35.0.0']
entries=[(manifest,packages[name],name,'') for name in requested]
if '--emulator' in sys.argv:
    entries.append((manifest,packages['emulator'],'emulator',''))
    images=ET.fromstring(urllib.request.urlopen(base+'sys-img/google_apis/sys-img2-1.xml',timeout=30).read())
    name='system-images;android-35;google_apis;x86_64'
    image=next(p for p in images if p.attrib.get('path')==name)
    entries.append((images,image,name,'sys-img/google_apis/'))
for document,package,name,prefix in entries:
    archives=child(package,'archives')
    selected=next(a for a in archives if child(a,'host-os') is None or child(a,'host-os').text=='windows')
    complete=child(selected,'complete'); url=child(complete,'url').text; checksum=child(complete,'checksum')
    install(name,prefix+url,root/Path(*name.split(';')),checksum.text,checksum.attrib.get('type','sha1'))
    license_ref=child(package,'uses-license')
    if license_ref is not None:
        identifier=license_ref.attrib['ref']
        license_node=next(n for n in document if n.tag.split('}')[-1]=='license' and n.attrib['id']==identifier)
        # sdkmanager's license hash is SHA-1 of trimmed UTF-8 license text.
        digest=hashlib.sha1((license_node.text or '').strip().encode()).hexdigest()
        folder=root/'licenses';folder.mkdir(exist_ok=True)
        destination=folder/identifier
        hashes=set(destination.read_text().splitlines()) if destination.exists() else set()
        hashes.add(digest);destination.write_text('\n'.join(sorted(hashes))+'\n')
    if name=='emulator' and not (root/'emulator/package.xml').exists():
        # Unlike platforms, the emulator has no source.properties fallback in
        # sdklib's local-package loader. Supply its standard generic metadata.
        repository=ET.Element('{http://schemas.android.com/repository/android/common/02}repository',{'xmlns:generic':'http://schemas.android.com/repository/android/generic/02'})
        if license_ref is not None:
            node=ET.SubElement(repository,'license',{'id':identifier,'type':'text'});node.text=license_node.text
        local=ET.SubElement(repository,'localPackage',{'path':name,'obsolete':'false'})
        ET.SubElement(local,'type-details',{'{http://www.w3.org/2001/XMLSchema-instance}type':'generic:genericDetailsType'})
        import copy
        local.append(copy.deepcopy(child(package,'revision')))
        ET.SubElement(local,'display-name').text='Android Emulator'
        if license_ref is not None:ET.SubElement(local,'uses-license',{'ref':identifier})
        ET.ElementTree(repository).write(root/'emulator/package.xml',encoding='utf-8',xml_declaration=True)
print('SDK READY',root,flush=True)
