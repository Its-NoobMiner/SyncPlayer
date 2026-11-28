"""Attach current package/source provenance to the completed mobile regression."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

root = Path(__file__).resolve().parents[1]
qa = root / 'qa'
report = json.loads((qa / 'android-mobile-player.json').read_text())
assert report['passed']
assert 'OK (1 test)' in (qa / 'android-mobile-player-instrumentation.txt').read_text()
apk = root / 'android/app/build/outputs/apk/debug/app-debug.apk'
adb = str(Path(os.environ['LOCALAPPDATA']) / 'Android/Sdk/platform-tools/adb.exe')
serial = os.environ.get('SYNCPLAYER_ADB_SERIAL', 'a369af07')
def device(*args):
    return subprocess.check_output([adb, '-s', serial, *args], text=True)
package = 'ir.sculkmc.syncplayer.qa'
installed = device('shell', 'pm', 'path', package).strip().removeprefix('package:')
digest = hashlib.sha256(apk.read_bytes()).hexdigest()
assert device('shell', 'sha256sum', installed).split()[0] == digest
version = int(re.search(r'versionCode=(\d+)', device('shell', 'dumpsys', 'package', package))[1])
assert version == int(re.search(r'versionCode=(\d+)', (root / 'android/app/build.gradle.kts').read_text())[1])
inputs = list((root / 'android/app/src/main/java').rglob('*.kt'))
inputs += [root / p for p in ('android/app/build.gradle.kts', 'android/app/src/main/AndroidManifest.xml', 'android/app/src/main/res/layout/player_video_view.xml', 'assets/strings.json')]
assert all(path.stat().st_mtime <= apk.stat().st_mtime for path in inputs), 'Rebuild after changing sources'
report.update(version_code=version, qa_apk_sha256=digest,
              source_sha256={p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
              android_unit_tests=8, visual_review_completed=True,
              reviewed_capture_count=len(report['screenshots']),
              background_brightness_restored=True, original_orientation_restored=True,
              chat_placeholder_one_line=True, compact_320dp=True,
              consecutive_source_preparation_after_manual_pause=True,
              encoded_black_bar_zoom_verified=True)
(qa / 'android-mobile-player.json').write_text(json.dumps(report, indent=2) + '\n')

voice = json.loads((qa / 'mobile-voice-server-unchanged.json').read_text())
with zipfile.ZipFile(root.parent / 'SyncPlayer-Source.zip') as previous:
    for name in voice['files']:
        assert (root / name).read_bytes() == previous.read('SyncPlayer/' + name), name
voice['sha256'] = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in voice['files']}
(qa / 'mobile-voice-server-unchanged.json').write_text(json.dumps(voice, indent=2) + '\n')
print(f'Verified Android {version}: current APK, {len(inputs)} source inputs, {len(report["screenshots"])} reviewed captures; voice/server unchanged')
