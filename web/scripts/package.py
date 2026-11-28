from pathlib import Path
import json,zipfile,hashlib
web=Path(__file__).resolve().parents[1];out=web.parent.parent
assert (web/'dist/index.html').is_file(),'Run npm run build'
assert json.loads((web/'qa/results.json').read_text())['passed'],'Browser tests must pass'
packages={}
def add(archive,path,name):
    if path.suffix=='.sh':archive.writestr(name,path.read_bytes().replace(b'\r\n',b'\n'))
    else:archive.write(path,name)
for kind in ('Deploy','Source'):
    target=out/f'SyncPlayer-Web-{kind}.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        if kind=='Deploy':
            for p in (web/'dist').rglob('*'):
                if p.is_file():z.write(p,'syncplayer-web-dist/'+p.relative_to(web/'dist').as_posix())
            for p in (web/'deploy').glob('*'):add(z,p,'deploy/'+p.name)
            z.write(web/'README.fa.md','README.fa.md')
        else:
            for p in web.rglob('*'):
                parts=p.relative_to(web).parts
                if not p.is_file() or any(x in ('node_modules','dist','__pycache__') for x in parts) or p.suffix in ('.mp4','.pyc','.log','.zip') or (parts[0]=='qa' and p.suffix=='.png'):continue
                add(z,p,'SyncPlayer-Web/web/'+p.relative_to(web).as_posix())
    packages[target.name]={'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'bytes':target.stat().st_size}
(out/'SyncPlayer-Web-SHA256.json').write_text(json.dumps({'version':json.loads((web/'package.json').read_text())['version'],'deployed':False,'packages':packages},indent=2),encoding='utf-8')
print(json.dumps(packages,indent=2))
