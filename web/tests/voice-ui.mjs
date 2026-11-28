import assert from 'node:assert/strict';
import { VoiceService } from '../src/voice.js';

const events = [];
const voice = new VoiceService((type) => events.push(type));
let startCalls = 0;
let micCalls = 0;
voice.room = {
  async startAudio() { startCalls++; },
  localParticipant: { async setMicrophoneEnabled() { micCalls++; } }
};
assert.equal(await voice.unlockAudio(), true);
assert.equal(startCalls, 1);
assert.equal(micCalls, 0, 'Listening to peers must not enable the microphone');
assert(events.includes('audioUnlocked'));

const element = { muted: false, volume: 1 };
voice.audio.set('peer', [element]);
voice.setMemberGain('peer', 35);
assert.equal(element.volume, .35);
voice.setDeafened(true);
assert.equal(element.muted, true, 'Deafen must use muted for iOS Safari');
voice.setDeafened(false);
assert.equal(element.muted, false);
voice.setMemberGain('peer', 0);
assert.equal(element.muted, true, 'Zero volume must mute even on Safari');

voice.room.startAudio = async () => { throw new Error('autoplay denied'); };
assert.equal(await voice.unlockAudio(), false);
assert(events.includes('audioGestureRequired'));
assert.equal(micCalls, 0);
console.log('PASS room-audio gesture unlock does not publish microphone; iOS deafen uses muted.');
