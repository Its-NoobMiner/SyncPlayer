"""Package reviewable source and a minimal Ubuntu server distribution."""
from pathlib import Path
import hashlib
import zipfile
import os
import re
import shutil
import subprocess,sys
from archive_payload import archive_bytes
from release_names import WINDOWS_PORTABLE, WINDOWS_SETUP, __version__, android_apk

root = Path(__file__).resolve().parents[1]
server_only = sys.argv[1:] == ["--server-only"]
if not server_only:
    subprocess.run([sys.executable,str(root/'scripts/verify_release_content.py')],check=True)
dist = root / "dist"
dist.mkdir(exist_ok=True)
files = [root / name for name in ("pyproject.toml", "run_player.py", "SyncPlayer.spec", "README.md", "README.fa.md", "LICENSE", ".gitignore", ".gitattributes", "CONTRIBUTING.md", "SECURITY.md")]
files += list(root.glob("requirements*.txt"))
for folder in ("syncplayer", "tests", "scripts", "deploy", "assets", "licenses", "docs"):
    files += [p for p in (root / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc" and p.name != "mpv-release.json" and not p.is_relative_to(root/'deploy/voice/offline')]
for p in (root / "qa").glob("*"):
    if p.suffix in (".json", ".md", ".xml", ".txt"): files.append(p)
web = root / 'web'
if web.is_dir():
    for folder in ('src', 'public', 'vendor', 'deploy', 'scripts', 'tests', 'qa'):
        files += [p for p in (web / folder).rglob('*') if p.is_file()
                  and '__pycache__' not in p.parts
                  and (folder != 'qa' or p.suffix in ('.json', '.md'))
                  and p.suffix not in ('.pyc', '.mp4')]
    files += [web / name for name in ('index.html', 'package.json', 'package-lock.json', 'README.fa.md', '.gitignore') if (web / name).is_file()]
for p in (root/'android').rglob('*'):
    if p.is_file() and not any(part in ('.gradle','.native-src','.cxx','.kotlin','build') for part in p.relative_to(root/'android').parts) and p.name!='local.properties' and p.suffix not in ('.jks','.keystore'):
        files.append(p)
if (root / "qa/connection-before-fix.log").exists(): files.append(root / "qa/connection-before-fix.log")
if not server_only:
    with zipfile.ZipFile(dist / "SyncPlayer-Source.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for p in sorted({p for p in files if p.is_file()}):
            archive.writestr("SyncPlayer/"+p.relative_to(root).as_posix(), archive_bytes(p, root))
web_dist=web/'dist'
import json
assert json.loads((web/'qa/results.json').read_text(encoding='utf-8'))['passed'], 'Run the web browser checks first'
assert (web_dist/'vendor/ffmpeg/core/ffmpeg-core.wasm').is_file(), 'Build the web client first'
# The web modal links only to published client types and derives labels from the builds.
apk=android_apk()
assert apk is not None, 'Build the signed Android release first'
android_report=json.loads((root/'qa/android-release.json').read_text(encoding='utf-8'))
client_downloads={
    'windows': (dist/WINDOWS_PORTABLE, __version__),
    'windows_installer': (dist/WINDOWS_SETUP, __version__),
    'android': (apk, android_report['version']),
}
published_checksums=dict(line.split("  ",1)[::-1] for line in (root.parent/'SHA256SUMS.txt').read_text(encoding='ascii').splitlines()) if server_only else {}
downloads=web_dist/'downloads'
downloads.mkdir(exist_ok=True)
release_manifest={}
for platform,(artifact,version) in client_downloads.items():
    if server_only:
        artifact=root.parent/artifact.name
    with artifact.open('rb') as stream:
        digest=hashlib.file_digest(stream,'sha256').hexdigest()
    if server_only:
        assert published_checksums.get(artifact.name)==digest,artifact.name
    if platform=='android':
        assert android_report['passed'] and android_report['sha256']==digest,artifact.name
    shutil.copyfile(artifact,downloads/artifact.name)
    release_manifest[platform]=dict(file=artifact.name,version=version,sha256=digest)
(downloads/'releases.json').write_text(json.dumps(release_manifest,indent=2)+'\n',encoding='utf-8')
with zipfile.ZipFile(dist / "SyncPlayer-Ubuntu-Server.zip", "w", zipfile.ZIP_DEFLATED) as archive:
    paths = [root / "syncplayer" / name for name in ("__init__.py", "server.py", "protocol.py", "voice_rtc.py", "room_store.py", "room_lobby.py", "update_policy.py", "update_service.py")]
    voice_images=set()
    voice_lock=root/'deploy/voice/images.lock.json'
    if voice_lock.exists():
        import json
        voice_images={entry['archive'] for entry in json.loads(voice_lock.read_text()).values()}
    paths += [p for p in (root/'deploy').rglob('*') if p.is_file() and '__pycache__' not in p.parts and (not p.is_relative_to(root/'deploy/voice/offline') or p.name in voice_images)] + [root / "LICENSE"]
    paths += [p for p in web_dist.rglob('*') if p.is_file() and not p.is_relative_to(downloads)]
    paths += [web/'deploy/nginx-web.conf', web/'README.fa.md']
    for p in paths: archive.writestr("sync-player/"+p.relative_to(root).as_posix(), archive_bytes(p, root))
    for name in ('releases.json', *(item['file'] for item in release_manifest.values())):
        p=downloads/name
        archive.write(p,"sync-player/"+p.relative_to(root).as_posix(),compress_type=zipfile.ZIP_STORED)
if server_only:
    artifact = dist / "SyncPlayer-Ubuntu-Server.zip"
    published = root.parent / artifact.name
    staging = published.with_suffix(".zip.partial")
    shutil.copyfile(artifact, staging)
    os.replace(staging, published)
    with published.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    for directory in (dist, root.parent):
        sums = directory / "SHA256SUMS.txt"
        previous = sums.read_text(encoding="ascii").splitlines() if sums.exists() else []
        lines = [line for line in previous if not line.endswith("  " + artifact.name)]
        sums.write_text("\n".join([*lines, f"{digest}  {artifact.name}"]) + "\n", encoding="ascii")
    print(published, digest)
    sys.exit()
# Publish only a fully verified Windows build.
portable = dist / WINDOWS_PORTABLE
setup = dist / WINDOWS_SETUP
for name in ("portable-single-file.json", "installer-lifecycle.json"):
    import json
    assert json.loads((root / "qa" / name).read_text(encoding="utf-8"))["passed"], name
assert portable.is_file() and setup.is_file(), "Run scripts/build_windows.ps1 first"

outputs = {
    "SyncPlayer-Source.zip": dist / "SyncPlayer-Source.zip",
    "SyncPlayer-Ubuntu-Server.zip": dist / "SyncPlayer-Ubuntu-Server.zip",
    portable.name: portable,
    setup.name: setup,
}
android=android_apk()
if android is not None and android.is_file():
    import json
    report = json.loads((root/'qa/android-release.json').read_text())
    with android.open('rb') as stream:
        assert report['passed'] and hashlib.file_digest(stream, 'sha256').hexdigest() == report['sha256'], 'Android release must be verified'
    outputs[android.name]=android
manifest = root.parent / "SHA256SUMS.txt"
previous = dict(line.split("  ", 1)[::-1] for line in manifest.read_text(encoding="ascii").splitlines()) if manifest.is_file() else {}
lines = []
for name, path in outputs.items():
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(4*1024*1024): digest.update(block)
    lines.append(digest.hexdigest()+"  "+name)
    destination = root.parent / name
    staging = destination.with_name(destination.name + ".partial")
    shutil.copyfile(path, staging)
    os.replace(staging, destination)
sums = "\n".join(lines)+"\n"
(dist / "SHA256SUMS.txt").write_text(sums, encoding="ascii")
manifest.write_text(sums, encoding="ascii")
# Retire only the old published aliases that still match their recorded bytes.
for legacy, replacement in {
    "data.exe": WINDOWS_PORTABLE,
    "setup.exe": WINDOWS_SETUP,
    "SyncPlayer-Android.apk": android.name if android else "",
}.items():
    if replacement not in outputs or legacy not in previous:
        continue
    staged = outputs[replacement].parent / legacy
    for old in (root.parent / legacy, staged):
        if not old.is_file() or old.is_symlink():
            continue
        with old.open("rb") as stream:
            unchanged = hashlib.file_digest(stream, "sha256").hexdigest() == previous[legacy]
        if unchanged:
            old.unlink()
# Publish and update the checksum manifests before retiring older binaries.
release_artifact = re.compile(
    r"SyncPlayer-(\d+\.\d+\.\d+)(?:(-portable-x64\.exe|-setup-x64\.exe)|(?:-r(\d+))?-universal\.apk)"
)
current_version = tuple(map(int, __version__.split('.')))
android_build = release_artifact.fullmatch(android.name) if android and android.name in outputs else None
for directory in (root.parent, dist, downloads):
    for candidate in directory.iterdir():
        match = release_artifact.fullmatch(candidate.name)
        if not match or candidate.name in outputs or candidate.is_symlink() or not candidate.is_file():
            continue
        version = tuple(map(int, match[1].split('.')))
        if match[2]:
            obsolete = version < current_version
        elif android_build:
            installed = tuple(map(int, android_build[1].split('.')))
            obsolete = (version, int(match[3] or 0)) < (installed, int(android_build[3] or 0))
        else:
            obsolete = False
        if obsolete:
            candidate.unlink()
print("Verified release published:", ", ".join(outputs))
