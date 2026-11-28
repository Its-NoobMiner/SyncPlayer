import asyncio
from websockets.asyncio.client import connect
from test_server import running, join, ready, send, MEDIA,processed

async def test_all_members_can_switch_to_a_new_local_movie():
    async with running() as (server, url):
        async with connect(url) as a, connect(url) as b:
            code = (await join(a, create=True))["room"]
            await join(b,code)
            await ready(a); await ready(b)
            await processed(a);await processed(b)
            room = server.rooms[code]
            new = {**MEDIA, "sha256": "c"*64, "size": 9999, "duration": 240}
            await send(a,type="media",media=new)
            await send(a,type="status",ready=True,rtt=.01)
            await processed(a)
            assert not room.playable
            await send(b,type="media",media=new)
            await send(b,type="status",ready=True,rtt=.01)
            await processed(b)
            assert room.playable and room.media["sha256"] == "c"*64
            assert room.timeline.events[-1].position == 0
