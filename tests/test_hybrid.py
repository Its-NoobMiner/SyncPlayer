import asyncio
import pytest
from websockets.asyncio.client import connect
from test_server import running,send,receive
from syncplayer.protocol import media_matches

async def modern(ws,code='',create=False):
    await send(ws,type='join',name='عضو',code=code,create=create,capabilities=['hybrid-media-v1','pause-cache-v1'])
    return await receive(ws,'joined')

async def until(condition):
    for _ in range(300):
        if condition():return
        await asyncio.sleep(.01)
    assert condition()

@pytest.mark.parametrize('count',[2,8])
async def test_hybrid_selection_permissions_identity_stale_ack_and_legacy_rejection(count):
    async with running() as (server,url):
        clients=[]
        try:
            for i in range(count):
                ws=await connect(url,max_queue=None); clients.append(ws)
                joined=await modern(ws,'' if i==0 else code,i==0)
                if i==0:code=joined['room']
            identity=dict(size=1234567,duration=120.,fingerprint='a'*64)
            await send(clients[0],type='movie',identity=identity,url='')
            room=server.rooms[code]
            await until(lambda:room.stream is not None); identifier=room.stream['id']
            media=dict(source='http',streamId=identifier,**identity)
            # Source location/URL never enter per-client identity messages.
            for ws in clients:
                await send(ws,type='media',media=media)
                await send(ws,type='status',ready=True,rtt=.01,streamId=identifier,prepare=room.prepare)
            for _ in range(200):
                if room.playable:break
                await asyncio.sleep(.01)
            assert room.playable
            await send(clients[-1],type='movie',identity=identity,url='')
            assert 'control' in (await receive(clients[-1],'error'))['message']
            await send(clients[-1],type='media',media={**media,'fingerprint':'b'*64,'size':identity['size']+1,'duration':125.})
            await until(lambda:not room.playable)
            await send(clients[-1],type='media',media=media)
            await send(clients[-1],type='status',ready=True,rtt=.01,streamId=identifier,prepare=room.prepare)
            await until(lambda:room.playable)
            await send(clients[0],type='control',id='seek',action='seek',position=45)
            await until(lambda:room.prepare>0); prepare=room.prepare
            await send(clients[-1],type='status',ready=True,rtt=.01,streamId=identifier,prepare=prepare-1)
            await asyncio.sleep(.03); assert not room.playable
            await send(clients[0],type='control',id='pause',action='pause',position=0)
            for ws in clients:await send(ws,type='status',ready=True,rtt=.01,streamId=identifier,prepare=prepare)
            for _ in range(200):
                if room.playable:break
                await asyncio.sleep(.01)
            assert room.playable and room.manual_pause and not room.timeline.events[-1].playing
            legacy=await connect(url,max_queue=None); clients.append(legacy)
            await send(legacy,type='join',name='قدیمی',code=code,create=False)
            assert '1.7' in (await receive(legacy,'error'))['message']
        finally:
            for ws in clients:await ws.close()

def test_only_equal_duration_allows_different_encodings():
    a=dict(source='http',streamId='a'*32,size=100,duration=50.,fingerprint='b'*64)
    assert media_matches(a,a)
    assert media_matches(a,{**a,'fingerprint':'c'*64,'size':101,'duration':50.99})
    assert not media_matches(a,{**a,'fingerprint':'c'*64,'duration':80.0})
    assert not media_matches(a,{**a,'size':101,'duration':51.0})
