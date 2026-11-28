"""Remove reproducible staging only after verifying the published release.

No SDK, runtime, signing material, user settings or media outside this workspace
is traversed. Run without --apply to inspect the proposed cleanup.
"""
import hashlib,json,shutil,stat,subprocess,sys,time
from pathlib import Path
from release_names import WINDOWS_PORTABLE, WINDOWS_SETUP, android_apk
ROOT=Path(__file__).resolve().parents[1]
OUTPUTS={WINDOWS_PORTABLE,WINDOWS_SETUP,'SyncPlayer-Source.zip','SyncPlayer-Ubuntu-Server.zip'}
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def checked(path):
    resolved=path.resolve()
    if resolved==ROOT or not resolved.is_relative_to(ROOT):raise RuntimeError('Cleanup target outside workspace: '+str(path))
    entries=[path]+(list(path.rglob('*')) if path.is_dir() else [])
    for entry in entries:
        if entry.is_symlink() or entry.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError('Refusing to traverse a reparse point: '+str(entry))
    return sum(p.stat().st_size for p in entries if p.is_file())
def main():
    manifest={name:sha for sha,name in (line.split('  ',1) for line in (ROOT.parent/'SHA256SUMS.txt').read_text().splitlines())}
    apk=android_apk()
    if apk is None:raise RuntimeError('Missing signed Android release metadata')
    expected=OUTPUTS | {apk.name}
    if set(manifest)!=expected:raise RuntimeError('Incomplete published release')
    for name in expected:
        if digest(ROOT.parent/name)!=manifest[name]:raise RuntimeError('Published checksum mismatch: '+name)
    for report in ('portable-single-file.json','installer-lifecycle.json','android-release.json','android-interop.json','ui-1.9.json'):
        if not json.loads((ROOT/'qa'/report).read_text())['passed']:raise RuntimeError('Release is not verified: '+report)
    candidates=[ROOT/p for p in ('build','dist','.pytest_cache','android/app/build','android/app/.cxx','android/.kotlin')]
    # Reports are retained; old bulky logs and generated captures are disposable.
    keep_images={'room-en-1.9.png','room-fa-1.9.png','empty-fullscreen-1.9.png','native-error-1.9.png','android-ui-screen.png','welcome-en-1.10.0.png','welcome-fa-1.10.0.png','join-en-1.10.0.png','join-fa-1.10.0.png','media-menu-1.10.0.png'}
    keep_images.update({f'settings-tab-{i}-1.10.0.png' for i in range(3)})
    keep_images.update({'android-release-audio.png','android-release-landscape.png','android-release-language-0.png','android-release-language-1.png'})
    keep_images.update({'android-join-1.10.0.png','android-create-1.10.0.png','connection-toast-1.10.0.png'})
    keep_images.update({'lalezar-before.png','lalezar-after.png','lalezar-reference.png','android-caption-reference.png'})
    candidates += [p for p in (ROOT/'qa').iterdir() if p.suffix=='.log' or (p.suffix=='.png' and p.name not in keep_images)]
    candidates=[p for p in candidates if p.exists()]
    sizes=[(p,checked(p)) for p in candidates]
    print('Validated cleanup candidates:',len(sizes),'bytes:',sum(size for _,size in sizes))
    if '--apply' not in sys.argv:return
    # The Gradle daemon retains Windows handles to lint JARs after a successful
    # build. Release those handles before deleting reproducible Android output.
    if (ROOT/'android/app/build').exists() and (ROOT/'.tools/gradle-8.13/bin/gradle.bat').exists():
        subprocess.run([sys.executable,str(ROOT/'scripts/android_gradle.py'),'--stop'],cwd=ROOT,check=True)
    removed=0
    for path,size in sizes:
        for attempt in range(10):
            try:
                checked(path)
                if path.is_dir():shutil.rmtree(path)
                else:path.unlink()
                break
            except PermissionError:
                if attempt==9:raise
                # Daemon stop acknowledgements precede final handle closure.
                time.sleep(.5)
        removed+=size
    (ROOT/'qa/cleanup.json').write_text(json.dumps(dict(passed=True,removed_bytes=removed,small_backup_bytes=(ROOT/'backups/last-edit.zip').stat().st_size,kept='Published release, source, runtime, build tools, QA reports and one source backup'),indent=2))
    print('Removed reproducible staging:',removed,'bytes')
if __name__=='__main__':main()
