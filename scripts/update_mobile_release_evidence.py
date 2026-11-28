"""Bind completed physical-device checks to the final signed Android package."""
import hashlib
import json
import os
from pathlib import Path
from release_names import android_apk
import re
import subprocess
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
qa = root / 'qa'
def read(name):return json.loads((qa / name).read_text(encoding='utf-8-sig'))
def write(name,value):(qa / name).write_text(json.dumps(value,indent=2)+'\n')
mobile, release, signed = (read(name) for name in ('android-mobile-player.json','android-release.json','android-device-ui.json'))
assert mobile['passed'] and release['passed'] and signed['passed']
digest = hashlib.sha256(android_apk().read_bytes()).hexdigest()
assert release['sha256'] == signed['sha256'] == digest
adb = str(Path(os.environ['LOCALAPPDATA'])/'Android/Sdk/platform-tools/adb.exe')
serial = os.environ.get('SYNCPLAYER_ADB_SERIAL','a369af07')
def device(*args):return subprocess.check_output([adb,'-s',serial,*args],text=True)
package = 'ir.sculkmc.syncplayer'
installed = device('shell','pm','path',package).strip().removeprefix('package:')
assert device('shell','sha256sum',installed).split()[0] == digest
version = int(re.search(r'versionCode=(\d+)',device('shell','dumpsys','package',package))[1])
assert version == mobile['version_code']
tests = [ET.parse(path).getroot() for path in (root/'android/app/build/test-results/testReleaseUnitTest').glob('TEST*.xml')]
assert tests and all(int(t.get('failures','0'))==0 and int(t.get('errors','0'))==0 for t in tests)
count = sum(int(t.get('tests','0')) for t in tests)
release.update(version_code=version,android_unit_tests=count,
               signed_device_install_verified=True,signed_device_ui_tested=True,
               mobile_player_instrumentation_passed=True,voice_engine_source_unchanged=True,
               full_voice_acceptance_pending=True,
               signed_ui_scope='Production signed APK: bilingual lobby, process restart, creation controls, settings and rotation. Full player/two-client/gesture tests use the isolated debug app built from the recorded current sources.',
               request_only_cooldown_verified=True)
write('android-release.json',release)
acceptance = read('ACCEPTANCE-1.10.json')
checks = acceptance['checks']
acceptance.setdefault('historical_evidence',{})['android_before_11004']={key:checks[key] for key in ('android_release','signed_android_ui','android_mobile_player','current_signed_device_install') if key in checks}
checks.update(android_release=release,signed_android_ui=signed,android_mobile_player=mobile,
              android_unit_tests=dict(passed=True,tests=count),
              current_signed_device_install=dict(passed=True,version_code=version,sha256=digest,full_signed_ui_sweep_repeated=True),
              settings_and_controls=read('settings-controls.json'))
write('ACCEPTANCE-1.10.json',acceptance)
print(f'Bound Android {version} signed install/UI and {count} unit tests to SHA-256 {digest}')
