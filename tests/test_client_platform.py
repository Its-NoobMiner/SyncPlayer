from websockets.asyncio.client import connect
from test_server import running,send,receive,eventually

async def test_platform_is_announced_per_peer_and_survives_room_rejoin():
    async with running() as (server,url):
        async with connect(url) as windows,connect(url) as android,connect(url) as legacy:
            await send(windows,type='join',name='Desktop',code='',create=True,capabilities=['client-windows'])
            joined=await receive(windows,'joined');code=joined['room']
            await send(android,type='join',name='Phone',code=code,create=False,capabilities=['client-android'])
            phone=await receive(android,'joined')
            await send(legacy,type='join',name='Old',code=code,create=False)
            await receive(legacy,'joined')
            await eventually(lambda:len(server.rooms[code].peers)==3)
            members={p['name']:p['client'] for p in server.rooms[code].packet()['members']}
            assert members==dict(Desktop='windows',Phone='android',Old='unknown')
            await android.close()
            async with connect(url) as reconnect:
                await send(reconnect,type='join',name='Phone',code=code,create=False,resume=phone['resume'],capabilities=['client-android'])
                await receive(reconnect,'joined')
                await eventually(lambda:any(p['name']=='Phone' and p['client']=='android' for p in server.rooms[code].packet()['members']))
