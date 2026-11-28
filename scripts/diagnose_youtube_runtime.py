"""Inspect our own WebEngine process during packaged acceptance."""
import asyncio,json,os,subprocess,socket,sys,time,urllib.request
from pathlib import Path
from websockets.asyncio.client import connect
root=Path(__file__).resolve().parents[1]
async def run():
    with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    env=dict(os.environ); env['QTWEBENGINE_REMOTE_DEBUGGING']=str(port)
    executable=Path(sys.argv[1]).resolve()
    process=subprocess.Popen([str(executable),'--verify-youtube','M7lc1UVf-VE','--report',str(root/'qa/youtube-diag.json')],env=env)
    try:
        targets=[]
        for _ in range(60):
            await asyncio.sleep(.2)
            try:
                targets=json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json',timeout=1))
                if targets: break
            except Exception: pass
        async with connect(targets[0]['webSocketDebuggerUrl']) as ws:
            await ws.send(json.dumps(dict(id=1,method='Runtime.enable')))
            contexts=[]
            while True:
                msg=json.loads(await ws.recv())
                if msg.get('method')=='Runtime.executionContextCreated': contexts.append(msg['params']['context'])
                if msg.get('id')==1: break
            await asyncio.sleep(3)
            expression="JSON.stringify({origin:location.origin,ua:navigator.userAgent,vp9:document.createElement('video').canPlayType('video/webm; codecs=\"vp9,opus\"'),h264:document.createElement('video').canPlayType('video/mp4; codecs=\"avc1.42E01E\"'),playability:window.ytInitialPlayerResponse&&window.ytInitialPlayerResponse.playabilityStatus,video:document.querySelector('video')&&{ready:document.querySelector('video').readyState,error:document.querySelector('video').error&&document.querySelector('video').error.message}})"
            for i,ctx in enumerate(contexts,10):
                if not ctx.get('auxData',{}).get('isDefault'): continue
                await ws.send(json.dumps(dict(id=i,method='Runtime.evaluate',params=dict(expression=expression,contextId=ctx['id'],returnByValue=True))))
                while True:
                    msg=json.loads(await ws.recv())
                    if msg.get('id')==i:
                        print(msg.get('result',{}).get('result',{}).get('value',msg),flush=True); break
        process.wait(timeout=50)
    finally:
        if process.poll() is None: process.terminate(); process.wait()
asyncio.run(run())
