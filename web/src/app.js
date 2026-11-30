import { Coordinator } from './coordinator.js';
import { identify, parseCaptions } from './media.js';
import { Voice } from './voice.js';
import { MovieAudio } from './movie-audio.js';
import { icons } from './icons.js';
const $=id=>document.getElementById(id), on=(id,type,fn,options)=>$(id).addEventListener(type,fn,options);
const storage={get(key){try{return localStorage.getItem('sp-web:'+key)||'';}catch{return '';}},set(key,value){try{localStorage.setItem('sp-web:'+key,String(value));}catch{}}};
let language=storage.get('language')==='en'?'en':'fa';
const catalog=await (await fetch('/strings.json'+new URL(import.meta.url).search)).json();
const t=key=>(catalog['web.'+key]||catalog[key])?.[language]||key;
const text=(id,value)=>{if($(id).textContent!==String(value))$(id).textContent=value;};
const show=(id,value=true)=>$(id).hidden=!value;
const icon=(el,name)=>{const dot=el.querySelector('#request-dot');el.innerHTML=icons[name]||icons.play;if(dot)el.append(dot);el.dataset.icon=name;};
const button=(label,action,iconName)=>{const el=document.createElement('button');el.type='button';if(iconName){const span=document.createElement('span');icon(span,iconName);el.append(span);}const span=document.createElement('span');span.textContent=label;el.append(span);el.onclick=action;return el;};
const toastTimers=new WeakMap();
function notify(message,type='info') {
  const stack=$('toasts'),before=new Map([...stack.children].map(el=>[el,el.getBoundingClientRect().top]));
  let el=[...stack.children].find(el=>el.dataset.message===message);
  const remove=()=>{const positions=new Map([...stack.children].map(e=>[e,e.getBoundingClientRect().top]));clearTimeout(toastTimers.get(el));el.remove();animateStack(positions);};
  if(!el){el=document.createElement('div');el.className='toast '+type;el.dataset.message=message;el.setAttribute('role','status');const span=document.createElement('span');span.textContent=message;const close=button('×',remove);close.setAttribute('aria-label',t('close'));el.append(span,close);}
  clearTimeout(toastTimers.get(el));stack.prepend(el);
  while(stack.children.length>3){const last=stack.lastElementChild;clearTimeout(toastTimers.get(last));last.remove();}
  animateStack(before);
  if(!before.has(el)&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
    el.animate([{translate:language==='fa'?'18px':'-18px',opacity:0},{translate:'0',opacity:1}],{duration:240,easing:'ease-out'});
  }
  toastTimers.set(el,setTimeout(remove,6000));
}
function animateStack(before){if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;for(const [el,top] of before){if(!el.isConnected)continue;for(const a of el.getAnimations())if(a.id==='stack')a.cancel();const delta=top-el.getBoundingClientRect().top;if(delta)el.animate([{transform:`translateY(${delta}px)`},{transform:'translateY(0)'}],{id:'stack',duration:260,easing:'cubic-bezier(.2,.8,.2,1)'});}}
const client=new Coordinator(()=>notify(t('cooldown'))), voice=new Voice(), video=$('video');
new ResizeObserver(([entry])=>document.documentElement.style.setProperty('--appbar-height',entry.target.getBoundingClientRect().height+'px')).observe(document.querySelector('.appbar'));
const recovery=document.createElement('div');recovery.className='media-recovery';recovery.hidden=true;
const downloadSource=document.createElement('a');downloadSource.className='button secondary';downloadSource.target='_blank';downloadSource.rel='noopener noreferrer';downloadSource.dataset.i='downloadOnDevice';
const selectLocal=button('',()=>$('file').click());selectLocal.className='button secondary';selectLocal.lastElementChild.dataset.i='selectLocal';
recovery.append(downloadSource,selectLocal);$('movie-error').after(recovery);
const cancelPreparation=button('',()=>{sourceAbort?.abort();video.pause();video.removeAttribute('src');video.load();converting=false;pendingMovie=false;show('media-cancel',false);text('room-status',t('pickCopy'));});
cancelPreparation.id='media-cancel';cancelPreparation.className='button quiet';cancelPreparation.lastElementChild.dataset.i='cancel';cancelPreparation.hidden=true;recovery.after(cancelPreparation);
let state=null,mode='join',roomCode='',page=0,memberKey='',requestKey='',directoryData=[],messages=[],reply=null,selectedMember='';
let lastSharedId='',lastSharedLink='';
let converting=false, reconnectTimer=0, retryDelay=1000, resumeTime=0, resumePending=false, lastSave=0, networkRetries=0;
function savePosition(){
  if(!info||resumeTime||video.currentTime<10||video.duration<30)return;
  storage.set('resume:'+info.fingerprint,video.currentTime>=video.duration-15?0:video.currentTime);
}
function reconnect(){
  clearTimeout(reconnectTimer);
  reconnectTimer=setTimeout(()=>connect(false,roomCode,true),retryDelay);
  retryDelay=Math.min(8000,retryDelay*2);
}
on('cancel-reconnect','click',()=>leave());
on('resume-accept','click',()=>{resumePending=true;closeDialog('resume-movie');});
on('resume-start','click',()=>{storage.set('resume:'+info.fingerprint,0);resumeTime=0;closeDialog('resume-movie');});
on('resume-movie','cancel',()=>{resumeTime=0;});
window.addEventListener('pagehide',savePosition);
let info=null,source=null,requestedUrl='',sourceKind='',sourceTitle='',sourceGeneration=0,sourceAbort=null,objectUrl='',published='',prepare=-1,aligned=false,pendingMovie=false,lastRevision=null,lastStatusAt=0,lastReady=null,mediaError='',playBlocked=false,unlocking=false,dragging=false;
let volume=Number(storage.get('volume')||80),lastVolume=Number(storage.get('lastVolume')||80),zoom=1,fit='fit',brightness=1,captions=[],feedbackTimer=0,chromeTimer=0,gesture=null,lastTap=null,singleTapTimer=0,rotationPreference='',rotationBefore='';
const movieAudio=new MovieAudio(video);
const myMember=()=>state?.members.find(m=>m.id===client.id);
const canControl=()=>Boolean(client.room&&(myMember()?.canControl||state?.owner===client.id));
const isFull=()=>Boolean(document.fullscreenElement||$('player').classList.contains('expanded'));
const time=value=>{value=Math.max(0,Math.floor(value||0));const parts=[Math.floor(value/3600),Math.floor(value/60)%60,value%60];return (parts[0]?parts:parts.slice(1)).map((x,i)=>i?String(x).padStart(2,'0'):String(x)).join(':');};
function translate(){
  document.documentElement.lang=language;document.documentElement.dir=language==='fa'?'rtl':'ltr';storage.set('language',language);closeMenu();
  for(const el of document.querySelectorAll('[data-i]'))el.textContent=t(el.dataset.i);
  for(const el of document.querySelectorAll('[data-label]')){el.setAttribute('aria-label',t(el.dataset.label));el.title=t(el.dataset.label);}
  for(const el of document.querySelectorAll('[data-placeholder]'))el.placeholder=t(el.dataset.placeholder);
  for(const el of document.querySelectorAll('[data-icon]'))icon(el,el.dataset.icon);
  text('capacity-value',$('capacity').value);renderDirectory();renderState(true);renderChat(true);renderDevices();
  $('player').dataset.drop=t('drop');
  if($('apps-dialog').open)text('apps-status',t(appsStatus));
}
function openDialog(id){closeMenu();if($('drawer').open&&id!=='drawer')$('drawer').close();if(!$(id).open)$(id).showModal();}
function closeDialog(id){$(id).close();}
for(const el of document.querySelectorAll('[data-close]'))el.addEventListener('click',()=>closeDialog(el.dataset.close));
for(const d of document.querySelectorAll('dialog'))d.addEventListener('click',e=>{if(e.target===d){const r=d.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom){if(d.id==='software-update')laterUpdate();else d.close();}}});
let appsStatus='appsLoading';
async function openDownloads(){
  openDialog('apps-dialog');
  show('apps-links',false);show('apps-status');text('apps-status',t(appsStatus='appsLoading'));
  try{
    const response=await fetch('/downloads/releases.json',{cache:'no-store'});
    if(!response.ok)throw new Error('downloads');
    const releases=await response.json();
    for(const [platform,suffix,detail] of [['windows','.exe','Portable · x64'],['android','.apk','Universal']]){
      const {file,version}=releases[platform];
      if(!/^SyncPlayer-[A-Za-z0-9._+-]+$/.test(file)||!file.endsWith(suffix)||typeof version!=='string')throw new Error('release');
      const link=$('apps-'+platform);link.href='/downloads/'+encodeURIComponent(file);link.download=file;
      text('apps-'+platform+'-version',detail+' · '+version);
    }
    show('apps-status',false);show('apps-links');
  }catch{text('apps-status',t(appsStatus='appsUnavailable'));}
}
on('apps-open','click',openDownloads);
on('lobby-download','click',openDownloads);
on('drawer-open','click',()=>openDialog('drawer'));
on('language','click',()=>{language=language==='fa'?'en':'fa';translate();});
$('server').value=storage.get('server')||(location.hostname==='127.0.0.1'||location.hostname==='localhost'?'ws://127.0.0.1:8765':`wss://${location.host}/ws`);
$('name').value=storage.get('name');$('code').value=storage.get('room');
function chooseMode(next){mode=next;show('join-fields',mode==='join');show('create-fields',mode==='create');for(const name of ['join','create']){$('mode-'+name).setAttribute('aria-selected',String(name===mode));$('mode-'+name).tabIndex=name===mode?0:-1;}}
on('mode-join','click',()=>chooseMode('join'));on('mode-create','click',()=>chooseMode('create'));
for(const id of ['mode-join','mode-create'])on(id,'keydown',e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();chooseMode(mode==='join'?'create':'join');$('mode-'+mode).focus();}});
on('capacity','input',()=>text('capacity-value',$('capacity').value));
on('lobby-form','submit',e=>{e.preventDefault();connect(mode==='create');});on('create','click',()=>connect(true));
const roomHash=code=>'#/room/'+code;
const linkedRoom=()=>location.hash.match(/^#\/room\/([A-Z2-9]{10})$/i)?.[1].toUpperCase()||'';
let restoreAttempts=0,restoreTimer=0,restoringRoom='';
function clearRestore(){clearTimeout(restoreTimer);restoreAttempts=0;restoringRoom='';}
function restoreLink(){
  const code=linkedRoom();
  if(!code||code===client.room)return;
  $('code').value=code;
  chooseMode('join');
  if($('name').value.trim())connect(false,code,true);
}
function connect(create=false,code=$('code').value.trim().toUpperCase(),fromLink=false){
  const name=$('name').value.trim();let url=$('server').value.trim();if(!name){$('name').focus();notify(t('nameRequired'));return;}
  if(!create&&!/^[A-Z2-9]{10}$/.test(code)){$('code').focus();$('code').setCustomValidity(t('codeHint'));$('code').reportValidity();return;}$('code').setCustomValidity('');
  if(!fromLink)clearRestore();
  try {
    url=new URL(url).href;
    const resume=storage.get('ticket:'+url+':'+code);
    const restore=Boolean(resume&&fromLink&&!create);
    if(fromLink&&!restore)return;
    if(client.connect(url,{name,code,create,capacity:Number($('capacity').value),public:$('public').checked,resume,...(restore?{restore:true}:{})})){
      restoringRoom=restore?code:'';
      storage.set('name',name);storage.set('server',url);text('directory-status',t('connecting'));
    }
  }
  catch{notify(t('network'),'error');}
}
on('code','input',()=>$('code').setCustomValidity(''));
async function directory(manual=false,more=false){
  if($('refresh').disabled||manual&&!client.gate.allow('request:directory'))return;
  $('refresh').disabled=true;
  try{const next=more?page+1:0,result=await Coordinator.directory($('server').value.trim(),next);page=next;directoryData=more?[...directoryData,...result.rooms]:result.rooms;renderDirectory();show('load-more',result.more);text('directory-status',t('filePrivate'));}
  catch{text('directory-status',t('network'));}
  finally{$('refresh').disabled=false;}
}
function renderDirectory(){const list=$('rooms');list.replaceChildren();for(const item of directoryData){const card=button('',()=>{$('code').value=item.room;chooseMode('join');connect(false,item.room);});card.className='public-room';card.replaceChildren();card.disabled=item.full;const image=document.createElement('span');image.className='avatar';icon(image,'people');const content=document.createElement('span');content.className='room-name';const name=document.createElement('strong');name.textContent=item.creator;const code=document.createElement('small');code.dir='ltr';code.textContent=item.room;content.append(name,code);const count=document.createElement('span');count.className='room-count';count.textContent=`${item.count}/${item.capacity}`;const status=document.createElement('small');status.textContent=t(item.full?'full':'joinRequest');count.append(status);card.append(image,content,count);list.append(card);}text('room-count',directoryData.length);show('directory-empty',!directoryData.length);}
let recentTimer=0;
async function recentRoom(){
  clearTimeout(recentTimer);show('recent-room',false);
  const code=storage.get('room');
  try{
    const url=new URL($('server').value.trim()).href,resume=storage.get('ticket:'+url+':'+code);
    if(!code||!resume||client.room)return;
    const result=await Coordinator.query(url,'room_info',{code,resume});
    if(client.room||code!==storage.get('room')||url!==new URL($('server').value.trim()).href)return;
    if(!result.available||result.expiresIn===0)return;
    text('recent-code',code);show('recent-room');
    if(result.expiresIn>0)recentTimer=setTimeout(()=>show('recent-room',false),result.expiresIn*1000);
  }catch{}
}
on('rejoin','click',()=>connect(false,$('recent-code').textContent));
on('server','change',recentRoom);
on('refresh','click',()=>{directory(true);recentRoom();});on('load-more','click',()=>directory(true,true));
client.on('joined',packet=>{clearTimeout(reconnectTimer);retryDelay=1000;closeDialog('reconnecting');clearRestore();state=null;roomCode=packet.room;history.replaceState(null,'',roomHash(roomCode));storage.set('room',roomCode);storage.set('ticket:'+client.url+':'+roomCode,packet.resume);closeDialog('pending');show('lobby',false);show('room');show('mic');show('deafen');show('people');show('recent-room',false);text('copy-code',roomCode);text('invite-code',roomCode);notify(t('connected'));});
client.on('join_pending',()=>openDialog('pending'));
client.on('state',packet=>{if(packet.stream&&!packet.stream.url&&packet.stream.id===lastSharedId)packet.stream.url=lastSharedLink;
  lastSharedId=packet.stream?.id||'';lastSharedLink=packet.stream?.url||'';
  state=packet;handleSelection();renderState();});
client.on('chat_history',packet=>{messages=packet.append?[...messages,...packet.messages]:packet.messages;renderChat(true);});
client.on('chat',packet=>{if(!messages.some(m=>m.id===packet.id))messages.push(packet);messages=messages.slice(-100);renderChat();if(packet.member===client.id&&packet.clientId===pendingChat){$('chat-input').value='';reply=null;show('reply',false);pendingChat='';}});
client.on('error',packet=>{
  if(roomCode&&$('reconnecting').open){
    if(['already_present','room_missing','rate_limited'].includes(packet.code)){client.close();reconnect();return;}
    leave();notify(t((catalog['web.'+packet.code]||catalog[packet.code])?packet.code:'serverError'),'error');return;
  }
  if(!client.room&&restoringRoom&&packet.code==='already_present'&&restoreAttempts<3){
    const code=restoringRoom;
    clearTimeout(restoreTimer);
    restoreTimer=setTimeout(()=>{if(linkedRoom()===code&&!client.room)connect(false,code,true);},600*++restoreAttempts);
    return;
  }
  if(!client.room)clearRestore();
  notify(t((catalog['web.'+packet.code]||catalog[packet.code])?packet.code:'serverError'),'error');if(!client.room)closeDialog('pending');pendingChat='';$('chat-input').disabled=false;});
client.on('network_error',()=>notify(t('network'),'error'));client.on('disconnected',()=>{if(!roomCode){leave(false);return;}
  savePosition();video.pause();client.close();state=null;published='';aligned=false;lastRevision=null;lastReady=null;
  voice.disconnect();if(!$('reconnecting').open)openDialog('reconnecting');reconnect();});
const voiceRetryDelays=[1000,3000,8000];
let voiceRetryTimer=0,voiceRetryCount=0;
function resetVoiceRetry(){clearTimeout(voiceRetryTimer);voiceRetryTimer=0;voiceRetryCount=0;}
function retryVoice(){
  if(!client.room||voiceRetryTimer)return;
  if(voiceRetryCount>=voiceRetryDelays.length){notify(t('voiceConnectionError'),'error');return;}
  const room=client.room;
  voiceRetryTimer=setTimeout(()=>{
    voiceRetryTimer=0;
    if(client.room===room&&!voice.ready)client.send('voice_refresh');
  },voiceRetryDelays[voiceRetryCount++]);
}
client.on('voice_config',packet=>voice.connect(packet));
client.on('voice_status',()=>{resetVoiceRetry();voice.disconnect();notify(t('voiceConnectionError'),'error');});
voice.addEventListener('connection-failed',retryVoice);
function leave(clearLink=true){lastSharedId='';lastSharedLink='';savePosition();clearTimeout(reconnectTimer);retryDelay=1000;resumeTime=0;resumePending=false;if(clearLink&&linkedRoom())history.replaceState(null,'',location.pathname+location.search);clearRestore();resetVoiceRetry();show('open-room-link',false);client.close();voice.disconnect();state=null;roomCode='';sourceGeneration++;sourceAbort?.abort();video.pause();video.removeAttribute('src');video.load();if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl='';info=null;source=null;requestedUrl='';sourceTitle='';mediaError='';converting=false;published='';delete $('player').dataset.selection;pendingMovie=false;prepare=-1;lastRevision=null;captions=[];messages=[];memberKey='';requestKey='';playBlocked=false;closeMenu();exitFull();for(const d of document.querySelectorAll('dialog[open]'))d.close();show('room',false);show('lobby');for(const id of ['mic','deafen','people','voice-unlock'])show(id,false);closeSocial();directory();recentRoom();}
on('leave','click',()=>leave());on('cancel-join','click',()=>leave());on('pending','cancel',e=>{e.preventDefault();leave();});
function renderState(force=false){
  if(!state)return;
  show('open-room-link',Boolean(state.stream?.url));
  const member=myMember();for(const id of ['play','back','forward','seek'])$(id).disabled=!canControl();
  text('connection',t('connected'));text('room-size',`${state.members.length} / ${state.capacity}`);text('movie-title',sourceTitle||t('noMovie'));text('fullscreen-name',sourceTitle||'Sync Player');
  text('room-status',converting?t('mediaConverting'):mediaError?t(mediaError):!info?t('pickCopy'):!client.synced?t('syncing'):state.playable?t('ready'):t('waiting'));
  const key=JSON.stringify(state.members)+language;
  if(force||key!==memberKey){memberKey=key;$('members').replaceChildren();for(const m of state.members){const li=document.createElement('li'),row=button('',()=>openMember(m.id));row.className='member-row';row.replaceChildren();const avatar=document.createElement('span');avatar.className='avatar';avatar.textContent=Array.from(m.name)[0]?.toUpperCase()||'?';const detail=document.createElement('span');detail.className='member-text';const name=document.createElement('strong');name.textContent=m.name+(m.id===client.id?' · '+t('you'):'');const status=document.createElement('small');status.textContent=(m.owner?t('host')+' · ':'')+t(m.ready?'ready':'waiting');detail.append(name,status);
  if(['web','android','windows'].includes(m.client)){const platform=document.createElement('small');platform.className='platform';platform.textContent=t('platform_'+m.client);detail.append(platform);}const dot=document.createElement('span');dot.className='ready-dot'+(m.ready?' ready':'');row.append(avatar,detail,dot);li.append(row);$('members').append(li);}}
  const requests=state.joinRequests||[],nextKey=JSON.stringify(requests.map(r=>[r.id,r.name]))+language;
  if(force||requestKey!==nextKey){requestKey=nextKey;$('requests').replaceChildren();for(const request of requests){const el=document.createElement('div');el.className='request';const name=document.createElement('strong');name.textContent=request.name+' · '+t('joinRequest');const actions=document.createElement('div');for(const accept of [true,false]){const action=button(t(accept?'accept':'reject'),()=>client.request('admit',{requestId:request.id,accept},'admission'));action.className='button '+(accept?'primary':'secondary');actions.append(action);}el.append(name,actions);$('requests').append(el);}}
  show('request-dot',requests.length>0);if(member&&!member.canSpeak&&state.owner!==client.id&&(voice.mic||voice.pendingMic))voice.microphone(false);renderVoice();
}
function renderVoice(){for(const id of ['mic','deafen'])$(id).setAttribute('aria-pressed',String(id==='mic'?voice.mic:voice.deaf));if(client.room)$('mic').disabled=!voice.ready;}
voice.addEventListener('change',()=>{if(voice.ready)resetVoiceRetry();else show('voice-unlock',false);renderVoice();if(client.room)client.send('voice',{active:voice.mic});});voice.addEventListener('error',()=>notify(t('voiceMicError'),'error'));voice.addEventListener('unlock',()=>show('voice-unlock'));voice.addEventListener('unlocked',()=>show('voice-unlock',false));
on('voice-unlock','click',()=>voice.unlock());on('voice-audio-unlock','click',()=>voice.unlock());on('deafen','click',()=>voice.deafen(!voice.deaf));
on('mic','click',()=>{if(voice.mic||voice.pendingMic){voice.microphone(false);return;}if(!myMember()?.canSpeak&&state?.owner!==client.id){notify(t('speakPermission'));return;}if(client.gate.allow('request:microphone'))voice.microphone(true);});
function socialTab(next){for(const name of ['members','chat']){$(name+'-tab').setAttribute('aria-selected',String(name===next));show(name+'-panel',name===next);}if(next==='chat')$('messages').scrollTop=$('messages').scrollHeight;}
on('members-tab','click',()=>socialTab('members'));on('chat-tab','click',()=>socialTab('chat'));
function closeSocial(){$('social').classList.remove('open');document.body.classList.remove('social-open');$('people').setAttribute('aria-expanded','false');}
on('people','click',()=>{$('social').classList.add('open');document.body.classList.add('social-open');$('people').setAttribute('aria-expanded','true');$('social-close').focus();});on('social-close','click',closeSocial);
on('social','keydown',e=>{if(e.key==='Escape'){closeSocial();$('people').focus();}if(e.key==='Tab'&&$('social').classList.contains('open')){const fields=[...$('social').querySelectorAll('button,input')].filter(el=>el.offsetParent!==null&&!el.disabled),first=fields[0],last=fields.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}});
let renderedMessages=new Map(),pendingChat='';
function renderChat(force=false){const list=$('messages'),atBottom=list.scrollHeight-list.scrollTop-list.clientHeight<55;if(force){list.replaceChildren();renderedMessages.clear();}const ids=new Set(messages.map(m=>m.id));for(const [id,el] of renderedMessages)if(!ids.has(id)){el.remove();renderedMessages.delete(id);}for(const m of messages){if(renderedMessages.has(m.id))continue;const el=document.createElement('li');el.className='message'+(m.member===client.id?' own':'');const name=document.createElement('strong');name.textContent=m.name;el.append(name);if(m.reply){const quote=document.createElement('span');quote.className='quote';quote.textContent=m.reply.name+': '+m.reply.text;el.append(quote);}const body=document.createElement('p');body.textContent=m.text;const action=button(t('reply'),()=>{reply=m;text('reply-text',m.name+': '+m.text);show('reply');$('chat-input').focus();});action.className='reply-action';el.append(body,action);list.append(el);renderedMessages.set(m.id,el);}text('chat-badge',messages.length);show('chat-empty',!messages.length);if(atBottom||force)list.scrollTop=list.scrollHeight;}
on('chat-form','submit',e=>{e.preventDefault();const value=$('chat-input').value.trim();if(!value||pendingChat)return;const id=crypto.randomUUID();if(client.request('chat',{id,text:value,...(reply?{replyTo:reply.id}:{})},'chat')){pendingChat=id;setTimeout(()=>{if(pendingChat===id)pendingChat='';},8000);}});on('reply-close','click',()=>{reply=null;show('reply',false);});
function openMember(id){const m=state?.members.find(m=>m.id===id);if(!m)return;selectedMember=id;text('member-name',m.name);$('member-volume').value=voice.gains.get(id)??100;$('can-control').checked=m.canControl;$('can-speak').checked=m.canSpeak;show('permissions',state.owner===client.id&&id!==client.id);openDialog('member');}
on('member-volume','input',e=>voice.gain(selectedMember,Number(e.target.value)));on('permissions','submit',e=>{e.preventDefault();if(client.request('permissions',{member:selectedMember,control:$('can-control').checked,speak:$('can-speak').checked},'permissions'))closeDialog('member');});
async function copyCode(){try{await navigator.clipboard.writeText(roomCode);notify(t('copied'));}catch{openSocialForCopy();}}
function openSocialForCopy(){$('people').click();const range=document.createRange();range.selectNodeContents($('invite-code'));const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);}
on('copy','click',copyCode);on('copy-code','click',copyCode);
function loadVideo(value,signal){
  if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl='';}
  video.pause();
  return new Promise((resolve,reject)=>{
    const loaded=()=>{if(video.videoWidth>0&&Number.isFinite(video.duration)&&video.duration>0)finish();else failed();};
    const failed=()=>finish(new Error('mediaError'));
    const timeout=setTimeout(()=>video.error?failed():loaded(),15000);
    function finish(error){
      clearTimeout(timeout);video.removeEventListener('loadeddata',loaded);video.removeEventListener('error',failed);signal.removeEventListener('abort',failed);
      error?reject(error):resolve();
    }
    video.addEventListener('loadeddata',loaded);video.addEventListener('error',failed);
    signal.addEventListener('abort',failed,{once:true});
    video.src=value instanceof Blob?(objectUrl=URL.createObjectURL(value)):value;video.load();
  });
}
async function openSource(value,kind,personal){
  if(!client.room){notify(t('notReady'));return;}
  if(!personal&&!canControl()){notify(t('permission'));return;}
  client.send('status',{ready:false,rtt:client.rtt,...(state?.stream?{streamId:state.stream.id,prepare:state.prepare}:{})});
  savePosition();resumeTime=0;resumePending=false;networkRetries=0;closeDialog('resume-movie');
  const generation=++sourceGeneration;sourceAbort?.abort();sourceAbort=new AbortController();
  converting=false;
  source=value;sourceKind=kind;sourceTitle=kind==='file'?value.name:t('directLink');info=null;published='';aligned=false;lastRevision=null;mediaError='';playBlocked=false;pendingMovie=!personal;
  requestedUrl=kind==='url'?value:'';
  fit='fit';zoom=1;brightness=1;captions=[];applyView();closeDialog('drawer');closeDialog('source');closeMenu();text('movie-title',sourceTitle);show('play-unlock',false);show('movie-error',false);text('room-status',t('verifying'));
  const signal=sourceAbort.signal;
  recovery.hidden=true;show('media-cancel',true);
  video.pause();video.removeAttribute('src');video.load();
  if(kind==='url')downloadSource.href=value;
  downloadSource.hidden=kind!=='url';
  try {
    let resolved=value;
    const identity=await identify(value,signal,url=>resolved=url);
    if(signal.aborted)return;
    value=resolved;source=value;
    const playable=await loadVideo(value,signal).then(()=>true,()=>false);
    if(signal.aborted)return;
    let duration=video.duration;
    if(!playable){
      converting=true;mediaError='';
      text('room-status',t('mediaConverting'));notify(t('mediaConverting'));
      try{
        let converted;
        try {
          const {remuxVideo}=await import('./remux.js');
          converted=await remuxVideo(value,signal,progress=>text('room-status',t('mediaPreparingLocal')+' '+progress+'%'));
        } catch(error) {
          signal.throwIfAborted();
          if(['localStorageFull'].includes(error.message))throw error;
          if(identity.size>256*1024*1024)throw new Error(error.message==='localStorageUnavailable'?'localStorageUnavailable':'remuxUnsupported');
          const {compatibleVideo}=await import('./compatibility.js');
          converted=await compatibleVideo(value,identity,signal);
        }
        if(signal.aborted)return;
        await loadVideo(converted.blob,signal);duration=converted.duration;
        mediaError='';
      }catch(error){if(catalog['web.'+error.message])throw error;throw new Error('mediaFallbackError');}
    }
    if(generation!==sourceGeneration)return;
    converting=false;
    info={...identity,duration,details:{width:video.videoWidth,height:video.videoHeight}};
    const saved=Number(storage.get('resume:'+info.fingerprint));
    if(canControl()&&saved>=10&&saved<duration-15&&!personal){
      resumeTime=saved;text('resume-time',time(saved));openDialog('resume-movie');
    }
    if(!personal){if(!client.request('movie',{identity:info,url:requestedUrl},'media')){pendingMovie=true;notify(t('requestFailed'),'error');}}else publish();
  }catch(error){if(generation!==sourceGeneration||signal.aborted)return;converting=false;pendingMovie=false;mediaError=catalog['web.'+error.message]?error.message:'mediaError';text('movie-error',t(mediaError));show('movie-error');recovery.hidden=false;notify(t(mediaError),'error');}
  finally{if(generation===sourceGeneration)show('media-cancel',false);}
}
on('file','change',e=>{const file=e.target.files[0];if(file)chooseSource(file,'file');e.target.value='';});
on('choose-empty','click',e=>{const r=e.currentTarget.getBoundingClientRect();sourceMenu(r.left,r.bottom);});function openLink(){openDialog('source');}
on('source-form','submit',e=>{e.preventDefault();try{const url=new URL($('url').value);if(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.hash)throw new Error();closeDialog('source');chooseSource(url.href,'url');}catch{notify(t('link'),'error');}});
let sourceChoice=null;
function chooseSource(value,kind){
  if(!canControl())return openSource(value,kind,true);
  if(!(state?.stream||state?.youtubeId||state?.duration>0))return openSource(value,kind,false);
  sourceChoice={value,kind,room:client.room};
  openDialog('source-scope');
}
for(const personal of [true,false])on(personal?'scope-personal':'scope-shared','click',()=>{
  const choice=sourceChoice;
  sourceChoice=null;closeDialog('source-scope');
  if(choice&&choice.room===client.room)openSource(choice.value,choice.kind,personal);
});
on('source-scope','close',()=>{if(!$('source-scope').open)sourceChoice=null;});
on('open-room-link','click',()=>{const link=state?.stream?.url;if(link)openSource(link,'url',true);});
function handleSelection(){
  const stream=state?.stream, next=stream?.id||'';
  if(next!==($('player').dataset.selection||'')){
    $('player').dataset.selection=next;
    pendingMovie=false;published='';aligned=false;lastRevision=null;
    video.pause();
    if(mediaError==='movie_source_mismatch')mediaError='';
  }
  if(prepare!==state.prepare){prepare=state.prepare;aligned=false;lastRevision=null;lastReady=null;}
  publish();
}
function publish(){
  if(!info||pendingMovie||!client.room)return;
  const stream=state?.stream;
  if(!stream||!stream.identity&&source!==stream.url&&requestedUrl!==stream.url)return;
  if(stream?.identity&&Math.floor(stream.identity.duration)!==Math.floor(info.duration)){
    if(mediaError!=='movie_source_mismatch')notify(t('movie_source_mismatch'),'error');
    mediaError='movie_source_mismatch';return;
  }
  const key=stream?.id||'local';if(published===key)return;
  const payload=stream?{source:'http',streamId:stream.id,...info}:{sha256:info.fingerprint,size:info.size,duration:info.duration,details:info.details};
  if(client.send('media',{media:payload}))published=key;
}
function target(){const events=state?.timeline||[];return [...events].reverse().find(e=>e.at<=client.time)||events[0];}
function readyStatus(force=false){if(!client.room)return;let cache=0;for(let i=0;i<video.buffered.length;i++)if(video.buffered.start(i)<=video.currentTime+.1&&video.buffered.end(i)>=video.currentTime)cache=Math.max(cache,video.buffered.end(i)-video.currentTime);const ready=Boolean(info&&published&&client.synced&&!mediaError&&!playBlocked&&(!state?.stream||(aligned&&(sourceKind==='file'||state.manualPause||target()?.playing&&state.playable&&video.readyState>=HTMLMediaElement.HAVE_FUTURE_DATA||cache>=2.9||video.currentTime+cache>=video.duration-.1))));if(force||ready!==lastReady||performance.now()-lastStatusAt>1000){client.send('status',{ready,rtt:client.rtt,...(state?.stream?{streamId:state.stream.id,prepare:state.prepare,failed:Boolean(mediaError)}:{})});lastStatusAt=performance.now();lastReady=ready;}}
const subtitleTracks=()=>Array.from(video.textTracks).filter(track=>['subtitles','captions'].includes(track.kind));
function disableSubtitleTracks(){for(const track of subtitleTracks())track.mode='disabled';}
function captionAt(position){
  const track=subtitleTracks().find(track=>track.mode==='hidden');
  if(track)return Array.from(track.activeCues||[]).map(cue=>cue.getCueAsHTML?.().textContent??cue.text??'').join('\n');
  let lo=0,hi=captions.length-1;
  while(lo<=hi){const mid=(lo+hi)>>1,cue=captions[mid];if(position<cue.start)hi=mid-1;else if(position>=cue.end)lo=mid+1;else return cue.text;}
  return '';
}
function tick(){
  if(performance.now()-lastSave>5000){savePosition();lastSave=performance.now();}
  if(resumePending&&state?.playable&&published&&client.control('seek',resumeTime,true)){resumePending=false;resumeTime=0;}
  setTimeout(tick,document.hidden?1000:100);text('current',time(video.currentTime));text('duration',time(info?.duration));if(!dragging){$('seek').max=info?.duration||1;$('seek').value=video.currentTime||0;}
  show('placeholder',!info);const cue=captionAt(video.currentTime);show('captions',Boolean(cue));if($('captions').textContent!==cue){const span=document.createElement('span');span.textContent=cue;$('captions').replaceChildren(span);}
  if(!state||!info||!client.synced||pendingMovie||!published||mediaError){readyStatus();return;}const event=target();if(!event)return;
  const position=Math.min(info.duration,Math.max(0,event.position+(event.playing?Math.max(0,client.time-event.at):0)));
  if(!dragging&&(!aligned||lastRevision!==event.revision)){if(Math.abs(video.currentTime-position)>.14)video.currentTime=position;lastRevision=event.revision;aligned=true;}
  const playing=event.playing&&position<info.duration-.03&&state.playable&&!dragging;
  if(playing&&video.paused&&!playBlocked&&!unlocking){unlocking=true;video.play().catch(()=>{playBlocked=true;show('play-unlock');}).finally(()=>unlocking=false);}
  else if(!playing&&!video.paused&&!unlocking)video.pause();
  const intended=event.playing||state.autoResume;const desiredIcon=intended?'pause':'play';if($('play').dataset.icon!==desiredIcon)icon($('play'),desiredIcon);$('play').setAttribute('aria-label',t(desiredIcon));
  readyStatus();
}
function play(){if(!canControl()){notify(t('permission'));return;}if(!info){notify(t('notReady'));return;}if(video.currentTime>=info.duration-.05){if(client.control('seek',0))client.control('play');return;}playBlocked=false;movieAudio.activate();video.play().then(()=>{if(!target()?.playing)video.pause();}).catch(()=>{playBlocked=true;show('play-unlock');});client.control(target()?.playing||state?.autoResume?'pause':'play');}
on('play','click',play);on('play-unlock','click',()=>{const current=target();if(current&&info){video.currentTime=Math.min(info.duration,Math.max(0,current.position+(current.playing?Math.max(0,client.time-current.at):0)));aligned=true;}playBlocked=false;movieAudio.activate();video.play().then(()=>{show('play-unlock',false);if(!target()?.playing)video.pause();readyStatus(true);}).catch(()=>{playBlocked=true;});});
function seekBy(amount){if(canControl()&&info&&client.control('seek',Math.min(info.duration,Math.max(0,video.currentTime+amount))))feedback((amount>0?'+':'−')+Math.abs(amount));}
on('back','click',()=>seekBy(-10));on('forward','click',()=>seekBy(10));
on('seek','input',()=>{dragging=true;text('current',time(Number($('seek').value)));});on('seek','change',()=>{const value=Number($('seek').value);dragging=false;if(canControl())client.control('seek',value,true);});on('seek','pointercancel',()=>{dragging=false;});
function feedback(value){text('feedback',value);show('feedback');clearTimeout(feedbackTimer);feedbackTimer=setTimeout(()=>show('feedback',false),900);}
function setVolume(value,userAction=false){if(userAction)movieAudio.activate();volume=Math.max(0,Math.min(100,Number(value)));movieAudio.set(volume);if(volume){lastVolume=volume;storage.set('lastVolume',volume);}storage.set('volume',volume);$('movie-volume').value=volume;text('volume-value',Math.round(volume)+'%');if($('popover-volume'))$('popover-volume').value=volume;if($('popover-volume-value'))text('popover-volume-value',Math.round(volume)+'%');icon($('volume'),volume?'volume':'mute');}
function applyView(){video.style.objectFit=fit==='fill'?'cover':'contain';video.style.transform=`scale(${zoom})`;video.style.filter=`brightness(${brightness})`;}
function closeMenu(){$('player-menu').inert=true;show('player-menu',false);for(const id of ['volume','subtitles','audio'])$(id).setAttribute('aria-expanded','false');}
function menu(trigger,fill){const el=$('player-menu'),closing=!el.hidden&&el.dataset.trigger===trigger;closeMenu();if(closing)return;el.classList.remove('context');el.style.removeProperty('left');el.style.removeProperty('top');el.replaceChildren();el.dataset.trigger=trigger;fill(el);el.inert=false;show('player-menu');$(trigger).setAttribute('aria-expanded','true');showChrome();}
function action(menu,key,callback,iconName,disabled=false){const item=button(t(key),()=>{closeMenu();callback();},iconName);item.disabled=disabled;menu.append(item);return item;}
function openPlaybackSettings(section){
  openSettings();
  $(section).scrollIntoView({block:'nearest'});
}
function subtitleMenu(){menu('subtitles',el=>{
  const tracks=subtitleTracks();
  action(el,'openSubtitle',()=>$('subtitle-file').click(),'subtitles');
  if(innerWidth<360)action(el,'audio',audioMenu,'audio',!video.audioTracks?.length);
  action(el,'captionsOff',()=>{captions=[];disableSubtitleTracks();show('captions',false);},'close',!captions.length&&!tracks.some(track=>track.mode==='hidden'));
  tracks.forEach((track,index)=>{
    const item=button(track.label||track.language||`${t('subtitles')} ${index+1}`,()=>{
      disableSubtitleTracks();
      track.mode='hidden';
      closeMenu();
    });
    item.setAttribute('aria-pressed',String(track.mode==='hidden'));
    el.append(item);
  });
  action(el,'subtitleSettings',()=>openPlaybackSettings('caption-settings'),'settings');
});}
function audioMenu(){menu('audio',el=>{const tracks=video.audioTracks;if(!tracks?.length){const p=document.createElement('p');p.className='hint';p.textContent=t('unsupportedAudio');el.append(p);return;}[...tracks].forEach((track,i)=>{const item=button(track.label||track.language||`${t('audio')} ${i+1}`,()=>{[...tracks].forEach((track,index)=>track.enabled=index===i);closeMenu();});item.setAttribute('aria-pressed',String(track.enabled));el.append(item);});});}
on('subtitles','click',subtitleMenu);on('audio','click',audioMenu);
on('volume','click',()=>menu('volume',el=>{const label=document.createElement('label');label.textContent=t('volume');const range=document.createElement('input');range.id='popover-volume';range.type='range';range.min=0;range.max=100;range.value=volume;range.setAttribute('aria-label',t('volume'));range.oninput=()=>setVolume(range.value,true);const output=document.createElement('output');output.id='popover-volume-value';output.textContent=Math.round(volume)+'%';label.append(range,output);el.append(label);action(el,volume?'mute':'unmute',()=>setVolume(volume?0:lastVolume,true),volume?'mute':'volume');if(!movieAudio.gain&&Math.abs(video.volume-volume/100)>.02){const hint=document.createElement('p');hint.className='hint';hint.textContent=t('iosVolume');el.append(hint);}}));
function sourceMenu(x,y){
  const el=$('player-menu'),player=$('player'),bounds=player.getBoundingClientRect();
  closeMenu();el.replaceChildren();el.dataset.trigger='stage';el.classList.add('context');
  action(el,'localFile',()=>$('file').click(),'open');
  action(el,'directLink',openLink,'link');
  const youtube=action(el,'YouTube',()=>{},'play',true);youtube.title=t('later');
  el.append(document.createElement('hr'));
  action(el,'subtitle_tracks_fff273',subtitleMenu,'subtitles');
  action(el,'audio_tracks_59d03b',audioMenu,'audio');
  action(el,'subtitleSettings',()=>openPlaybackSettings('caption-settings'),'settings');
  action(el,'audio_settings_419a6c',()=>openPlaybackSettings('movie-audio-settings'),'settings');
  action(el,'resync',resync,'sync');
  const divider=document.createElement('hr');el.append(divider);
  for(const value of ['fit','fill'])action(el,value,()=>{fit=value;zoom=1;applyView();feedback(t(value));},value);
  el.inert=false;
  show('player-menu');
  const w=el.offsetWidth,h=el.offsetHeight;
  el.style.left=Math.max(6,Math.min(x-bounds.left,bounds.width-w-6))+'px';
  el.style.top=Math.max(6,Math.min(y-bounds.top,bounds.height-h-6))+'px';
  el.querySelector('button')?.focus({preventScroll:true});
  showChrome();
}
let lastLongPress=-Infinity;
on('stage','contextmenu',e=>{if(e.target.closest('button,input'))return;if(e.pointerType!=='touch'&&performance.now()-lastLongPress>750)sourceMenu(e.clientX,e.clientY);});
document.addEventListener('contextmenu',e=>e.preventDefault());
on('player','keydown',e=>{
  if(e.target!==$('player')||!(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10')))return;
  e.preventDefault();const r=$('stage').getBoundingClientRect();sourceMenu(r.left+r.width/2,r.top+r.height/2);
});
document.addEventListener('pointerdown',e=>{if(!e.target.closest('#player-menu,#volume,#audio,#subtitles,#choose-empty'))closeMenu();});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){if(!$('player-menu').hidden){const trigger=$('player-menu').dataset.trigger;closeMenu();($(trigger==='stage'?'player':trigger))?.focus({preventScroll:true});return;}closeMenu();if($('player').classList.contains('expanded'))exitFull();}if(e.target.closest?.('button,input,select,textarea,dialog[open]')||document.querySelector('dialog[open]')||!client.room)return;if(e.code==='Space'){e.preventDefault();play();}if(e.code==='ArrowLeft'){e.preventDefault();seekBy(-10);}if(e.code==='ArrowRight'){e.preventDefault();seekBy(10);}if(e.code==='KeyF')toggleFull();});
function resync(){aligned=false;lastRevision=null;feedback(t('resyncing'));closeDialog('drawer');}
on('subtitle-file','change',async e=>{const file=e.target.files[0];if(!file)return;try{const result=parseCaptions(await file.text());if(!result.length)throw new Error();disableSubtitleTracks();captions=result;closeDialog('drawer');notify(t('captionsLoaded'));}catch{notify(t('captionError'),'error');}e.target.value='';});
let devices=[];
async function openSettings(){openDialog('settings');try{devices=await voice.devices();renderDevices();}catch{}}
const runningVersion=document.querySelector('meta[name=syncplayer-version]').content;
const checkUpdates=button('',()=>checkForUpdate(true),'sync');
checkUpdates.id='check-updates';
checkUpdates.className='button secondary wide';
checkUpdates.lastElementChild.dataset.i='updates_check';
const updateCard=document.createElement('section');
updateCard.className='setting-card';
const updateHeading=document.createElement('h3');
updateHeading.dataset.i='updates_title';
const currentVersion=document.createElement('p');
currentVersion.textContent=runningVersion;
const updateStatus=document.createElement('p');
updateStatus.className='muted';
updateStatus.setAttribute('role','status');
const automaticLabel=document.createElement('label');
automaticLabel.className='setting';
const automaticText=document.createElement('span');
automaticText.dataset.i='updates_auto';
const automaticUpdates=document.createElement('input');
automaticUpdates.type='checkbox';
automaticUpdates.checked=storage.get('updates:auto')!=='false';
automaticUpdates.addEventListener('change',()=>storage.set('updates:auto',automaticUpdates.checked));
automaticLabel.append(automaticText,automaticUpdates);
updateCard.append(updateHeading,currentVersion,automaticLabel,checkUpdates,updateStatus);
$('settings').append(updateCard);

const releaseNumber=value=>{
  const match=typeof value==='string'&&/^(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})(?:-web\.\d+)?$/.exec(value);
  if(!match)throw Error('Invalid update version');
  return Number(match[1])*100000000+Number(match[2])*10000+Number(match[3]);
};
let presentedUpdate=null;
async function checkForUpdate(manual=false){
  if(checkUpdates.disabled||presentedUpdate||runningVersion==='development')return;
  checkUpdates.disabled=true;
  if(manual)updateStatus.textContent=t('updates_checking');
  try {
    const response=await fetch('/api/updates/v1',{cache:'no-store',signal:AbortSignal.timeout(8000)});
    if(!response.ok)throw Error('Update status unavailable');
    const manifest=await response.json();
    if(manifest.schema!==1)throw Error('Invalid update manifest');
    const policy=manifest.platforms.web;
    if(!policy||releaseNumber(policy.version)<=releaseNumber(runningVersion)){
      if(manual)updateStatus.textContent=t('updates_current_ok');
      return;
    }
    const required=Boolean(policy.minimum&&releaseNumber(runningVersion)<releaseNumber(policy.minimum));
    if(!manual&&!required&&(!automaticUpdates.checked||Date.now()<Number(storage.get('updates:snooze:'+policy.version))))return;
    // The web player can update only when a new build is already being served.
    const latest=await fetch('/version.json',{cache:'no-store',signal:AbortSignal.timeout(8000)});
    if(!latest.ok||releaseNumber((await latest.json()).version)<releaseNumber(policy.version))throw Error('Web update not deployed');
    presentedUpdate={version:policy.version,required};
    const title=required?'updates_required':policy.security?'updates_security':'updates_available';
    text('software-update-title',t(title)+' · '+policy.version);
    text('software-update-notes',policy['notes_'+language]||policy.notes_en||'');
    show('software-update-later',!required);
    updateStatus.textContent='';
    openDialog('software-update');
  }catch{
    if(manual) updateStatus.textContent=t('updates_failed');
  }finally{
    checkUpdates.disabled=false;
  }
}
function laterUpdate(){
  if(!presentedUpdate||presentedUpdate.required)return;
  storage.set('updates:snooze:'+presentedUpdate.version,Date.now()+86400000);
  closeDialog('software-update');
}
on('software-update-later','click',laterUpdate);
on('software-update-reload','click',()=>location.reload());
on('software-update','cancel',event=>{event.preventDefault();laterUpdate();});
on('software-update','close',()=>{
  if(presentedUpdate?.required){openDialog('software-update');return;}
  presentedUpdate=null;
});
setTimeout(()=>checkForUpdate(),1500);
function renderDevices(){for(const [id,kind] of [['voice-input','audioinput'],['voice-output','audiooutput'],['movie-output','audiooutput']]){const select=$(id),previous=select.value;select.replaceChildren(new Option(t('defaultDevice'),''));devices.filter(d=>d.kind===kind).forEach((d,i)=>select.append(new Option(d.label||`${t(kind==='audioinput'?'microphone':'output')} ${i+1}`,d.deviceId)));select.value=previous;select.disabled=kind==='audiooutput'&&!(id==='movie-output'?video.setSinkId:HTMLMediaElement.prototype.setSinkId);}}
on('settings-open','click',openSettings);on('movie-volume','input',e=>setVolume(e.target.value,true));
on('caption-size','input',e=>{const value=Number(e.target.value);$('captions').style.fontSize=`${24*value/100}px`;storage.set('captionSize',value);text('caption-size-value',value+'%');});on('caption-background','change',e=>{document.documentElement.style.setProperty('--caption-bg',e.target.checked?'#0007':'transparent');storage.set('captionBg',e.target.checked?'1':'0');});
const defaultCaptionColor='#8080ff';
const captionPresets=new Set([defaultCaptionColor,'#ffffff','#ffff00','#b2a1ff','#80cbc4','#ffb4ab','#00ffff']);
function setCaptionColor(value){
  const color=/^#[0-9a-f]{6}$/i.test(value)?value.toLowerCase():defaultCaptionColor;
  $('captions').style.setProperty('--caption-color',color);
  $('caption-color').value=captionPresets.has(color)?color:'custom';
  $('caption-custom-color').value=color;
  storage.set('captionColor',color);
}
on('caption-color','change',e=>{
  if(e.target.value==='custom')$('caption-custom-color').focus();
  else setCaptionColor(e.target.value);
});
on('caption-custom-color','input',e=>setCaptionColor(e.target.value));
for(const [id,key,fallback,scale] of [['caption-outline','captionOutline',2,2],['caption-shadow','captionShadow',3,1]]){
  const field=$(id),previous=storage.get(key);
  field.value=previous!==''&&Number.isFinite(Number(previous))?previous:fallback;
  const apply=()=>{
    const length=Number(field.value);
    $('captions').style.setProperty('--'+id,`${length*scale}px`);
    text(id+'-value',length);
    storage.set(key,length);
  };
  field.addEventListener('input',apply);
  apply();
}
setCaptionColor(storage.get('captionColor'));
on('movie-output','change',e=>movieAudio.output(e.target.value).catch(()=>notify(t('voiceError'))));on('voice-input','change',e=>voice.selectInput(e.target.value).catch(()=>notify(t('voiceError'))));on('voice-output','change',e=>voice.selectOutput(e.target.value).catch(()=>notify(t('voiceError'))));
function showChrome(){clearTimeout(chromeTimer);$('player').classList.remove('chrome-hidden');if(isFull()&&$('player-menu').hidden)chromeTimer=setTimeout(()=>{if($('player-menu').hidden&&!document.querySelector('dialog[open]')&&!video.paused&&!dragging)$('player').classList.add('chrome-hidden');},3500);}
async function toggleFull(){
  if(isFull()){await exitFull();return;}
  rotationBefore=screen.orientation?.type?.startsWith('landscape')?'landscape':'portrait';rotationPreference=rotationBefore;
  try{if($('player').requestFullscreen)await $('player').requestFullscreen();else throw new Error();}
  catch{$('player').classList.add('expanded');document.body.classList.add('expanded-open');fullChanged();}
  showChrome();
}
async function exitFull(){if(document.fullscreenElement)await document.exitFullscreen().catch(()=>{});$('player').classList.remove('expanded');document.body.classList.remove('expanded-open');screen.orientation?.unlock?.();fullChanged();}
function fullChanged(){show('fullscreen-bar',isFull());closeMenu();showChrome();if(isFull())$('player').append($('toasts'));else{document.body.append($('toasts'));zoom=1;fit='fit';brightness=1;applyView();gesture=null;}}
on('fullscreen','click',toggleFull);on('exit-fullscreen','click',exitFull);document.addEventListener('fullscreenchange',fullChanged);
on('rotate','click',async()=>{const next=rotationPreference==='portrait'?'landscape':'portrait';try{if(!screen.orientation?.lock)throw new Error();await screen.orientation.lock(next);rotationPreference=next;}catch{notify(t('rotateHint'));}});
on('player','pointermove',showChrome);on('player','focusin',showChrome);
let holdTimer,holdConsumed=false;
on('stage','touchstart',e=>{clearTimeout(holdTimer);holdConsumed=false;if(e.target.closest('button,input'))return;if(e.touches.length===2){clearTimeout(singleTapTimer);gesture={multi:true,distance:Math.hypot(e.touches[0].clientX-e.touches[1].clientX,e.touches[0].clientY-e.touches[1].clientY),zoom};lastTap=null;}else if(e.touches.length===1){
  const start=gesture={x:e.touches[0].clientX,y:e.touches[0].clientY,time:performance.now(),volume,brightness};
  holdTimer=setTimeout(()=>{if(gesture!==start)return;gesture=null;lastTap=null;clearTimeout(singleTapTimer);lastLongPress=performance.now();holdConsumed=true;sourceMenu(start.x,start.y);},500);
}},{passive:true});
on('stage','touchmove',e=>{if(!gesture)return;if(Math.hypot(e.touches[0].clientX-gesture.x,e.touches[0].clientY-gesture.y)>10)clearTimeout(holdTimer);if(e.touches.length===2&&gesture.multi){e.preventDefault();const d=Math.hypot(e.touches[0].clientX-e.touches[1].clientX,e.touches[0].clientY-e.touches[1].clientY);zoom=Math.max(1,Math.min(3,gesture.zoom*d/Math.max(1,gesture.distance)));applyView();}else if(isFull()&&e.touches.length===1&&!gesture.multi){const r=$('stage').getBoundingClientRect(),dx=e.touches[0].clientX-gesture.x,dy=e.touches[0].clientY-gesture.y,fraction=(gesture.x-r.left)/r.width;if(Math.abs(dy)>12&&Math.abs(dy)>Math.abs(dx)){e.preventDefault();gesture.dragged=true;lastTap=null;clearTimeout(singleTapTimer);if(fraction>.6){setVolume(gesture.volume-dy/r.height*100,true);feedback(t('volume')+' '+Math.round(volume)+'%');}else if(fraction<.4){brightness=Math.max(.05,Math.min(1,gesture.brightness-dy/r.height));applyView();feedback(t('brightness')+' '+Math.round(brightness*100)+'%');}}}},{passive:false});
function setChromeHidden(hidden){
  if(!hidden){showChrome();return;}
  clearTimeout(chromeTimer);
  $('player').classList.add('chrome-hidden');
}
on('stage','touchend',e=>{
  clearTimeout(holdTimer);
  if(holdConsumed){holdConsumed=false;e.preventDefault();return;}
  if(!gesture)return;
  if(gesture.multi){if(!e.touches.length)gesture=null;return;}
  const touch=e.changedTouches[0],now=performance.now();
  const movement=Math.hypot(touch.clientX-gesture.x,touch.clientY-gesture.y);
  if(!gesture.dragged&&movement<18&&now-gesture.time<300){
    clearTimeout(singleTapTimer);
    if(lastTap&&now-lastTap.time<300&&Math.abs(lastTap.x-touch.clientX)<60){
      if(lastTap.wasHidden!==undefined)setChromeHidden(lastTap.wasHidden);
      const rect=$('stage').getBoundingClientRect(),fraction=(touch.clientX-rect.left)/rect.width;
      if(fraction<1/3)seekBy(-10);else if(fraction>2/3)seekBy(10);else play();
      lastTap=null;
    }else{
      const tap=lastTap={x:touch.clientX,time:now};
      singleTapTimer=setTimeout(()=>{
        if(!isFull())return;
        tap.wasHidden=$('player').classList.contains('chrome-hidden');
        setChromeHidden(!tap.wasHidden);
      },110);
    }
  }
  gesture=null;
},{passive:false});
on('stage','touchcancel',()=>{clearTimeout(holdTimer);holdConsumed=false;gesture=null;lastTap=null;clearTimeout(singleTapTimer);});
document.addEventListener('visibilitychange',()=>{if(document.hidden){savePosition();brightness=1;applyView();gesture=null;}else{aligned=false;lastRevision=null;}});
window.addEventListener('pagehide',()=>{voice.disconnect();client.close();});
function viewport(){document.documentElement.style.setProperty('--visual-height',`${window.visualViewport?.height||innerHeight}px`);}window.visualViewport?.addEventListener('resize',viewport);viewport();
new ResizeObserver(entries=>$('player').style.setProperty('--stage-height',entries[0].contentRect.height+'px')).observe($('stage'));
video.addEventListener('error',()=>{if(source&&info&&!converting){
  if(sourceKind==='url'&&!objectUrl&&video.error?.code===MediaError.MEDIA_ERR_NETWORK&&networkRetries<3){
    const generation=sourceGeneration;aligned=false;
    setTimeout(()=>{if(generation!==sourceGeneration)return;video.src=requestedUrl;video.load();lastRevision=null;aligned=false;},1000*2**networkRetries++);
  }else{mediaError='mediaError';readyStatus(true);}
}});for(const name of ['playing','canplay','pause','seeked'])video.addEventListener(name,()=>show('buffering',false));video.addEventListener('waiting',()=>{if(info&&target()?.playing)show('buffering');});
video.addEventListener('loadedmetadata',()=>{if(video.videoWidth)$('stage').style.aspectRatio=`${video.videoWidth}/${video.videoHeight}`;$('audio').disabled=!video.audioTracks?.length;$('audio').title=t(video.audioTracks?.length?'audio':'unsupportedAudio');});
document.addEventListener('dragover',e=>{if(client.room&&[...(e.dataTransfer?.types||[])].includes('Files'))e.preventDefault();});document.addEventListener('drop',e=>{if(!client.room)return;const file=[...(e.dataTransfer?.files||[])].find(f=>f.type.startsWith('video/')||/\.(mp4|mkv|mov|webm|avi|mpg|mpeg|ts|m4v)$/i.test(f.name));if(file){e.preventDefault();chooseSource(file,'file');}});
$('caption-size').value=Number(storage.get('captionSize')||100);$('caption-size').dispatchEvent(new Event('input'));$('caption-background').checked=storage.get('captionBg')==='1';$('caption-background').dispatchEvent(new Event('change'));
window.addEventListener('hashchange',()=>{
  const code=linkedRoom();
  if(code===client.room&&code)return;
  leave(false);
  if(code)restoreTimer=setTimeout(restoreLink,550);
});
setInterval(()=>{if(!client.room&&!document.hidden)directory();},10000);
translate();setVolume(volume);applyView();directory();recentRoom();restoreLink();tick();
$('rotate').hidden=!screen.orientation?.lock;
export { notify };
