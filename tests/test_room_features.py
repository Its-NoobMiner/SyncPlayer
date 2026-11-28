import asyncio
import json
import pytest
from websockets.asyncio.client import connect
from syncplayer.lan import LocalHost, lan_url
from syncplayer.connection import validate_url
from test_server import running, send, receive, join, ready

async def settle(): await asyncio.sleep(.04)

async def test_permissions_are_enforced_by_server_and_reconnect_keeps_them():
    async with running() as (server, url):
        async with connect(url) as owner, connect(url) as guest:
            first = await join(owner, create=True)
            member = await join(guest, first["room"])
            await ready(owner); await ready(guest); await settle()
            room = server.rooms[first["room"]]
            revision = room.timeline.revision
            await send(guest, type="control", id="forbidden", action="seek", position=40)
            assert "viewer" in (await receive(guest, "error"))["message"]
            assert room.timeline.revision == revision
            await send(guest, type="permissions", member=first["id"], control=False, speak=False)
            assert "host" in (await receive(guest, "error"))["message"]
            await send(owner, type="permissions", member=member["id"], control=True, speak=False)
            await settle()
            await send(guest, type="control", id="allowed", action="seek", position=40)
            await settle()
            assert room.timeline.events[-1].position == 40
            await guest.close(); await settle()
            async with connect(url) as resumed:
                await send(resumed, type="join", name="بازگشت", code=first["room"], create=False, resume=member["resume"])
                response = await receive(resumed, "joined")
                assert response["id"] == member["id"]
                state = await receive(resumed, "state")
                own = next(p for p in state["members"] if p["id"] == member["id"])
                assert own["canControl"] and not own["canSpeak"]
            async with connect(url) as new_identity:
                identity = await join(new_identity, first["room"])
                assert not room.peers[identity["id"]].can_control
                assert not room.peers[identity["id"]].can_speak

async def test_admin_transfers_and_rooms_have_separate_roles():
    async with running() as (server, url):
        async with connect(url) as owner, connect(url) as guest, connect(url) as other:
            first = await join(owner, create=True)
            member = await join(guest, first["room"])
            separate = await join(other, create=True)
            await send(other, type="permissions", member=member["id"], control=True, speak=True)
            assert (await receive(other, "error"))["type"] == "error"
            await send(owner, type="permissions", member=member["id"], control=False, speak=False)
            await settle(); await owner.close(); await settle()
            room = server.rooms[first["room"]]
            assert room.owner == member["id"]
            assert room.peers[member["id"]].can_control and room.peers[member["id"]].can_speak
            assert server.rooms[separate["room"]].owner == separate["id"]

async def test_chat_everyone_history_duplicates_limits_and_no_cross_room():
    async with running() as (server, url):
        async with connect(url) as a, connect(url) as b, connect(url) as other:
            code = (await join(a, create=True))["room"]
            await join(b, code)
            other_code = (await join(other, create=True))["room"]
            content = "سلام دوست من <b>متن ساده</b>"
            await send(b, type="chat", id="hello", text=content)
            assert (await receive(a, "chat"))["text"] == content
            await send(b, type="chat", id="hello", text=content)
            await settle()
            assert len(server.rooms[code].history) == 1
            assert not server.rooms[other_code].history
            async with connect(url) as late:
                await join(late, code)
                assert (await receive(late, "chat_history"))["messages"][0]["text"] == content
            for index in range(8): await send(b, type="chat", id=f"spam{index}", text="پیام")
            assert (await receive(b, "error"))["code"] == "action_cooldown"
            await send(b, type="chat", id="long", text="x"*501)
            assert (await receive(b, "error"))["type"] == "error"

async def test_long_chat_history_is_chunked_under_websocket_size_limit():
    async with running() as (server, url):
        async with connect(url, max_size=8192) as owner:
            first = await join(owner, create=True)
            room = server.rooms[first["room"]]
            for index in range(100):
                room.history.append(dict(type="chat",id=str(index),member=first["id"],name="نام فارسی",text="ف"*500))
            async with connect(url, max_size=8192) as late:
                await join(late, first["room"])
                messages = []
                while len(messages) < 100:
                    chunk = await receive(late,"chat_history")
                    messages.extend(chunk["messages"])
                assert len(messages) == 100 and messages[-1]["id"] == "99"

async def test_webrtc_eight_members_moderation_and_isolation():
    from syncplayer.voice_rtc import VoiceService,CAPABILITY
    from unittest.mock import AsyncMock
    import base64
    async with running() as (server,url):
        server.voice=VoiceService(dict(url='wss://voice.owned.test',api_key='qa',api_secret='s'*32,turn_host='turn.owned.test',turn_secret='t'*32))
        server.voice.rpc=AsyncMock(return_value={});server.capabilities.append(CAPABILITY)
        sockets=[await connect(url,max_queue=None) for _ in range(8)]
        async def rtc_join(ws,code='',create=False):
            await send(ws,type='join',name='RTC viewer',code=code,create=create,capabilities=[CAPABILITY])
            member=await receive(ws,'joined');config=await receive(ws,'voice_config')
            claims=json.loads(base64.urlsafe_b64decode(config['token'].split('.')[1]+'=='))
            assert claims['sub']==member['id'] and config['transport']=='livekit'
            assert 'key' not in config and 'port' not in config
            return member,config,claims
        try:
            owner,first,claims=await rtc_join(sockets[0],create=True)
            assert claims['video']['canPublish']
            guests=[await rtc_join(ws,owner['room']) for ws in sockets[1:]]
            assert all(not claims['video']['canPublish'] for _,_,claims in guests)
            assert all(config['room']==first['room'] for _,config,_ in guests)
            async with connect(url) as outsider:
                _,other,_=await rtc_join(outsider,create=True)
                assert other['room']!=first['room']
            member=guests[0][0]
            await send(sockets[0],type='permissions',member=member['id'],control=False,speak=True);await settle()
            await send(sockets[1],type='voice',active=True);await settle()
            assert server.rooms[owner['room']].peers[member['id']].voice_active
            await send(sockets[0],type='permissions',member=member['id'],control=False,speak=False);await settle()
            assert not server.rooms[owner['room']].peers[member['id']].voice_active
            assert any(call.kwargs.get('identity')==member['id'] and call.kwargs.get('permission',{}).get('canPublish') is False for call in server.voice.rpc.call_args_list)
            await send(sockets[1],type='voice',active=True)
            assert 'disabled' in (await receive(sockets[1],'error'))['message']
            await send(sockets[1],type='voice_refresh');refreshed=await receive(sockets[1],'voice_config')
            assert not json.loads(base64.urlsafe_b64decode(refreshed['token'].split('.')[1]+'=='))['video']['canPublish']
        finally:
            for ws in sockets:await ws.close()


@pytest.mark.parametrize("address", ["192.168.1.5:8765", "26.1.2.3:1234", "100.64.0.2:9000", "127.0.0.1:8765", "[::1]:8765"])
def test_numeric_virtual_lan_addresses(address):
    url = lan_url(address)
    assert validate_url(url, lan=True) == url
    if "127.0.0.1" not in url and "::1" not in url:
        with pytest.raises(ValueError): validate_url(url)

@pytest.mark.parametrize("address", ["host:8765", "192.168.1.1:0", "0.0.0.0:8765", "1.2.3.4:65536", " 1.2.3.4:8765", "1.2.3.4:8765/path", "1.2.3.4:۸۷۶۵", "224.0.0.1:8765"])
def test_invalid_lan_addresses(address):
    with pytest.raises(ValueError): lan_url(address)

async def test_embedded_host_numeric_join_no_room_code_and_shutdown():
    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1",0)); port = probe.getsockname()[1]
    host = LocalHost()
    try:
        addresses = await asyncio.to_thread(host.start, port)
        assert addresses and host.thread.is_alive()
        with pytest.raises(ValueError):
            await asyncio.to_thread(LocalHost().start, port)
        async with connect(lan_url(f"127.0.0.1:{port}"), proxy=None) as owner, connect(lan_url(f"127.0.0.1:{port}"), proxy=None) as guest:
            first = await join(owner, create=True)
            second = await join(guest, code="")
            assert second["room"] == first["room"]
            await send(guest, type="chat", id="local", text="محلی")
            assert (await receive(owner, "chat"))["text"] == "محلی"
    finally: await asyncio.to_thread(host.stop)
    with pytest.raises(OSError):
        await asyncio.wait_for(connect(lan_url(f"127.0.0.1:{port}"), proxy=None), 1)
