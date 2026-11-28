"""An in-process coordinator for trusted physical or virtual LANs."""
import asyncio
import ipaddress
import socket
import threading
from .protocol import MAX_MESSAGE

def lan_url(address):
    if not isinstance(address, str) or not address or address != address.strip():
        raise ValueError("Enter a LAN address as IP:port")
    try:
        host, port = address.rsplit(":", 1)
        host = host.removeprefix("[").removesuffix("]")
        ip = ipaddress.ip_address(host)
        if ip.is_unspecified or ip.is_multicast or ip.is_link_local: raise ValueError()
        if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535: raise ValueError()
    except ValueError as exc:
        raise ValueError("Use a numeric IP and port 1–65535, e.g. 26.10.20.30:8765") from exc
    return f"ws://{'['+str(ip)+']' if ip.version == 6 else ip}:{int(port)}"

def local_addresses():
    # No Internet probe or external service: only addresses configured on this PC.
    try:
        addresses = sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
                            if not ipaddress.ip_address(a[4][0]).is_loopback})
        return addresses or ["127.0.0.1"]
    except OSError: return ["127.0.0.1"]

class LocalHost:
    def __init__(self):
        self.thread = None
        self.loop = None
        self.stop_event = None
        self.error = None
        self.port = None

    def start(self, port):
        if type(port) is not int or not 1 <= port <= 65535: raise ValueError("Invalid port")
        self.stop()
        ready = threading.Event()
        self.error = None
        def worker():
            async def run():
                from websockets.asyncio.server import serve
                from .server import SyncServer
                self.loop = asyncio.get_running_loop()
                self.stop_event = asyncio.Event()
                server = SyncServer(max_rooms=1, lan=True)
                try:
                    async with serve(server.handler, "0.0.0.0", port, max_size=MAX_MESSAGE,
                                     max_queue=16, compression=None, ping_interval=10, ping_timeout=10, close_timeout=1):
                        await server.start_voice("0.0.0.0",port)
                        self.port = port
                        heartbeat = asyncio.create_task(server.heartbeat())
                        ready.set()
                        try: await self.stop_event.wait()
                        finally:
                            if server.voice:await server.voice.close()
                            heartbeat.cancel()
                            await asyncio.gather(heartbeat, return_exceptions=True)
                except Exception as exc:
                    self.error = exc
                    ready.set()
            asyncio.run(run())
        self.thread = threading.Thread(target=worker, daemon=True, name="SyncPlayer-LAN")
        self.thread.start()
        if not ready.wait(3):
            self.stop()
            raise ValueError("Local hosting timed out")
        if self.error: raise ValueError("Port unavailable; choose another port") from self.error
        return [f"{address}:{port}" for address in local_addresses()]

    def stop(self):
        if self.loop and self.loop.is_running() and self.stop_event:
            self.loop.call_soon_threadsafe(self.stop_event.set)
        if self.thread and self.thread.is_alive(): self.thread.join(timeout=3)
        self.thread = self.loop = self.stop_event = None
