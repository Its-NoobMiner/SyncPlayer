import {webkit} from 'playwright';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {setTimeout as sleep} from 'node:timers/promises';
const web=resolve(fileURLToPath(new URL('..',import.meta.url))),root=resolve(web,'..'),temp=await mkdtemp(join(tmpdir(),'sp-webkit-'));
const server=spawn(join(root,'.venv/Scripts/python.exe'),['-m','syncplayer.server','--host','127.0.0.1','--port','18775'],{cwd:root,env:{...process.env,SYNCPLAYER_STATE_DIR:temp},windowsHide:true,stdio:'ignore'});
const dev=spawn(process.execPath,['scripts/serve.mjs'],{cwd:web,env:{...process.env,PORT:'4176'},windowsHide:true,stdio:'ignore'});
let browser,page;const result={passed:false,engine:'Playwright WebKit on Windows',physical_iphone:false,microphone_opened:false,errors:[]};
try{
  for(let i=0;i<100;i++){try{if((await fetch('http://127.0.0.1:4176')).ok)break;}catch{}await sleep(100);}
  browser=await webkit.launch({headless:true});
  const context=await browser.newContext({viewport:{width:390,height:844},deviceScaleFactor:1,isMobile:true,hasTouch:true});
  await context.addInitScript(()=>{localStorage.setItem('sp-web:server','ws://127.0.0.1:18775');window.micCalls=0;const original=navigator.mediaDevices?.getUserMedia?.bind(navigator.mediaDevices);if(original)navigator.mediaDevices.getUserMedia=(...args)=>{window.micCalls++;return original(...args);};});
  page=await context.newPage();page.on('pageerror',e=>result.errors.push(e.message));
  await page.goto('http://127.0.0.1:4176');await page.locator('#name').fill('WebKit');await page.locator('#mode-create').click();await page.locator('#create').click();await page.locator('#room').waitFor({state:'visible'});
  result.media_probe=await page.evaluate(async()=>{const data=await(await fetch('/qa/sample.mp4')).arrayBuffer(),video=document.createElement('video');video.muted=true;video.preload='auto';document.body.append(video);const src=URL.createObjectURL(new Blob([data],{type:'video/mp4'}));video.src=src;const result=await new Promise(resolve=>{const timer=setTimeout(()=>resolve({error:'metadata_timeout'}),5000);video.onloadedmetadata=()=>{clearTimeout(timer);resolve({error:0});};video.onerror=()=>{clearTimeout(timer);resolve({error:video.error?.code});};video.load();});video.remove();URL.revokeObjectURL(src);return result;});
  result.playback_passed=false;
  if(result.media_probe.error===0){
    await page.locator('#file').setInputFiles(join(web,'qa/sample.mp4'));
    await page.waitForFunction(()=>document.getElementById('video').videoWidth>0&&document.getElementById('room-status').textContent.includes('آمادهٔ تماشا'));
    await page.locator('#play').click();await page.waitForFunction(()=>!document.getElementById('video').paused);result.playback_passed=true;
  }else{result.playback_unverified_reason='Independent bare video element cannot decode the MP4 fixture in this Windows WebKit build. UI tests continue without claiming playback.';}
  await page.locator('#volume').click();await page.locator('#popover-volume').fill('35');await page.locator('#volume').click();
  await page.waitForTimeout(350);await page.screenshot({path:join(web,'qa/webkit-iphone-player.png')});
  await page.locator('#fullscreen').click();await page.waitForFunction(()=>!!document.fullscreenElement||document.getElementById('player').classList.contains('expanded'));
  await page.locator('#exit-fullscreen').click();await page.waitForFunction(()=>!document.fullscreenElement&&!document.getElementById('player').classList.contains('expanded'));
  for(const width of [320,360,390,430]){await page.setViewportSize({width,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));}
  await page.locator('#language').click();assert.equal(await page.evaluate(()=>document.documentElement.dir),'ltr');await page.locator('#drawer-open').click();await page.locator('#settings-open').click();await page.waitForTimeout(350);await page.screenshot({path:join(web,'qa/webkit-iphone-settings.png')});
  assert.equal(await page.evaluate(()=>window.micCalls),0);assert.deepEqual(result.errors,[]);result.passed=true;result.scope='WebKit UI, real room join, volume control, fullscreen/expanded exit, mobile FA/EN, no microphone capture';console.log('PASS',result.scope,'; playback:',result.playback_passed?'PASS':'UNVERIFIED (independent decoder probe failed)');
}catch(error){result.failure=String(error);if(page){result.state=await page.evaluate(()=>({status:document.getElementById('room-status').textContent,mediaError:document.getElementById('movie-error').textContent,notices:document.getElementById('toasts').textContent,readyState:document.getElementById('video').readyState,error:document.getElementById('video').error?.message,src:document.getElementById('video').currentSrc,duration:document.getElementById('video').duration}));await page.waitForTimeout(350);await page.screenshot({path:join(web,'qa/webkit-failure.png')});}console.log(JSON.stringify(result,null,2));throw error;
}finally{await browser?.close();server.kill();dev.kill();await writeFile(join(web,'qa/webkit-results.json'),JSON.stringify(result,null,2));await sleep(300);await rm(temp,{recursive:true,force:true,maxRetries:6,retryDelay:250}).catch(()=>{});}
