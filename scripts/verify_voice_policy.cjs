/* No network: exercise the actual browser policy, including SDK reconfiguration. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Native {constructor(config){this.config=config;}setConfiguration(config){this.config=config;}}
const sandbox={window:{RTCPeerConnection:Native}};
vm.runInNewContext(fs.readFileSync('assets/VoicePolicy.js','utf8'),sandbox);
const w=sandbox.window;w.voicePolicy.configure(['turn.owned.test']);
const own={iceServers:[{urls:['stun:turn.owned.test:3478','turns:turn.owned.test:443?transport=tcp'],username:'user',credential:'secret'}]};
const peer=new w.RTCPeerConnection(own);
for(const invalid of [{},{iceServers:[]},{iceServers:[{urls:'stun:stun.l.google.com:19302'}]},{iceServers:[{urls:['stun:turn.owned.test:3478','turns:external.test:443']}]}]){
  assert.throws(()=>new w.RTCPeerConnection(invalid));
  assert.throws(()=>peer.setConfiguration(invalid));
}
peer.setConfiguration(own);console.log('PASS: empty, public and mixed ICE lists rejected; own STUN/TURN accepted.');
