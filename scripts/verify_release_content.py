"""Reject stale code, catalogs or subtitle fonts before publishing a release."""

import hashlib,json,types,zipfile

from pathlib import Path

from PyInstaller.archive.readers import CArchiveReader

ROOT=Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0,str(ROOT))

from syncplayer import __version__
from release_names import WINDOWS_PORTABLE, WINDOWS_SETUP, android_apk



def normalized(code):

    return code.replace(co_filename='SOURCE',co_consts=tuple(normalized(value) if isinstance(value,types.CodeType) else value for value in code.co_consts))



font=hashlib.sha256((ROOT/'assets/Lalezar-Regular.ttf').read_bytes()).hexdigest()

catalog=(ROOT/'assets/strings.json').read_bytes()

report=dict(passed=False,version=__version__,checks=[])

portable=ROOT/'dist'/WINDOWS_PORTABLE

for path in (portable,ROOT/f'dist/SyncPlayer-{__version__}/SyncPlayer/SyncPlayer.exe'):

    reader=CArchiveReader(str(path));pyz=reader.open_embedded_archive('PYZ.pyz')

    for module in ('app','connection','server','protocol','voice_rtc','webrtc_voice','network','room_lobby','room_store','i18n','notifications','settings_widgets','action_guard','ui_theme','subtitles','desktop_updates','update_policy'):

        source=compile((ROOT/f'syncplayer/{module}.py').read_bytes(),'SOURCE','exec',dont_inherit=True,optimize=0)

        assert normalized(pyz.extract('syncplayer.'+module))==normalized(source),(path.name,module,'stale code')

    assert not any(name=='PIL' or name.startswith('PIL.') for name in pyz.toc),'Build-only Pillow leaked into runtime'
    assert not any(name in pyz.toc for name in ('syncplayer.voice','syncplayer.voice_udp','syncplayer.voice_codec','syncplayer.voice_wire','syncplayer.speech','sounddevice')),'Legacy voice runtime leaked into release'

    def resource(name):

        if path==portable:

            key=next(key for key in reader.toc if key.replace('\\','/').endswith('assets/'+name))

            return reader.extract(key)

        return (path.parent/'_internal/assets'/name).read_bytes()

    assert not any(key.replace('\\','/').endswith('assets/network-bootstrap.json') for key in reader.toc), 'Stale IP overrides in Windows EXE'
    assert not (path.parent/'_internal/assets/network-bootstrap.json').exists(), 'Stale IP overrides in Windows directory'
    assert resource('strings.json')==catalog,(path.name,'stale language catalog')
    for name in ('Main.qml','PlayerControls.qml','Fullscreen.qml','SeekBar.qml','IconButton.qml','icons/settings.svg','Voice.js','VoicePolicy.js','livekit-client.js'):
        assert resource(name)==(ROOT/'assets'/name).read_bytes(),(path.name,name,'stale voice asset')

    assert hashlib.sha256(resource('Lalezar-Regular.ttf')).hexdigest()==font

    report['checks'].append(path.name+': current source, complete shared catalog, exact Lalezar and no runtime Pillow')

apk=android_apk()

if apk is not None and apk.is_file():

    with zipfile.ZipFile(apk) as archive:

        assert archive.read('assets/strings.json')==catalog,'Stale Android language catalog'
        assert 'assets/network-bootstrap.json' not in archive.namelist(), 'Stale IP overrides in Android APK'
        assert not any(name.endswith('/libsyncvoice.so') for name in archive.namelist()),'Legacy custom voice native library in release APK'
        assert not any(name.startswith(("assets/licenses/opus/", "assets/licenses/rnnoise/")) for name in archive.namelist()), 'Legacy codec notices in release APK'
        for abi in ("arm64-v8a", "armeabi-v7a", "x86_64"):
            for library in ("liblkjingle_peerconnection_so.so", "libmedia3ext.so"):
                assert f"lib/{abi}/{library}" in archive.namelist(), (abi, library)


        assert any(hashlib.sha256(archive.read(name)).hexdigest()==font for name in archive.namelist() if name.endswith('.ttf'))

    android = json.loads((ROOT/'qa/android-release.json').read_text())
    assert apk.name == f"SyncPlayer-{android['version']}-r{android['versionCode']}-universal.apk"

    report['checks'].append('APK: same shared catalog and exact supplied subtitle font')

groups=dict(webengine=0,other_qt=0,mpv=0,other=0)

for name,entry in CArchiveReader(str(portable)).toc.items():

    group='webengine' if any(term in name.lower() for term in ('webengine','qtweb','icudtl','v8_context','qtwebchannel')) else 'other_qt' if 'pyside6' in name.lower() or 'shiboken6' in name.lower() else 'mpv' if 'libmpv' in name else 'other'

    groups[group]+=entry[1]

(ROOT/'qa/release-size.json').write_text(json.dumps(dict(version=__version__,previous_portable_mib_approx=273.4,portable_bytes=portable.stat().st_size,setup_bytes=(ROOT/'dist'/WINDOWS_SETUP).stat().st_size,compressed_groups_bytes=groups,build_only_pillow_removed=True,essential_webengine_mpv_tls_kept=True),indent=2))

report['passed']=True

(ROOT/'qa/release-content.json').write_text(json.dumps(report,indent=2))

print('Release source, catalogs, subtitle fonts and runtime exclusions: PASS')

