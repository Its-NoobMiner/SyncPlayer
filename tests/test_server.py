import asyncio
import json
import time
from contextlib import asynccontextmanager
import pytest
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from syncplayer.server import SyncServer

MEDIA = dict(sha256="a"*64, size=12345, duration=120)
YOUTUBE = dict(source="youtube", videoId="M7lc1UVf-VE", duration=120)

async def processed(ws):
    """A pong is a barrier for commands on this connection, independent of load."""
    await send(ws,type='ping',t0=0)
    await receive(ws,'pong')

@asynccontextmanager
async def running():
    coordinator = SyncServer()
    await coordinator.start_voice("127.0.0.1",0)
    async with serve(coordinator.handler, "127.0.0.1", 0, max_size=8192) as server:
        url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        try: yield coordinator, url
        finally:
            if coordinator.voice:await coordinator.voice.close()

async def send(ws, **kwargs):
    await ws.send(json.dumps(dict(v=1, **kwargs)))

async def receive(ws, kind):
    async def collect():
        while True:
            msg = json.loads(await ws.recv())
            if msg["type"] == kind: return msg
    return await asyncio.wait_for(collect(), 3)

async def join(ws, code="", create=False):
    await send(ws, type="join", name="دوست", code=code, create=create)
    return await receive(ws, "joined")

async def ready(ws):
    await send(ws, type="media", media=MEDIA)
    await send(ws, type="status", ready=True, rtt=.03)

async def eventually(predicate):
    async with asyncio.timeout(3):
        while not predicate():await asyncio.sleep(.01)

@pytest.mark.parametrize("count", [2, 8])
async def test_room_controls_from_every_peer_and_dedup(count):
    async with running() as (server, url):
        clients = []
        try:
            first = await connect(url, max_queue=None)
            clients.append(first)
            code = (await join(first, create=True))["room"]
            for i in range(count-1):
                ws = await connect(url, max_queue=None)
                clients.append(ws)
                member = await join(ws, code)
                await send(first, type="permissions", member=member["id"], control=True, speak=True)
            for ws in clients: await ready(ws)
            await asyncio.sleep(.1)
            room = server.rooms[code]
            assert room.playable
            initial_revision = room.timeline.revision
            for i, ws in enumerate(clients):
                await asyncio.sleep(i % 3 * .01)  # jittered arrivals
                await send(ws, type="control", id=str(i), action="seek", position=10+i)
                await send(ws, type="control", id=str(i), action="seek", position=99)
            await asyncio.sleep(.15)
            assert room.timeline.events[-1].position == 10+count-1
            assert len({s.revision for s in room.timeline.events}) == len(room.timeline.events)
            revision = room.timeline.revision
            assert revision == initial_revision + count
            assert room.timeline.events[-1].at > time.monotonic()
            await send(clients[-1], type="control", id="play", action="play", position=0)
            await asyncio.sleep(.05)
            assert room.timeline.events[-1].playing
            await clients[-1].close()
            await asyncio.sleep(.05)
            assert not room.timeline.events[-1].playing
            assert len(room.peers) == count-1
        finally:
            for ws in clients: await ws.close()
        await asyncio.sleep(.05)
        assert not server.rooms

async def test_mismatch_unready_late_join_and_room_isolation():
    async with running() as (server, url):
        async with connect(url) as a, connect(url) as b, connect(url) as other:
            code = (await join(a, create=True))["room"]
            othercode = (await join(other, create=True))["room"]
            await ready(a)
            await asyncio.sleep(.05)
            await send(a, type="control", id="p", action="play", position=0)
            await asyncio.sleep(.6)
            await join(b, code)
            room = server.rooms[code]
            assert not room.timeline.events[-1].playing
            assert not room.playable
            assert not server.rooms[othercode].peers[next(iter(server.rooms[othercode].peers))].media
            await send(b, type="media", media={**MEDIA, "sha256": "b"*64,'size':MEDIA['size']+1,'duration':125})
            await send(b, type="status", ready=True, rtt=.1)
            await asyncio.sleep(.05)
            assert not room.playable
            await ready(b)
            await asyncio.sleep(.05)
            assert room.playable
            await send(a, type="control", id="again", action="play", position=0)
            await send(b, type="status", ready=False, rtt=.1)
            await asyncio.sleep(.05)
            assert not room.timeline.events[-1].playing
            await send(b, type="status", ready=True, rtt=.1)
            await asyncio.sleep(.05)
            assert room.playable and not room.timeline.events[-1].playing

async def test_binary_and_extra_media_data_are_rejected():
    async with running() as (server, url):
        async with connect(url) as ws:
            await join(ws, create=True)
            await ws.send(b"video bytes")
            assert (await receive(ws, "error"))["type"] == "error"
            await send(ws, type="media", media={**MEDIA, "content": "not allowed"})
            assert (await receive(ws, "error"))["type"] == "error"
            await ws.send("{")
            assert (await receive(ws, "error"))["type"] == "error"
            await send(ws, type="ping", t0=10)
            assert (await receive(ws, "pong"))["t0"] == 10

async def test_ninth_member_is_rejected_and_invalid_room():
    async with running() as (server, url):
        clients = []
        try:
            for i in range(9):
                ws = await connect(url)
                clients.append(ws)
                if i == 0: code = (await join(ws, create=True))["room"]
                elif i < 8: await join(ws, code)
                else:
                    await send(ws, type="join", name="ninth", code=code, create=False)
                    assert "8" in (await receive(ws, "error"))["message"]
            assert len(server.rooms[code].peers) == 8
        finally:
            for ws in clients: await ws.close()

async def test_heartbeat_freezes_stale_ready_peer():
    async with running() as (server, url):
        async with connect(url) as ws:
            code = (await join(ws, create=True))["room"]
            await ready(ws)
            await asyncio.sleep(.05)
            room = server.rooms[code]
            peer = next(iter(room.peers.values()))
            peer.last_status = time.monotonic()-25
            task = asyncio.create_task(server.heartbeat())
            await asyncio.sleep(1.1)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            assert not peer.ready and not room.timeline.events[-1].playing

async def test_youtube_id_is_shared_for_official_embed_and_syncs_without_payload():
    async with running() as (server, url):
        async with connect(url) as a, connect(url) as b:
            code = (await join(a, create=True))["room"]
            await join(b, code)
            await send(b, type="youtube", videoId=YOUTUBE["videoId"])
            assert "control" in (await receive(b,"error"))["message"]
            await send(a, type="youtube", videoId=YOUTUBE["videoId"])
            await asyncio.sleep(.04)
            assert server.rooms[code].packet()["youtubeId"] == YOUTUBE["videoId"]
            for ws in (a,b):
                await send(ws, type="media", media=YOUTUBE)
                await send(ws, type="status", ready=True, rtt=.03)
            await asyncio.sleep(.08)
            room = server.rooms[code]
            assert room.playable and room.media == {**YOUTUBE, "duration": 120.0}
            packet = room.packet()
            assert packet["media"] == room.media
            assert "url" not in packet["media"] and "content" not in packet["media"]
            await send(a,type="youtube",videoId="")
            await asyncio.sleep(.04)
            assert not room.playable and room.media is None and not room.youtube_id

@pytest.mark.parametrize("count", [2,8])
async def test_youtube_selection_and_late_join_for_full_room(count):
    async with running() as (server,url):
        clients=[]
        try:
            host=await connect(url,max_queue=None); clients.append(host)
            code=(await join(host,create=True))["room"]
            await send(host,type="youtube",videoId=YOUTUBE["videoId"])
            for _ in range(count-1):
                guest=await connect(url,max_queue=None); clients.append(guest)
                await join(guest,code)
                state=await receive(guest,"state")
                assert state["youtubeId"] == YOUTUBE["videoId"]
            for ws in clients:
                await send(ws,type="media",media=YOUTUBE)
                await send(ws,type="status",ready=True,rtt=.03)
            await eventually(lambda:server.rooms[code].playable)
            assert server.rooms[code].playable
        finally:
            for ws in clients: await ws.close()


async def test_costly_request_burst_leaves_normal_room_controls_responsive():
    async with running() as (server, url):
        async with connect(url) as ws:
            code = (await join(ws, create=True))["room"]
            await ready(ws)
            await eventually(lambda: server.rooms[code].playable)
            for _ in range(22):
                await send(ws, type="voice_refresh")
            error = await receive(ws, "error")
            assert error["code"] == "action_cooldown"
            await send(ws, type="control", id="after-burst", action="seek", position=15)
            await processed(ws)
            assert server.rooms[code].timeline.events[-1].position == 15
