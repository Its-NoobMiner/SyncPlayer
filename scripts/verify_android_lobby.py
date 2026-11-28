"""Physical Android admission recovery, three rooms and actual notification UI."""
import asyncio,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from websockets.asyncio.server import serve
from syncplayer.server import SyncServer
adb=str(Path(os.environ['LOCALAPPDATA'])/'Android/Sdk/platform-tools/adb.exe')
serial=os.environ.get('SYNCPLAYER_ADB_SERIAL','a369af07')
def device(*args):
    result=subprocess.run([adb,'-s',serial,*args],capture_output=True,timeout=150)
    assert result.returncode==0,result.stdout.decode(errors='replace')+result.stderr.decode(errors='replace')
    return result.stdout
async def run():
    report=dict(passed=False,physical_device_tested=not serial.startswith('emulator-'),microphone_opened=False)
    with tempfile.TemporaryDirectory() as temporary:
        coordinator=SyncServer()
        async def handler(ws):
            if ws.request.path=='/drop':
                await ws.recv();await ws.send(json.dumps(dict(v=1,type='join_pending',expiresIn=60)))
                await asyncio.sleep(1);ws.transport.abort()
            else:await coordinator.handler(ws)
        async with serve(handler,'127.0.0.1',0) as listener:
            port=listener.sockets[0].getsockname()[1]
            heartbeat=asyncio.create_task(coordinator.heartbeat())
            try:
                device('reverse',f'tcp:{port}',f'tcp:{port}')
                for apk in ('android/app/build/outputs/apk/debug/app-debug.apk','android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk'):
                    print(device('install','-r',str(ROOT/apk)).decode(),flush=True)
                device('shell','pm','enable','ir.sculkmc.syncplayer.qa')
                device('shell','am','start','-W','-n','ir.sculkmc.syncplayer.qa/ir.sculkmc.syncplayer.MainActivity')
                async def foreground():
                    while True:
                        await asyncio.sleep(3)
                        await asyncio.to_thread(device,'shell','am','start','-n','ir.sculkmc.syncplayer.qa/ir.sculkmc.syncplayer.MainActivity')
                pump=asyncio.create_task(foreground())
                try:
                    output=await asyncio.to_thread(device,'shell','am','instrument','-w','-r','-e','class','ir.sculkmc.syncplayer.LobbyNotificationTest','-e','lobby',f'ws://127.0.0.1:{port}','ir.sculkmc.syncplayer.qa.test/androidx.test.runner.AndroidJUnitRunner')
                finally:
                    pump.cancel();await asyncio.gather(pump,return_exceptions=True)
                (ROOT/'qa/android-lobby-instrumentation.txt').write_bytes(output)
                assert b'OK (3 tests)' in output,output.decode(errors='replace')[-6000:]
                for name in ('lobby-recovery','lobby-notices','stack-actions'):
                    data=json.loads(device('shell','run-as','ir.sculkmc.syncplayer.qa','cat',f'files/qa-{name}.json'))
                    assert data['passed'];report[name]=data
                for language in ('fa','en'):
                    (ROOT/f'qa/android-notice-{language}.png').write_bytes(device('exec-out','run-as','ir.sculkmc.syncplayer.qa','cat',f'files/qa-notice-{language}.png'))
                report['passed']=True
            finally:
                heartbeat.cancel();await asyncio.gather(heartbeat,return_exceptions=True)
                device('reverse','--remove',f'tcp:{port}')
        if coordinator.store:coordinator.store.close()
    return report
try:report=asyncio.run(run())
except Exception as e:report=dict(passed=False,error=str(e),microphone_opened=False)
(ROOT/'qa/android-lobby-notifications.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2));raise SystemExit(0 if report['passed'] else 1)
