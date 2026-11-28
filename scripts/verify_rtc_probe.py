"""Two real Chromium clients and an owned local SFU. Synthetic audio only."""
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
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));return sock.getsockname()[1]
port,tcp,udp,turn=free(),free(),free(),free();secret=secrets.token_hex(32);key='local-qa'
folder=tempfile.TemporaryDirectory();config=Path(folder.name)/'livekit.yaml'
config.write_text(f'port: {port}\nbind_addresses: [127.0.0.1]\nrtc:\n  tcp_port: {tcp}\n  udp_port: {udp}\n  use_external_ip: false\n  advertise_internal_ip: true\n  enable_loopback_candidate: true\n  ips:\n    includes: [127.0.0.1/32]\n  stun_servers: [127.0.0.1:{turn}]\nturn:\n  enabled: true\n  udp_port: {turn}\n  tls_port: 0\n  allow_restricted_peer_cidrs: [127.0.0.0/8]\nkeys:\n  {key}: {secret}\nlogging:\n  level: warn\n',encoding='utf-8')
log=(ROOT/'qa/rtc-probe-server.log').open('w',encoding='utf-8')
server=subprocess.Popen([str(ROOT/'.tools/livekit/server/livekit-server.exe'),'--config',str(config),'--node-ip','127.0.0.1'],stdout=log,stderr=subprocess.STDOUT)
count=int(os.environ.get("SYNCPLAYER_RTC_CLIENTS","2"));assert 2<=count<=8
app=QApplication([]);voices=[WebRtcVoice(ROOT) for _ in range(count)];ready=set();tone=False;subscribed=False;started=time.monotonic()
report=dict(passed=False,microphone_opened=False,external_services=False,international_outage_tested=False,ice_hosts=['127.0.0.1'])
def observed(index,event):
    global subscribed
    kind=event.get('type');print(index,kind,flush=True)
    if kind=='status' and event.get('ready'):ready.add(index)
    if kind=='stats' and index==count-1 and event.get('stats',{}).get('received_packets',0)>10:subscribed=True
    if kind=='stats':report['rtp_stats']=event.get('stats')
    if kind=='error':report['error']=event.get('message')
for i,voice in enumerate(voices):voice.bridge.event.connect(lambda event,i=i:observed(i,event))
def tick():
    global tone
    if server.poll() is not None:
        report["error"]="Owned QA SFU failed to start; inspect rtc-probe-server.log";app.quit();return
    if time.monotonic()-started>45:
        report["error"]="Real WebRTC probe timed out";app.quit();return
    if not report.get('connected'):
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=.1):pass
        except OSError:return
        for i,voice in enumerate(voices):
            token=jwt(key,secret,dict(roomJoin=True,room='probe',canPublish=True,canSubscribe=True,canPublishData=False,canPublishSources=['microphone']),str(i))
            voice.connect(dict(url=f'ws://127.0.0.1:{port}',token=token,ice_servers=[{'urls':f'stun:127.0.0.1:{turn}'}],ice_hosts=['127.0.0.1'],qa=True))
        report['connected']=True
    if len(ready)==count and not tone:tone=True;voices[0].send(dict(type='test-tone'))
    if subscribed:
        report['passed']=True;report['real_sfu_clients']=count;app.quit()
    if time.monotonic()-started>45:report['error']='Real WebRTC probe timed out';app.quit()
timer=QTimer();timer.timeout.connect(tick);timer.start(100)
try:app.exec()
finally:
    for voice in voices:voice.close()
    report['blocked_http_requests']=sum(voice.requests.blocked for voice in voices)
    app.processEvents();server.terminate();server.wait(10);log.close()
    (ROOT/('qa/rtc-probe-8.json' if count==8 else 'qa/rtc-probe.json')).write_text(json.dumps(report,indent=2))
raise SystemExit(0 if report['passed'] else 1)
