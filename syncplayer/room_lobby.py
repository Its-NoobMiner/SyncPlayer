"""Admission and stable identity, sharing the authoritative room locks."""
import secrets,time,uuid,ipaddress
from .protocol import ProtocolError,text
from .room_store import EMPTY_ROOM_TTL, token_hash

FEATURE='persistent-rooms-v1'
class RoomError(ProtocolError):
    def __init__(self,code,message):super().__init__(message);self.code=code

def elect(room):
    room.owner=room.founder if room.founder in room.peers else next(iter(room.peers),'')
    for member in room.peers.values():
        if member.id != room.owner and not member.can_speak: member.voice_active=False

def lookup(room,token):
    if not isinstance(token,str) or len(token)>64:return None
    try:key=token_hash(token)
    except (ValueError,UnicodeError):return None
    return room.identities.get(key)

def summary(room):
    reserved=bool(room.founder not in room.peers)
    return dict(room=room.code,creator=room.creator,capacity=room.capacity,count=len(room.peers),
                ownerReserved=reserved,full=len(room.peers)+int(reserved)>=room.capacity,public=room.public)

def persist(server,room):
    if room.persistent and server.store and server.rooms.get(room.code) is room:server.store.save(room)

async def admit(server,room,peer,name,token):
    """Caller owns room.lock. Reservation and identity restoration are atomic."""
    identity=lookup(room,token)
    founder=bool(identity and identity['id']==room.founder)
    if identity and identity['id'] in room.peers:
        raise RoomError('already_present','This device is already in this room')
    if len(room.peers)+int(not founder and room.founder not in room.peers)>=room.capacity:
        raise RoomError('room_full','The room is full; the host slot is reserved when absent')
    if not identity:
        token=secrets.token_hex(24);identity=dict(id=peer.id,control=False,speak=False)
        room.identities[token_hash(token)]=identity
    peer.id=identity['id'];peer.resume=token;peer.name=name;peer.room=room
    peer.can_control=identity['control'];peer.can_speak=identity['speak']
    if founder:peer.can_control=True;peer.can_speak=True
    room.peers[peer.id]=peer
    if founder:room.empty_since=0
    elect(room);persist(server,room)
    if room.stream:room.hold_stream()
    else:room.timeline.freeze(time.monotonic(),room.duration)
    await server.send(peer,dict(type='joined',room=room.code,id=peer.id,resume=token,capabilities=server.capabilities))
    await server.voice_config(peer)
    await server.history(peer,room);await server.broadcast(room)

async def dispatch(server,peer,msg):
    kind=msg.get('type')
    if kind=='rooms':
        server.expire_rooms()
        page=msg.get('page',0)
        if type(page)!=int or page<0:raise RoomError('invalid_request','Invalid directory page')
        rooms=[summary(r) for r in server.rooms.values() if r.persistent and r.public and not r.empty_since]
        return await server.send(peer,dict(type='rooms',rooms=rooms[page*20:page*20+20],page=page,more=len(rooms)>(page+1)*20))
    if kind=='room_info':
        server.expire_rooms()
        room=server.rooms.get(text(msg.get('code'),12).upper())
        identity=lookup(room,msg.get('resume','')) if room else None
        founder=bool(identity and identity['id']==room.founder)
        if not room or not room.persistent or not identity or (room.empty_since and not founder):
            return await server.send(peer,dict(type='room_info',available=False))
        info=summary(room);info['founder']=founder
        info['expiresIn']=max(0,room.empty_since+room.reconnect_window-time.time()) if room.empty_since else None
        return await server.send(peer,dict(type='room_info',available=True,**info))
    if kind=='admit':
        room=peer.room
        if not room or peer.id!=room.owner:raise RoomError('permission_denied','Only the room manager can approve requests')
        request_id=msg.get('requestId');item=server.pending.get(request_id)
        if not item or item['room'] is not room:raise RoomError('request_expired','This request has expired')
        if type(msg.get('accept'))!=bool:raise RoomError('invalid_request','Invalid admission decision')
        async with room.lock:
            item=server.pending.pop(request_id,None)
            if room.empty_since or not item or item['until']<time.monotonic():raise RoomError('request_expired','This request has expired')
            guest=item['peer'];guest.pending_until=0
            if not msg['accept']:await server.send(guest,dict(type='error',code='join_rejected',message='The host declined your request'))
            else:
                try:await admit(server,room,guest,item['name'],item['token'])
                except RoomError as exc:await server.send(guest,dict(type='error',code=exc.code,message=str(exc)))
        await server.broadcast(room)

async def join(server,peer,msg):
    from .server import Room
    if peer.room:raise RoomError('already_present','Already in a room')
    if any(p['peer'] is peer for p in server.pending.values()):raise RoomError('request_pending','Your request is already pending')
    name=text(msg.get('name'));caps=msg.get('capabilities',[])
    if not isinstance(caps,list) or len(caps)>32 or any(not isinstance(c,str) or len(c)>64 for c in caps):raise RoomError('invalid_request','Invalid client capabilities')
    peer.capabilities=set(caps)
    server.expire_rooms()
    address=peer.ws.remote_address[0] if peer.ws.remote_address else 'local'
    if address in ('127.0.0.1','::1') and getattr(peer.ws,'request',None):
        forwarded=peer.ws.request.headers.get('X-Real-IP')
        if forwarded:
            try:address=str(ipaddress.ip_address(forwarded))
            except ValueError:raise RoomError('invalid_request','Invalid connection address')
    times=server.attempts[address];now=time.monotonic()
    while times and times[0]<now-60:times.popleft()
    if len(times)>=15:raise RoomError('rate_limited','Please wait before joining again')
    times.append(now)
    restore=msg.get('restore',False)
    if type(restore) is not bool:raise RoomError('invalid_request','Invalid room restore request')
    if msg.get('create') is True:
        capacity=msg.get('capacity',8);public=msg.get('public',False)
        if type(capacity)!=int or not 2<=capacity<=8 or type(public)!=bool:raise RoomError('invalid_request','Capacity must be between 2 and 8')
        if server.lan and (address not in ('127.0.0.1','::1') or server.rooms):raise RoomError('permission_denied','Only the local host can create the room')
        if len(server.rooms)>=server.max_rooms:raise RoomError('server_full','Server capacity reached')
        code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(10))
        while code in server.rooms:code=secrets.token_hex(5).upper()
        room=Room(code,persistent=True,capacity=capacity,public=public,founder=peer.id,creator=name)
        token=secrets.token_hex(24);room.identities[token_hash(token)]=dict(id=peer.id,control=True,speak=True)
        server.rooms[code]=room
    else:
        code=next(iter(server.rooms),'') if server.lan else text(msg.get('code'),12).upper()
        room=server.rooms.get(code);token=msg.get('resume','')
        if not room:raise RoomError('room_missing','Room not found; check the code')
        if not room.persistent:raise RoomError('update_required','Create a new room with the updated client')
    async with room.lock:
        server.expire_rooms()
        identity=lookup(room,token)
        founder=bool(identity and identity['id']==room.founder)
        if server.rooms.get(room.code) is not room or (room.empty_since and not founder and not (identity and restore and room.stream)):
            raise RoomError('room_missing','Room not found; check the code')
        if room.public and not founder and not (restore and identity):
            if summary(room)['full']:raise RoomError('room_full','The room is full')
            if len(server.pending)>=100 or sum(item['room'] is room for item in server.pending.values())>=8:raise RoomError('rate_limited','Please try again later')
            request_id=uuid.uuid4().hex;peer.pending_until=now+60
            server.pending[request_id]=dict(room=room,peer=peer,name=name,token=token,until=now+60)
            await server.send(peer,dict(type='join_pending',requestId=request_id,expiresIn=60))
            await server.broadcast(room)
        else:await admit(server,room,peer,name,token)
