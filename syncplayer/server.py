"""Authoritative coordinator for playback, permissions, text and bounded speech."""
from __future__ import annotations
import argparse
import asyncio
from collections import defaultdict, deque
from dataclasses import dataclass, field
import json
import ipaddress
import logging
import re
import secrets
import time
import uuid
import os
from . import room_lobby
from .room_store import RoomStore,EMPTY_ROOM_TTL,MOVIE_ROOM_TTL
from .room_lobby import RoomError
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed
from .protocol import VERSION, MAX_MESSAGE, ProtocolError, Timeline, State, media_info, media_matches, number, text, stream_url
from .protocol import CAPABILITIES
from .voice_rtc import VoiceService,CAPABILITY as VOICE_CAPABILITY

log = logging.getLogger("syncplayer.server")

@dataclass(eq=False)
class Peer:
    ws: object
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = ""
    room: object = None
    media: dict | None = None
    ready: bool = False
    rtt: float = .1
    seen: deque = field(default_factory=lambda: deque(maxlen=256))
    messages: deque = field(default_factory=deque)
    costly_requests: deque = field(default_factory=deque)
    last_rate_notice: float = float('-inf')
    last_status: float = field(default_factory=time.monotonic)
    can_control: bool = False
    can_speak: bool = False
    voice_active: bool = False
    resume: str = field(default_factory=lambda: secrets.token_hex(24))
    chat_times: deque = field(default_factory=deque)
    udp_token: bytes | None = None
    prepared: int = -1
    capabilities: set = field(default_factory=set)
    pending_until: float = 0

def client_platform(peer):
    return next((platform for platform in ('web', 'android', 'windows')
                 if f'client-{platform}' in peer.capabilities), 'unknown')


@dataclass
class Room:
    code: str
    peers: dict = field(default_factory=dict)
    timeline: Timeline = field(default_factory=lambda: Timeline(time.monotonic()))
    media: dict | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    owner: str = ""
    history: deque = field(default_factory=lambda: deque(maxlen=100))
    departed: dict = field(default_factory=dict)
    youtube_id: str = ""
    stream: dict | None = None
    prepare: int = 0
    holding: bool = False
    resume_pending: bool = False
    manual_pause: bool = False
    persistent: bool = False
    capacity: int = 8
    public: bool = False
    founder: str = ""
    creator: str = ""
    identities: dict = field(default_factory=dict)
    last_checkpoint: float = 0
    empty_since: float = 0


    def hold_stream(self, position=None, resume=None):
        now=time.monotonic()
        if resume is None: resume=self.resume_pending or self.timeline.events[-1].playing
        current=self.timeline.state_at(now)
        target=current.position_at(now,self.duration) if position is None else position
        self.timeline.revision+=1
        self.timeline.events=[State(now,target,False,self.timeline.revision)]
        self.prepare+=1; self.holding=True; self.resume_pending=bool(resume)
        for member in self.peers.values(): member.ready=False; member.prepared=-1

    def resume_stream(self):
        if not self.stream or not self.playable: return
        self.holding=False
        if self.resume_pending:
            lead=min(2.5,max(.5,max(p.rtt for p in self.peers.values())*1.5+.25))
            self.timeline.schedule('play',0,time.monotonic(),lead,self.duration)
            self.resume_pending=False

    @property
    def reconnect_window(self):
        return MOVIE_ROOM_TTL if self.stream and self.stream.get("hybrid") and self.media else EMPTY_ROOM_TTL

    @property
    def duration(self):
        if not self.media:return 0.
        return min([self.media['duration']]+[p.media['duration'] for p in self.peers.values() if p.media and self.matches(p)])

    def matches(self, peer):
        return media_matches(self.media, peer.media)

    @property
    def playable(self):
        return bool(self.peers) and all(p.ready and self.matches(p) for p in self.peers.values())

    def packet(self):
        now = time.monotonic()
        return dict(type="state", v=VERSION, room=self.code, server_time=now,
                    owner=self.owner, founder=self.founder,capacity=self.capacity,public=self.public,ownerReserved=bool(self.persistent and self.founder not in self.peers), capabilities=CAPABILITIES,
                    duration=self.duration, playable=self.playable,hybridAvailable=all('hybrid-media-v1' in p.capabilities for p in self.peers.values()),
                    timeline=self.timeline.snapshot(now, self.duration),
                    # A YouTube id is intentionally shared so joining members
                    # can load the official embed themselves. Local file data
                    # remains private and is never echoed here.
                    media=self.media if self.media and self.media.get("source") == "youtube" else None,
                    youtubeId=self.youtube_id,
                    stream=self.stream, prepare=self.prepare, holding=self.holding, autoResume=self.resume_pending,manualPause=self.manual_pause,
                    members=[dict(id=p.id, name=p.name, client=client_platform(p), ready=p.ready and self.matches(p),
                                  canControl=p.can_control or (self.persistent and p.id==self.owner), canSpeak=p.can_speak or (self.persistent and p.id==self.owner), voiceActive=p.voice_active,
                                  owner=p.id == (self.founder if self.persistent else self.owner),temporaryManager=bool(self.persistent and p.id==self.owner and p.id!=self.founder),
                                  mediaInfo={key:p.media[key] for key in ('size','duration','details') if p.media and key in p.media},
                                  mismatch=bool(p.media and not self.matches(p))) for p in self.peers.values()])

class SyncServer:
    def __init__(self, max_rooms=1000, lan=False,state_path=None):
        self.rooms = {}
        self.max_rooms = max_rooms
        self.attempts = defaultdict(deque)
        self.lan = lan
        self.voice = None
        self.capabilities=[c for c in CAPABILITIES if c != VOICE_CAPABILITY]
        self.pending={}
        self.store=RoomStore(state_path) if state_path else None
        if self.store:
            for code,value in self.store.load():
                self.rooms[code]=Room(code,persistent=True,founder=value['founder'],creator=value['creator'],capacity=value['capacity'],public=value['public'],identities=value['identities'],history=deque(value['history'],maxlen=100),empty_since=value['emptySince'])
                room=self.rooms[code]
                checkpoint=value.get('movie')
                if checkpoint:
                    room.media=checkpoint['identity']
                    room.stream=dict(id=room.media['streamId'],hybrid=True,url='',identity=room.media)
                    room.hold_stream(position=checkpoint['position'],resume=False)

    def expire_rooms(self):
        for code,room in list(self.rooms.items()):
            if room.persistent and room.empty_since and room.empty_since+room.reconnect_window<=time.time():
                self.rooms.pop(code,None)
                if self.store:self.store.delete(code)
                for peer in room.peers.values():
                    peer.room = None
                    asyncio.create_task(peer.ws.close(code=1000, reason='Room expired'))
                room.peers.clear()


    async def start_voice(self, host="0.0.0.0", port=8766):
        self.voice = VoiceService.from_environment()
        if self.voice:self.capabilities.append(VOICE_CAPABILITY)
        return self.voice

    async def voice_config(self,peer):
        if self.voice and VOICE_CAPABILITY in peer.capabilities:
            await self.voice.wait_removed(peer)
            await self.send(peer,self.voice.register(peer))
        elif self.voice:
            await self.send(peer,dict(type='voice_status',ready=False,message='Update Sync Player to use room voice',code='voice_update_required'))

    async def send(self, peer, packet):
        try: await asyncio.wait_for(peer.ws.send(json.dumps({"v": VERSION, **packet}, ensure_ascii=False)), 2)
        except (ConnectionClosed, asyncio.TimeoutError): pass

    async def broadcast(self, room):
        if self.voice:
            try:await self.voice.sync_room(room)
            except RuntimeError:log.warning('Own voice permission update unavailable')
        room_lobby.persist(self,room)
        packet = {**room.packet(),'capabilities':self.capabilities}
        requests=[dict(id=key,name=value['name'],client=client_platform(value['peer']),expiresIn=max(0,round(value['until']-time.monotonic()))) for key,value in self.pending.items() if value['room'] is room]
        await asyncio.gather(*(self.send(p,{**packet,'joinRequests':requests if p.id==room.owner else []}) for p in list(room.peers.values())))

    async def history(self, peer, room):
        batch, append = [], False
        for message in room.history:
            candidate = batch + [message]
            if len(json.dumps(candidate, ensure_ascii=False).encode("utf-8")) > 6000:
                await self.send(peer, dict(type="chat_history", messages=batch, append=append))
                batch, append = [], True
            batch.append(message)
        await self.send(peer, dict(type="chat_history", messages=batch, append=append))

    @staticmethod
    def rate_limit(requests, limit, interval):
        now = time.monotonic()
        while requests and now - requests[0] >= interval:
            requests.popleft()
        if len(requests) >= limit:
            raise RoomError('action_cooldown', 'Too many requests. Try again shortly.')
        requests.append(now)

    async def dispatch(self, peer, msg):
        self.rate_limit(peer.messages, 40, 1)
        if not isinstance(msg, dict) or msg.get("v") != VERSION:
            raise ProtocolError("Unsupported protocol version")
        kind = msg.get("type")
        allowed = {"ping": {"t0"}, "join": {"name", "code", "create", "resume", "capabilities","capacity","public","restore"},
                   "media": {"media"}, "status": {"ready", "rtt", "streamId", "prepare", "failed"},
                   "control": {"id", "action", "position"},
                   "permissions": {"member", "control", "speak"}, "chat": {"text", "id","replyTo"},
                   "voice": {"active"},'voice_refresh':set(), "youtube": {"videoId"}, "stream": {"url"},'movie':{'identity','url'},'rooms':{'page'},'room_info':{'code','resume'},'admit':{'requestId','accept'}}
        if not isinstance(kind, str) or kind not in allowed or set(msg) - {"v", "type"} - allowed[kind]:
            raise ProtocolError("Unknown message or extra data")
        if kind in ('movie','stream','youtube','permissions','voice_refresh','admit'):
            self.rate_limit(peer.costly_requests, 20, 10)
        if kind in ('rooms','room_info','admit'):
            return await room_lobby.dispatch(self,peer,msg)
        if kind=='join':
            caps=msg.get('capabilities',[])
            if isinstance(caps,list) and room_lobby.FEATURE in caps:return await room_lobby.join(self,peer,msg)
            target=self.rooms.get(str(msg.get('code','')).upper())
            if target and target.persistent:raise RoomError('update_required','Update Sync Player to join this room')
        if kind == "ping":
            t1 = time.monotonic()
            return await self.send(peer, dict(type="pong", t0=number(msg.get("t0")), t1=t1, t2=time.monotonic()))
        if kind == "join":
            if peer.room: raise ProtocolError("Already in a room")
            name = text(msg.get("name"))
            caps=msg.get('capabilities',[])
            if not isinstance(caps,list) or len(caps)>32 or any(not isinstance(c,str) or len(c)>64 for c in caps):raise ProtocolError('Invalid client capabilities')
            peer.capabilities=set(caps)
            address = peer.ws.remote_address[0] if peer.ws.remote_address else "local"
            if address in ("127.0.0.1", "::1") and getattr(peer.ws, "request", None):
                forwarded = peer.ws.request.headers.get("X-Real-IP")
                if forwarded:
                    try: address = str(ipaddress.ip_address(forwarded))
                    except ValueError: raise ProtocolError("Invalid connection address")
            now = time.monotonic()
            queue = self.attempts[address]
            while queue and queue[0] < now - 60: queue.popleft()
            if len(queue) >= 15: raise ProtocolError("Please wait before joining again")
            queue.append(now)
            if msg.get("create") is True:
                if self.lan and (address not in ("127.0.0.1", "::1") or self.rooms):
                    raise ProtocolError("Only the local host can create the room")
                if len(self.rooms) >= self.max_rooms: raise ProtocolError("Server capacity reached")
                code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
                while code in self.rooms:
                    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
                room = Room(code)
                self.rooms[code] = room
            else:
                code = next(iter(self.rooms), "") if self.lan else text(msg.get("code"), 12).upper().replace(" ", "")
                room = self.rooms.get(code)
                if not room: raise ProtocolError("Room not found; check the code")
            async with room.lock:
                if room.stream and room.stream.get('hybrid') and 'hybrid-media-v1' not in peer.capabilities:
                    raise ProtocolError('This room uses mixed sources; update your client to 1.7 or later')
                if len(room.peers) >= 8: raise ProtocolError("The room supports up to 8 members")
                resume = msg.get("resume", "")
                if not isinstance(resume, str) or len(resume) > 64: raise ProtocolError("Invalid join request")
                for token, (expires, _) in list(room.departed.items()):
                    if expires < now: room.departed.pop(token, None)
                previous = room.departed.pop(resume, None)
                if previous:
                    old = previous[1]
                    peer.id, peer.resume = old.id, old.resume
                    peer.can_control, peer.can_speak = old.can_control, old.can_speak
                if not room.owner:
                    room.owner = peer.id
                    peer.can_control = True
                    peer.can_speak = True
                peer.name, peer.room = name, room
                room.peers[peer.id] = peer
                if room.stream: room.hold_stream()
                else: room.timeline.freeze(time.monotonic(), room.duration)
                await self.send(peer, dict(type="joined", room=room.code, id=peer.id,
                                          resume=peer.resume, capabilities=self.capabilities))
                await self.voice_config(peer)
                await self.history(peer, room)
                await self.broadcast(room)
            return
        room = peer.room
        if not room: raise ProtocolError("Join a room first")
        async with room.lock:
            if kind=='voice_refresh':
                return await self.voice_config(peer)
            if kind == 'movie':
                if not (peer.can_control or (room.persistent and peer.id==room.owner)):raise ProtocolError('Playback control is required to change the movie')
                if not all('hybrid-media-v1' in p.capabilities for p in room.peers.values()):raise ProtocolError('Everyone needs version 1.7 or later for mixed sources')
                identity=msg.get('identity'); identifier=uuid.uuid4().hex
                if not isinstance(identity,dict) or set(identity)-{'details'}!={'size','duration','fingerprint'}:raise ProtocolError('Invalid movie identity')
                identity=media_info(dict(source='http',streamId=identifier,**identity))
                url=msg.get('url',''); url=stream_url(url) if url else ''
                room.stream=dict(id=identifier,url=url,hybrid=True,identity=identity)
                room.media=identity; room.youtube_id=''; room.timeline=Timeline(time.monotonic())
                room.prepare=0; room.holding=True; room.resume_pending=False; room.manual_pause=False
                for member in room.peers.values():member.media=None; member.ready=False; member.prepared=-1
            elif kind == "stream":
                if not (peer.can_control or (room.persistent and peer.id==room.owner)): raise ProtocolError('Playback control is required to choose a link')
                url=msg.get('url')
                if url != '': url=stream_url(url)
                room.stream=dict(id=uuid.uuid4().hex,url=url) if url else None
                if room.stream and all('hybrid-media-v1' in p.capabilities for p in room.peers.values()):room.stream['hybrid']=True
                room.youtube_id=''; room.media=None; room.timeline=Timeline(time.monotonic())
                room.resume_pending=False; room.holding=bool(url); room.prepare=0
                room.manual_pause=False
                for member in room.peers.values(): member.media=None; member.ready=False; member.prepared=-1
            elif kind == "youtube":
                if not (peer.can_control or (room.persistent and peer.id==room.owner)): raise ProtocolError("Playback control is required to choose a video")
                video_id = msg.get("videoId")
                if not isinstance(video_id, str) or (video_id and not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id)):
                    raise ProtocolError("Invalid YouTube ID")
                room.youtube_id = video_id
                room.stream=None; room.holding=False; room.resume_pending=False
                room.media = None
                room.timeline = Timeline(time.monotonic())
                for member in room.peers.values():
                    member.media = None; member.ready = False
            elif kind == "permissions":
                if peer.id != room.owner: raise ProtocolError("Only the host can change permissions")
                target = room.peers.get(msg.get("member"))
                if not target or target.id == room.owner: raise ProtocolError("Cannot edit this member")
                if type(msg.get("control")) is not bool or type(msg.get("speak")) is not bool:
                    raise ProtocolError("Invalid permission")
                if self.voice:
                    try:await self.voice.permission(target,msg['speak'])
                    except RuntimeError:raise RoomError('voice_unavailable','Voice permission service is unavailable; please try again') from None
                target.can_control, target.can_speak = msg["control"], msg["speak"]
                if not target.can_speak:
                    target.voice_active = False
            elif kind == "voice":
                if type(msg.get("active")) is not bool: raise ProtocolError("Invalid voice state")
                if msg['active'] and (not self.voice or VOICE_CAPABILITY not in peer.capabilities):raise RoomError('voice_update_required','Update Sync Player and its server to use room voice')
                if msg["active"] and not (peer.can_speak or (room.persistent and peer.id==room.owner)): raise ProtocolError("The host has disabled voice permission")
                peer.voice_active = msg["active"]
            elif kind == "chat":
                value = text(msg.get("text"), 500)
                identifier = text(msg.get("id"), 64)
                if room.persistent:
                    previous=next((item for item in room.history if item.get('clientId')==identifier and item['member']==peer.id),None)
                    if previous:return await self.send(peer,previous)
                if identifier in peer.seen:return
                self.rate_limit(peer.chat_times, 8, 5)
                reply=None
                if msg.get('replyTo'):
                    parent=next((item for item in room.history if item['id']==msg['replyTo']),None)
                    if not parent:raise RoomError('reply_missing','The original message is no longer available')
                    reply=dict(id=parent['id'],name=parent['name'],text=parent['text'][:120])
                peer.seen.append(identifier)
                packet = dict(type="chat", id=uuid.uuid4().hex if room.persistent else identifier, member=peer.id, name=peer.name, text=value)
                if room.persistent:packet['clientId']=identifier
                if reply:packet['reply']=reply
                room.history.append(packet)
                room_lobby.persist(self,room)
                await asyncio.gather(*(self.send(p, packet) for p in list(room.peers.values())))
                return
            elif kind == "media":
                incoming = media_info(msg.get("media"))
                if room.stream:
                    if not incoming or incoming.get('source')!='http' or incoming.get('streamId')!=room.stream['id']: return
                    if room.stream.get('hybrid') and 'fingerprint' not in incoming:raise ProtocolError('A fingerprint is required for movie verification')
                    if peer.media==incoming:return
                    peer.media=incoming; peer.ready=False
                    if room.media is None:
                        room.media=incoming
                        if room.stream.get('hybrid'):room.stream['identity']=incoming
                    await self.broadcast(room)
                    return
                if room.youtube_id and incoming and (incoming.get("source") != "youtube" or incoming.get("videoId") != room.youtube_id):
                    raise ProtocolError("This media does not match the room video")
                peer.media = incoming
                peer.ready = False
                # First selected file establishes identity; changing films is possible once all unload.
                if not any(p.media for p in room.peers.values() if p is not peer):
                    room.media = peer.media
                    room.timeline = Timeline(time.monotonic())
                elif room.media is None and peer.media:
                    room.media = peer.media
                elif peer.media and all(media_matches(p.media, peer.media) for p in room.peers.values()):
                    if room.media and not media_matches(room.media, peer.media):
                        room.media = peer.media
                        room.timeline = Timeline(time.monotonic())
                room.timeline.freeze(time.monotonic(), room.duration)
            elif kind == "status":
                if not isinstance(msg.get("ready"), bool): raise ProtocolError("Invalid state")
                if room.stream:
                    if msg.get('streamId')!=room.stream['id'] or type(msg.get('prepare')) is not int or msg['prepare']!=room.prepare: return
                    peer.rtt=number(msg.get('rtt',.1),0,30); peer.last_status=time.monotonic()
                    if msg.get('failed') is True: room.resume_pending=False
                    if not msg['ready'] and not room.holding and not room.manual_pause:
                        room.hold_stream(resume=False if msg.get('failed') is True else None)
                    else:
                        peer.ready=msg['ready']; peer.prepared=room.prepare
                    room.resume_stream()
                    await self.broadcast(room)
                    return
                was_playable = room.playable
                previous_ready = peer.ready
                peer.ready = msg["ready"]
                peer.rtt = number(msg.get("rtt", .1), 0, 30)
                peer.last_status = time.monotonic()
                if was_playable and not room.playable:
                    room.timeline.freeze(time.monotonic(), room.duration)
                if previous_ready == peer.ready:
                    return  # Heartbeat provides timeline updates; don't rebroadcast unchanged status.
            elif kind == "control":
                if not (peer.can_control or (room.persistent and peer.id==room.owner)): raise ProtocolError("You are a viewer; the host controls playback")
                command_id = text(msg.get("id"), 64)
                if command_id in peer.seen: return
                action = msg.get("action")
                if action not in ("play", "pause", "stop", "seek"):
                    raise ProtocolError("Unknown command")
                if room.stream:
                    if action=='seek':
                        position=min(room.duration,number(msg.get('position')))
                        room.hold_stream(position=position)
                    elif action=='stop': room.hold_stream(position=0.,resume=False)
                    elif action=='pause':
                        room.manual_pause=True
                        room.resume_pending=False
                        room.timeline.freeze(time.monotonic(),room.duration)
                    elif action=='play' and room.manual_pause:
                        room.manual_pause=False
                        room.hold_stream(resume=True)
                    elif room.playable:
                        room.manual_pause=False
                        if not room.timeline.events[-1].playing:
                            room.timeline.schedule('play',0,time.monotonic(),min(2.5,max(.5,max(p.rtt for p in room.peers.values())*1.5+.25)),room.duration)
                    else: room.resume_pending=True; room.manual_pause=False
                    peer.seen.append(command_id)
                    room.resume_stream()
                    await self.broadcast(room)
                    return
                if not room.playable: raise ProtocolError("Everyone must prepare a compatible movie")
                if sum(event.at > time.monotonic() for event in room.timeline.events) >= 32:
                    raise ProtocolError("Playback command queue is full; please wait")
                lead = min(2.5, max(.5, max(p.rtt for p in room.peers.values()) * 1.5 + .25))
                room.timeline.schedule(action, msg.get("position"), time.monotonic(), lead, room.duration)
                peer.seen.append(command_id)
            if kind in ('movie','stream','youtube','control'):room_lobby.persist(self,room)
            if room.persistent:
                for identity in room.identities.values():
                    member=room.peers.get(identity['id'])
                    if member:identity.update(control=member.can_control,speak=member.can_speak)
            await self.broadcast(room)

    async def handler(self, ws):
        peer = Peer(ws)
        join_deadline = time.monotonic() + 15
        try:
            while True:
                raw = await asyncio.wait_for(ws.recv(), None if peer.room else max(.01,max(join_deadline,peer.pending_until)-time.monotonic()))
                try:
                    if isinstance(raw, bytes): raise ProtocolError("Update Sync Player; voice uses the own-server WebRTC service")
                    else: await self.dispatch(peer, json.loads(raw))
                except ProtocolError as exc:
                    code = getattr(exc, "code", "request_failed")
                    if code == 'action_cooldown':
                        now = time.monotonic()
                        if now - peer.last_rate_notice < 2:
                            continue
                        peer.last_rate_notice = now
                    await self.send(peer, dict(type="error", code=code, message=str(exc)))
                except (ValueError, TypeError, KeyError):
                    await self.send(peer, dict(type="error", message="Invalid message; check the connection and room details"))
        except (ConnectionClosed, asyncio.TimeoutError):
            pass
        finally:
            if self.voice: self.voice.remove(peer)
            for request_id,item in list(self.pending.items()):
                if item['peer'] is peer:self.pending.pop(request_id,None)
            room = peer.room
            if room:
                async with room.lock:
                    if self.rooms.get(room.code) is not room:return
                    room.peers.pop(peer.id, None)
                    room.departed[peer.resume] = (time.monotonic()+30, peer)
                    if room.persistent:
                        room_lobby.elect(room)
                        if peer.id == room.founder:
                            room.empty_since=time.time()
                            for request_id, item in list(self.pending.items()):
                                if item['room'] is room:
                                    self.pending.pop(request_id)
                                    await self.send(item['peer'],dict(type='error',code='room_missing',message='The host left the room'))
                        room_lobby.persist(self,room)
                    if not room.persistent and room.owner == peer.id:
                        room.owner = next(iter(room.peers), "")
                        if room.owner:
                            room.peers[room.owner].can_control = True
                            room.peers[room.owner].can_speak = True
                    if room.stream: room.hold_stream(resume=False)
                    else: room.timeline.freeze(time.monotonic(), room.duration)
                    if room.peers: await self.broadcast(room)
                    elif not room.persistent: self.rooms.pop(room.code, None)

    async def heartbeat(self):
        while True:
            await asyncio.sleep(1)
            now = time.monotonic()
            self.expire_rooms()
            for request_id,item in list(self.pending.items()):
                if item['until']<now:
                    self.pending.pop(request_id,None)
                    await self.send(item['peer'],dict(type='error',code='request_expired',message='Your join request timed out'))
            for address in list(self.attempts):
                if not self.attempts[address] or self.attempts[address][-1] < now - 60:
                    self.attempts.pop(address, None)
            for room in list(self.rooms.values()):
                async with room.lock:
                    for token, (expires, _) in list(room.departed.items()):
                        if expires < now: room.departed.pop(token, None)
                    for p in room.peers.values():
                        if p.ready and now - p.last_status > 20:
                            p.ready = False
                            if room.stream and not room.holding: room.hold_stream()
                            elif not room.stream: room.timeline.freeze(now, room.duration)
                    state = room.timeline.state_at(now)
                    if state.playing and now-room.last_checkpoint>=5:
                        room_lobby.persist(self,room);room.last_checkpoint=now
                    if state.playing and state.position_at(now, room.duration) >= room.duration:
                        room.timeline.freeze(now, room.duration)
                    await self.broadcast(room)

async def run(host, port, voice_host="0.0.0.0", voice_port=8766):
    state_dir=os.environ.get("SYNCPLAYER_STATE_DIR",os.path.expanduser("~/.local/state/syncplayer"))
    server = SyncServer(state_path=os.path.join(state_dir,"rooms.sqlite3"))
    await server.start_voice(voice_host,voice_port)
    try:
        async with serve(server.handler, host, port, max_size=MAX_MESSAGE, max_queue=16,
                         ping_interval=10, ping_timeout=10, compression=None, open_timeout=10):
            log.info("Sync Player listening on %s:%s", host, port)
            log.info("Own-server WebRTC voice %s",'enabled' if server.voice else 'not configured')
            await server.heartbeat()
    finally:
        # Connection finalizers persist departures while the listener closes.
        # SQLite must remain open until all handlers have completed.
        if server.voice:await server.voice.close()
        if server.store:server.store.close()

def main():
    parser = argparse.ArgumentParser(description="Sync Player coordination server — no media uploads")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--voice-host", default="0.0.0.0")
    parser.add_argument("--voice-port", type=int, default=8766)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try: asyncio.run(run(args.host, args.port, args.voice_host, args.voice_port))
    except KeyboardInterrupt: pass

if __name__ == "__main__": main()
