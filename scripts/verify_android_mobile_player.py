"""Physical touch, real decoder, two-client timeline and visual evidence."""
import asyncio,hashlib,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from http_fixture import MediaOrigin
from syncplayer.server import SyncServer
from websockets.asyncio.server import serve
adb=str(Path(os.environ['LOCALAPPDATA'])/'Android/Sdk/platform-tools/adb.exe')
serial=os.environ.get('SYNCPLAYER_ADB_SERIAL','a369af07');package='ir.sculkmc.syncplayer.qa'
def device(*args):
    p=subprocess.run([adb,'-s',serial,*args],capture_output=True,timeout=480)
    assert p.returncode==0,p.stdout.decode(errors='replace')+p.stderr.decode(errors='replace')
    return p.stdout
async def run():
    fixtures={'source':ROOT/'qa/mobile-fixture.mp4'}
    for name,size,filter in [('wide','640x268','null'),('portrait','270x480','null'),('barred','640x268','pad=640:360:0:46:black')]:
        path=ROOT/f'qa/player-{name}.mp4'
        if not path.exists():subprocess.run(['C:/FFmpeg/bin/ffmpeg.exe','-hide_banner','-loglevel','error','-f','lavfi','-i',f'testsrc2=size={size}:rate=24','-vf',filter,'-t','20','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p','-movflags','+faststart',str(path)],check=True)
        fixtures[name]=path
    bind=os.environ.get('SYNCPLAYER_QA_BIND','127.0.0.1')
    origins={key:MediaOrigin(path,bind) for key,path in fixtures.items()}
    coordinator=SyncServer();reversed_ports=[]
    rotation=device('shell','settings','get','system','user_rotation').decode().strip()
    automatic=device('shell','settings','get','system','accelerometer_rotation').decode().strip()
    try:
        async with serve(coordinator.handler,bind,0) as server:
            port=server.sockets[0].getsockname()[1];heartbeat=asyncio.create_task(coordinator.heartbeat())
            for number in ([port]+[o.server.server_port for o in origins.values()] if bind=='127.0.0.1' else []):device('reverse',f'tcp:{number}',f'tcp:{number}');reversed_ports.append(number)
            for apk,pkg in [('android/app/build/outputs/apk/debug/app-debug.apk',package),('android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk',package+'.test')]:
                installed=device('shell','pm','path',pkg).decode().strip().removeprefix('package:')
                expected=hashlib.sha256((ROOT/apk).read_bytes()).hexdigest()
                if installed and device('shell','sha256sum',installed).decode().split()[0]==expected:
                    print('Already installed; identical APK:',pkg,flush=True)
                else:print(device('install','--no-streaming','-r',str(ROOT/apk)).decode(),flush=True)
            device('shell','settings','put','system','accelerometer_rotation','0');device('shell','settings','put','system','user_rotation','0')
            device('shell','pm','enable',package)
            device('shell','am','force-stop',package);device('shell','am','start','-W','-n',package+'/ir.sculkmc.syncplayer.MainActivity')
            device('shell','run-as',package,'rm','-f','files/qa-hold-background')
            command=['shell','am','instrument','-w','-r','-e','class','ir.sculkmc.syncplayer.MobilePlayerTest#realPlayerPresentationAndGestures','-e','lobby',f'ws://{bind}:{port}']
            for key,o in origins.items():command+=['-e',key,o.url.replace('video.avi',fixtures[key].name)]
            command+=[package+'.test/androidx.test.runner.AndroidJUnitRunner']
            async def foreground():
                while True:
                    await asyncio.sleep(3)
                    check=await asyncio.to_thread(subprocess.run,[adb,'-s',serial,'shell','run-as',package,'test','-f','files/qa-hold-background'],capture_output=True,timeout=15)
                    if check.returncode!=0:await asyncio.to_thread(device,'shell','am','start','-n',package+'/ir.sculkmc.syncplayer.MainActivity')
            pump=asyncio.create_task(foreground())
            try:output=await asyncio.to_thread(device,*command)
            finally:pump.cancel();heartbeat.cancel();await asyncio.gather(pump,heartbeat,return_exceptions=True)
            (ROOT/'qa/android-mobile-player-instrumentation.txt').write_bytes(output)
            # Fetch captures even on failure so a visual regression can be diagnosed.
            names=device('shell','run-as',package,'ls','files').decode().splitlines()
            for name in names:
                if name.startswith('mobile-') and name.endswith('.png'):(ROOT/'qa'/name).write_bytes(device('exec-out','run-as',package,'cat','files/'+name))
            assert b'OK (1 test)' in output,output.decode(errors='replace')[-7000:]
            return json.loads(device('shell','run-as',package,'cat','files/qa-mobile-player.json'))
    finally:
        for number in reversed_ports:device('reverse','--remove',f'tcp:{number}')
        device('shell','settings','put','system','user_rotation',rotation);device('shell','settings','put','system','accelerometer_rotation',automatic)
        for origin in origins.values():origin.close()
        if coordinator.store:coordinator.store.close()
try:report=asyncio.run(run())
except Exception as error:report=dict(passed=False,error=str(error),microphone_opened=False)
(ROOT/'qa/android-mobile-player.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2));raise SystemExit(0 if report['passed'] else 1)
