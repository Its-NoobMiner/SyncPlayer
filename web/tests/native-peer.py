"""Exercise the installed Windows client's real connection and join helpers."""
import asyncio,json,sys
from syncplayer.connection import open_connection,join_room
from syncplayer.diagnostics import Trace
CAPABILITIES=['permissions','chat','persistent-rooms-v1','hybrid-media-v1','pause-cache-v1','chat-reply-v1','client-windows']
async def run():
    trace=Trace()
    async with open_connection('ws://127.0.0.1:18765','direct',trace,lan=True) as (ws,_,__):
        await join_room(ws,trace,'Native Windows',sys.argv[1],False,capabilities=CAPABILITIES)
        await ws.send(json.dumps(dict(v=1,type='control',id='unauthorized-native-seek',action='seek',position=20)))
        async with asyncio.timeout(10):
            while True:
                denial=json.loads(await ws.recv())
                if denial.get('type')=='error':
                    assert 'viewer' in denial.get('message',''),denial
                    break
        await ws.send(json.dumps(dict(v=1,type='chat',id='native-interop-check',text='Hello from the native connection')))
        async with asyncio.timeout(10):
            while True:
                packet=json.loads(await ws.recv())
                if packet.get('type')=='chat' and packet.get('text')=='Hello from the native connection':
                    print('PASS native Windows connection joined and exchanged chat',flush=True)
                    break
asyncio.run(run())
