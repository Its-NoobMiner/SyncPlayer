import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';
import { Coordinator } from '../src/coordinator.js';

globalThis.location = { href: 'http://127.0.0.1/' };
const root = resolve(fileURLToPath(new URL('../..', import.meta.url)));
const python = process.env.SYNCPLAYER_PYTHON || '.venv/Scripts/python.exe';
const address = 'ws://127.0.0.1:18766';
const state = await mkdtemp(join(tmpdir(), 'sp-native-web-'));
const server = spawn(python, ['-m', 'syncplayer.server', '--host','127.0.0.1','--port','18766'], {
  cwd: root, env: { ...process.env, SYNCPLAYER_STATE_DIR: state }, windowsHide: true
});
let serverError = '';
server.stderr.on('data', bytes => serverError += bytes.toString());
let native, errors = '';
const web = new Coordinator();
const stream = [];
const listeners = new Set();
const nextNative = (predicate, timeout = 8000) => new Promise((resolve, reject) => {
  for (const msg of stream) if (predicate(msg)) return resolve(msg);
  const fn = msg => { if (predicate(msg)) { clearTimeout(timer); listeners.delete(fn); resolve(msg); } };
  const timer = setTimeout(() => { listeners.delete(fn); reject(new Error('Native timeout ' + errors)); }, timeout);
  listeners.add(fn);
});
const nextWeb = (type, predicate = () => true, timeout = 8000) => new Promise((resolve, reject) => {
  const timer = setTimeout(() => { unsubscribe(); reject(new Error('Web timeout ' + type)); }, timeout);
  const unsubscribe = web.on(type, msg => { if (!predicate(msg)) return; clearTimeout(timer); unsubscribe(); resolve(msg); });
});
function nativeSend(packet) { native.stdin.write(JSON.stringify(packet) + '\n'); }
try {
  let reachable = false;
  for (let i = 0; i < 90; i++) {
    if (server.exitCode !== null) throw new Error(serverError);
    try {
      const ws = new WebSocket(address);
      await new Promise((resolve, reject) => { ws.onopen = () => { ws.close(); resolve(); }; ws.onerror = reject; });
      reachable = true; break;
    } catch (_) { await delay(80); }
  }
  assert(reachable, 'Coordinator did not start');
  native = spawn(python, ['-u', 'web/tests/native-peer.py', address], {
    cwd: root, windowsHide: true, stdio: ['pipe','pipe','pipe'],
    env: { ...process.env, PYTHONPATH: [root, process.env.PYTHONPATH].filter(Boolean).join(process.platform === 'win32' ? ';' : ':') }
  });
  native.stderr.on('data', value => errors += value.toString());
  let buffer = '';
  native.stdout.on('data', data => {
    buffer += data.toString();
    while (buffer.includes('\n')) {
      const index = buffer.indexOf('\n'), line = buffer.slice(0, index);
      buffer = buffer.slice(index + 1);
      try {
        const packet = JSON.parse(line);
        stream.push(packet);
        for (const listener of [...listeners]) listener(packet);
      } catch (_) {}
    }
  });
  const joinedNative = await nextNative(msg => msg.type === 'joined');
  const joinedWeb = nextWeb('joined');
  web.connect({ url: address, name: 'Web Partner', code: joinedNative.room });
  await joinedWeb;
  const memberState = await nextWeb('state', msg => msg.members?.length === 2);
  assert.equal(memberState.members.find(m => m.id === joinedNative.id).client, 'windows');
  const nativeReceived = nextNative(msg => msg.type === 'chat' && msg.text === 'Hello native');
  web.chat('Hello native');
  await nativeReceived;
  const webReceived = nextWeb('chat', msg => msg.text === 'Hello browser');
  nativeSend({ type:'chat', id:'native-chat-123', text:'Hello browser' });
  await webReceived;
  const grant = nextWeb('state', msg => msg.members?.find(m => m.id === web.id)?.canControl);
  nativeSend({ type:'permissions', member:web.id, control:true, speak:false });
  await grant;
  const playable = nextWeb('state', msg => msg.playable);
  nativeSend({ type:'media', media:{ sha256:'a'.repeat(64), size:11112, duration:6 } });
  web.media({ sha256:'b'.repeat(64), size:10095, duration:6 });
  nativeSend({ type:'status', ready:true, rtt:0.1 });
  web.roomStatus(true);
  await playable;
  for (let i = 0; i < 4; i++) { web.ping(); await delay(100); }
  assert(web.clock.ready);
  const play = nextWeb('state', msg => msg.timeline?.some(t => t.playing));
  nativeSend({ type:'control', id:'native-play-123', action:'play', position:0 });
  await play;
  const seek = nextNative(msg => msg.type === 'state' && msg.timeline?.some(t => t.position > 2.4));
  web.playback('seek', 3);
  await seek;
  console.log('PASS native Windows connection.py + browser coordinator: join, member identity, bidirectional chat, permissions, different encodes, play and seek.');
} finally {
  web.close();
  if (native) native.kill();
  server.kill();
  await delay(250);
  await rm(state, { recursive:true, force:true, maxRetries:4, retryDelay:100 });
}
