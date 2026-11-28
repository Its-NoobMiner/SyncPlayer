"""Actual mpv Windows host and Android instrumented Media3 players; synthetic media only."""
import asyncio,threading,json,os,socket,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from http_fixture import MediaOrigin
from PySide6.QtWebEngineQuick import QtWebEngineQuick
QtWebEngineQuick.initialize()
from PySide6.QtCore import QSettings,QTimer,QUrl
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication
from syncplayer.app import Controller
from syncplayer import __version__

fixture=ROOT/'qa/mobile-fixture.mp4'
if not fixture.exists():
    subprocess.run(['C:/FFmpeg/bin/ffmpeg.exe','-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x180:rate=24','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-f','lavfi','-i','sine=frequency=660:sample_rate=48000','-t','45','-map','0:v','-map','1:a','-map','2:a','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p','-b:v','700k','-c:a','aac','-movflags','+faststart',str(fixture)],check=True)
from websockets.asyncio.server import serve
from syncplayer.server import SyncServer
lobby_loop=asyncio.new_event_loop();lobby_ready=threading.Event();lobby_port=[]
async def lobby_start():
    global lobby_listener
    coordinator=SyncServer()
    lobby_listener=await serve(coordinator.handler,'0.0.0.0',0)
    lobby_port.append(lobby_listener.sockets[0].getsockname()[1]);lobby_ready.set()
def lobby_thread():
    asyncio.set_event_loop(lobby_loop);lobby_loop.run_until_complete(lobby_start());lobby_loop.run_forever()
threading.Thread(target=lobby_thread,daemon=True).start();assert lobby_ready.wait(10)
serial=os.environ.get('SYNCPLAYER_ADB_SERIAL','emulator-5554')
physical=not serial.startswith('emulator-')
qa_package='ir.sculkmc.syncplayer.qa'
chrome_only=os.environ.get('SYNCPLAYER_ANDROID_CHROME_ONLY')=='1'
trio=os.environ.get('SYNCPLAYER_THREE_CLIENT_QA')=='1'
adb=str(Path(os.environ['LOCALAPPDATA'])/'Android/Sdk/platform-tools/adb.exe')
def device(*args):return subprocess.run([adb,'-s',serial,*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
assert device('shell','pm','enable',qa_package).returncode==0
app=QApplication([]);temp=tempfile.TemporaryDirectory();origin=MediaOrigin(fixture)
w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1000,760)
c=Controller(w,QSettings(str(Path(temp.name)/'qa.ini'),QSettings.IniFormat))
w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
site_process=None;web_process=None
if trio:
    with socket.socket() as s:s.bind(('127.0.0.1',0));site_port=s.getsockname()[1]
    site_process=subprocess.Popen(['node','scripts/serve.mjs'],cwd=ROOT/'web',env={**os.environ,'PORT':str(site_port)},stdout=subprocess.DEVNULL)
c.joinLocal(str(port),'Windows QA',True)
report=dict(passed=False,physical_device_tested=physical,experimental=not physical,version=__version__)
if physical:
    report['device_model']=device('shell','getprop','ro.product.model').stdout.strip()
    for reverse_port in (port,lobby_port[0],origin.server.server_port):
        result=device('reverse',f'tcp:{reverse_port}',f'tcp:{reverse_port}');assert result.returncode==0,result.stderr
process=None;seen=set();started=time.monotonic();opened=False;log=None;last_debug=0;last_foreground=0
def tick():
    global process,opened,log,last_debug,last_foreground,web_process
    try:
        if time.monotonic()-started>220:raise TimeoutError('Android/Windows instrumented playback timed out')
        # Some OEMs block ActivityScenario background launches. Foreground only
        # this isolated QA package through the authorized shell launcher intent.
        if physical and process and time.monotonic()-last_foreground>3:
            last_foreground=time.monotonic()
            resumed=device('shell','dumpsys','activity','activities').stdout
            if any('mResumedActivity:' in line and ('launcher' in line.lower() or 'ir.sculkmc.syncplayer/.MainActivity' in line) for line in resumed.splitlines()):
                device('shell','am','start','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-f','0x10008000','-n',qa_package+'/ir.sculkmc.syncplayer.MainActivity')
        if process and time.monotonic()-last_debug>2:
            last_debug=time.monotonic()
            summary={key:c.data[key] for key in ('playing','playable','position','error')}
            summary['members']=[{key:member.get(key) for key in ('client','ready')} for member in c.data['members']]
            print('HOST',json.dumps(summary,ensure_ascii=True),flush=True)
        if c.data['connected'] and not opened:
            opened=True;c.open_path(fixture)
        if c.data['playable'] and not process:
            url=origin.url.replace('127.0.0.1','127.0.0.1' if physical else '10.0.2.2').replace('video.avi','video.mp4')
            test_class='ir.sculkmc.syncplayer.InteropTest'+('#b_windowsAndroidHybrid' if trio else '#f_playerGesturesAndChatComposer' if chrome_only else '')
            command=[adb,'-s',serial,'shell','am','instrument','-w','-r','-e','class',test_class,'-e','ws',f'ws://{"127.0.0.1" if physical else "10.0.2.2"}:{port}','-e','room',c.data['room'],'-e','source',url,'-e','lobby',f'ws://{"127.0.0.1" if physical else "10.0.2.2"}:{lobby_port[0]}']
            if trio:command+=['-e','trio','1']
            command+=[qa_package+'.test/androidx.test.runner.AndroidJUnitRunner']
            if trio:
                web_process=subprocess.Popen(['node','tests/windows-android-room.mjs',f'http://127.0.0.1:{site_port}',f'ws://127.0.0.1:{port}',c.data['room'],str(fixture)],
                    cwd=ROOT/'web',stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8')
            log=(ROOT/'qa/android-instrumentation.log').open('w',encoding='utf-8')
            process=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
            print('Windows, Android and browser join the same room' if trio else 'Instrumented Windows/Android hybrid and two Android players started',flush=True)
        if trio:
            if web_process and web_process.poll() not in (None,0):
                raise AssertionError(web_process.communicate()[0])
            for request in c.data.get('joinRequests',[]):
                if request.get('name') in ('Web QA','Android QA'):c.admitGuest(request['id'],True)
        for message in c.data['chat']:
            if message['id'] in seen:continue
            seen.add(message['id']);text=message.get('text','')
            action={'QA:play':('play',0),'QA:seek':('seek',12),'QA:pause':('pause',0),'QA:resume':('play',0)}.get(text)
            if trio and text=='QA:resume':report['windows_pause_position_s']=c.data['position']
            if action:c.control(*action);print(text,flush=True)
            if text=='QA:twoplay':c.control('seek',0);c.control('play');print(text,flush=True)
        if process and process.poll() is not None:
            if log:log.close();log=None
            result=(ROOT/'qa/android-instrumentation.log').read_text()
            assert ('OK (1 test)' if chrome_only or trio else 'OK (5 tests)') in result,result[-8000:]
            if trio:
                if web_process.poll() is None:return
                web_output=web_process.communicate()[0]
                assert web_process.returncode==0,web_output
                report['web']=json.loads(web_output.strip().splitlines()[-1])
                report['windows_web_pause_delta_ms']=round(abs(report['web']['paused']-report['windows_pause_position_s'])*1000)
                assert report['windows_web_pause_delta_ms']<400,report
            for name in (('windows',) if trio else ('chrome',) if chrome_only else ('windows','android','platform-ui','persistent','chrome')):
                output=device('shell','run-as',qa_package,'cat',f'files/qa-{name}.json')
                assert output.returncode==0,output.stderr
                report[name]=json.loads(output.stdout)
                assert report[name]['passed']
            assert c.data['mediaMode']=='local'
            assert any(m.get('client')=='windows' for m in c.data['members'])
            report['client_platform_announced']=True
            report['windows_source_stayed_local']=True;report['passed']=True
            print('PASS: Same-room Windows, Android and browser playback, seek and pause' if trio else
                  'PASS: Actual Windows/Android and Android/Android playback, tracks, and pause',flush=True)
            app.quit()
    except Exception as exc:
        report['error']=str(exc);print(str(exc),flush=True);app.quit()
timer=QTimer();timer.timeout.connect(tick);timer.start(50)
try:app.exec()
finally:
    if process and process.poll() is None:process.terminate();process.wait(10)
    for child in (web_process,site_process):
        if child and child.poll() is None:child.terminate();child.wait(10)
    if log:log.close()
    c.close();w.close();origin.close();app.shutdown()
    lobby_loop.call_soon_threadsafe(lobby_listener.close)
    if physical:
        for reverse_port in (port,lobby_port[0],origin.server.server_port):device('reverse','--remove',f'tcp:{reverse_port}')
    (ROOT/('qa/windows-android-web.json' if trio else 'qa/android-chrome.json' if chrome_only else 'qa/android-interop.json')).write_text(json.dumps(report,indent=2),encoding='utf-8')
raise SystemExit(0 if report['passed'] else 1)
