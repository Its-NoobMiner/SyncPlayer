"""Real room authorization, two Controllers and SFU. Synthetic tracks, no mic."""
import json,os,secrets,socket,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ['SYNCPLAYER_RTC_QA']='1'
from PySide6.QtCore import QSettings,QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtQuick import QQuickView
from syncplayer.app import Controller

def free():
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));return sock.getsockname()[1]
port,tcp,udp,turn,lobby=[free() for _ in range(5)]
temporary=tempfile.TemporaryDirectory();folder=Path(temporary.name)
key='app-qa';secret=secrets.token_hex(32)
config=folder/'livekit.yaml'
config.write_text(f'port: {port}\nbind_addresses: [127.0.0.1]\nrtc:\n  tcp_port: {tcp}\n  udp_port: {udp}\n  use_external_ip: false\n  enable_loopback_candidate: true\n  ips:\n    includes: [127.0.0.1/32]\n  stun_servers: [127.0.0.1:{turn}]\nturn:\n  enabled: true\n  udp_port: {turn}\n  tls_port: 0\n  allow_restricted_peer_cidrs: [127.0.0.0/8]\nkeys:\n  {key}: {secret}\nlogging:\n  level: warn\n')
service=folder/'voice.json';service.write_text(json.dumps(dict(url=f'ws://127.0.0.1:{port}',api_url=f'http://127.0.0.1:{port}',api_key=key,api_secret=secret,turn_host='127.0.0.1',turn_port=turn,turn_secret=secret)))
os.environ['SYNCPLAYER_VOICE_CONFIG']=str(service)
log=(ROOT/'qa/rtc-app-server.log').open('w')
server=subprocess.Popen([str(ROOT/'.tools/livekit/server/livekit-server.exe'),'--config',str(config),'--node-ip','127.0.0.1'],stdout=log,stderr=subprocess.STDOUT)
app=QApplication([]);windows=[];clients=[]
for i in range(2):
    window=QQuickView();window.resize(900,700);window.setResizeMode(QQuickView.SizeRootObjectToView)
    client=Controller(window,QSettings(str(folder/f'{i}.ini'),QSettings.IniFormat))
    window.rootContext().setContextProperty('backend',client);window.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')))
    windows.append(window);clients.append(client)
report=dict(passed=False,microphone_opened=False,real_room_authorization=True)
started=time.monotonic();phase=0;at=0
def tick():
    global phase,at
    try:
        if time.monotonic()-started>60:raise AssertionError('Integrated room voice timed out at phase '+str(phase))
        if server.poll() is not None:raise AssertionError('QA SFU stopped')
        first,second=clients
        if phase==0:
            first.joinLocal(str(lobby),'Host QA',True);phase=1
        elif phase==1 and first.data['connected']:
            second.joinLocal('127.0.0.1:'+str(lobby),'Guest QA',False);phase=2
        elif phase==2 and all(c.data['voiceReady'] for c in clients):
            assert first.data['canSpeak'] and not second.data['canSpeak']
            first.voice.send(dict(type='test-tone'));phase=3
        elif phase==3 and second.voice.stats.get('received_packets',0)>10:
            volume=second.data['volume'];second.toggleDeafen();assert second.voice.deafened and second.data['volume']==volume
            second.toggleDeafen();first.setPermissions(second.data['memberId'],False,True);phase=4
        elif phase==4 and second.data['canSpeak']:
            second.voice.send(dict(type='test-tone'));phase=5
        elif phase==5 and first.voice.stats.get('received_packets',0)>10:
            first.setPermissions(second.data['memberId'],False,False);phase=6
        elif phase==6 and not second.data['canSpeak']:
            assert all(c.voice.input is None for c in clients)
            report.update(passed=True,bidirectional_rtp=True,permission_grant_and_revoke=True,deafen_movie_independent=True)
            app.quit()
    except Exception as error:report['error']=str(error);app.quit()
timer=QTimer();timer.timeout.connect(tick);timer.start(100)
try:app.exec()
finally:
    for client in reversed(clients):client.close()
    for window in windows:window.close()
    app.processEvents();server.terminate();server.wait(10);log.close()
    (ROOT/'qa/rtc-app.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
raise SystemExit(0 if report['passed'] else 1)
