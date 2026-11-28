import assert from 'node:assert/strict';
import { RequestGate, Coordinator } from '../src/coordinator.js';

const gate = new RequestGate();
for (let i = 0; i < 20; i++) assert(gate.allow('local:menu'));
assert.equal(gate.actions.size, 0, 'Local controls never accumulate attempts');
const coordinator = new Coordinator();
coordinator.clock.samples = [[0,0],[0,0],[0,0]];
const messages = [];
coordinator.send = (type, payload) => { messages.push({type,...payload}); return true; };
for (let i = 0; i < 6; i++) coordinator.playback('seek', i);
assert.equal(coordinator.playback('seek', 20), false, 'Discrete seek burst is blocked');
assert(coordinator.seekTimeline(25), 'Timeline drag stays responsive during discrete seek cooldown');
assert.equal(messages.at(-1).position, 25);
assert.equal(messages.at(-1).action, 'seek');
assert(coordinator.playback('pause'), 'A seek cooldown must not block the transport action');
console.log('PASS request-only guard: local actions stay free; timeline drag remains responsive during seek cooldown.');
