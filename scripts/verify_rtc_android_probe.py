"""Owned SFU, actual Chromium publisher and native Android receiver over USB."""
import json,os,secrets,subprocess,sys,tempfile,time,socket
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ["SYNCPLAYER_RTC_QA"]="1"
from PySide6.QtWebEngineQuick import QtWebEngineQuick
QtWebEngineQuick.initialize()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from syncplayer.webrtc_voice import WebRtcVoice
from syncplayer.voice_rtc import jwt
def free():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
port,tcp,udp,turn=free(),free(),free(),free();secret=secrets.token_hex(32);key='local-qa'
folder=tempfile.TemporaryDirectory();config=Path(folder.name)/'livekit.yaml'
config.write_text(f'port: {port}\nbind_addresses: [127.0.0.1]\nrtc:\n  tcp_port: {tcp}\n  udp_port: {udp}\n  use_external_ip: false\n  advertise_internal_ip: true\n  enable_loopback_candidate: true\n  ips:\n    includes: [127.0.0.1/32]\n  stun_servers: [127.0.0.1:{turn}]\nturn:\n  enabled: true\n  udp_port: {turn}\n  tls_port: 0\n  allow_restricted_peer_cidrs: [127.0.0.0/8]\nkeys:\n  {key}: {secret}\nlogging:\n  level: warn\n')
log=(ROOT/'qa/rtc-android-server.log').open('w',encoding='utf-8')
server=subprocess.Popen([str(ROOT/'.tools/livekit/server/livekit-server.exe'),'--config',str(config),'--node-ip','127.0.0.1'],stdout=log,stderr=subprocess.STDOUT)
adb=str(Path(os.environ['LOCALAPPDATA'])/'Android/Sdk/platform-tools/adb.exe');serial=os.environ.get('SYNCPLAYER_ADB_SERIAL','a369af07')
def device(*args):return subprocess.run([adb,'-s',serial,*args],capture_output=True,timeout=90)
for p in (port,tcp):assert device('reverse',f'tcp:{p}',f'tcp:{p}').returncode==0
app=QApplication([]);voice=WebRtcVoice(ROOT);ready=False;process=None;started=time.monotonic();instrument=None
report=dict(passed=False,microphone_opened=False,external_services=False,international_outage_tested=False,ice_hosts=['127.0.0.1'],physical_device_tested=not serial.startswith('emulator-'))
def token(identity,publish):return jwt(key,secret,dict(roomJoin=True,room='probe',canPublish=publish,canSubscribe=True,canPublishData=False,canPublishSources=['microphone']),identity)
def event(value):
    global ready
    if value.get('type')=='status' and value.get('ready'):ready=True
voice.bridge.event.connect(event)
def tick():
    global process,instrument
    if not report.get('connected'):
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=.1):pass
        except OSError:return
        voice.connect(dict(url=f'ws://127.0.0.1:{port}',token=token('windows',True),ice_servers=[{'urls':f'stun:127.0.0.1:{turn}'}],ice_hosts=['127.0.0.1'],qa=True));report['connected']=True
    if ready and process is None:
        # MIUI can block ActivityScenario's background launch. Bring only our
        # QA app forward explicitly before instrumentation; later intentional
        # background playback remains untouched by the driver.
        opened=device('shell','am','start','-W','-n','ir.sculkmc.syncplayer.qa/ir.sculkmc.syncplayer.MainActivity')
        if opened.returncode:report['error']='Could not open the QA activity';app.quit();return
        voice.send(dict(type='test-tone'));instrument=(ROOT/'qa/rtc-android-instrumentation.log').open('w',encoding='utf-8')
        process=subprocess.Popen([adb,'-s',serial,'shell','am','instrument','-w','-r','-e','class','ir.sculkmc.syncplayer.RtcProbeTest','-e','url',f'ws://127.0.0.1:{port}','-e','stun',f'stun:127.0.0.1:{turn}','-e','token',token('android',False),'ir.sculkmc.syncplayer.qa.test/androidx.test.runner.AndroidJUnitRunner'],stdout=instrument,stderr=subprocess.STDOUT)
        print('Native Android receive probe started; synthetic audio only',flush=True)
    if process and process.poll() is not None:
        instrument.close();instrument=None
        output=(ROOT/'qa/rtc-android-instrumentation.log').read_text()
        if 'OK (1 test)' in output:
            result=device('shell','run-as','ir.sculkmc.syncplayer.qa','cat','files/qa-rtc-probe.json')
            report.update(json.loads(result.stdout));app.quit()
        else:report['error']=output[-5000:];app.quit()
    if time.monotonic()-started>100:report['error']='Windows/Android WebRTC probe timed out';app.quit()
timer=QTimer();timer.timeout.connect(tick);timer.start(100)
try:app.exec()
finally:
    if process and process.poll() is None:process.terminate();process.wait(10)
    if instrument:instrument.close()
    voice.close();app.processEvents();server.terminate();server.wait(10);log.close()
    for p in (port,tcp):device('reverse','--remove',f'tcp:{p}')
    (ROOT/'qa/rtc-android-probe.json').write_text(json.dumps(report,indent=2))
raise SystemExit(0 if report['passed'] else 1)
