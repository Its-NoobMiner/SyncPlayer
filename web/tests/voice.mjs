import assert from 'node:assert/strict';
import {Voice} from '../src/voice.js';
let micCalls=[],starts=0,resolveEnable;
class Room {
  constructor(){this.localParticipant={setMicrophoneEnabled:async active=>{micCalls.push(active);if(active)await new Promise(resolve=>resolveEnable=resolve);}};}
  events=new Map();
  on(event,handler){this.events.set(event,handler);}
  async connect(){} async disconnect(){} async startAudio(){starts++;}
}
globalThis.window={RTCPeerConnection:class{},LivekitClient:{Room,RoomEvent:{Reconnecting:"reconnecting",Reconnected:"reconnected",Disconnected:"disconnected"},AudioPresets:{}},voicePolicy:{configure(){},validate(config){return config;}}};
const voice=new Voice();await voice.connect({transport:'livekit',ice_hosts:['own.test'],ice_servers:[{urls:'stun:own.test'}]});
assert.equal(starts,1);assert.deepEqual(micCalls,[],'Connecting/listening must never request microphone capture');
await voice.unlock();assert.deepEqual(micCalls,[]);
const enable=voice.microphone(true);await voice.microphone(false);resolveEnable();await enable;
assert.equal(voice.mic,false,'Cancel during permission wait must win');assert.equal(micCalls.at(-1),false);
const element={muted:false,volume:1,remove(){}};voice.audio.set('member',[element]);voice.deafen(true);assert(element.muted);voice.deafen(false);assert.equal(element.muted,false);voice.gain('member',0);assert(element.muted);
const session=voice.room;
let failures=0;
voice.addEventListener('connection-failed',()=>failures++);
session.events.get('reconnecting')();
assert.equal(voice.ready,false);
assert.equal(failures,0,'LiveKit recovery must run before requesting a replacement session');
session.events.get('reconnected')();
assert.equal(voice.ready,true);
session.events.get('disconnected')();
assert.equal(voice.ready,false);
assert.equal(failures,1,'A terminal disconnect requests recovery');
assert.equal(micCalls.at(-1),false,'Voice recovery must not enable the microphone');
await voice.disconnect();assert.equal(await voice.unlock(),false,'Audio unlock cannot report success without a connected room');
session.events.get('disconnected')();assert.equal(failures,1,'Leaving must ignore stale disconnect events');
console.log('PASS voice adapter: connect/listen never captures; cancel wins over pending mic enable; deafen and zero gain use actual mute. No real microphone was opened.');
