/* Headless Chrome: real DOM/UI, coordinator, bilingual view, two peers. No prod access. */
import { spawn } from 'node:child_process';
import { mkdtemp, rm, readFile, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as sleep } from 'node:timers/promises';
import assert from 'node:assert/strict';
const root = resolve(fileURLToPath(new URL('../..', import.meta.url)));
const web = resolve(root, 'web');
const temp = await mkdtemp(join(tmpdir(), 'sp-browser-'));
const chrome = process.env.SYNCPLAYER_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const python = process.env.SYNCPLAYER_PYTHON || resolve(root, '.venv/Scripts/python.exe');
const directMovie = await readFile(join(web, 'qa', 'browser-sample.mp4'));
const rangeServer = createServer((req, res) => {
  const headers = {
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, HEAD, OPTIONS',
    'Access-Control-Allow-Headers': 'Range, Accept-Encoding',
    'Access-Control-Expose-Headers': 'Content-Range, ETag, Last-Modified',
    'Content-Type': 'video/mp4',
    'Accept-Ranges': 'bytes',
    'ETag': '"syncplayer-range-fixture"'
  };
  if (req.method === 'OPTIONS') { res.writeHead(204, headers).end(); return; }
  const match = /^bytes=(\d+)-(\d+)$/.exec(req.headers.range || '');
  if (!match) { res.writeHead(200, { ...headers, 'Content-Length': directMovie.length }).end(directMovie); return; }
  const start = Number(match[1]), end = Math.min(directMovie.length - 1, Number(match[2]));
  if (start > end) { res.writeHead(416, headers).end(); return; }
  res.writeHead(206, { ...headers, 'Content-Range': `bytes ${start}-${end}/${directMovie.length}`, 'Content-Length': end - start + 1 }).end(directMovie.subarray(start, end + 1));
});
await new Promise(resolve => rangeServer.listen(18767, '127.0.0.1', resolve));
const services = [
  spawn(python, ['-m','syncplayer.server','--host','127.0.0.1','--port','18765'], { cwd:root,env:{...process.env,SYNCPLAYER_STATE_DIR:temp},windowsHide:true }),
  spawn(process.execPath, ['scripts/dev.mjs'], { cwd:web,env:{...process.env,PORT:'4175'},windowsHide:true }),
  spawn(chrome, ['--headless=new','--no-first-run','--disable-extensions','--disable-gpu','--remote-debugging-port=9238','--window-size=1440,900','--force-device-scale-factor=1','--user-data-dir='+join(temp,'chrome'),'about:blank'], { stdio:'ignore',windowsHide:true }),
  spawn(chrome, ['--headless=new','--no-first-run','--disable-extensions','--disable-gpu','--remote-debugging-port=9239','--window-size=1440,900','--force-device-scale-factor=1','--user-data-dir='+join(temp,'chrome2'),'about:blank'], { stdio:'ignore',windowsHide:true })
];
async function ready(url) {
  for (let i=0;i<120;i++) {
    try {const result=await fetch(url);if(result.ok)return await result.json().catch(()=>null);} catch (_) {}
    await sleep(100);
  }
  throw new Error('Timed out opening '+url);
}
class CDP {
  constructor(url) {
    this.ws=new WebSocket(url);
    this.id=0;this.pending=new Map();
    this.ws.onmessage=event=>{
      const response=JSON.parse(event.data);
      if(!response.id)return;
      const pending=this.pending.get(response.id);
      if(!pending)return;
      this.pending.delete(response.id);
      if(response.error)pending.reject(new Error(JSON.stringify(response.error)));
      else pending.resolve(response.result||{});
    };
  }
  async open() {if(this.ws.readyState===WebSocket.OPEN)return;await new Promise((resolve,reject)=>{this.ws.onopen=resolve;this.ws.onerror=reject;});}
  send(method,params={}) {return new Promise((resolve,reject)=>{const id=++this.id;this.pending.set(id,{resolve,reject});this.ws.send(JSON.stringify({id,method,params}));});}
  async evaluate(expression) {
    const reply=await this.send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true});
    if(reply.exceptionDetails)throw new Error(reply.exceptionDetails.text+' '+JSON.stringify(reply.exceptionDetails.exception?.description||''));
    return reply.result?.value;
  }
  async navigate(url) {await this.send('Page.enable');await this.send('Runtime.enable');await this.send('Page.navigate',{url});await sleep(800);}
  close(){this.ws.close();}
}
async function page(port=9238) {
  const target=await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`,{method:'PUT'})).json();
  const client=new CDP(target.webSocketDebuggerUrl);
  await client.open();
  await client.send('Page.addScriptToEvaluateOnNewDocument',{source:"localStorage.setItem('syncplayer-server','ws://127.0.0.1:18765')"});
  await client.navigate('http://127.0.0.1:4175/');
  return client;
}
const wait=async (client,expression,timeout=12000)=>{
  const until=Date.now()+timeout;
  while(Date.now()<until){if(await client.evaluate(expression))return;await sleep(150);}
  throw new Error('UI timed out: '+expression);
};
async function physicalClick(client,id) {
  await client.evaluate(`document.getElementById('${id}').scrollIntoView({block:'center'})`);
  const point=await client.evaluate(`(()=>{const r=document.getElementById('${id}').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()`);
  await client.send('Input.dispatchMouseEvent',{type:'mousePressed',x:point.x,y:point.y,button:'left',clickCount:1});
  await client.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:point.x,y:point.y,button:'left',clickCount:1});
}
async function capture(client, name) {
  if (process.env.SYNCPLAYER_UI_CAPTURE !== '1') return;
  await sleep(330);
  const shot = await client.send('Page.captureScreenshot', {format:'png',captureBeyondViewport:false});
  await writeFile(join(web,'qa',`web5-${name}.png`),Buffer.from(shot.data,'base64'));
}
async function controlGeometry(client) {
  const result = await client.evaluate(`(()=>{
    const frame=document.getElementById('movie-frame').getBoundingClientRect();
    const controls=[...document.querySelectorAll('.transport-row button')].filter(e=>getComputedStyle(e).display!=='none' && e.getBoundingClientRect().width>0).map(e=>({id:e.id,...e.getBoundingClientRect().toJSON()}));
    return {frame:frame.toJSON(),controls};
  })()`);
  const sorted=result.controls.sort((x,y)=>x.x-y.x);
  for(let i=0;i<sorted.length;i++) {
    const r=sorted[i];
    assert(r.width>=43 && r.height>=43, `Small touch target ${r.id}: ${r.width}x${r.height}`);
    assert(r.x>=result.frame.x-1 && r.right<=result.frame.right+1,'Control outside frame '+r.id);
    if(i) assert(r.x>=sorted[i-1].right-1,'Controls overlap: '+sorted[i-1].id+' / '+r.id);
    assert(Math.abs(r.y-sorted[0].y)<5,'Media buttons wrapped onto another row');
  }
}
let a,b;
try {
  await ready('http://127.0.0.1:9238/json/version');
  await ready('http://127.0.0.1:9239/json/version');
  await ready('http://127.0.0.1:4175/');
  a=await page(9238);b=await page(9239);
  await wait(a,"!!document.getElementById('view-lobby') && !!document.getElementById('name-input')");
  assert.equal(await a.evaluate("document.documentElement.dir"),'rtl');
  assert.equal(await a.evaluate("document.querySelector('#i-menu path')?.getAttribute('d')"),'M4 6h16M4 12h16M4 18h16','Menu must use the native app icon');
  assert.equal(await a.evaluate("Boolean(document.getElementById('voice-unlock'))"),true,'Room audio unlock needs its own control');
  const toastMetrics = async client => client.evaluate("(()=>{const host=document.getElementById('toast-stack');const item=document.createElement('div');item.className='glass-toast';const label=document.createElement('span');label.textContent='Test';item.appendChild(label);host.prepend(item);const r=item.getBoundingClientRect();const h=host.getBoundingClientRect();item.remove();return {left:r.left,right:r.right,width:r.width,hostLeft:h.left,hostRight:h.right,viewport:innerWidth}})()");
  const faToast=await toastMetrics(a);
  assert(faToast.right > faToast.viewport-45 && faToast.width < 170,'Persian notification must be compact and anchored right: '+JSON.stringify(faToast));
  await a.evaluate("document.getElementById('language-toggle').click()");
  assert.equal(await a.evaluate("document.documentElement.dir"),'ltr');
  const enToast=await toastMetrics(a);
  assert(enToast.left < 45 && enToast.width < 170,'English notification must be compact and anchored left: '+JSON.stringify(enToast));
  assert.match(await a.evaluate("document.getElementById('join-heading').textContent"),/Join Sync Player/);
  assert.equal(await a.evaluate("Boolean(document.querySelector('#language-toggle svg use'))"),true,'Language switch must retain globe icon');
  const untranslated = await a.evaluate("(()=>{const walk=document.createTreeWalker(document.getElementById('view-lobby'),NodeFilter.SHOW_TEXT);let n;const lines=[];while(n=walk.nextNode()){if(n.parentElement.closest('[hidden]'))continue;if(/[\u0600-\u06ff]/.test(n.data)&&n.data.trim())lines.push(n.data.trim())}return [...new Set(lines)].slice(0,50)})()");
  if (untranslated.length) console.log('TRANSLATION GAPS:', JSON.stringify(untranslated));
  await a.evaluate("document.getElementById('language-toggle').click()");
  assert.equal(await a.evaluate("document.documentElement.dir"),'rtl');
  assert.equal(await a.evaluate("document.querySelectorAll('.section-caption').length === 0"),true,'Remove obsolete promotional dialog eyebrow labels');
  assert.match(await a.evaluate("document.getElementById('join-heading').textContent"),/ورود به Sync Player/);
  await capture(a,'lobby-fa');
  await a.evaluate("document.getElementById('settings-open').click()");
  assert.equal(await a.evaluate("document.getElementById('overlay-settings').open"),true);
  await capture(a,'settings-fa');
  await a.evaluate("document.getElementById('settings-close').click()");
  assert.equal(await a.evaluate("document.getElementById('overlay-settings').open"),false);
  await a.evaluate("document.getElementById('mode-create').click()");
  assert.equal(await a.evaluate("document.getElementById('mode-create').classList.contains('is-active')"),true);
  assert.equal(await a.evaluate("document.getElementById('mode-join').getAttribute('aria-selected')"),'false');
  await a.evaluate("document.getElementById('mode-join').click()");
  assert.equal(await a.evaluate("document.getElementById('mode-join').classList.contains('is-active')"),true);
  await a.evaluate("document.getElementById('name-input').value='Web Alice'; document.getElementById('server-input').value='ws://127.0.0.1:18765'; document.getElementById('mode-create').click(); document.getElementById('public-switch').checked=true; document.getElementById('create-room').click()");
  await wait(a,"!document.getElementById('view-room').hidden");
  const room=await a.evaluate("document.getElementById('room-code-display').textContent.trim()");
  assert.match(room,/^[A-Z2-9]{10}$/);
  await b.evaluate("document.getElementById('server-input').value='ws://127.0.0.1:18765';document.getElementById('refresh-rooms').click()");
  await wait(b, "document.querySelectorAll('.directory-room__details strong').length > 0");
  assert.equal(await b.evaluate("Boolean(document.querySelector('.directory-room__count .directory-room__state'))"),true,'Public room needs clear status and capacity');
  await b.evaluate(`document.getElementById('name-input').value='Web Bob';document.getElementById('server-input').value='ws://127.0.0.1:18765';document.getElementById('room-code-input').value='${room}';document.getElementById('join-room').click()`);
  await wait(b,"!document.getElementById('waiting-approval').hidden");
  await wait(a,"document.querySelectorAll('#join-requests > *').length > 0");
  await a.evaluate("document.querySelector('#join-requests button').click()");
  await wait(b,"!document.getElementById('view-room').hidden");
  await wait(a,"document.querySelectorAll('#member-list > li').length===2");
  if (process.env.SYNCPLAYER_UI_CAPTURE === '1') {
    const snapshot = await a.send('Page.captureScreenshot', {format:'png',captureBeyondViewport:false});
    await writeFile(join(web,'qa','ui-audit-room-desktop.png'),Buffer.from(snapshot.data,'base64'));
  }
  assert.equal(await a.evaluate("document.getElementById('members-empty').hidden"),true);
  await a.evaluate("document.querySelector('#member-list .member-name-action').click()");
  assert.equal(await a.evaluate("document.getElementById('member-dialog').open"),true);
  await a.evaluate("document.getElementById('member-dialog-close').click()");
  await b.evaluate("document.getElementById('tab-chat').click(); document.getElementById('chat-input').value='سلام از وب';document.getElementById('chat-form').requestSubmit()");
  await wait(a,"document.querySelector('#chat-messages')?.textContent.includes('سلام از وب')");
  assert.equal(await b.evaluate("document.getElementById('chat-empty').hidden"),true);
  await sleep(550);
  await b.evaluate("document.getElementById('chat-input').value='تنظیمات';document.getElementById('chat-form').requestSubmit()");
  await wait(a,"document.querySelector('#chat-messages').textContent.includes('تنظیمات')");
  await a.evaluate("document.getElementById('language-toggle').click();document.getElementById('tab-chat').click()");
  assert(await a.evaluate("document.querySelector('#chat-messages').textContent.includes('تنظیمات')"),'Language change must preserve user messages');
  await capture(a,'room-chat-en');
  await a.evaluate("document.getElementById('settings-open').click()");
  await capture(a,'settings-en');
  await a.evaluate("document.getElementById('settings-close').click();document.getElementById('language-toggle').click()");
  await controlGeometry(a);
  await physicalClick(a,'media-open');
  await capture(a,'source-fa');
  await physicalClick(a,'media-close');
  const sampleFor = file => `(async()=>{const bytes=await (await fetch('/qa/${file}')).arrayBuffer();const mediaFile=new File([bytes],'${file}',{type:'video/mp4'});const transfer=new DataTransfer();transfer.items.add(mediaFile);const input=document.getElementById('file-input');input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));return bytes.byteLength;})()`;
  const sample = sampleFor('browser-sample.mp4'), alternative = sampleFor('browser-alt.mp4');
  assert((await a.evaluate(sample))>1000);
  await wait(a,"document.getElementById('video-element').videoWidth>0");
  await wait(b,"document.getElementById('room-status').textContent.includes('آماده') || document.getElementById('toast-stack').textContent.includes('نسخه')");
  assert((await b.evaluate(alternative))>1000);
  await wait(b,"document.getElementById('video-element').videoWidth>0");
  await wait(a,"document.getElementById('room-status').textContent.includes('همه آماده')");
  const subtitle = `(()=>{const file=new File(['1\\n00:00:00,000 --> 00:00:01,000\\nسلام سینما\\n'],'captions.srt',{type:'text/plain'});const input=document.getElementById('subtitle-input');const dt=new DataTransfer();dt.items.add(file);input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));return true})()`;
  await a.evaluate(subtitle);
  await wait(a,"document.getElementById('toast-stack').textContent.includes('زیرنویس بارگذاری')");
  await a.evaluate("document.getElementById('player-play').click()");
  await wait(a,"document.getElementById('player-play').getAttribute('aria-label') === 'مکث'");
  await a.evaluate("const bar=document.getElementById('seek-slider');bar.value='3.2';bar.dispatchEvent(new Event('input',{bubbles:true}));bar.dispatchEvent(new Event('change',{bubbles:true}));");
  await wait(a,"document.getElementById('video-element').currentTime>2.8");
  await wait(b,"document.getElementById('video-element').currentTime>2.8");
  await a.evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{code:'Space',key:' ',bubbles:true,cancelable:true}))");
  await wait(a,"document.getElementById('player-play').getAttribute('aria-label') === 'پخش'");
  assert.equal(await b.evaluate("document.getElementById('seek-slider').disabled"),true);
  const directUrl = 'http://127.0.0.1:18767/movie.mp4';
  await a.evaluate(`document.getElementById('source-url-input').value='${directUrl}';document.getElementById('source-shared').checked=true;document.getElementById('source-shared').dispatchEvent(new Event('change'));document.getElementById('source-form').requestSubmit()`);
  await wait(a, `document.getElementById('video-element').currentSrc === '${directUrl}'`);
  await wait(b, `document.getElementById('video-element').currentSrc === '${directUrl}'`);
  await wait(b, `document.getElementById('video-element').readyState >= 2`);
  const desktop=await a.evaluate("({width:innerWidth,body:document.documentElement.scrollWidth})");
  if (desktop.body>desktop.width+2) console.log('DESKTOP OVERFLOW',await a.evaluate("Array.from(document.querySelectorAll('body *')).map(e=>({id:e.id,cls:e.className?.baseVal||e.className,rect:e.getBoundingClientRect().toJSON()})).filter(e=>e.rect?.right>innerWidth+3||e.rect?.left < -3).slice(0,25).map(e=>({id:e.id,cls:String(e.cls).slice(0,45),x:Math.round(e.rect.x),w:Math.round(e.rect.width),right:Math.round(e.rect.right)}))"));
  assert(desktop.body<=desktop.width+2,'Desktop horizontal overflow '+JSON.stringify(desktop));
  await controlGeometry(a);
  await capture(a,'player-desktop');
  await physicalClick(a,'player-fullscreen');
  await sleep(350);
  const fullscreenSupported = Boolean(await a.evaluate("Boolean(document.fullscreenElement)"));
  if (fullscreenSupported) {
    await capture(a,'fullscreen');
    await physicalClick(a,'player-fullscreen');
    await sleep(250);
    assert.equal(await a.evaluate("Boolean(document.fullscreenElement)"),false);
  } else {
    // Headless Chrome denies activation even through trusted CDP input.
    // Record this separately; do not claim fullscreen passed.
    assert(await a.evaluate("document.getElementById('toast-stack').textContent.includes('تمام‌صفحه')"),'Fullscreen failure should have a visible error');
    console.log('UNVERIFIED Chrome headless denied fullscreen activation; interactive Chrome/manual validation required.');
  }
  // Check responsive sizes with real Chrome emulation.
  await a.send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await sleep(350);
  const metrics=await a.evaluate("({width:innerWidth,body:document.documentElement.scrollWidth,lang:document.documentElement.lang,room:!document.getElementById('view-room').hidden})");
  assert.equal(metrics.room,true);
  assert(metrics.body<=metrics.width+2,'Mobile horizontal overflow '+JSON.stringify(metrics));
  assert.notEqual(await a.evaluate("getComputedStyle(document.querySelector('.brand__name')).display"),'none','iPhone room header should retain the WATCH TOGETHER logo');
  assert(await a.evaluate("document.getElementById('movie-screen').getBoundingClientRect().height < innerWidth * .75"),'Portrait iPhone video surface should not waste the viewport on empty letterboxing');
  assert.equal(await a.evaluate("parseFloat(getComputedStyle(document.getElementById('chat-input')).fontSize)>=16"),true,'iOS chat input should prevent autozoom');
  const mobileToast=await toastMetrics(a);
  assert(mobileToast.right > mobileToast.viewport-30 && mobileToast.width < 170,'Mobile RTL toast must stay on the right: '+JSON.stringify(mobileToast));
  assert.equal(await a.evaluate("document.getElementById('mobile-room-toggle').hidden"),false);
  if (process.env.SYNCPLAYER_UI_CAPTURE === '1') {
    const snapshot = await a.send('Page.captureScreenshot', {format:'png',captureBeyondViewport:false});
    await writeFile(join(web,'qa','ui-audit-room-mobile.png'),Buffer.from(snapshot.data,'base64'));
  }
  await controlGeometry(a);
  await capture(a,'player-mobile-fa');
  await physicalClick(a,'player-subtitle');
  assert.equal(await a.evaluate("document.getElementById('subtitle-track-menu').hidden"),false);
  await capture(a,'subtitles-mobile');
  await physicalClick(a,'player-subtitle');
  assert.equal(await a.evaluate("document.getElementById('subtitle-track-menu').hidden"),true,'Second subtitle click should close menu');
  await physicalClick(a,'player-more');
  await physicalClick(a,'player-more');
  assert.equal(await a.evaluate("document.getElementById('subtitle-track-menu').hidden"),true);
  await a.evaluate("document.getElementById('mobile-room-toggle').click()");
  assert.equal(await a.evaluate("document.getElementById('room-sidebar').classList.contains('open')"),true);
  assert.equal(await a.evaluate("document.getElementById('mobile-sidebar-scrim').hidden"),false);
  await capture(a,'chat-mobile-fa');
  await a.evaluate("document.getElementById('mobile-sidebar-scrim').click()");
  assert.equal(await a.evaluate("document.getElementById('room-sidebar').classList.contains('open')"),false);
  await a.send('Emulation.setDeviceMetricsOverride',{width:320,height:720,deviceScaleFactor:1,mobile:true});
  await sleep(250);
  const compact=await a.evaluate("({width:innerWidth,body:document.documentElement.scrollWidth,more:getComputedStyle(document.getElementById('player-more')).display})");
  assert(compact.body<=compact.width+2,'Compact mobile horizontal overflow '+JSON.stringify(compact));
  assert.notEqual(compact.more,'none','320px track menu must be accessible');
  await controlGeometry(a);
  await physicalClick(a,'player-more');
  const popover=await a.evaluate("document.getElementById('subtitle-track-menu').getBoundingClientRect().toJSON()");
  const frame=await a.evaluate("document.getElementById('movie-frame').getBoundingClientRect().toJSON()");
  assert(popover.top>=frame.top-1 && popover.right<=frame.right+1,'Compact menu must stay inside player');
  assert(await a.evaluate("Boolean(document.getElementById('menu-volume'))"),'Mobile volume must remain adjustable');
  await capture(a,'compact-menu-fa');
  await a.send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape'});
  assert.equal(await a.evaluate("document.getElementById('subtitle-track-menu').hidden"),true,'Escape should dismiss menu');
  await a.evaluate("document.getElementById('player-mute').click()");
  assert.equal(await a.evaluate("document.getElementById('volume-slider').value"),'0');
  assert.equal(await a.evaluate("document.querySelector('#player-mute use').getAttribute('href')"),'#i-muted');
  await a.evaluate("document.getElementById('player-mute').click()");
  assert(Number(await a.evaluate("document.getElementById('volume-slider').value"))>0);
  for(const width of [360,390,768,1024,1280]) {
    await a.send('Emulation.setDeviceMetricsOverride',{width,height:844,deviceScaleFactor:1,mobile:width<800});
    await sleep(150); await controlGeometry(a);
  }
  await a.evaluate("document.getElementById('language-toggle').click()");
  await a.send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await capture(a,'player-mobile-en');
  await a.evaluate("document.getElementById('settings-open').click()");
  await capture(a,'settings-mobile-en');
  await a.evaluate("document.getElementById('settings-close').click()");
  const toastResult=await a.evaluate(`(async()=>{
    const {createNotices}=await import('/src/notices.js');
    const host=document.getElementById('toast-stack');host.replaceChildren();
    const send=createNotices(host,()=> 'Close');
    for(let i=0;i<12;i++)send('Same message');
    const duplicateCount=host.children.length;
    send('Second');send('Third');send('Fourth');
    const messages=[...host.children].map(e=>e.dataset.message);
    host.firstElementChild.querySelector('button').click();
    return {duplicateCount,messages,afterClose:host.children.length};
  })()`);
  assert.equal(toastResult.duplicateCount,1,'Repeated notices should refresh one card');
  assert.deepEqual(toastResult.messages,['Fourth','Third','Second']);
  assert.equal(toastResult.afterClose,2);
  await capture(a,'toast-stack-en');
  console.log('PASS Chrome UI: FA/EN RTL/LTR, 2 browsers admission/chat, different-encode Hybrid, shared play/seek, direct HTTP Range/CORS from separate media host, SRT, guest seek denied, mobile/desktop geometry.');
} finally {
  a?.close();b?.close();
  for (const service of services) service.kill();
  rangeServer.close();
  await sleep(400);
  await rm(temp,{recursive:true,force:true,maxRetries:8,retryDelay:250}).catch(()=>{});
}
