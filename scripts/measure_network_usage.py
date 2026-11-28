"""Measure application payload on loopback; excludes transport/TLS/VPN overhead."""
import asyncio
import contextlib
import json
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from syncplayer.server import SyncServer

async def measure(count, seconds=8):
    server = SyncServer()
    clients = []
    counters = [dict(sent=0, received=0) for _ in range(count)]
    tasks = []
    enabled = False
    async with serve(server.handler, '127.0.0.1', 0, compression=None) as listener:
        url = f'ws://127.0.0.1:{listener.sockets[0].getsockname()[1]}'
        code = ''
        for index in range(count):
            ws = await connect(url, compression=None, proxy=None)
            clients.append(ws)
            await ws.send(json.dumps(dict(v=1, type='join', name=f'کاربر {index+1}', code=code, create=index==0)))
            while True:
                message = json.loads(await ws.recv())
                if message['type'] == 'state':
                    code = message['room']; break
        async def receive(index, ws):
            async for raw in ws:
                if enabled: counters[index]['received'] += len(raw.encode('utf-8'))
        async def send(index, ws):
            tick=0
            while True:
                packets=[dict(v=1, type='status', ready=False, rtt=.05)]
                if tick%2==0: packets.append(dict(v=1, type='ping', t0=time.monotonic()))
                for packet in packets:
                    raw=json.dumps(packet)
                    if enabled: counters[index]['sent'] += len(raw.encode('utf-8'))
                    await ws.send(raw)
                tick+=1
                await asyncio.sleep(1)
        tasks.append(asyncio.create_task(server.heartbeat()))
        for i,ws in enumerate(clients):
            tasks.extend([asyncio.create_task(receive(i,ws)),asyncio.create_task(send(i,ws))])
        await asyncio.sleep(1.2)
        enabled = True
        begin=time.monotonic()
        await asyncio.sleep(seconds)
        elapsed=time.monotonic()-begin
        enabled=False
        result=dict(members=count,seconds=round(elapsed,3),scope='Per-client JSON payload; idle room, microphone off, no chat; excludes WebSocket/TCP/TLS/IP/UDP keepalive/VPN',
                    clients=[dict(upload_bytes_per_second=round(c['sent']/elapsed,2),download_bytes_per_second=round(c['received']/elapsed,2),
                                  total_decimal_MB_per_hour=round(sum(c.values())/elapsed*3600/1e6,3)) for c in counters])
        for task in tasks: task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        for ws in clients: await ws.close()
        return result

async def main():
    results=[]
    for count in (2,8): results.append(await measure(count))
    target=Path(__file__).resolve().parents[1]/'qa/network-usage-1.3.json'
    target.write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(json.dumps(results,indent=2))
asyncio.run(main())
