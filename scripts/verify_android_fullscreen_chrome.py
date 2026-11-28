"""Focused real-device fullscreen chrome regression; never opens a microphone."""
import json,os,subprocess,sys,threading
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
from http_fixture import MediaOrigin
SDK=Path(os.environ['ANDROID_HOME'])
ADB=str(SDK/'platform-tools/adb.exe')
SERIAL=os.environ.get('SYNCPLAYER_ADB_SERIAL','a369af07')
PACKAGE='ir.sculkmc.syncplayer.qa'
def device(*args,timeout=180):
    result=subprocess.run([ADB,'-s',SERIAL,*args],capture_output=True,timeout=timeout)
    if result.returncode:raise RuntimeError((result.stdout+result.stderr).decode(errors='replace'))
    return result.stdout
report={'passed':False,'versionCode':11005,'physical_device':True,'microphone_opened':False}
origin=None;port=None
try:
    for apk in ('android/app/build/outputs/apk/debug/app-debug.apk','android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk'):
        print(device('install','--no-streaming','-r',str(ROOT/apk)).decode(),flush=True)
    device('shell','pm','enable',PACKAGE)
    device('shell','am','force-stop',PACKAGE)
    device('shell','am','start','-W','-n',PACKAGE+'/ir.sculkmc.syncplayer.MainActivity')
    origin=MediaOrigin(ROOT/'qa/mobile-fixture.mp4')
    from urllib.parse import urlsplit
    port=urlsplit(origin.url).port
    device('reverse',f'tcp:{port}',f'tcp:{port}')
    # Instrumentation replaces the process started above. MIUI needs the QA
    # activity brought forward after the runner starts, not only before it.
    stop=threading.Event()
    def foreground():
        while not stop.wait(3):
            device('shell','am','start','-n',PACKAGE+'/ir.sculkmc.syncplayer.MainActivity')
    pump=threading.Thread(target=foreground,daemon=True);pump.start()
    try:
        output=device('shell','am','instrument','-w','-r','-e','class',PACKAGE.removesuffix('.qa')+'.MobilePlayerTest#fullscreenChromeStaysHiddenAfterDisposalAndPlaybackUpdates','-e','source',origin.url,PACKAGE+'.test/androidx.test.runner.AndroidJUnitRunner',timeout=240)
    finally:
        stop.set();pump.join(timeout=20)
    (ROOT/'qa/fullscreen-autohide-instrumentation.txt').write_bytes(output)
    print(output.decode(errors='replace'),flush=True)
    assert b'OK (1 test)' in output,'Focused fullscreen regression failed'
    for name in ('chrome-hidden','chrome-shown'):
        (ROOT/f'qa/mobile-{name}.png').write_bytes(device('exec-out','run-as',PACKAGE,'cat',f'files/mobile-{name}.png'))
    report.update(passed=True,real_decoder=True,hidden_across_disposal=True,stays_hidden_during_playback_updates=True,single_tap_reveals_both_bars=True,rehides_after_timeout=True)
except Exception as error:
    report['error']=str(error)
    print(str(error),flush=True)
finally:
    if port:device('reverse','--remove',f'tcp:{port}')
    if origin:origin.close()
    device('shell','am','force-stop',PACKAGE)
    device('shell','pm','disable-user','--user','0',PACKAGE)
    (ROOT/'qa/android-fullscreen-chrome-11005.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
raise SystemExit(0 if report['passed'] else 1)
