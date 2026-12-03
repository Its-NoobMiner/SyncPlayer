import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {readFile,writeFile,mkdtemp,rm} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {setTimeout as sleep} from 'node:timers/promises';
import {createServer} from 'node:http';
import {RequestGate} from '../src/coordinator.js';
import {fingerprint,parseCaptions} from '../src/media.js';
const web=resolve(fileURLToPath(new URL('..',import.meta.url))),root=resolve(web,'..'),temp=await mkdtemp(join(tmpdir(),'sp-mobile-web-'));
const python=join(root,'.venv/Scripts/python.exe'),chrome='C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const gate=new RequestGate();for(let i=0;i<12;i++)assert(gate.allow('local:settings'));assert.equal(gate.items.size,0);for(let i=0;i<32;i++)assert(gate.allow('request:seek'));for(let i=0;i<16;i++)assert(gate.allow('request:directory'));assert.equal(gate.allow('request:directory'),false);assert(gate.allow('request:directory',true));assert(gate.allow('request:transport'));
assert.equal(parseCaptions('WEBVTT\n\n00:00.000 --> 00:02.000\nسلام\n')[0].text,'سلام');
const fixture=join(web,'qa/sample.mp4');
execFileSync('C:\\FFmpeg\\bin\\ffmpeg.exe',['-v','error','-y','-f','lavfi','-i','testsrc2=size=640x360:rate=24','-t','30','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',fixture],{windowsHide:true});
execFileSync('C:\\FFmpeg\\bin\\ffmpeg.exe',['-v','error','-y','-f','lavfi','-i','testsrc2=size=320x180:rate=24','-f','lavfi','-i','sine=frequency=440','-t','3','-c:v','mpeg4','-c:a','pcm_s16le',join(web,'qa/compat.avi')],{windowsHide:true});
const bytes=await readFile(fixture);const jsHash=await fingerprint(bytes.length,async(s,n)=>bytes.subarray(s,s+n));
const pyHash=execFileSync(python,['-c','from syncplayer.content_id import local; import sys; print(local(sys.argv[1]))',fixture],{cwd:root,windowsHide:true}).toString().trim();assert.equal(jsHash,pyHash,'Native and browser fingerprint must match exactly');
let redirectCount=0;
const range=createServer((req,res)=>{
  const headers={'Content-Type':'video/mp4','Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'Range','Access-Control-Expose-Headers':'Content-Range, ETag','Accept-Ranges':'bytes','ETag':'"fixture"'};
  if(req.method==='OPTIONS'){res.writeHead(204,headers).end();return;}
  if(req.url==='/redirect'){
    res.writeHead(302,{...headers,Location:'/movie.mp4?token='+ ++redirectCount}).end();
    return;
  }
  const match=/bytes=(\d+)-(\d*)/.exec(req.headers.range||'');
  if(match){
    const start=Number(match[1]),end=match[2]?Math.min(bytes.length-1,Number(match[2])):bytes.length-1;
    res.writeHead(206,{...headers,'Content-Length':end-start+1,'Content-Range':`bytes ${start}-${end}/${bytes.length}`}).end(bytes.subarray(start,end+1));
  }else res.writeHead(200,{...headers,'Content-Length':bytes.length}).end(bytes);
});
await new Promise(done=>range.listen(18767,'127.0.0.1',done));
const services=[spawn(python,['-m','syncplayer.server','--host','127.0.0.1','--port','18765'],{cwd:root,env:{...process.env,SYNCPLAYER_STATE_DIR:temp},windowsHide:true,stdio:'ignore'}),spawn(process.execPath,['scripts/serve.mjs'],{cwd:web,env:{...process.env,PORT:'4175'},windowsHide:true,stdio:'ignore'})];
for(const port of [9238,9239])services.push(spawn(chrome,['--headless=new','--no-first-run','--disable-extensions','--disable-gpu','--remote-debugging-port='+port,'--window-size=1440,1000','--force-device-scale-factor=1','--user-data-dir='+join(temp,String(port)),'about:blank'],{windowsHide:true,stdio:'ignore'}));
async function ready(url){for(let i=0;i<100;i++){try{const r=await fetch(url);if(r.ok)return;}catch{}await sleep(100);}throw Error('Service timeout '+url);}
class Page{
  constructor(url){this.ws=new WebSocket(url);this.id=0;this.pending=new Map();this.errors=[];this.ws.onmessage=e=>{const p=JSON.parse(e.data);if(p.method==='Runtime.exceptionThrown')this.errors.push(p.params.exceptionDetails);if(!p.id)return;const call=this.pending.get(p.id);if(!call)return;this.pending.delete(p.id);p.error?call.reject(Error(JSON.stringify(p.error))):call.resolve(p.result);};}
  async open(){await new Promise((ok,no)=>{this.ws.onopen=ok;this.ws.onerror=no;});}
  send(method,params={}){return new Promise((resolve,reject)=>{const id=++this.id;this.pending.set(id,{resolve,reject});this.ws.send(JSON.stringify({id,method,params}));});}
  async eval(expression){const r=await this.send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result?.value;}
  async click(id,button='left'){await sleep(330);await this.eval(`document.getElementById('${id}').scrollIntoView({block:'nearest'})`);const r=await this.eval(`document.getElementById('${id}').getBoundingClientRect().toJSON()`);for(const type of ['mousePressed','mouseReleased'])await this.send('Input.dispatchMouseEvent',{type,x:r.x+r.width/2,y:r.y+r.height/2,button,clickCount:1});}
  async size(width,height=844){await this.send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<800});await sleep(300);}
  async shot(name){await sleep(400);const r=await this.send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile(join(web,'qa',name+'.png'),Buffer.from(r.data,'base64'));}
}
async function page(port){const target=await(await fetch(`http://127.0.0.1:${port}/json/new?about:blank`,{method:'PUT'})).json();const p=new Page(target.webSocketDebuggerUrl);await p.open();await p.send('Page.enable');await p.send('Runtime.enable');await p.send('Page.addScriptToEvaluateOnNewDocument',{source:"localStorage.setItem('sp-web:server','ws://127.0.0.1:18765');const nativeSend=WebSocket.prototype.send;WebSocket.prototype.send=function(data){if(typeof data==='string'&&data.includes('\"join\"'))window.qaRoomSocket=this;return nativeSend.call(this,data)}"});await p.send('Page.navigate',{url:'http://127.0.0.1:4175'});await wait(p,"document.getElementById('join')?.textContent.includes('ورود')");return p;}
async function wait(p,expression,timeout=18000){const deadline=Date.now()+timeout;while(Date.now()<deadline){if(await p.eval(expression))return;await sleep(150);}throw Error('UI timeout '+expression+'\n'+JSON.stringify(await p.eval("[document.getElementById('room-status')?.textContent,document.getElementById('video')?.error?.message,document.getElementById('video')?.readyState,document.getElementById('video')?.currentTime,[...document.querySelectorAll('.toast')].map(e=>e.textContent)]"))+'\n'+JSON.stringify(p.errors));}
async function geometry(p){const result=await p.eval(`(()=>{const frame=document.getElementById('player').getBoundingClientRect();return {w:innerWidth,body:document.documentElement.scrollWidth,frame:frame.toJSON(),controls:[...document.querySelectorAll('.transport button')].filter(b=>b.getBoundingClientRect().width>0).map(b=>({id:b.id,...b.getBoundingClientRect().toJSON()}))}})()`);assert(result.body<=result.w+1,'Horizontal overflow '+JSON.stringify(result));const controls=result.controls.sort((a,b)=>a.x-b.x);for(let i=0;i<controls.length;i++){const c=controls[i];assert(c.width>=44&&c.height>=44,'Small target '+c.id);assert(c.left>=result.frame.left-1&&c.right<=result.frame.right+1,'Outside player '+c.id);if(i)assert(c.left>=controls[i-1].right-1,'Overlapping controls');assert(Math.abs(c.top-controls[0].top)<4,'Wrapped controls');}}
let a,b;
const report={date:new Date().toISOString().slice(0,10),passed:false,physical_iphone_tested:false,microphone_opened:false,production_deployed:false,checks:[]};
try{
  await Promise.all([ready('http://127.0.0.1:9238/json/version'),ready('http://127.0.0.1:9239/json/version'),ready('http://127.0.0.1:4175')]);
  a=await page(9238);b=await page(9239);await a.size(390);await a.shot('01-iphone-lobby-fa');
  assert.equal(await a.eval("document.getElementById('language').nextElementSibling?.href"),'https://github.com/Its-NoobMiner/SyncPlayer');
  assert.equal(await a.eval("(()=>{const icon=document.querySelector('#github-link path');const style=getComputedStyle(icon);return icon.getBoundingClientRect().width>0&&style.fill===style.color;})()"),true,'The GitHub glyph must paint in the header color');
  assert.equal(await a.eval("document.querySelector('.connection-settings,#server,.lobby-feature a')===null"),true);
  report.checks.push('GitHub sits next to the language button; the lobby exposes no connection settings or duplicate GitHub link');
  const selection=await b.eval(`(()=>{
    document.addEventListener('contextmenu',event=>window.lastContextMenuCanceled=event.defaultPrevented);
    const name=document.getElementById('name');
    name.value='Guest';name.select();
    return [getComputedStyle(document.querySelector('.welcome h1')).userSelect,getComputedStyle(name).userSelect,name.selectionEnd-name.selectionStart];
  })()`);
  assert.deepEqual(selection,['none','text',5]);
  await b.click('name','right');
  assert.equal(await b.eval('window.lastContextMenuCanceled'),true,'The browser context menu is canceled even over editable fields');
  await a.eval("document.getElementById('name').value='میزبان';document.getElementById('mode-create').click();document.getElementById('public').checked=true;document.getElementById('capacity').value='3';document.getElementById('create').click()");
  await wait(a,"!document.getElementById('room').hidden");const code=await a.eval("document.getElementById('invite-code').textContent");assert.match(code,/^[A-Z2-9]{10}$/);
  await b.eval(`document.getElementById('name').value='Guest';document.getElementById('code').value='${code}';document.getElementById('join').click()`);await wait(b,"document.getElementById('pending').open");await wait(a,"document.querySelector('#requests button')");
  await a.eval("document.querySelector('#requests button').click()");await wait(b,"!document.getElementById('room').hidden");await wait(a,"document.querySelectorAll('#members li').length===2");
  report.checks.push('Real coordinator, public room, host admission, two independent Chrome profiles');
  assert.equal(await a.eval('location.hash'),'#/room/'+code);
  assert.equal(await b.eval('location.hash'),'#/room/'+code);
  await b.send('Page.reload');
  await wait(b,"document.getElementById('lobby')?.hidden && !document.getElementById('room').hidden");
  assert.equal(await b.eval('location.hash'),'#/room/'+code);
  assert.equal(await b.eval("document.getElementById('pending').open"),false);
  await b.eval("location.hash=''");
  await wait(b,"!document.getElementById('lobby').hidden && !document.getElementById('recent-room').hidden");
  assert.equal(await b.eval("document.getElementById('recent-code').textContent"),code);
  await b.eval(`location.hash='#/room/${code}'`);
  await wait(b,"!document.getElementById('room').hidden");
  report.checks.push('An approved guest survives refresh and reopening the room URL, and clearing the hash returns to the lobby');

  await a.click('people');await a.click('chat-tab');await a.eval("document.getElementById('chat-input').value='تنظیمات';document.getElementById('chat-form').requestSubmit()");await wait(b,"document.getElementById('messages').textContent.includes('تنظیمات')");assert(await a.eval("document.querySelector('#chat-form button').getBoundingClientRect().left>document.getElementById('chat-input').getBoundingClientRect().left"));await a.shot('02-iphone-chat-fa');await a.click('social-close');
  await a.click('language');assert.equal(await a.eval('document.documentElement.dir'),'ltr');assert(await a.eval("document.getElementById('messages').textContent.includes('تنظیمات')"),'User messages must not be translated');await a.click('language');
  const native=spawn(python,[join(web,'tests/native-peer.py'),code],{cwd:root,env:{...process.env,PYTHONPATH:root},windowsHide:true});services.push(native);
  let nativeOutput='';native.stdout.on('data',b=>nativeOutput+=b);native.stderr.on('data',b=>nativeOutput+=b);
  const nativeDone=new Promise(resolve=>native.on('exit',resolve));
  await wait(a,"document.querySelector('#requests button')");await a.eval("document.querySelector('#requests button').click()");
  await wait(a,"document.getElementById('messages').textContent.includes('Hello from the native connection')");
  assert.equal(await nativeDone,0,nativeOutput);await wait(a,"document.querySelectorAll('#members li').length===2");
  report.checks.push('Actual Windows open_connection/join_room interoperates with browser admission and chat');
  const file=`(async()=>{const bytes=await(await fetch('/qa/sample.mp4')).arrayBuffer();const file=new File([bytes],'Movie.mp4',{type:'video/mp4'});const dt=new DataTransfer();dt.items.add(file);const input=document.getElementById('file');input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));})()`;
  await a.eval(file);await wait(a,"document.getElementById('video').videoWidth>0");await b.eval(file);await wait(a,"document.getElementById('room-status').textContent.includes('آمادهٔ تماشا')");await wait(b,"!document.getElementById('placeholder').hidden===false");
  const subtitle=`(()=>{const file=new File(['1\\n00:00:00,000 --> 00:00:28,000\\nسلام از سینک پلیر\\n'],'movie.srt');const dt=new DataTransfer();dt.items.add(file);const input=document.getElementById('subtitle-file');input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));})()`;
  await a.eval(subtitle);await wait(a,"document.getElementById('captions').textContent.includes('سلام')");await geometry(a);await a.shot('03-iphone-player-fa');
  await a.click('play');await wait(b,"!document.getElementById('video').paused");await a.eval("const bar=document.getElementById('seek');bar.value='7';bar.dispatchEvent(new Event('input'));bar.dispatchEvent(new Event('change'))");await wait(b,"document.getElementById('video').currentTime>6.8");assert.equal(await b.eval("document.getElementById('seek').disabled"),true);
  report.checks.push('Shared play and continuous seek, guest controls disabled, SRT subtitles, exact native fingerprint');
  const retainedSource=await b.eval("document.getElementById('video').currentSrc");
  await b.eval("window.qaRoomSocket.close()");
  await wait(b,"document.getElementById('reconnecting').open && document.getElementById('lobby').hidden");
  await wait(b,"!document.getElementById('reconnecting').open && document.getElementById('room-status').textContent.includes('آمادهٔ تماشا')");
  assert.equal(await b.eval("document.getElementById('video').currentSrc"),retainedSource);
  assert.equal(await b.eval('location.hash'),'#/room/'+code);
  report.checks.push('Dropped socket rejoins a public room and retains the selected local video');
  await a.click('volume');await a.eval("document.getElementById('popover-volume').value=0;document.getElementById('popover-volume').dispatchEvent(new Event('input'))");assert.equal(await a.eval("document.getElementById('video').muted"),true);await a.click('volume');
  await a.click('subtitles');assert.equal(await a.eval("document.getElementById('player-menu').hidden"),false);await a.shot('04-iphone-subtitles');await a.click('subtitles');assert.equal(await a.eval("document.getElementById('player-menu').hidden"),true);
  await a.click('drawer-open');await a.shot('05-iphone-drawer');await a.click('settings-open');await a.shot('06-iphone-settings-fa');await a.eval("document.querySelector('[data-close=settings]').click()");
  await a.click('fullscreen');await wait(a,"Boolean(document.fullscreenElement)||document.getElementById('player').classList.contains('expanded')");await geometry(a);await a.shot('07-iphone-fullscreen');await a.click('exit-fullscreen');await wait(a,"!document.fullscreenElement&&!document.getElementById('player').classList.contains('expanded')");
  assert.equal(await a.eval("document.getElementById('video').style.transform"),'scale(1)');
  await a.send('Emulation.setTouchEmulationEnabled',{enabled:true});
  const stage=await a.eval("document.getElementById('stage').getBoundingClientRect().toJSON()");
  const touch=async(type,points)=>a.send('Input.dispatchTouchEvent',{type,touchPoints:points.map(([x,y],i)=>({x,y,id:i+1}))});
  await touch('touchStart',[[stage.left+stage.width*.3,stage.top+stage.height*.5],[stage.left+stage.width*.7,stage.top+stage.height*.5]]);
  await touch('touchMove',[[stage.left+stage.width*.1,stage.top+stage.height*.5],[stage.left+stage.width*.9,stage.top+stage.height*.5]]);await touch('touchEnd',[]);
  assert(Number((await a.eval("document.getElementById('video').style.transform")).match(/scale\(([^)]+)/)[1])>1.5,'Pinch should zoom the actual video');
  await a.click('fullscreen');const fullStage=await a.eval("document.getElementById('stage').getBoundingClientRect().toJSON()");
  await touch('touchStart',[[fullStage.left+fullStage.width*.8,fullStage.top+fullStage.height*.6]]);await touch('touchMove',[[fullStage.left+fullStage.width*.8,fullStage.top+fullStage.height*.35]]);await touch('touchEnd',[]);
  assert(Number((await a.eval("document.getElementById('volume-value').textContent")).replace('%',''))>0,'Fullscreen drag should change movie gain');
  await touch('touchStart',[[fullStage.left+fullStage.width*.2,fullStage.top+fullStage.height*.3]]);await touch('touchMove',[[fullStage.left+fullStage.width*.2,fullStage.top+fullStage.height*.6]]);await touch('touchEnd',[]);
  assert.notEqual(await a.eval("document.getElementById('video').style.filter"),'brightness(1)');
  await a.eval(`(() => {
    const player=document.getElementById('player');
    player.classList.add('chrome-hidden');
    document.getElementById('stage').addEventListener('touchend',()=> {
      const released=performance.now();
      const observer=new MutationObserver(()=>{
        if(player.classList.contains('chrome-hidden'))return;
        window.revealLatency=performance.now()-released;
        observer.disconnect();
      });
      observer.observe(player,{attributes:true,attributeFilter:['class']});
    },{once:true});
  })()`);
  await touch('touchStart',[[fullStage.left+fullStage.width*.5,fullStage.top+fullStage.height*.5]]);
  await touch('touchEnd',[]);
  await wait(a,'Number.isFinite(window.revealLatency)');
  assert((await a.eval('window.revealLatency'))<270,'Playback controls should begin revealing before the double-tap window ends');
  report.checks.push('A single fullscreen touch begins revealing controls before the double-tap timeout');
  await a.eval("document.getElementById('exit-fullscreen').click()");await wait(a,"!document.fullscreenElement&&!document.getElementById('player').classList.contains('expanded')");assert.equal(await a.eval("document.getElementById('video').style.filter"),'brightness(1)');assert.equal(await a.eval("document.getElementById('video').style.transform"),'scale(1)');
  const portraitStage=await a.eval("document.getElementById('stage').getBoundingClientRect().toJSON()");
  await touch('touchStart',[[portraitStage.left+portraitStage.width*.4,portraitStage.top+portraitStage.height*.45]]);
  await wait(a,"!document.getElementById('player-menu').hidden && document.getElementById('player-menu').classList.contains('context')");
  await touch('touchEnd',[]);
  await sleep(350);
  assert.equal(await a.eval("document.querySelectorAll('#player-menu button').length"),10);
  assert(await a.eval("!document.getElementById('player-menu').hidden&&!document.querySelector('dialog[open]')"),'Releasing a long press must leave the popup open without activating an item');
  await a.eval("document.querySelectorAll('#player-menu button')[5].click()");
  await wait(a,"document.getElementById('settings').open");
  const captionStyle=()=>a.eval(`(()=> {
    const style=getComputedStyle(document.getElementById('captions'));
    return {color:style.color,stroke:style.webkitTextStrokeColor,width:style.webkitTextStrokeWidth,
      outline:document.getElementById('caption-outline').value,shadow:document.getElementById('caption-shadow').value,
      renderedShadow:style.textShadow};
  })()`);
  const selectCaptionColor=color=>a.eval(`(()=> {
    const preset=document.getElementById('caption-color');
    preset.value=${JSON.stringify(color)};
    preset.dispatchEvent(new Event('change'));
  })()`);
  const initialCaption=await captionStyle();
  assert.equal(initialCaption.color,'rgb(128, 128, 255)');
  assert.equal(initialCaption.stroke,'rgb(0, 0, 0)');
  assert.equal(initialCaption.width,'4px');
  assert.equal(initialCaption.outline,'2');
  assert.equal(initialCaption.shadow,'3');
  assert.match(initialCaption.renderedShadow,/^rgba\(0, 0, 0, [\d.]+\) 3px 3px 3px$/);
  for(const [value,color] of [['#ffffff','rgb(255, 255, 255)'],['#ffff00','rgb(255, 255, 0)']]){
    await selectCaptionColor(value);
    assert.equal((await captionStyle()).color,color);
  }
  await a.eval("const picker=document.getElementById('caption-custom-color');picker.value='#52c1fe';picker.dispatchEvent(new Event('input'))");
  assert.equal(await a.eval("getComputedStyle(document.getElementById('captions')).color"),'rgb(82, 193, 254)');
  assert.equal(await a.eval("localStorage.getItem('sp-web:captionColor')"),'#52c1fe');
  await selectCaptionColor('#8080ff');
  assert.deepEqual(await captionStyle(),initialCaption);
  const panelMotion=await a.eval(`(async()=> {
    const dialog=document.getElementById('settings');
    await new Promise(requestAnimationFrame);
    await Promise.allSettled(dialog.getAnimations().map(animation=>animation.finished));
    dialog.close();
    const closing=dialog.getAnimations().some(animation=>animation.transitionProperty==='opacity');
    await Promise.allSettled(dialog.getAnimations().map(animation=>animation.finished));
    dialog.showModal();
    const opening=dialog.getAnimations().some(animation=>animation.transitionProperty==='opacity');
    await Promise.allSettled(dialog.getAnimations().map(animation=>animation.finished));
    dialog.close();
    return {opening,closing};
  })()`);
  assert.deepEqual(panelMotion,{opening:true,closing:true});
  report.checks.push('Context-menu caption settings render purple, white, yellow and persistent custom color with black outline 2 and shadow 3; settings animate on entry and exit');
  await a.eval("document.getElementById('player').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))");
  report.checks.push('Actual Chrome touch dispatch: pinch, independent volume/brightness drags, Fit and brightness restoration');
  for(const width of [320,360,390,430,768,1024,1440]){await a.size(width);await geometry(a);}
  assert(await a.eval("document.getElementById('social').getBoundingClientRect().width>=400"),'Room panel should fill its desktop grid column');
  assert(await a.eval("document.querySelector('.header-actions').getBoundingClientRect().left>document.querySelector('.brand').getBoundingClientRect().right"),'Header actions belong to the right of the brand');
  await a.shot('08-desktop-player');await a.eval("if(document.documentElement.lang==='fa')document.getElementById('language').click()");assert.equal(await a.eval('document.documentElement.lang'),'en');await a.size(390);await a.shot('09-iphone-player-en');await a.click('drawer-open');await a.click('settings-open');await a.shot('10-iphone-settings-en');await a.eval("document.querySelector('[data-close=settings]').click()");
  report.checks.push('FA/EN RTL/LTR, 320–1440 widths, 44px targets, no overlaps, fullscreen exit restores Fit, mute');
  const enterDirect = "document.getElementById('stage').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,clientX:100,clientY:140}));document.querySelectorAll('#player-menu button')[1].click();document.getElementById('url').value='http://127.0.0.1:18767/redirect';document.getElementById('source-form').requestSubmit()";
  await a.eval("document.addEventListener('contextmenu',event=>window.lastContextMenuCanceled=event.defaultPrevented)");
  await a.click('stage','right');
  await wait(a,"!document.getElementById('player-menu').hidden && document.getElementById('player-menu').classList.contains('context')");
  assert.equal(await a.eval('window.lastContextMenuCanceled'),true,'Only the player context menu opens');
  report.checks.push('Interface text is unselectable, form text stays editable, and native context menus are canceled');
  await a.eval(enterDirect);
  await wait(a,"document.getElementById('source-scope').open");
  await a.eval("document.getElementById('source-scope').close()");
  assert(await a.eval("document.getElementById('video').currentSrc.startsWith('blob:')"),'Cancelling keeps the host source');
  await a.eval(enterDirect);
  await wait(a,"document.getElementById('source-scope').open");
  await a.eval("document.getElementById('scope-shared').click()");
  await wait(a,"document.getElementById('video').currentSrc==='http://127.0.0.1:18767/movie.mp4?token=1'");
  await wait(b,"!document.getElementById('open-room-link').hidden");
  assert(await b.eval("document.getElementById('video').currentSrc.startsWith('blob:')"),'Hybrid should preserve a compatible local copy');
  await b.click('open-room-link');
  await wait(b,"document.getElementById('video').currentSrc==='http://127.0.0.1:18767/movie.mp4?token=2' && document.getElementById('video').readyState>=2");
  assert.equal(redirectCount,2,'Each browser should resolve the shared link exactly once');
  report.checks.push('Shared redirect, separate resolved URLs, and actual Range/206/CORS from independent media server');
  await a.eval("{const seek=document.getElementById('seek');seek.value='12';seek.dispatchEvent(new Event('input'));seek.dispatchEvent(new Event('change'));}");
  await wait(a,"document.getElementById('video').currentTime>=11.8 && document.getElementById('video').currentTime<14");
  const notices=await a.eval(`(async()=>{const {notify}=await import('/src/app.js');const host=document.getElementById('toasts');host.replaceChildren();const height=document.getElementById('stage').getBoundingClientRect().height;for(let i=0;i<12;i++)notify('Same notice');const count=host.children.length;notify('Second');notify('Third');notify('Fourth');return{count,stack:[...host.children].map(e=>e.dataset.message),height,afterHeight:document.getElementById('stage').getBoundingClientRect().height};})()`);
  assert.equal(notices.count,1);assert.deepEqual(notices.stack,['Fourth','Third','Second']);assert.equal(notices.height,notices.afterHeight);report.checks.push('Rapid repeated notification deduplication, newest-first bounded stack, no content reflow');
  await a.eval("document.getElementById('leave').click()");await wait(a,"!document.getElementById('lobby').hidden");await wait(a,"!document.getElementById('recent-room').hidden");await b.eval("document.getElementById('leave').click()");await wait(b,"!document.getElementById('lobby').hidden");assert(await b.eval("document.getElementById('recent-room').hidden"));await a.click('rejoin');await wait(a,"!document.getElementById('room').hidden");assert.equal(await a.eval("document.getElementById('pending').open"),false);report.checks.push('Founder resume ticket survives normalized URL and leave/rejoin without a second approval');
  await wait(a,"!document.getElementById('open-room-link').hidden");
  assert(await a.eval("!document.getElementById('video').hasAttribute('src') && document.getElementById('video').readyState===0"),'Returning to an active room must not load the URL');
  await a.eval(file);await wait(a,"document.getElementById('source-scope').open");
  await a.eval("document.getElementById('scope-shared').click()");
  await wait(a,"document.getElementById('resume-movie').open");
  await a.click('resume-accept');
  await wait(a,"document.getElementById('video').currentTime>=11.8 && document.getElementById('video').currentTime<15");
  report.checks.push('Reopening the same bytes from a local file restores the saved direct-link position');
  await a.eval(`(async()=>{const bytes=await(await fetch('/qa/compat.avi')).arrayBuffer();const dt=new DataTransfer();dt.items.add(new File([bytes],'Compatibility.avi',{type:'video/x-msvideo'}));const input=document.getElementById('file');input.files=dt.files;input.dispatchEvent(new Event('change'));})()`);
  await wait(a,"document.getElementById('source-scope').open");
  await a.eval("document.getElementById('scope-shared').click()");
  await wait(a,"document.getElementById('video').readyState>=2 && document.getElementById('video').videoWidth===320",60000);
  await wait(a,"document.getElementById('room-status').textContent.includes('Ready')");
  await a.click('play');await wait(a,"document.getElementById('video').currentTime>0.35");
  report.checks.push('Unsupported MPEG-4/PCM AVI converted locally to playable H.264/AAC');
  assert.deepEqual(a.errors,[]);assert.deepEqual(b.errors,[]);report.passed=true;console.log('PASS:',report.checks.join('; '));
}finally{
  await writeFile(join(web,'qa/results.json'),JSON.stringify(report,null,2));a?.ws.close();b?.ws.close();for(const s of services)s.kill();range.close();await sleep(350);await rm(temp,{recursive:true,force:true,maxRetries:6,retryDelay:250}).catch(()=>{});
}

