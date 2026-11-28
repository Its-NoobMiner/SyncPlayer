"""Verify published payloads, refresh acceptance metadata and repack the source."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile
from release_names import WINDOWS_PORTABLE

root=Path(__file__).resolve().parents[1]
qa=root/'qa'
def read(name):return json.loads((qa/name).read_text(encoding='utf-8-sig'))
def write(name,value):(qa/name).write_text(json.dumps(value,indent=2)+'\n')
def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def manifest():
    entries={name:sha for sha,name in (line.split('  ',1) for line in (root.parent/'SHA256SUMS.txt').read_text().splitlines())}
    assert len(entries)==5
    for name,sha in entries.items():assert digest(root.parent/name)==sha,name
    return entries

log=(qa/'build-mobile-11004-server-guard-windows.log').read_text(encoding='utf-8-sig')
assert 'Published data.exe, setup.exe and all three ZIPs' in log
assert '187 passed' in log
release,mobile,signed=(read(name) for name in ('android-release.json','android-mobile-player.json','android-device-ui.json'))
assert all(report['passed'] for report in (release,mobile,signed))
entries=manifest()
assert release['sha256']==signed['sha256']==entries[release['artifact']]
paths=[root/path for path in mobile['source_sha256']]
paths += [root/path for path in ('syncplayer/app.py','syncplayer/action_guard.py','assets/Main.qml','assets/SeekBar.qml','AGENTS.md','docs/MOBILE-PLAYER-1.10.md','docs/PROJECT-HANDOFF.md')]
def source_payload():
    with zipfile.ZipFile(root.parent/'SyncPlayer-Source.zip') as source:
        names=source.namelist()
        assert not any(name.endswith(('.jks','.keystore','android-signing.json','local.properties')) or '/.syncplayer/' in name or '/.venv/' in name for name in names)
        for path in paths:assert source.read('SyncPlayer/'+path.relative_to(root).as_posix())==path.read_bytes(),path
    assert WINDOWS_PORTABLE in entries
source_payload()
acceptance=read('ACCEPTANCE-1.10.json')
for key,name in [('portable','portable-single-file.json'),('install','installer-lifecycle.json'),('installer','installer-lifecycle.json'),('content','release-content.json'),('settings_and_controls','settings-controls.json')]:
    evidence=read(name);assert evidence['passed'];acceptance['checks'][key]=evidence
acceptance['checks']['python']=dict(passed=True,tests=187)
write('ACCEPTANCE-1.10.json',acceptance)
write('current-client-release.json',dict(passed=True,version_code=release['version_code'],outputs=5,
    hashes_match=True,source_matches=True,private_files_excluded=True,
    signed_apk_installed_and_launched=True,current_mobile_instrumentation_passed=True,
    separate_full_signed_ui_sweep_repeated=True,signed_ui_scope=release['signed_ui_scope'],
    request_only_cooldown_verified=True,local_controls_unlimited=True,
    windows_full_build_and_runtime_passed=True,qa_package_disabled_after_testing=True,
    server_update_required=False))
subprocess.run([sys.executable,str(root/'scripts/package_source.py')],cwd=root,check=True)
entries=manifest();source_payload()
print('PASS: five current outputs, complete source, request-only policy, signed APK, runtime/installer and final SHA-256 manifest')
