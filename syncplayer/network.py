"""WebSocket worker. All UI communication goes through queued Qt signals."""
import asyncio
import json
import threading
import time
from PySide6.QtCore import QObject, Signal, Slot
from .connection import validate_url, open_connection, join_room, decode_packet, RoomRejected
from .diagnostics import Trace

class Network(QObject):
    received = Signal(object)
    lobby = Signal(object)
    status = Signal(str)
    disconnected = Signal()
    _event = Signal(int, str, object)

    def __init__(self):
        super().__init__()
        self.loop = None
        self.queue = None
        self.thread = None
        self.stopping = threading.Event()
        self.session = 0
        self.task = None
        self._event.connect(self._deliver)

    @Slot(int, str, object)
    def _deliver(self, session, kind, payload):
        if session != self.session: return
        if kind == "packet": self.received.emit(payload)
        elif kind == "status": self.status.emit(payload)
        elif kind == "disconnect": self.disconnected.emit()
        elif kind == "voice_status": self.received.emit(dict(type="voice_status", **payload))

    def start(self, url, name, code, create, proxy_mode="direct", lan=False,options=None):
        self.options=options or {}
        self.stop()
        self.stopping = threading.Event()
        self.session += 1
        session = self.session
        self.thread = threading.Thread(target=self._run, args=(url, name, code, create, session, self.stopping, proxy_mode, lan), daemon=True)
        self.thread.start()

    def query(self,url,packet,proxy_mode="direct"):
        def work():
            async def request():
                trace=Trace();trace.redactor.remember(packet.get('resume',''))
                try:
                    async with open_connection(url,proxy_mode,trace) as (ws,_,_):
                        await ws.send(json.dumps({'v':1,**packet}))
                        response=decode_packet(await asyncio.wait_for(ws.recv(),8),trace)
                        response['_server']=url;self.lobby.emit(response)
                except Exception:self.lobby.emit(dict(type='lobby_unavailable',_server=url))
            asyncio.run(request())
        threading.Thread(target=work,daemon=True,name='SyncPlayer-Lobby').start()

    def stop(self):
        self.session += 1
        self.stopping.set()
        if self.loop and self.loop.is_running() and self.task:
            try: self.loop.call_soon_threadsafe(self.task.cancel)
            except RuntimeError: pass
        if self.thread and self.thread.is_alive(): self.thread.join(timeout=2)

    def send(self, message):
        if self.loop and self.loop.is_running() and self.queue and not self.stopping.is_set():
            queue = self.queue
            def enqueue():
                if not queue.full(): queue.put_nowait({"v": 1, **message})
            try: self.loop.call_soon_threadsafe(enqueue)
            except RuntimeError: pass

    def _run(self, url, name, code, create, session, stopping, proxy_mode, lan=False):
        try: asyncio.run(self._session(url, name, code, create, session, stopping, proxy_mode, lan))
        except asyncio.CancelledError: pass
        except Exception:
            # Even inability to create the log file must reach the windowed UI.
            self._event.emit(session, "packet", dict(type="connection_error", message="Internal error; check log folder write permissions"))

    async def _session(self, url, name, code, create, session, stopping, proxy_mode="direct", lan=False):
        loop = asyncio.get_running_loop()
        queue = asyncio.Queue(maxsize=256)
        if session != self.session or stopping.is_set(): return
        self.loop, self.queue, self.task = loop, queue, asyncio.current_task()
        def event(kind, payload=None): self._event.emit(session, kind, payload)
        joined = False
        delay = 1
        resume = self.options.get("resume","")
        while not stopping.is_set() and session == self.session:
            trace = Trace(callback=lambda status: event("status", status))
            trace.redactor.remember(name, code)
            try:
                event("status", "Connecting…" if not joined else "Reconnecting…")
                async with open_connection(url, proxy_mode, trace, lan=lan) as (ws, _, _):
                    # Discard commands issued on the previous connection.
                    while not queue.empty(): queue.get_nowait()
                    from .protocol import CAPABILITIES
                    response = await join_room(ws, trace, name, code, create and not joined, resume=resume,capabilities=CAPABILITIES+['client-windows'],options={**self.options,**({"restore":True} if joined else {})},on_event=lambda packet:event('packet',packet))
                    resume = response.get("resume", "")
                    code, joined, delay = response["room"], True, 1
                    event("status", "Connected")
                    event("packet", response)
                    from urllib.parse import urlsplit
                    await self._active(ws, queue, trace, event, voice_host=urlsplit(url).hostname)
            except Exception as exc:
                trace.closed(exc=exc)
                failure = trace.failure(exc)
                if isinstance(exc,RoomRejected):failure.update(message=str(exc),code=getattr(exc,"code",""))
                if not stopping.is_set():
                    event("packet", dict(type="connection_error", **failure))
                    event("status", f"Disconnected; stage: {failure['stage']}; retrying…")
                if isinstance(exc, RoomRejected) and not (joined and getattr(exc,"code","") in ("already_present","room_missing")):
                    event("status", "Room rejected; see error details and log")
                    event("disconnect")
                    return
            if not stopping.is_set():
                event("disconnect")
                # If a room vanished, do not silently create a different shared session.
                for _ in range(delay * 10):
                    if stopping.is_set(): break
                    await asyncio.sleep(.1)
                delay = min(delay * 2, 8)
        event("disconnect")

    async def _active(self, ws, queue, trace, event, voice_host=None):
        async def reader():
            async for raw in ws:
                received_at = time.monotonic()
                if isinstance(raw, bytes):
                    raise ValueError("Audio over WebSocket is not supported; use UDP")
                packet = decode_packet(raw, trace)
                if packet.get("type") == "pong":
                    # Timestamp receipt in the socket worker, before Qt's GUI
                    # queue can add rendering/decoding delay to the clock sample.
                    packet["_received_at"] = received_at
                if packet.get("type") == "voice_config":
                    trace.redactor.remember(packet.get("key"),packet.get("token"))
                event("packet", packet)
            raise ws.protocol.close_exc

        async def writer():
            while True:
                message = await queue.get()
                trace.packet("send", message)
                await ws.send(json.dumps(message))

        async def pinger():
            count = 0
            while True:
                message = dict(v=1, type="ping", t0=time.monotonic())
                trace.packet("send", message)
                await ws.send(json.dumps(message))
                await asyncio.sleep(.15 if count < 8 else 2)
                count += 1

        async def guarded(coro, stage):
            try: return await coro
            except Exception as exc:
                exc.connection_stage = stage
                raise
        tasks = [asyncio.create_task(guarded(reader(), "receive")),
                 asyncio.create_task(guarded(writer(), "send")),
                 asyncio.create_task(guarded(pinger(), "ping"))]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done: task.result()
        finally:
            for task in tasks: task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
