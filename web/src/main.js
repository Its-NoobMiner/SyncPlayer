import { Coordinator } from './coordinator.js';
import { BrowserMedia, parseSrt } from './media.js';
import { VoiceService } from './voice.js';
import { applyLanguage } from './locale.js';
import { createNotices } from './notices.js';

const $ = id => document.getElementById(id);
const on = (id, event, callback) => $(id)?.addEventListener(event, callback);
const setText = (id, content) => {
  const element = $(id);
  if (element && element.textContent !== String(content)) element.textContent = content;
};
const visible = (id, show) => { if ($(id)) $(id).hidden = !show; };
function connectionStatus(text, connected = false) {
  setText('connection-status-text', text);
  setText('room-connection', text);
  const dot = $('connection-status')?.querySelector('.status-dot');
  dot?.classList.toggle('status-dot--offline', !connected);
  dot?.classList.toggle('status-dot--online', connected);
  const roomDot = $('room-sidebar')?.querySelector('.sidebar-foot .status-dot');
  roomDot?.classList.toggle('status-dot--offline', !connected);
  roomDot?.classList.toggle('status-dot--online', connected);
}
function dialog(id, show) {
  const element = $(id);
  if (!element) return;
  if (typeof element.showModal === 'function') {
    if (show && !element.open) element.showModal();
    else if (!show && element.open) element.close();
  } else element.hidden = !show;
}
const sharedCopy = new Map();
const t = (fa, en) => sharedCopy.get(fa)?.[language] || (language === 'fa' ? fa : en);
const formatTime = seconds => {
  const value = Math.max(0, Math.floor(Number(seconds) || 0));
  return [Math.floor(value / 3600), Math.floor(value / 60) % 60, value % 60].map(x => String(x).padStart(2, '0')).join(':');
};
let language = localStorage.getItem('syncplayer-language') || 'fa';
const saved = key => localStorage.getItem('syncplayer-' + key) || '';
const store = (key, value) => localStorage.setItem('syncplayer-' + key, value);
const notice = createNotices($('toast-stack'), () => t('بستن اعلان', 'Dismiss notification'));
const coordinator = new Coordinator({ onCooldown: () => notice(t('زیاد تلاش کردی، یه دقیقه دیگه امتحان کن.', 'Too many tries. Try again in a minute.')) });
const video = $('video-element') || document.createElement('video');
const media = new BrowserMedia(video, { onReady: duration => { durationReady = duration; publishIfReady(); }, onError: message => { mediaError = message; notice(message, 'error'); status(true); }, onPlaybackBlocked: () => visible('playback-unlock', true), onTrackChange: renderTracks });
const voice = new VoiceService((type, value) => {
  if (type === 'error') notice(value.message, 'error');
  if (type === 'status') { voiceReady = Boolean(value.ready); if (!voiceReady) voiceNeedsGesture = false; renderVoice(); }
  if (type === 'microphone') { micActive = Boolean(value.active); renderVoice(); coordinator.voiceActive(micActive); }
  if (type === 'audioGestureRequired') { voiceNeedsGesture = true; renderVoice(); notice(t('برای شنیدن صدای اعضا روی دکمهٔ صدا بزن.', 'Tap the room audio button to hear other members.')); }
  if (type === 'audioUnlocked') { voiceNeedsGesture = false; renderVoice(); }
});
let voiceReady = false, micActive = false, deafened = false, voiceNeedsGesture = false;
let roomState = null, localFile = null, localSourceUrl = '', mediaInfo = null;
let mediaError = '', durationReady = 0, published = false, prepare = -1, selection = '', lastStatus = 0, lastReady = null;
let aligned = false, lastRevision = null, manualPause = false, lastSelectionGeneration = 0, pendingSharedMovie = false;
let pendingChat = null, reply = null, chats = [], pendingRoom = '', directoryPage = 0;
let selectedMember = '';
let lastRoomRenderKey = '';
let captions = [], subtitleFileUrl = '', movieVolume = Number(saved('volume') || 80), previousVolume = Number(saved('last-volume') || saved('volume') || 80);
let zoom = 1, fitMode = 'fit', brightness = 1, draggingSeek = false, activeMediaKind = 'file', sourcePersonal = false;
let previousTouch = null, suppressClick = false;
let feedbackTimer = 0, bufferingTimer = 0;
function feedback(message) {
  setText('player-feedback-text', message);
  visible('player-feedback', true);
  clearTimeout(feedbackTimer);
  feedbackTimer = setTimeout(() => visible('player-feedback', false), 900);
}
function clearBuffering() {
  clearTimeout(bufferingTimer);
  visible('player-buffering', false);
}
function bufferIfNeeded() {
  clearTimeout(bufferingTimer);
  bufferingTimer = setTimeout(() => {
    const latest = roomState?.timeline?.at(-1);
    visible('player-buffering', Boolean(coordinator.room && latest?.playing && video.readyState < HTMLMediaElement.HAVE_FUTURE_DATA));
  }, 250);
}
video.addEventListener('waiting', bufferIfNeeded);
video.addEventListener('stalled', bufferIfNeeded);
video.addEventListener('seeking', bufferIfNeeded);
for (const name of ['playing', 'canplay', 'seeked', 'pause', 'emptied']) video.addEventListener(name, clearBuffering);
const defaultServer = location.hostname && location.hostname !== 'localhost' && location.hostname !== '127.0.0.1'
  ? `wss://${location.host}/ws` : 'wss://sync.sculkmc.ir';
if ($('server-input')) $('server-input').value = saved('server') || defaultServer;
if ($('name-input')) $('name-input').value = saved('name');
if ($('room-code-input')) $('room-code-input').value = saved('room');
if ($('volume-slider')) $('volume-slider').value = movieVolume;
video.volume = movieVolume / 100;

function setLanguage(next) {
  language = next === 'en' ? 'en' : 'fa';
  store('language', language);
  closePlayerMenus();
  document.documentElement.lang = language;
  document.documentElement.dir = language === 'fa' ? 'rtl' : 'ltr';
  document.body.classList.toggle('english', language === 'en');
  $('movie-frame')?.setAttribute('data-drop-label', t('فایل ویدیو رو اینجا رها کن', 'Drop a video here'));
  for (const close of document.querySelectorAll('.glass-toast > button')) close.setAttribute('aria-label', t('بستن اعلان', 'Dismiss notification'));
  for (const element of document.querySelectorAll('[data-fa][data-en]')) element.textContent = element.dataset[language];
  applyLanguage(language, window.syncPlayerStrings);
  // Keep the globe SVG intact: replacing a button's textContent destroys its icon.
  const languageButton = $('language-toggle');
  if (languageButton) {
    languageButton.setAttribute('aria-label', t('تغییر زبان به انگلیسی', 'Switch to Persian'));
    languageButton.setAttribute('title', t('English', 'فارسی'));
  }
  setText('playback-unlock', t('برای شروع پخش لمس کن', 'Tap to start playback'));
  for (const card of document.querySelectorAll('.directory-room')) {
    const label = card.querySelector('.directory-room__state');
    if (label) label.textContent = card.disabled ? t('پر شده', 'Full') : t('درخواست ورود', 'Request to join');
  }
  renderChat();
  renderVoice();
  renderRoom(true);
}
setLanguage(language);
async function loadSharedCatalog() {
  try {
    const response = await fetch('/strings.json' + new URL(import.meta.url).search);
    if (response.ok) { window.syncPlayerStrings = await response.json(); for (const item of Object.values(window.syncPlayerStrings)) if (item?.fa && item?.en) sharedCopy.set(item.fa, item); applyLanguage(language, window.syncPlayerStrings); }
  } catch (_) {}
}
loadSharedCatalog();
function currentTicket(server, code) { return saved(`ticket:${server}:${code.toUpperCase()}`); }
function serverUrl() {
  const address = $('server-input')?.value.trim() || defaultServer;
  return new URL(address, location.href).href;
}
function connect(create = false, overrideCode = '') {
  try {
    const url = serverUrl(), name = $('name-input')?.value.trim() || '';
    const code = overrideCode || $('room-code-input')?.value.trim().toUpperCase() || '';
    if (!create && !code) throw new Error(t('کد اتاق رو بنویس.', 'Enter a room code.'));
    const capacity = Number($('capacity-input')?.value || 8);
    const isPublic = Boolean($('public-switch')?.checked);
    if (!coordinator.connect({ url, name, code, create, capacity, public: isPublic, resume: currentTicket(url, code) })) return;
    store('name', name); store('server', url); if (code) store('room', code);
    pendingRoom = code; visible('waiting-approval', false);
    connectionStatus(t('در حال اتصال...', 'Connecting...'));
  } catch (error) { notice(error.message, 'error'); }
}
on('create-room', 'click', () => connect(true));
on('join-room', 'click', () => connect(false));
on('lobby-form', 'submit', event => {
  event.preventDefault();
  connect(Boolean($('mode-create')?.classList.contains('is-active')));
});
on('cancel-join', 'click', leave);
on('leave-room', 'click', leave);
on('refresh-rooms', 'click', () => directory(true));
on('copy-room-code', 'click', async () => {
  try { await navigator.clipboard.writeText(coordinator.room); notice(t('کد اتاق کپی شد.', 'Room code copied.')); }
  catch (_) { notice(coordinator.room); }
});
function selectLobbyMode(mode) {
  const creating = mode === 'create';
  visible('join-options', !creating);
  visible('create-options', creating);
  for (const [id, active] of [['mode-create', creating], ['mode-join', !creating]]) {
    const button = $(id);
    button?.classList.toggle('is-active', active);
    button?.setAttribute('aria-selected', String(active));
    button && (button.tabIndex = active ? 0 : -1);
  }
}
on('mode-join', 'click', () => selectLobbyMode('join'));
on('mode-create', 'click', () => selectLobbyMode('create'));
on('language-toggle', 'click', () => setLanguage(language === 'fa' ? 'en' : 'fa'));
on('capacity-input', 'input', event => setText('capacity-value', event.target.value + t(' نفر', ' people')));
async function directory(userInitiated = false, page = 0) {
  try {
    if (userInitiated && !coordinator.gate.allow('request:directory')) return;
    const refresh = $('refresh-rooms');
    if (refresh) refresh.disabled = true;
    const data = await Coordinator.directory(serverUrl(), page);
    const list = $('public-rooms');
    if (!list) return;
    if (page === 0) list.replaceChildren();
    for (const item of data.rooms || []) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'directory-room';
      button.disabled = item.full;
      const icon = document.createElement('span');
      icon.className = 'directory-room__icon';
      icon.setAttribute('aria-hidden', 'true');
      icon.innerHTML = '<svg class="icon"><use href="#i-people"></use></svg>';
      const details = document.createElement('span');
      details.className = 'directory-room__details';
      const title = document.createElement('strong');
      title.textContent = item.creator || t('اتاق تماشا', 'Watch room');
      const code = document.createElement('small');
      code.textContent = item.room;
      details.append(title, code);
      const count = document.createElement('span');
      count.className = 'directory-room__count';
      count.textContent = `${item.count}/${item.capacity}`;
      const state = document.createElement('span');
      state.className = 'directory-room__state';
      state.textContent = item.full ? t('پر شده', 'Full') : t('درخواست ورود', 'Request to join');
      count.append(state);
      button.append(icon, details, count);
      button.addEventListener('click', () => { $('room-code-input').value = item.room; connect(false, item.room); });
      list.append(button);
    }
    visible('public-rooms-empty', !list.childElementCount);
    visible('load-more-rooms', Boolean(data.more));
    directoryPage = page;
    setText('public-count', String(list.childElementCount));
  } catch (error) {
    if (userInitiated) notice(error.message, 'error');
  } finally {
    const refresh = $('refresh-rooms');
    if (refresh) refresh.disabled = false;
  }
}
directory();
if (saved('room')) {
  visible('recent-room', true);
  setText('recent-room-name', saved('room'));
}
on('load-more-rooms', 'click', () => directory(true, directoryPage + 1));
on('recent-room-rejoin', 'click', () => {
  selectLobbyMode('join');
  if ($('room-code-input')) $('room-code-input').value = saved('room');
  connect(false, saved('room'));
});
function leave() {
  coordinator.voiceActive(false);
  voice.disconnect();
  coordinator.close();
  media.clear();
  clearBuffering();
  visible('playback-unlock', false);
  zoom = 1; fitMode = 'fit'; brightness = 1; applyZoom();
  localFile = null; mediaInfo = null; roomState = null; pendingChat = null; reply = null;
  lastRoomRenderKey = '';
  captions = []; durationReady = 0; selection = ''; published = false; prepare = -1;
  lastRevision = null; aligned = false; pendingSharedMovie = false;
  visible('view-lobby', true); visible('view-room', false); visible('waiting-approval', false);
  if ($('chat-input')) $('chat-input').disabled = true;
  if ($('chat-send')) $('chat-send').disabled = true;
  connectionStatus(t('آماده', 'Ready'));
  visible('header-voice-controls', false);
  visible('mobile-room-toggle', false);
  $('room-sidebar')?.classList.remove('open');
  visible('mobile-sidebar-scrim', false);
  visible('recent-room', Boolean(saved('room')));
  setText('recent-room-name', saved('room'));
  directory();
}
function renderVoice() {
  const mic = $('mic-toggle');
  if (mic) { mic.classList.toggle('active', micActive); mic.setAttribute('aria-pressed', String(micActive)); }
  const deaf = $('deafen-toggle');
  if (deaf) { deaf.classList.toggle('active', deafened); deaf.setAttribute('aria-pressed', String(deafened)); }
  visible('voice-unlock', voiceReady && voiceNeedsGesture);
  setText('voice-status', voiceReady ? t('وویس وصله', 'Voice connected') : t('وویس قطع', 'Voice offline'));
}
on('voice-unlock', 'click', async () => {
  if (await voice.unlockAudio()) {
    voiceNeedsGesture = false;
    renderVoice();
  } else notice(t('مرورگر اجازهٔ پخش صدای اتاق نداد.', 'The browser blocked room audio.'), 'error');
});
on('mic-toggle', 'click', async () => {
  voice.room?.startAudio().catch(() => {});
  if (!micActive && (!voiceReady || !myMember()?.canSpeak)) { notice(t('اجازهٔ صحبت نداری یا وویس وصل نیست.', 'Voice is unavailable or you cannot speak.')); return; }
  await voice.enableMicrophone(!micActive);
});
on('deafen-toggle', 'click', () => { voice.room?.startAudio().catch(() => {}); deafened = !deafened; voice.setDeafened(deafened); renderVoice(); });
function myMember() { return roomState?.members?.find(member => member.id === coordinator.id); }
function canControl() { return Boolean(myMember()?.canControl); }
function renderRoom(force = false) {
  if (!roomState) return;
  const snapshot = JSON.stringify({
    room: coordinator.room, language, owner: roomState.owner, capacity: roomState.capacity,
    playable: roomState.playable, requests: (roomState.joinRequests || []).map(request => [request.id, request.name]),
    members: (roomState.members || []).map(member => [member.id, member.name, member.ready, member.canControl, member.canSpeak, member.voiceActive, member.owner, member.client])
  });
  if (!force && snapshot === lastRoomRenderKey) return;
  lastRoomRenderKey = snapshot;
  setText('room-code-display', coordinator.room);
  setText('room-name', coordinator.room);
  setText('room-status', roomState.playable ? t('همه آماده‌ان', 'Everyone is ready') : t('منتظر آماده‌شدن اعضا', 'Waiting for members'));
  setText('player-ready', roomState.playable ? t('آماده', 'Ready') : t('در انتظار فیلم', 'Waiting for movie'));
  setText('member-count', `${roomState.members.length}/${roomState.capacity}`);
  setText('ready-count', `${roomState.members.filter(m => m.ready).length} ${t('نفر', 'ready')}`);
  setText('join-request-count', String(roomState.joinRequests?.length || 0));
  visible('join-requests-button', Boolean(roomState.joinRequests?.length));
  visible('join-requests-empty', !(roomState.joinRequests?.length));
  visible('members-empty', !(roomState.members?.length));
  if ($('mobile-request-dot')) $('mobile-request-dot').hidden = !(roomState.joinRequests?.length > 0);
  const list = $('member-list');
  if (list) {
    list.replaceChildren();
    for (const member of roomState.members || []) {
      const entry = document.createElement('li');
      entry.className = 'member-row member-card';
      const name = document.createElement('span');
      name.textContent = `${member.name}${member.id === coordinator.id ? t(' (تو)', ' (you)') : ''}${member.owner ? ' ★' : ''}`;
      const status = document.createElement('span');
      status.textContent = `${member.ready ? '✓' : '○'}  ${member.voiceActive ? '🎙' : ''}`;
      entry.append(name, status);
      name.tabIndex = 0;
      name.className = 'member-name-action';
      name.setAttribute('role', 'button');
      name.title = t('تنظیمات این عضو', 'Member settings');
      name.onclick = () => showMember(member.id);
      name.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); showMember(member.id); } };
      if (roomState.owner === coordinator.id && member.id !== coordinator.id) {
        for (const [field, label] of [['canControl', t('کنترل', 'Control')], ['canSpeak', t('صحبت', 'Speak')]]) {
          const wrapper = document.createElement('label'), check = document.createElement('input');
          check.type = 'checkbox'; check.checked = Boolean(member[field]);
          check.onchange = () => {
            if (!coordinator.permissions(member.id, field === 'canControl' ? check.checked : member.canControl, field === 'canSpeak' ? check.checked : member.canSpeak)) check.checked = !check.checked;
          };
          wrapper.append(check, document.createTextNode(label)); entry.append(wrapper);
        }
      }
      list.append(entry);
    }
  }
  for (const id of ['player-play', 'player-forward', 'player-back']) if ($(id)) $(id).disabled = !canControl();
  if ($('seek-slider')) $('seek-slider').disabled = !canControl();
  const requests = $('join-requests');
  if (requests) {
    requests.replaceChildren();
    for (const request of roomState.joinRequests || []) {
      const element = document.createElement('li'), title = document.createElement('span');
      title.textContent = request.name;
      const accept = document.createElement('button'), reject = document.createElement('button');
      accept.textContent = t('قبول', 'Accept'); reject.textContent = t('رد', 'Decline');
      accept.onclick = () => coordinator.admit(request.id, true);
      reject.onclick = () => coordinator.admit(request.id, false);
      element.append(title, accept, reject); requests.append(element);
    }
  }
  if (!myMember()?.canSpeak && micActive) voice.enableMicrophone(false);
  if ($('member-dialog')?.open && selectedMember) renderSelectedMember();
}
function showMember(memberId) {
  selectedMember = memberId;
  renderSelectedMember();
  dialog('member-dialog', true);
}
function renderSelectedMember() {
  const member = roomState?.members?.find(m => m.id === selectedMember);
  if (!member) { dialog('member-dialog', false); return; }
  setText('member-dialog-name', member.name);
  setText('member-dialog-client', member.client || 'unknown');
  setText('member-dialog-status', member.ready ? t('آمادهٔ تماشا', 'Ready to watch') : t('هنوز آماده نیست', 'Not ready yet'));
  if ($('member-volume-range')) $('member-volume-range').value = voice.gains.get(member.id) ?? 100;
  if ($('permission-control-checkbox')) $('permission-control-checkbox').checked = member.canControl;
  if ($('permission-speak-checkbox')) $('permission-speak-checkbox').checked = member.canSpeak;
  visible('member-permissions', roomState.owner === coordinator.id && selectedMember !== coordinator.id);
}
on('member-dialog-close', 'click', () => dialog('member-dialog', false));
on('member-volume-range', 'input', event => { if (selectedMember) voice.setMemberGain(selectedMember, Number(event.target.value)); });
on('member-permissions-save', 'click', () => {
  if (!selectedMember || !canControl() || roomState?.owner !== coordinator.id) return;
  if (coordinator.permissions(selectedMember, $('permission-control-checkbox').checked, $('permission-speak-checkbox').checked)) dialog('member-dialog', false);
});
function renderChat() {
  const list = $('chat-messages');
  if (!list) return;
  for (const button of list.querySelectorAll('.reply-action')) button.textContent = t('پاسخ', 'Reply');
  const ids = new Set(chats.map(message => String(message.id)));
  for (const element of [...list.children]) {
    if (!ids.has(element.dataset.messageId)) element.remove();
  }
  const rendered = new Set([...list.children].map(element => element.dataset.messageId));
  const nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 80;
  const fragment = document.createDocumentFragment();
  for (const message of chats) {
    const key = String(message.id);
    if (rendered.has(key)) continue;
    const entry = document.createElement('li');
    entry.className = 'chat-message';
    entry.dataset.messageId = key;
    if (message.member === coordinator.id) entry.classList.add('own');
    const meta = document.createElement('div');
    meta.className = 'chat-meta'; meta.textContent = message.name;
    entry.append(meta);
    if (message.reply) {
      const quotation = document.createElement('div');
      quotation.className = 'chat-quote';
      quotation.textContent = `${message.reply.name}: ${message.reply.text}`;
      entry.append(quotation);
    }
    const content = document.createElement('div');
    content.className = 'chat-text'; content.textContent = message.text;
    const replyButton = document.createElement('button');
    replyButton.type = 'button'; replyButton.className = 'reply-action'; replyButton.textContent = t('پاسخ', 'Reply');
    replyButton.onclick = () => { reply = message; setText('reply-preview-name', message.name); setText('reply-preview-text', message.text.slice(0, 120)); visible('reply-preview', true); $('chat-input')?.focus(); };
    entry.append(content, replyButton); fragment.append(entry);
  }
  if (fragment.childNodes.length) list.append(fragment);
  if (nearBottom || !list.dataset.initialized) list.scrollTop = list.scrollHeight;
  list.dataset.initialized = 'true';
  visible('chat-empty', !chats.length);
  setText('chat-count', String(chats.length));
}
on('reply-cancel', 'click', () => { reply = null; visible('reply-preview', false); });
on('chat-form', 'submit', event => {
  event.preventDefault();
  const field = $('chat-input'), value = field?.value.trim();
  if (!value || pendingChat) return;
  const id = crypto.randomUUID();
  if (!coordinator.request('chat', { id, text: value.slice(0, 500), ...(reply ? { replyTo: reply.id } : {}) }, 'chat')) return;
  pendingChat = { id, text: value };
});
coordinator.on('chat', message => {
  chats = [...chats.filter(item => item.id !== message.id), message].slice(-100);
  if (pendingChat && (message.clientId === pendingChat.id || message.id === pendingChat.id)) {
    if ($('chat-input')?.value === pendingChat.text) $('chat-input').value = '';
    pendingChat = null; reply = null; visible('reply-preview', false);
  }
  renderChat();
});
coordinator.on('chat_history', packet => {
  const messages = packet.messages || [];
  const byId = new Map((packet.append ? chats : []).map(message => [message.id, message]));
  for (const message of messages) byId.set(message.id, message);
  chats = [...byId.values()].slice(-100);
  if (!packet.append) $('chat-messages')?.replaceChildren();
  renderChat();
});
coordinator.on('joined', packet => {
  store(`ticket:${coordinator.server}:${packet.room}`, packet.resume);
  store('room', packet.room);
  visible('view-lobby', false); visible('view-room', true); visible('waiting-approval', false);
  connectionStatus(t('متصل شدی', 'Connected'), true);
  visible('header-voice-controls', true);
  visible('mobile-room-toggle', true);
  if ($('chat-input')) $('chat-input').disabled = false;
  if ($('chat-send')) $('chat-send').disabled = false;
  setText('room-code-display', packet.room);
  chats = []; renderChat();
  notice(t('وارد اتاق شدی!', 'You joined the room!'), 'success');
});
coordinator.on('join_pending', () => { visible('waiting-approval', true); connectionStatus(t('منتظر تایید میزبان...', 'Waiting for host approval...')); });
coordinator.on('error', packet => {
  notice(packet.message || t('مشکلی پیش اومد.', 'Something went wrong.'), 'error');
  if (pendingChat) pendingChat = null;
  if (packet.code === 'join_rejected' || packet.code === 'request_expired') leave();
});
coordinator.on('network_error', packet => notice(packet.message, 'error'));
coordinator.on('disconnected', () => { notice(t('اتصال اتاق قطع شد.', 'Disconnected from the room.'), 'error'); leave(); });
coordinator.on('voice_config', packet => voice.connect(packet).catch(() => {}));
coordinator.on('voice_status', packet => { voiceReady = false; renderVoice(); if (packet.message) notice(packet.message); });

async function prepareSource(source, kind, personal) {
  const current = ++lastSelectionGeneration;
  if (!personal && !canControl()) { notice(t('اجازهٔ تغییر فیلم نداری.', 'You cannot change the movie.'), 'error'); return; }
  pendingSharedMovie = !personal;
  mediaError = ''; durationReady = 0; published = false; aligned = false; lastRevision = null;
  mediaInfo = null;
  visible('playback-unlock', false);
  zoom = 1; fitMode = 'fit'; brightness = 1; applyZoom();
  localFile = kind === 'file' ? source : null;
  localSourceUrl = kind === 'url' ? source : '';
  setText('media-title', kind === 'file' ? source.name : t('لینک مستقیم', 'Direct link'));
  setText('media-status', personal ? t('فقط روی دستگاه من', 'Only on my device') : t('در حال بررسی فیلم', 'Verifying shared movie'));
  try {
    const details = kind === 'file' ? await media.openFile(source) : await media.openUrl(source);
    if (current !== lastSelectionGeneration || !details) return;
    mediaInfo = details;
    setText('media-status', t('فیلم بررسی شد', 'Movie verified'));
    if (!personal) {
      // Local movie selection establishes a new shared hybrid identity.
      const ready = await awaitVideoMetadata();
      if (current !== lastSelectionGeneration || !ready) return;
      const identity = { ...details, duration: durationReady };
      if (!coordinator.chooseMovie(identity, kind === 'url' ? source : '')) {
        pendingSharedMovie = false;
        notice(t('درخواست تغییر فیلم ارسال نشد.', 'Could not send the new movie request.'), 'error');
      }
    } else {
      publishIfReady();
    }
  } catch (error) { pendingSharedMovie = false; mediaError = error.message; notice(error.message, 'error'); status(true); }
}
function awaitVideoMetadata() {
  if (media.ready && durationReady > 0) return Promise.resolve(true);
  return new Promise(resolve => {
    const deadline = setTimeout(() => { cleanup(); resolve(false); }, 12000);
    const handler = () => { cleanup(); resolve(true); };
    const cleanup = () => { clearTimeout(deadline); video.removeEventListener('loadedmetadata', handler); };
    video.addEventListener('loadedmetadata', handler, { once: true });
  });
}
function publishIfReady() {
  if (!mediaInfo || !durationReady || !coordinator.room || published || !media.ready || pendingSharedMovie) return;
  if (selection) {
    const reference = roomState?.stream?.identity;
    if (reference && Math.floor(reference.duration) !== Math.floor(durationReady)) {
      mediaError = t('مدت این نسخه با فیلم اتاق فرق داره.', 'This version has a different duration from the room movie.');
      notice(mediaError, 'error');
      return;
    }
    coordinator.media({ source: 'http', streamId: selection, size: mediaInfo.size, duration: durationReady, fingerprint: mediaInfo.fingerprint,
      details: { width: video.videoWidth, height: video.videoHeight } });
  } else {
    coordinator.media({ sha256: mediaInfo.fingerprint, size: mediaInfo.size, duration: durationReady,
      details: { width: video.videoWidth, height: video.videoHeight } });
  }
  published = true;
  status(true);
}
function loadSharedStream(packet) {
  const stream = packet.stream;
  if (stream) {
    if (selection !== stream.id) {
      pendingSharedMovie = false;
      selection = stream.id; prepare = -1; aligned = false; published = false; lastRevision = null;
      const compatible = mediaInfo && durationReady && stream.identity && Math.floor(stream.identity.duration) === Math.floor(durationReady);
      if (compatible) publishIfReady();
      else if (stream.url) prepareSource(stream.url, 'url', true);
      else {
        media.clear(); mediaInfo = null; durationReady = 0; localFile = null; localSourceUrl = '';
        notice(t('نسخهٔ خودت از این فیلم رو انتخاب کن.', 'Choose your own copy of this movie.'));
      }
    }
    if (prepare !== packet.prepare) {
      prepare = packet.prepare; aligned = false; lastRevision = null; lastReady = null;
    }
  } else if (selection) {
    pendingSharedMovie = false;
    selection = ''; prepare = -1; aligned = false; published = false; lastRevision = null;
    publishIfReady();
  }
  manualPause = Boolean(packet.manualPause);
}
coordinator.on('state', packet => {
  roomState = packet;
  loadSharedStream(packet);
  renderRoom();
});
function serverTarget(now) {
  const events = roomState?.timeline || [];
  let target = events[0];
  for (let index = events.length - 1; index >= 0; index--) {
    if (events[index].at <= now) { target = events[index]; break; }
  }
  if (!target) return null;
  return { ...target, positionAt: Math.min(durationReady, Math.max(0, target.position + (target.playing ? Math.max(0, now - target.at) : 0))) };
}
function captionAt(seconds) {
  let low = 0, high = captions.length - 1;
  while (low <= high) {
    const middle = (low + high) >>> 1;
    const cue = captions[middle];
    if (seconds < cue.start) high = middle - 1;
    else if (seconds >= cue.end) low = middle + 1;
    else return cue.text;
  }
  return '';
}
function status(force = false) {
  if (!coordinator.room) return;
  const now = performance.now();
  const buffered = video.buffered;
  let remaining = 0;
  if (buffered?.length) {
    for (let i = 0; i < buffered.length; i++) if (buffered.start(i) <= video.currentTime + 0.1 && buffered.end(i) >= video.currentTime) remaining = Math.max(remaining, buffered.end(i) - video.currentTime);
  }
  // A locally selected File/Blob is already in the browser: it doesn't need
  // a network cache threshold before the coordinator can resume playback.
  const ready = Boolean(media.ready && published && coordinator.clock.ready && !document.hidden && !mediaError && (!selection || (aligned && (Boolean(localFile) || manualPause || remaining >= 2.9 || buffered.length && buffered.end(buffered.length - 1) >= durationReady - .1))));
  if (force || ready !== lastReady || now - lastStatus >= 1000) {
    coordinator.roomStatus(ready, selection ? { streamId: selection, prepare, failed: Boolean(mediaError) } : {});
    lastStatus = now; lastReady = ready;
  }
}
function tick() {
  // Video paints independently. Updating the UI around 10 times a second
  // keeps controls responsive without forcing a 60fps DOM loop on mobile.
  setTimeout(tick, document.hidden ? 1000 : (coordinator.room ? 100 : 400));
  const now = coordinator.clock.serverNow;
  if (!draggingSeek && $('seek-slider')) {
    $('seek-slider').max = String(durationReady || 1);
    $('seek-slider').value = String(Math.min(video.currentTime || 0, durationReady || 1));
  }
  setText('player-current-time', formatTime(video.currentTime));
  setText('player-duration', formatTime(durationReady));
  visible('video-placeholder', !media.ready);
  const caption = media.ready ? captionAt(video.currentTime) : '';
  setText('subtitle-text', caption);
  visible('subtitle-text', Boolean(caption));
  if (!coordinator.room || !roomState) return;
  const target = serverTarget(now);
  if (target && media.ready && coordinator.clock.ready) {
    const previous = lastRevision;
    if (previous === null || previous.revision !== target.revision) {
      const priorTargetAtAction = previous && previous.position + (previous.playing ? Math.max(0, target.at - previous.at) : 0);
      const shouldSeek = !previous || (previous.playing === target.playing && Math.abs(target.position - priorTargetAtAction) > .005);
      if (shouldSeek && Math.abs(video.currentTime - target.positionAt) > .1) media.seek(target.positionAt);
      else if (Math.abs(video.currentTime - target.positionAt) > .25 && previous?.playing !== target.playing) media.seek(target.positionAt);
      lastRevision = target;
    }
    if (!aligned && Math.abs(video.currentTime - target.positionAt) > .35) media.seek(target.positionAt);
    if (!aligned && Math.abs(video.currentTime - target.positionAt) < .35) aligned = true;
    media.setPlaying(target.playing && roomState.playable && !document.hidden && !draggingSeek);
    const playButton = $('player-play');
    if (playButton) {
      playButton.setAttribute('aria-label', target.playing || roomState.autoResume ? t('مکث', 'Pause') : t('پخش', 'Play'));
      const icon = playButton.querySelector('use');
      if (icon) icon.setAttribute('href', target.playing || roomState.autoResume ? '#i-pause' : '#i-play');
    }
    const drift = target.positionAt - video.currentTime;
    if (Math.abs(drift) > .75) document.body.dataset.drift = 'true';
    else document.body.dataset.drift = 'false';
  }
  status();
}
tick();
on('player-play', 'click', () => {
  if (media.ready && video.paused && !media.playBlocked) video.play().then(() => {
    if (!roomState?.playable) video.pause();
  }).catch(() => visible('playback-unlock', true));
  if (canControl()) coordinator.playback(roomState?.timeline?.at(-1)?.playing || roomState?.autoResume ? 'pause' : 'play');
});
on('player-back', 'click', () => { if (canControl()) coordinator.playback('seek', Math.max(0, video.currentTime - 10)); });
on('player-forward', 'click', () => { if (canControl()) coordinator.playback('seek', Math.min(durationReady, video.currentTime + 10)); });
on('player-resync', 'click', () => { aligned = false; lastRevision = null; feedback(t('در حال هماهنگی', 'Resyncing')); });
on('seek-slider', 'input', event => { draggingSeek = true; setText('player-current-time', formatTime(Number(event.target.value))); });
on('seek-slider', 'change', event => {
  const position = Number(event.target.value);
  draggingSeek = false;
  if (canControl()) coordinator.seekTimeline(position);
  else notice(t('فقط کسی که مجوز داره می‌تونه جابه‌جا کنه.', 'Only members with control permission can seek.'));
});
function setVolume(amount) {
  movieVolume = Math.max(0, Math.min(100, Number(amount)));
  video.volume = movieVolume / 100;
  if (movieVolume > 0) { previousVolume = movieVolume; store('last-volume', String(movieVolume)); }
  video.muted = movieVolume <= 0;
  if ($('volume-slider')) $('volume-slider').value = movieVolume;
  if ($('settings-volume')) $('settings-volume').value = movieVolume;
  if ($('player-mute')) $('player-mute').setAttribute('aria-pressed', String(movieVolume <= 0));
  $('player-mute')?.querySelector('use')?.setAttribute('href', movieVolume > 0 ? '#i-volume' : '#i-muted');
  if ($('menu-volume')) $('menu-volume').value = movieVolume;
  store('volume', String(movieVolume));
}
on('volume-slider', 'input', event => setVolume(event.target.value));
on('player-mute', 'click', () => {
  setVolume(movieVolume ? 0 : previousVolume);
  feedback(movieVolume ? t('صدا روشنه', 'Sound on') : t('بی‌صدا', 'Muted'));
});
const videoFrame = $('movie-frame') || video.parentElement;
const playbackUnlock = document.createElement('button');
playbackUnlock.id = 'playback-unlock';
playbackUnlock.className = 'playback-unlock';
playbackUnlock.type = 'button';
playbackUnlock.textContent = t('برای شروع پخش لمس کن', 'Tap to start playback');
playbackUnlock.hidden = true;
videoFrame?.append(playbackUnlock);
playbackUnlock.addEventListener('click', async () => {
  const started = await media.unlock();
  if (started) visible('playback-unlock', false);
  else notice(t('مرورگر هنوز اجازهٔ پخش نداد.', 'Your browser still blocked playback.'), 'error');
});
function applyZoom() {
  video.style.objectFit = fitMode === 'fill' ? 'cover' : 'contain';
  video.style.transform = `scale(${zoom})`;
  video.style.filter = `brightness(${brightness})`;
  $('player-fit')?.setAttribute('aria-pressed', String(fitMode === 'fit' && zoom === 1));
  $('player-fill')?.setAttribute('aria-pressed', String(fitMode === 'fill' && zoom === 1));
}
on('player-fit', 'click', () => { zoom = 1; fitMode = 'fit'; applyZoom(); feedback('Fit'); });
on('player-fill', 'click', () => { zoom = 1; fitMode = 'fill'; applyZoom(); feedback('Fill'); });
on('player-fullscreen', 'click', async () => {
  const element = videoFrame || video;
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (element.requestFullscreen) await element.requestFullscreen();
    else if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();
    else notice(t('این مرورگر fullscreen رو پشتیبانی نمی‌کنه.', 'Fullscreen is unavailable in this browser.'));
  } catch (_) { notice(t('مرورگر اجازهٔ تمام‌صفحه نداد.', 'Fullscreen was blocked by your browser.')); }
});
on('fullscreen-close', 'click', async () => {
  if (document.fullscreenElement) await document.exitFullscreen().catch(() => {});
});
document.addEventListener('fullscreenchange', () => {
  const active = Boolean(document.fullscreenElement);
  visible('fullscreen-topbar', active);
  if (active) $('movie-frame')?.append($('toast-stack'));
  else document.body.append($('toast-stack'));
  closePlayerMenus();
  if (!active) { zoom = 1; fitMode = 'fit'; brightness = 1; previousTouch = null; applyZoom(); }
});
on('file-input', 'change', event => {
  const file = event.target.files?.[0];
  if (file) { dialog('media-source-dialog', false); prepareSource(file, 'file', sourcePersonal || !canControl()); }
});
on('source-shared', 'change', () => { sourcePersonal = false; });
on('source-personal', 'change', () => { sourcePersonal = true; });
function openMediaDialog() {
  const shared = $('source-shared');
  const personal = $('source-personal');
  if (shared) shared.disabled = !canControl();
  if (!canControl()) {
    sourcePersonal = true;
    if (personal) personal.checked = true;
  } else {
    sourcePersonal = Boolean(personal?.checked);
  }
  dialog('media-source-dialog', true);
}
on('media-open', 'click', openMediaDialog);
on('media-open-empty', 'click', openMediaDialog);
on('media-close', 'click', () => dialog('media-source-dialog', false));
on('source-file-tab', 'click', () => $('file-input')?.click());
on('source-link-tab', 'click', () => $('source-url-input')?.focus());
on('source-youtube-tab', 'click', () => notice(t('پخش زندهٔ یوتیوب فعلاً معوقه.', 'Live YouTube playback is currently postponed.')));
async function submitSource(event) {
  event.preventDefault();
  const value = $('source-url-input')?.value.trim();
  if (!value) { $('file-input')?.click(); return; }
  dialog('media-source-dialog', false);
  if (!sourcePersonal && canControl()) {
    if (coordinator.chooseSharedUrl(value)) notice(t('لینک برای اتاق ارسال شد.', 'Shared link sent to room.'));
  } else await prepareSource(value, 'url', true);
}
on('source-form', 'submit', submitSource);
on('source-submit', 'click', submitSource);
on('subtitle-input', 'change', async event => {
  const file = event.target.files?.[0];
  if (!file) return;
  try {
    const text = await file.text();
    captions = parseSrt(text);
    if (!captions.length) throw new Error(t('زیرنویس SRT معتبر نیست.', 'This SRT subtitle is invalid.'));
    notice(t('زیرنویس بارگذاری شد.', 'Subtitles loaded.'));
  } catch (error) { notice(error.message, 'error'); }
});
function renderTracks() {
  const menu = $('audio-track-menu');
  if (!menu) return;
  menu.replaceChildren();
  const tracks = media.audioTracks();
  const control = $('player-audio');
  if (control) {
    control.disabled = !tracks.length;
    control.title = tracks.length ? t('انتخاب ترک صوتی', 'Choose audio track') : t('این مرورگر انتخاب ترک صوتی رو پشتیبانی نمی‌کنه', 'Audio track switching is unavailable in this browser');
  }
  if (!tracks.length) { const label = document.createElement('span'); label.textContent = t('انتخاب ترک صوتی در این مرورگر در دسترس نیست.', 'Audio track switching is unavailable in this browser.'); menu.append(label); return; }
  for (const track of tracks) {
    const button = document.createElement('button');
    button.textContent = track.label;
    button.setAttribute('aria-pressed', String(Boolean(track.enabled)));
    button.onclick = () => { media.selectAudio(track.index); closePlayerMenus(); };
    menu.append(button);
  }
}
function closePlayerMenus() {
  visible('audio-track-menu', false);
  visible('subtitle-track-menu', false);
  for (const id of ['player-audio', 'player-subtitle', 'player-more']) $(id)?.setAttribute('aria-expanded', 'false');
}
function openPlayerMenu(menuId, triggerId, populate) {
  const menu = $(menuId), trigger = $(triggerId);
  if (!menu || !trigger) return;
  const wasOpen = !menu.hidden && menu.dataset.trigger === triggerId;
  closePlayerMenus();
  if (wasOpen) return;
  populate(menu);
  menu.dataset.trigger = triggerId;
  menu.hidden = false;
  trigger.setAttribute('aria-expanded', 'true');
}
function menuAction(menu, text, action, disabled = false) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = text;
  button.disabled = disabled;
  button.onclick = () => { closePlayerMenus(); action(); };
  menu.append(button);
  return button;
}
function openSubtitleMenu() {
  openPlayerMenu('subtitle-track-menu', 'player-subtitle', menu => {
    menu.replaceChildren();
    menuAction(menu, t('انتخاب فایل زیرنویس SRT / VTT', 'Open SRT / VTT subtitles'), () => $('subtitle-input')?.click());
    menuAction(menu, t('خاموش‌کردن زیرنویس', 'Turn subtitles off'), () => { captions = []; setText('subtitle-text', ''); visible('subtitle-text', false); });
    menuAction(menu, t('تنظیمات زیرنویس', 'Subtitle settings'), () => { dialog('overlay-settings', true); $('caption-settings')?.scrollIntoView({ block: 'nearest' }); });
  });
}
on('player-audio', 'click', () => openPlayerMenu('audio-track-menu', 'player-audio', renderTracks));
on('player-subtitle', 'click', openSubtitleMenu);
on('player-more', 'click', () => openPlayerMenu('subtitle-track-menu', 'player-more', menu => {
  menu.replaceChildren();
  const label = document.createElement('label');
  label.className = 'popover-volume';
  label.textContent = t('صدای فیلم', 'Movie audio');
  const range = document.createElement('input');
  range.id = 'menu-volume'; range.type = 'range'; range.min = 0; range.max = 100; range.value = movieVolume;
  range.setAttribute('aria-label', t('بلندی صدای فیلم', 'Movie volume'));
  range.oninput = () => setVolume(range.value);
  label.append(range); menu.append(label);
  menuAction(menu, t('زیرنویس', 'Subtitles'), openSubtitleMenu);
  menuAction(menu, t('ترک صوتی', 'Audio track'), () => openPlayerMenu('audio-track-menu', 'player-audio', renderTracks), !media.audioTracks().length);
  menuAction(menu, t('تنظیمات زیرنویس', 'Subtitle settings'), () => { dialog('overlay-settings', true); $('caption-settings')?.scrollIntoView({ block: 'nearest' }); });
  menuAction(menu, t('نمایش کامل تصویر', 'Fit the whole picture'), () => $('player-fit')?.click());
  menuAction(menu, t('پُر کردن صفحه', 'Fill the screen'), () => $('player-fill')?.click());
  menuAction(menu, t('هماهنگ‌سازی دوباره', 'Resync playback'), () => $('player-resync')?.click());
}));
document.addEventListener('pointerdown', event => {
  if (!event.target.closest('.track-popover,#player-audio,#player-subtitle,#player-more')) closePlayerMenus();
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    const menu = document.querySelector('.track-popover:not([hidden])');
    if (menu) { const trigger = $(menu.dataset.trigger); closePlayerMenus(); trigger?.focus(); event.preventDefault(); }
  }
});
on('settings-open', 'click', () => dialog('overlay-settings', true));
on('settings-close', 'click', () => dialog('overlay-settings', false));
on('settings-volume', 'input', event => setVolume(event.target.value));
on('subtitle-size', 'input', event => { if ($('subtitle-text')) $('subtitle-text').style.fontSize = `${Number(event.target.value) * .30}px`; });
on('subtitle-background', 'change', event => { if ($('subtitle-text')) $('subtitle-text').style.backgroundColor = event.target.checked ? 'rgba(0,0,0,.55)' : 'transparent'; });
function fillDeviceSelect(id, devices, kind) {
  const select = $(id);
  if (!select) return;
  const previous = select.value;
  select.replaceChildren();
  const standard = new Option(kind === 'audioinput' ? t('میکروفن پیش‌فرض', 'Default microphone') : t('خروجی پیش‌فرض', 'Default output'), '');
  select.append(standard);
  devices.filter(item => item.kind === kind).forEach((item, index) => select.append(new Option(item.label || (kind === 'audioinput' ? t('میکروفن', 'Microphone') : t('اسپیکر', 'Speaker')) + ` ${index + 1}`, item.deviceId)));
  if (Array.from(select.options).some(option => option.value === previous)) select.value = previous;
}
async function refreshAudioDevices() {
  try {
    const devices = await voice.devices();
    fillDeviceSelect('voice-input-select', devices, 'audioinput');
    fillDeviceSelect('voice-output-select', devices, 'audiooutput');
    fillDeviceSelect('audio-output-select', devices, 'audiooutput');
  } catch (_) { notice(t('لیست دستگاه‌های صدا در دسترس نیست.', 'Audio device list unavailable.')); }
}
on('voice-settings-open', 'click', () => { refreshAudioDevices(); dialog('voice-settings-dialog', true); });
on('voice-input-select', 'change', event => voice.selectInputDevice(event.target.value));
on('voice-output-select', 'change', event => voice.selectOutputDevice(event.target.value));
on('audio-output-select', 'change', async event => {
  if (!video.setSinkId) { notice(t('تغییر خروجی صدا در این مرورگر پشتیبانی نمی‌شه.', 'Movie audio output selection is unavailable here.')); return; }
  try { await video.setSinkId(event.target.value); }
  catch (_) { notice(t('دستگاه خروجی قابل استفاده نیست.', 'Audio output device unavailable.'), 'error'); }
});
on('voice-settings-close', 'click', () => dialog('voice-settings-dialog', false));
on('join-requests-button', 'click', () => dialog('join-requests-dialog', true));
on('join-requests-close', 'click', () => dialog('join-requests-dialog', false));
function selectRoomTab(tab) {
  const chat = tab === 'chat';
  visible('member-panel', !chat);
  visible('chat-panel', chat);
  for (const [id, active] of [['tab-members', !chat], ['tab-chat', chat]]) {
    $(id)?.classList.toggle('is-active', active);
    $(id)?.setAttribute('aria-selected', String(active));
    if ($(id)) $(id).tabIndex = active ? 0 : -1;
  }
}
on('tab-members', 'click', () => selectRoomTab('members'));
on('tab-chat', 'click', () => selectRoomTab('chat'));
function closeRoomSidebar() {
  $('room-sidebar')?.classList.remove('open');
  visible('mobile-sidebar-scrim', false);
  $('mobile-room-toggle')?.setAttribute('aria-expanded', 'false');
}
on('mobile-room-toggle', 'click', () => {
  const open = $('room-sidebar')?.classList.toggle('open') || false;
  visible('mobile-sidebar-scrim', open);
  $('mobile-room-toggle')?.setAttribute('aria-expanded', String(open));
});
on('mobile-sidebar-close', 'click', closeRoomSidebar);
on('mobile-sidebar-scrim', 'click', closeRoomSidebar);
// Desktop shortcuts mirror the native player's familiar controls. Never
// intercept text fields or dialogs, and never bypass server permissions.
document.addEventListener('keydown', event => {
  if (!coordinator.room || !roomState || !canControl() || event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.target.closest?.('input,textarea,select,[contenteditable="true"],dialog[open]')) return;
  if (event.code === 'Space' || event.key.toLowerCase() === 'k') {
    event.preventDefault();
    coordinator.playback(roomState.timeline?.at(-1)?.playing || roomState.autoResume ? 'pause' : 'play');
  } else if (event.code === 'ArrowLeft' || event.code === 'ArrowRight') {
    event.preventDefault();
    const direction = event.code === 'ArrowRight' ? 1 : -1;
    coordinator.playback('seek', Math.max(0, Math.min(durationReady, video.currentTime + direction * 5)));
  } else if (event.key.toLowerCase() === 'f') {
    event.preventDefault();
    $('player-fullscreen')?.click();
  }
});
let draggingFile = 0;
const dropTarget = $('movie-frame');
if (dropTarget) {
  const supported = event => [...(event.dataTransfer?.types || [])].includes('Files');
  document.addEventListener('dragenter', event => {
    if (!coordinator.room || !supported(event)) return;
    event.preventDefault();
    draggingFile += 1;
    dropTarget.classList.add('file-drop-active');
  });
  document.addEventListener('dragover', event => {
    if (!coordinator.room || !supported(event)) return;
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
  });
  document.addEventListener('dragleave', () => {
    draggingFile = Math.max(0, draggingFile - 1);
    if (!draggingFile) dropTarget.classList.remove('file-drop-active');
  });
  document.addEventListener('drop', event => {
    if (!coordinator.room || !supported(event)) return;
    event.preventDefault();
    draggingFile = 0;
    dropTarget.classList.remove('file-drop-active');
    const file = [...(event.dataTransfer?.files || [])].find(item =>
      item.type.startsWith('video/') || /\.(mp4|m4v|mov|webm|mkv|avi)$/i.test(item.name));
    if (!file) {
      notice(t('یه فایل ویدیویی انتخاب کن.', 'Choose a video file.'), 'error');
      return;
    }
    prepareSource(file, 'file', !canControl());
  });
}
document.addEventListener('visibilitychange', () => { if (document.hidden) { video.pause(); brightness = 1; previousTouch = null; applyZoom(); status(true); } else { aligned = false; lastRevision = null; } });
// Only the video surface owns gestures; buttons and timeline retain native input.
const gestureSurface = $('movie-screen');
if (gestureSurface) {
  new ResizeObserver(entries => {
    videoFrame.style.setProperty('--stage-height', `${entries[0].contentRect.height}px`);
  }).observe(gestureSurface);
  video.addEventListener('loadedmetadata', () => {
    if (video.videoWidth && video.videoHeight) gestureSurface.style.aspectRatio = `${video.videoWidth} / ${video.videoHeight}`;
  });
}
gestureSurface?.addEventListener('touchstart', event => {
  if (event.target.closest('button,input,select,textarea')) { previousTouch = null; return; }
  if (event.touches.length === 1) previousTouch = { x: event.touches[0].clientX, y: event.touches[0].clientY, time: Date.now(), volume: movieVolume, brightness };
  if (event.touches.length === 2) previousTouch = { pinch: Math.hypot(event.touches[0].clientX - event.touches[1].clientX, event.touches[0].clientY - event.touches[1].clientY), zoom, multi: true };
}, { passive: true });
gestureSurface?.addEventListener('touchmove', event => {
  if (!previousTouch) return;
  if (event.touches.length === 2 && previousTouch.pinch > 0) {
    event.preventDefault();
    const distance = Math.hypot(event.touches[0].clientX - event.touches[1].clientX, event.touches[0].clientY - event.touches[1].clientY);
    zoom = Math.max(1, Math.min(3, previousTouch.zoom * distance / previousTouch.pinch)); applyZoom();
    gestureSurface._lastTap = null;
  } else if (document.fullscreenElement && event.touches.length === 1 && previousTouch.x !== undefined) {
    const rect = gestureSurface.getBoundingClientRect();
    const dx = event.touches[0].clientX - previousTouch.x;
    const dy = event.touches[0].clientY - previousTouch.y;
    const fraction = (previousTouch.x - rect.left) / rect.width;
    if (Math.abs(dy) > 12 && Math.abs(dy) > Math.abs(dx)) {
      event.preventDefault(); previousTouch.dragged = true; gestureSurface._lastTap = null;
      if (fraction > .6) { setVolume(previousTouch.volume - dy / rect.height * 100); feedback(`${t('صدا', 'Volume')} ${Math.round(movieVolume)}%`); }
      else if (fraction < .4) {
        brightness = Math.max(.05, Math.min(1, previousTouch.brightness - dy / rect.height));
        applyZoom(); feedback(`${t('روشنایی', 'Brightness')} ${Math.round(brightness * 100)}%`);
      }
    }
  }
}, { passive: false });
gestureSurface?.addEventListener('touchend', event => {
  if (!previousTouch) return;
  if (previousTouch.multi) { if (!event.touches.length) previousTouch = null; return; }
  const touch = event.changedTouches[0], movement = Math.hypot(touch.clientX - previousTouch.x, touch.clientY - previousTouch.y);
  if (!previousTouch.dragged && movement < 20 && Date.now() - previousTouch.time < 250) {
    const rect = gestureSurface.getBoundingClientRect(), fraction = (touch.clientX - rect.left) / rect.width;
    const last = gestureSurface._lastTap;
    if (last && Date.now() - last.time < 300 && Math.abs(last.x - touch.clientX) < 60) {
      if (canControl()) {
        if (fraction < 1 / 3) { if (coordinator.playback('seek', Math.max(0, video.currentTime - 10))) feedback('−10'); }
        else if (fraction > 2 / 3) { if (coordinator.playback('seek', Math.min(durationReady, video.currentTime + 10))) feedback('+10'); }
        else $('player-play')?.click();
      }
      gestureSurface._lastTap = null;
    } else gestureSurface._lastTap = { time: Date.now(), x: touch.clientX };
  }
  previousTouch = null;
}, { passive: true });
gestureSurface?.addEventListener('touchcancel', () => { previousTouch = null; gestureSurface._lastTap = null; });
renderVoice();
setVolume(movieVolume);
applyZoom();
visible('view-lobby', true);
visible('view-room', false);
