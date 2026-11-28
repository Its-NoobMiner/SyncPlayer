import asyncio,json,time
from contextlib import asynccontextmanager
import pytest
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from syncplayer.server import SyncServer
from syncplayer.room_store import EMPTY_ROOM_TTL
from test_server import send,receive,eventually
CAPS=['persistent-rooms-v1','hybrid-media-v1','client-windows']
@asynccontextmanager
async def running(path):
    s=SyncServer(state_path=path)
    try:
        async with serve(s.handler,'127.0.0.1',0) as listener:
            yield s,f'ws://127.0.0.1:{listener.sockets[0].getsockname()[1]}'
    finally:
        if s.store:s.store.close()
async def join(ws,code='',create=False,**options):
    await send(ws,type='join',name=options.pop('name','Tester'),code=code,create=create,capabilities=CAPS,**options)
    return await receive(ws,'joined')

async def test_owner_reservation_return_permissions_and_restart(tmp_path):
    path=tmp_path/'rooms.db'
    async with running(path) as (s,url):
        host=await connect(url);guest=await connect(url)
        owner=await join(host,create=True,capacity=2)
        member=await join(guest,owner['room'])
        await host.close();room=s.rooms[owner['room']];await eventually(lambda:len(room.peers)==1)
        assert room.founder==owner['id'] and room.owner==member['id']
        async with connect(url) as extra:
            await send(extra,type='join',name='extra',code=room.code,create=False,capabilities=CAPS)
            assert (await receive(extra,'error'))['code']=='room_missing'
        async with connect(url) as returned:
            again=await join(returned,room.code,resume=owner['resume'])
            assert again['id']==owner['id'] and room.owner==owner['id']
            await send(returned,type='chat',id='a',text='original')
            original=await receive(guest,'chat')
            await send(guest,type='chat',id='b',text='answer',replyTo=original['id'])
            assert (await receive(returned,'chat'))['text']=='original'
            reply=await receive(returned,'chat');assert reply['reply']['name']=='Tester' and reply['reply']['text']=='original'
        await guest.close();await eventually(lambda:not room.peers)
        assert room.code in s.rooms
    assert owner['resume'].encode() not in path.read_bytes()
    async with running(path) as (s,url):
        assert len(s.rooms[owner['room']].history)==2
        async with connect(url) as returned:
            again=await join(returned,owner['room'],resume=owner['resume'])
            assert again['id']==owner['id'] and s.rooms[owner['room']].owner==owner['id']
        await eventually(lambda:not s.rooms[owner['room']].peers)
        s.rooms[owner['room']].empty_since=time.time()-EMPTY_ROOM_TTL-1;s.expire_rooms();assert not s.rooms

async def test_empty_room_expires_from_directory_return_card_and_database(tmp_path):
    async with running(tmp_path/'rooms.db') as (server,url):
        host=await connect(url)
        owner=await join(host,create=True,public=True)
        room=server.rooms[owner['room']]
        guest=await connect(url)
        await send(guest,type='join',name='Guest',code=room.code,capabilities=['persistent-rooms-v1','client-web'])
        pending=await receive(guest,'join_pending')
        await send(host,type='admit',requestId=pending['requestId'],accept=True)
        member=await receive(guest,'joined')
        packet=await receive(host,'state')
        while len(packet['members'])<2:packet=await receive(host,'state')
        assert next(item for item in packet['members'] if item['id']==member['id'])['client']=='web'
        await host.close();await eventually(lambda:bool(room.empty_since))
        room.empty_since=time.time()-EMPTY_ROOM_TTL+10
        server.store.save(room)
        async with connect(url) as browser:
            await send(browser,type='rooms')
            assert not (await receive(browser,'rooms'))['rooms']
            await send(browser,type='room_info',code=room.code,resume=member['resume'])
            assert not (await receive(browser,'room_info'))['available']
            await send(browser,type='room_info',code=room.code,resume=owner['resume'])
            recent=await receive(browser,'room_info')
            assert recent['available'] and recent['founder'] and 0<recent['expiresIn']<=10
            room.empty_since=time.time()-EMPTY_ROOM_TTL-1
            server.store.save(room)
            # Return-card queries also trigger expiry, without a directory query first.
            await send(browser,type='room_info',code=room.code,resume=owner['resume'])
            assert not (await receive(browser,'room_info'))['available']
            await asyncio.wait_for(guest.wait_closed(),2)
            await send(browser,type='rooms')
            assert not (await receive(browser,'rooms'))['rooms']
            assert not server.store.db.execute('SELECT code FROM rooms').fetchall()
            await send(browser,type='join',name='Returned',code=room.code,create=False,capabilities=CAPS,resume=owner['resume'])
            assert (await receive(browser,'error'))['code']=='room_missing'

def test_empty_expiry_survives_restarts_and_active_restart_starts_new_clock(tmp_path,monkeypatch):
    from syncplayer.room_store import RoomStore
    from syncplayer.server import Room
    now=[100000.0]
    monkeypatch.setattr(time,'time',lambda:now[0])
    path=tmp_path/'restart.db'
    store=RoomStore(path)
    store.save(Room('EMPTY',persistent=True,empty_since=now[0]-EMPTY_ROOM_TTL+10))
    store.save(Room('ACTIVE',persistent=True,empty_since=0))
    store.close()
    store=RoomStore(path)
    loaded=dict(store.load())
    assert loaded['ACTIVE']['emptySince']==now[0]
    assert 'EMPTY' in loaded
    store.close();now[0]+=11
    store=RoomStore(path)
    loaded=dict(store.load())
    assert 'EMPTY' not in loaded and loaded['ACTIVE']['emptySince']==100000.0
    store.close();now[0]=100000.0+EMPTY_ROOM_TTL
    store=RoomStore(path)
    assert not dict(store.load())
    assert not store.db.execute('SELECT code FROM rooms').fetchall()
    store.close()

async def test_public_approval_private_directory_and_atomic_capacity(tmp_path):
    async with running(tmp_path/'rooms.db') as (s,url):
        clients=[await connect(url) for _ in range(4)]
        try:
            owner=await join(clients[0],create=True,capacity=2,public=True)
            private=await join(clients[3],create=True)
            await send(clients[1],type='rooms');listing=await receive(clients[1],'rooms')
            assert [r['room'] for r in listing['rooms']]==[owner['room']]
            for c in clients[1:3]:
                await send(c,type='join',name='guest',code=owner['room'],create=False,capabilities=CAPS)
                await receive(c,'join_pending')
            requests=list(s.pending)
            await send(clients[0],type='admit',requestId=requests[0],accept=True)
            await receive(clients[1],'joined')
            await send(clients[0],type='admit',requestId=requests[1],accept=True)
            assert (await receive(clients[2],'error'))['code']=='room_full'
            assert len(s.rooms[owner['room']].peers)==2
            await send(clients[1],type='chat',id='forged',text='x',replyTo='another-room-id')
            assert (await receive(clients[1],'error'))['code']=='reply_missing'
        finally:
            for c in clients:await c.close()

async def test_eight_seats_saved_permissions_and_public_return_requires_approval(tmp_path):
    async with running(tmp_path/'rooms.db') as (s,url):
        clients=[await connect(url,max_queue=None,close_timeout=1) for _ in range(8)]
        try:
            owner=await join(clients[0],create=True,capacity=8,public=True)
            guests=[]
            for ws in clients[1:]:
                await send(ws,type='join',name='Guest',code=owner['room'],create=False,capabilities=CAPS)
                pending=await receive(ws,'join_pending')
                await send(clients[0],type='admit',requestId=pending['requestId'],accept=True)
                guests.append(await receive(ws,'joined'))
            room=s.rooms[owner['room']];assert len(room.peers)==8
            await clients[-1].close();await eventually(lambda:len(room.peers)==7)
            async with connect(url) as returned:
                await send(returned,type='join',name='Returning guest',code=room.code,create=False,
                           capabilities=CAPS,resume=guests[-1]['resume'])
                pending=await receive(returned,'join_pending')
                assert len(room.peers)==7
                await send(clients[0],type='admit',requestId=pending['requestId'],accept=True)
                again=await receive(returned,'joined')
                assert again['id']==guests[-1]['id'] and len(room.peers)==8
            # A client without the feature cannot bypass admission by joining by code.
            async with connect(url) as old:
                await send(old,type='join',name='Old client',code=room.code,create=False)
                assert (await receive(old,'error'))['code']=='update_required'
        finally:
            for ws in clients:await ws.close()

async def test_coordinator_shutdown_finishes_departures_before_closing_sqlite(tmp_path,monkeypatch):
    import socket
    from syncplayer import server as module
    monkeypatch.setenv('SYNCPLAYER_STATE_DIR',str(tmp_path))
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    captured=[];original=module.SyncServer
    class ObservedServer(original):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs);captured.append(self)
    monkeypatch.setattr(module,'SyncServer',ObservedServer)
    failures=[];loop=asyncio.get_running_loop();previous=loop.get_exception_handler()
    loop.set_exception_handler(lambda _,context:failures.append(context))
    task=asyncio.create_task(module.run('127.0.0.1',port,'127.0.0.1',0))
    try:
        await eventually(lambda:bool(captured))
        await asyncio.sleep(.05)
        async with connect(f'ws://127.0.0.1:{port}') as ws:
            owner=await join(ws,create=True)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
        assert not failures
        restored=original(state_path=tmp_path/'rooms.sqlite3')
        try:assert restored.rooms[owner['room']].founder==owner['id']
        finally:restored.store.close()
    finally:
        task.cancel();await asyncio.gather(task,return_exceptions=True)
        loop.set_exception_handler(previous)


async def test_public_guest_restores_with_ticket_and_full_room_reports_duplicate(tmp_path):
    async with running(tmp_path/'rooms.db') as (server,url):
        async with connect(url) as host, connect(url) as guest:
            owner=await join(host,create=True,capacity=2,public=True)
            code=owner['room']
            await send(guest,type='join',name='Guest',code=code,capabilities=CAPS,restore=True)
            pending=await receive(guest,'join_pending')
            await send(host,type='admit',requestId=pending['requestId'],accept=True)
            member=await receive(guest,'joined')
            async with connect(url) as duplicate:
                await send(duplicate,type='join',name='Guest',code=code,capabilities=CAPS,restore=True,resume=member['resume'])
                assert (await receive(duplicate,'error'))['code']=='already_present'
            await guest.close()
            await eventually(lambda:len(server.rooms[code].peers)==1)
            async with connect(url) as returning:
                await send(returning,type='room_info',code=code,resume=member['resume'])
                recent=await receive(returning,'room_info')
                assert recent['available'] and not recent['founder'] and recent['expiresIn'] is None
                again=await join(returning,code,resume=member['resume'],restore=True)
                assert again['id']==member['id']

async def test_movie_checkpoint_survives_restart_without_persisting_link(tmp_path):
    path=tmp_path/'movie.sqlite3'
    async with running(path) as (server,url):
        async with connect(url) as host:
            owner=await join(host,create=True)
            room=server.rooms[owner['room']]
            await send(host,type='movie',identity=dict(size=100,duration=900,fingerprint='a'*64),url='https://example.org/movie?private=qa')
            await eventually(lambda:room.stream is not None)
            selected=room.stream['id']
            await send(host,type='control',action='seek',id='seek',position=123)
            await eventually(lambda:room.timeline.events[-1].position==123)
        await eventually(lambda:not room.peers)
    assert b'private=qa' not in path.read_bytes()
    async with running(path) as (server,url):
        restored=server.rooms[owner['room']]
        assert restored.stream['id']==selected and restored.stream['url']==''
        restored.empty_since=time.time()-300
        server.expire_rooms()
        async with connect(url) as host:
            result=await join(host,restored.code,resume=owner['resume'],restore=True)
            assert result['id']==owner['id'] and restored.timeline.events[-1].position==123
