/* Audio only. The room server supplies every endpoint; no cloud/STUN discovery. */
(() => {
  const LK=window.LivekitClient;
  let room=null,epoch=0,microphone=false,deafened=false,input='',output='',bridge=null,tone=null,qa=false;
  let queue=Promise.resolve(),wantedMicrophone=false;
  const gains=new Map(),elements=new Map();
  const emit=(type,data={})=>bridge?.publish(JSON.stringify({type,...data}));
  const applyGain=id=>{for(const e of elements.get(id)||[])e.volume=deafened?0:Math.min(1,(gains.get(id)??100)/100)};
  async function devices(){
    const list=await navigator.mediaDevices.enumerateDevices();
    emit('devices',{devices:list.filter(d=>['audioinput','audiooutput'].includes(d.kind)).map(d=>({id:d.deviceId,kind:d.kind,label:d.label||d.kind}))});
  }
  async function capture(){
    if(!room)return;
    if(microphone&&!room.localParticipant.permissions?.canPublish){microphone=false;emit('microphone',{active:false});return;}
    await room.localParticipant.setMicrophoneEnabled(microphone,{deviceId:input||undefined,echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1},{audioPreset:LK.AudioPresets.speech,dtx:true,red:true});
    emit('microphone',{active:microphone});await devices();
  }
  async function command(c){
    try {
      if(c.type==='connect'){
        const current=++epoch;await room?.disconnect();microphone=false;
        if(tone){tone.oscillator.stop();await tone.context.close();tone=null;}
        for(const entries of elements.values())entries.forEach(e=>e.remove());elements.clear();
        window.voicePolicy.configure(c.iceHosts||[]);
        const rtcConfig=window.voicePolicy.validate({iceServers:c.iceServers});qa=!!c.qa;
        room=new LK.Room({adaptiveStream:false,dynacast:false,disconnectOnPageLeave:true,publishDefaults:{audioPreset:LK.AudioPresets.speech,dtx:true}});
        room.on(LK.RoomEvent.TrackSubscribed,(track,publication,participant)=>{
          if(current!==epoch)return;
          if(track.kind!=='audio')return;emit('subscribed',{identity:participant.identity});
          const element=track.attach();element.autoplay=true;document.body.appendChild(element);
          const entries=elements.get(participant.identity)||[];entries.push(element);elements.set(participant.identity,entries);
          if(output&&element.setSinkId)element.setSinkId(output).catch(()=>emit('error',{message:'Voice output unavailable'}));
          applyGain(participant.identity);
          const currentEpoch=epoch;
          const statsTimer=setInterval(async()=>{
            if(currentEpoch!==epoch){clearInterval(statsTimer);return;}
            try {const report=await track.getRTCStatsReport();let packets=0,bytes=0,jitter=0;
              report?.forEach(stat=>{if(stat.type==='inbound-rtp'){packets+=stat.packetsReceived||0;bytes+=stat.bytesReceived||0;jitter=Math.max(jitter,stat.jitter||0)}});
              emit('stats',{stats:{received_packets:packets,received_bytes:bytes,jitter_ms:jitter*1000}});
            }catch(_){}
          },500);
        });
        room.on(LK.RoomEvent.TrackUnsubscribed,track=>track.detach().forEach(e=>e.remove()));
        room.on(LK.RoomEvent.Reconnecting,()=>{if(current===epoch)emit('status',{ready:false,reconnecting:true})});
        room.on(LK.RoomEvent.Reconnected,()=>{if(current!==epoch)return;emit('status',{ready:true});microphone=wantedMicrophone;capture().catch(()=>emit('microphone',{active:false}))});
        room.on(LK.RoomEvent.Disconnected,()=>{if(current===epoch)emit('status',{ready:false})});
        await room.connect(c.url,c.token,{autoSubscribe:true,rtcConfig});
        if(current!==epoch)return;
        await room.startAudio();emit('status',{ready:true});await devices();
      }else if(c.type==='mic'){microphone=wantedMicrophone;await capture();}
      else if(c.type==='deafen'){deafened=!!c.value;for(const id of elements.keys())applyGain(id);}
      else if(c.type==='gain'){gains.set(c.member,Math.max(0,Math.min(100,c.value)));applyGain(c.member);}
      else if(c.type==='devices'){
        input=c.input||'';output=c.output||'';
        if(room&&input&&microphone)await room.switchActiveDevice('audioinput',input);
        if(room&&output)await room.switchActiveDevice('audiooutput',output);
        await devices();
      }else if(c.type==='disconnect'){++epoch;microphone=false;await room?.disconnect();room=null;if(tone){tone.oscillator.stop();await tone.context.close();tone=null;}for(const entries of elements.values())entries.forEach(e=>e.remove());elements.clear();emit('status',{ready:false});}
      else if(c.type==='test-tone'&&qa&&room){
        // Only a synthetic track; this command never opens a microphone.
        const context=new AudioContext({sampleRate:48000}),oscillator=context.createOscillator(),target=context.createMediaStreamDestination();
        oscillator.frequency.value=440;oscillator.connect(target);oscillator.start();
        await room.localParticipant.publishTrack(target.stream.getAudioTracks()[0],{source:LK.Track.Source.Microphone,audioPreset:LK.AudioPresets.speech});
        tone={context,oscillator};emit('tone',{published:true});
      }
    }catch(error){emit('error',{message:'Voice connection or audio device unavailable'});if(c.type==='mic'){microphone=false;emit('microphone',{active:false});}}
  }
  window.voice={command(c){
    if(c.type==='mic')wantedMicrophone=!!c.active;
    if(c.type==='connect'||c.type==='disconnect')wantedMicrophone=false;
    // Serialize disconnect/connect and device operations; an old async leave
    // must never clear the newly joined room. Fast mute supersedes queued on.
    queue=queue.then(()=>command(c));return queue;
  }};
  new QWebChannel(qt.webChannelTransport,channel=>{bridge=channel.objects.voiceBridge;emit('ready')});
})();
