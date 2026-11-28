export class Voice extends EventTarget {
  constructor(){super();this.generation=0;this.audio=new Map();this.gains=new Map();this.mic=false;this.deaf=false;this.input='';this.output='';}
  emit(type,data={}){this.dispatchEvent(new CustomEvent(type,{detail:data}));}
  async connect(config){
    const generation=++this.generation;await this.disconnect(false);if(generation!==this.generation)return;
    const LK=window.LivekitClient;
    if(!LK||config.transport!=='livekit'||typeof window.RTCPeerConnection!=='function'){this.emit('connection-failed');return;}
    try {
    window.voicePolicy.configure(config.ice_hosts||[]);
    const rtcConfig=window.voicePolicy.validate({iceServers:config.ice_servers});
    const room=new LK.Room({adaptiveStream:false,dynacast:false,disconnectOnPageLeave:true,publishDefaults:{audioPreset:LK.AudioPresets.speech,dtx:true}});this.room=room;
    room.on(LK.RoomEvent.TrackSubscribed,(track,publication,participant)=>{
      if(generation!==this.generation||track.kind!=='audio')return;
      const element=track.attach();element.autoplay=true;element.hidden=true;document.body.append(element);
      const list=this.audio.get(participant.identity)||[];list.push(element);this.audio.set(participant.identity,list);this.apply(participant.identity);
      if(this.output&&element.setSinkId)element.setSinkId(this.output).catch(()=>{});
      element.play().catch(()=>this.emit('unlock'));
    });
    room.on(LK.RoomEvent.TrackUnsubscribed,track=>{const detached=track.detach();for(const el of detached)el.remove();for(const [id,list] of this.audio){const remaining=list.filter(el=>!detached.includes(el));if(remaining.length)this.audio.set(id,remaining);else this.audio.delete(id);}});
    room.on(LK.RoomEvent.LocalTrackUnpublished,()=>{this.mic=false;this.emit('change');});
    room.on(LK.RoomEvent.Reconnecting,()=>{
      if(this.room!==room||generation!==this.generation)return;
      this.ready=false;this.emit('change');
    });
    room.on(LK.RoomEvent.Reconnected,()=>{
      if(this.room!==room||generation!==this.generation)return;
      this.ready=true;this.emit('change');this.unlock();
    });
    room.on(LK.RoomEvent.Disconnected,()=>{
      if(this.room!==room||generation!==this.generation)return;
      this.mic=false;this.pendingMic=false;this.wantMic=false;this.micRequest=(this.micRequest||0)+1;
      this.ready=false;this.emit('change');this.emit('connection-failed');
    });
    await room.connect(config.url,config.token,{autoSubscribe:true,rtcConfig});if(generation!==this.generation){await room.disconnect();return;}this.ready=true;this.emit('change');await this.unlock();}
    catch {if(generation===this.generation){this.ready=false;this.emit('connection-failed');}}
  }
  async unlock(){if(!this.room||!this.ready)return false;try{await this.room.startAudio();for(const list of this.audio.values())for(const e of list)await e.play();this.emit('unlocked');return true;}catch{this.emit('unlock');return false;}}
  async microphone(active){
    if(!this.room||!this.ready)return false;
    this.wantMic=active;this.pendingMic=active;const request=this.micRequest=(this.micRequest||0)+1;
    const room=this.room,generation=this.generation;this.emit('change');
    try {await room.localParticipant.setMicrophoneEnabled(active,{deviceId:this.input||undefined,echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1});if(room!==this.room||generation!==this.generation)return false;if(request!==this.micRequest){if(!this.wantMic)await room.localParticipant.setMicrophoneEnabled(false);return false;}this.pendingMic=false;this.mic=active;this.emit('change');return true;}catch{if(request===this.micRequest){this.pendingMic=false;this.mic=false;this.emit('change');this.emit('error');}return false;}
  }
  apply(id){for(const e of this.audio.get(id)||[]){e.muted=this.deaf||(this.gains.get(id)??100)===0;e.volume=(this.gains.get(id)??100)/100;}}
  deafen(value){this.deaf=value;for(const id of this.audio.keys())this.apply(id);this.emit('change');}
  gain(id,value){this.gains.set(id,Math.max(0,Math.min(100,value)));this.apply(id);}
  async devices(){return await navigator.mediaDevices?.enumerateDevices()||[];}
  async selectInput(id){this.input=id;if(this.mic)await this.room?.switchActiveDevice('audioinput',id);}
  async selectOutput(id){this.output=id;for(const list of this.audio.values())for(const e of list)if(e.setSinkId)await e.setSinkId(id);}
  async disconnect(invalidate=true){if(invalidate)++this.generation;this.wantMic=false;this.pendingMic=false;this.micRequest=(this.micRequest||0)+1;const room=this.room;this.room=null;this.ready=false;this.mic=false;for(const list of this.audio.values())for(const e of list)e.remove();this.audio.clear();await room?.disconnect().catch(()=>{});this.emit('change');}
}
