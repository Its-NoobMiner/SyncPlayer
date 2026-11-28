import asyncio
from pathlib import Path
import pytest
from websockets.asyncio.client import connect
from syncplayer.protocol import stream_url, media_info, media_matches, ProtocolError
from syncplayer.http_stream import probe
from scripts.http_fixture import MediaOrigin
from test_server import processed, running,send,receive,join

def test_signed_url_preserved_and_schemes_rejected():
    url='https://media.example/movie.mkv?expire=123&hash=a%2Bb%3D&x=1'
    assert stream_url(url)==url
    for bad in ('file:///movie.mkv','ftp://host/v.mkv','http://user:pass@host/v','http://host/v#f','http://host/a\nb',url+'\\x'):
        with pytest.raises(ProtocolError): stream_url(bad)

def test_probe_reads_range_only_and_reports_http_failures(tmp_path):
    file=tmp_path/'media.avi'; file.write_bytes(b'x'*100000)
    origin=MediaOrigin(file)
    try:
        assert probe(origin.url)==dict(size=100000)
        # The receiver can return before the fixture thread updates its byte
        # counter immediately after socket.write(). Wait for that observation.
        import time
        deadline=time.monotonic()+1
        while origin.bytes<1 and time.monotonic()<deadline:time.sleep(.001)
        assert origin.bytes==1
        for path in ('403','404','html','no-range'):
            result=probe(origin.url.replace('/video.avi',f'/{path}'))
            assert result.get('error') and origin.url not in result['error']
    finally: origin.close()

def test_http_identity_checks_size_duration_and_source():
    media=dict(source='http',streamId='a'*32,size=100,duration=60.)
    assert media_info(media)==media and media_matches(media,media)
    assert media_matches(media,{**media,'size':101})
    assert not media_matches(media,{**media,'size':101,'duration':61.})
    assert not media_matches(media,{**media,'streamId':'b'*32})
    with pytest.raises(ProtocolError): media_info({**media,'url':'https://secret.test/?token=x'})

@pytest.mark.parametrize('count',[2,8])
async def test_stream_prepare_stale_ack_hold_resume_and_pause(count):
    async with running() as (server,url):
        clients=[]
        try:
            host=await connect(url,max_queue=None); clients.append(host)
            code=(await join(host,create=True))['room']
            link='http://media.example/video.mkv?signature=fixture-only'
            await send(host,type='stream',url=link)
            await asyncio.sleep(.03)
            for _ in range(count-1):
                guest=await connect(url,max_queue=None); clients.append(guest)
                await join(guest,code)
                assert (await receive(guest,'state'))['stream']['url']==link
            room=server.rooms[code]; identifier=room.stream['id']
            media=dict(source='http',streamId=identifier,size=100000,duration=120.)
            for ws in clients:
                await send(ws,type='media',media=media)
                await send(ws,type='status',ready=True,rtt=.01,streamId=identifier,prepare=room.prepare)
            for _ in range(200):
                if room.playable:break
                await asyncio.sleep(.01)
            assert room.playable
            await send(clients[-1],type='stream',url=link)
            assert 'control' in (await receive(clients[-1],'error'))['message']
            await send(host,type='control',id='play',action='play',position=0)
            await asyncio.sleep(.6); assert room.timeline.state_at(__import__('time').monotonic()).playing
            old_prepare=room.prepare
            await send(clients[-1],type='status',ready=False,rtt=.01,streamId=identifier,prepare=old_prepare)
            await asyncio.sleep(.03)
            assert room.holding and room.resume_pending and not room.playable
            await send(clients[-1],type='status',ready=True,rtt=.01,streamId=identifier,prepare=old_prepare)
            await asyncio.sleep(.03); assert not room.playable
            for ws in clients:
                await send(ws,type='status',ready=True,rtt=.01,streamId=identifier,prepare=room.prepare)
            for ws in clients:await processed(ws)
            assert room.playable and room.timeline.events[-1].playing and not room.resume_pending
            await send(host,type='control',id='seek',action='seek',position=50)
            await processed(host); assert room.holding and room.resume_pending
            await send(host,type='control',id='pause',action='pause',position=0)
            await processed(host)
            for ws in clients:
                await send(ws,type='status',ready=True,rtt=.01,streamId=identifier,prepare=room.prepare)
            for ws in clients:await processed(ws)
            assert room.playable and not room.resume_pending and not room.timeline.events[-1].playing
            assert room.timeline.events[-1].position==50
            await send(host,type='stream',url=link+'&new=1')
            await asyncio.sleep(.03); assert room.stream['id']!=identifier
            await send(host,type='status',ready=True,rtt=.01,streamId=identifier,prepare=room.prepare)
            await asyncio.sleep(.03); assert not room.playable
        finally:
            for ws in clients: await ws.close()
