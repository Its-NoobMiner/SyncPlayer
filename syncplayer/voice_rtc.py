"""Self-hosted LiveKit authorization. No cloud discovery or external STUN."""
import asyncio,base64,hashlib,hmac,json,os,time,urllib.request,urllib.error
from urllib.parse import urlsplit

CAPABILITY='webrtc-voice-v1'
def b64(value):return base64.urlsafe_b64encode(value).rstrip(b'=').decode()
def jwt(key,secret,grants,identity='',ttl=300):
    now=int(time.time())
    body=dict(iss=key,sub=identity,nbf=now-5,exp=now+ttl,video=grants)
    data=b64(b'{"alg":"HS256","typ":"JWT"}')+'.'+b64(json.dumps(body,separators=(',',':')).encode())
    return data+'.'+b64(hmac.new(secret.encode(),data.encode(),hashlib.sha256).digest())

class VoiceService:
    def __init__(self,config):
        self.url=config['url'];self.api=config.get('api_url','http://127.0.0.1:7880')
        self.key=config['api_key'];self.secret=config['api_secret'];self.bootstrap=config.get('bootstrap',{})
        if urlsplit(self.url).scheme!='wss' and os.environ.get('SYNCPLAYER_RTC_QA')!='1':raise ValueError('Voice requires WSS')
        endpoint=urlsplit(self.url);admin=urlsplit(self.api)
        if not endpoint.hostname or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:raise ValueError('Invalid voice URL')
        if endpoint.hostname.endswith('livekit.cloud'):raise ValueError('A self-hosted voice endpoint is required')
        if admin.hostname not in ('localhost','127.0.0.1','::1') or admin.scheme!='http':raise ValueError('Voice admin API must remain on loopback')
        if len(self.secret)<32:raise ValueError('Voice API secret must contain at least 32 characters')
        self.turn_host=config.get('turn_host','');self.turn_secret=config.get('turn_secret','')
        self.turn_port=config.get('turn_port',3478)
        if type(self.turn_port)!=int or not 1024<=self.turn_port<=65535:raise ValueError('Invalid own TURN port')
        if not self.turn_host or '/' in self.turn_host or ':' in self.turn_host:raise ValueError('Own TURN hostname required')
        if len(self.turn_secret)<32:raise ValueError('Own TURN shared secret required')
        self.grants={};self.tasks=set();self.removals={}
    @classmethod
    def from_environment(cls):
        path=os.environ.get('SYNCPLAYER_VOICE_CONFIG')
        if not path and os.path.isfile('/etc/syncplayer-voice/voice-service.json'):path='/etc/syncplayer-voice/voice-service.json'
        return cls(json.load(open(path,encoding='utf-8'))) if path else None
    def room_name(self,room):return 'sp-'+hmac.new(self.secret.encode(),room.code.encode(),hashlib.sha256).hexdigest()[:24]
    def ice(self,identity):
        # coturn REST credentials: short lived and scoped to this installation's member.
        username=f'{int(time.time())+3600}:{identity}'
        credential=base64.b64encode(hmac.new(self.turn_secret.encode(),username.encode(),hashlib.sha1).digest()).decode()
        return [dict(urls=f'stun:{self.turn_host}:{self.turn_port}'),dict(urls=[f'turn:{self.turn_host}:{self.turn_port}?transport=udp',f'turns:{self.turn_host}:443?transport=tcp'],username=username,credential=credential)]
    def register(self,peer):
        permitted=bool(peer.can_speak or peer.id==peer.room.owner)
        room=self.room_name(peer.room);self.grants[(room,peer.id)]=permitted
        token=jwt(self.key,self.secret,dict(roomJoin=True,room=room,canPublish=permitted,canSubscribe=True,canPublishData=False,canPublishSources=['microphone']),peer.id)
        return dict(type='voice_config',transport='livekit',url=self.url,token=token,identity=peer.id,room=room,bootstrap=self.bootstrap,ice_hosts=[self.turn_host],ice_servers=self.ice(peer.id))
    async def rpc(self,method,room,**fields):
        token=jwt(self.key,self.secret,dict(roomAdmin=True,room=room),ttl=60)
        def request():
            req=urllib.request.Request(self.api+'/twirp/livekit.RoomService/'+method,data=json.dumps(dict(room=room,**fields)).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=4) as response:return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code==404:return None  # A listener may not have connected yet.
                raise RuntimeError('Voice permission service unavailable') from None
        return await asyncio.to_thread(request)
    async def sync_room(self,room):
        name=self.room_name(room)
        for peer in list(room.peers.values()):
            key=(name,peer.id);allowed=bool(peer.can_speak or peer.id==room.owner)
            if key not in self.grants or self.grants[key]==allowed:continue
            await self.rpc('UpdateParticipant',name,identity=peer.id,permission=dict(canPublish=allowed,canSubscribe=True,canPublishData=False,canPublishSources=['MICROPHONE']))
            self.grants[key]=allowed
    async def permission(self,peer,allowed):
        room=self.room_name(peer.room)
        await self.rpc('UpdateParticipant',room,identity=peer.id,permission=dict(canPublish=bool(allowed),canSubscribe=True,canPublishData=False,canPublishSources=['MICROPHONE']))
        self.grants[(room,peer.id)]=bool(allowed)
    def remove(self,peer):
        if not peer.room:return
        room=self.room_name(peer.room);self.grants.pop((room,peer.id),None)
        task=asyncio.create_task(self.rpc('RemoveParticipant',room,identity=peer.id));self.tasks.add(task);self.removals[(room,peer.id)]=task
        def done(result):
            self.tasks.discard(result)
            key=(room,peer.id)
            if self.removals.get(key) is result:self.removals.pop(key,None)
            if not result.cancelled():result.exception()  # Consume without logging credentials.
        task.add_done_callback(done)
    async def wait_removed(self,peer):
        key=(self.room_name(peer.room),peer.id);task=self.removals.pop(key,None)
        if task:await asyncio.gather(task,return_exceptions=True)
    async def close(self):
        if self.tasks:await asyncio.gather(*self.tasks,return_exceptions=True)
