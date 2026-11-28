/* Real v1 coordinator integration: two browser WebSocket peers, no production server. */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';
import { Coordinator } from '../src/coordinator.js';

globalThis.location = { href: 'http://127.0.0.1/' };
const url = 'ws://127.0.0.1:18765';
const directory = await mkdtemp(join(tmpdir(), 'syncplayer-web-test-'));
const projectRoot = resolve(fileURLToPath(new URL('../..', import.meta.url)));
const python = process.env.SYNCPLAYER_PYTHON || '.venv/Scripts/python.exe';
const child = spawn(python, ['-m', 'syncplayer.server', '--host', '127.0.0.1', '--port', '18765'], {
  cwd: projectRoot, env: { ...process.env, SYNCPLAYER_STATE_DIR: directory }, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true
});
let serverError = '';
child.stderr.on('data', bytes => { serverError += bytes.toString(); });
const alice = new Coordinator(), bob = new Coordinator();
const wait = (client, type, timeout = 9000) => new Promise((resolve, reject) => {
  const timer = setTimeout(() => { unsubscribe(); reject(new Error('Timeout waiting for ' + type + '; ' + serverError)); }, timeout);
  const unsubscribe = client.on(type, packet => { clearTimeout(timer); unsubscribe(); resolve(packet); });
});
async function waitForServer() {
  for (let i = 0; i < 100; i++) {
    if (child.exitCode !== null) throw new Error(serverError || 'Coordinator stopped');
    try {
      const socket = new WebSocket(url);
      await new Promise((resolve, reject) => {
        socket.onopen = () => { socket.close(); resolve(); };
        socket.onerror = reject;
      });
      return;
    } catch (_) { await delay(80); }
  }
  throw new Error('Coordinator did not start: ' + serverError);
}
try {
  await waitForServer();
  const hostJoined = wait(alice, 'joined');
  alice.connect({ url, name: 'Web Alice', create: true, public: true, capacity: 3 });
  const host = await hostJoined;
  assert.match(host.room, /^[A-Z2-9]{10}$/);
  const rooms = await Coordinator.directory(url);
  assert(rooms.rooms.some(item => item.room === host.room && item.public));
  const pending = wait(bob, 'join_pending');
  bob.connect({ url, name: 'Web Bob', code: host.room });
  const request = await pending;
  const hostState = await wait(alice, 'state');
  assert.equal(hostState.joinRequests.length, 1);
  const joined = wait(bob, 'joined');
  alice.admit(request.requestId, true);
  await joined;
  const paired = await wait(alice, 'state');
  assert.equal(paired.members.length, 2);
  const target = paired.members.find(item => item.id === bob.id);
  assert.equal(target.canControl, false);
  const rejected = wait(bob, 'error');
  bob.send('control', { id: crypto.randomUUID(), action: 'seek', position: 30 });
  assert.match((await rejected).message, /viewer|host controls|permission/i);
  const updated = wait(bob, 'state');
  alice.permissions(bob.id, true, true);
  assert((await updated).members.find(item => item.id === bob.id).canControl);
  const chat = wait(bob, 'chat');
  alice.chat('Hello from web');
  assert.equal((await chat).text, 'Hello from web');
  // Both clients publish distinct encodes with equal displayed durations.
  const aHash = 'a'.repeat(64), bHash = 'b'.repeat(64);
  alice.media({ sha256: aHash, size: 10000, duration: 123.8 });
  bob.media({ sha256: bHash, size: 20000, duration: 123.2 });
  alice.roomStatus(true);
  bob.roomStatus(true);
  await delay(150);
  for (let i = 0; i < 5; i++) { alice.ping(); bob.ping(); await delay(100); }
  assert(alice.clock.ready && bob.clock.ready);
  const state = wait(bob, 'state');
  alice.playback('play');
  assert((await state).timeline.some(entry => entry.playing));
  console.log('PASS two browser WebSockets: public admission, permissions, rejected guest seek, chat, differing encodes with equal duration, shared play.');
} finally {
  alice.close(); bob.close(); child.kill();
  await rm(directory, { recursive: true, force: true, maxRetries: 4, retryDelay: 100 });
}
