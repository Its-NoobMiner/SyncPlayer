import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {setTimeout as sleep} from 'node:timers/promises';
const web=resolve(fileURLToPath(new URL('..',import.meta.url))),root=resolve(web,'..'),temp=await mkdtemp(join(tmpdir(),'sp-production-'));
const processes=[spawn(join(root,'.venv/Scripts/python.exe'),['-m','syncplayer.server','--host','127.0.0.1','--port','18785'],{cwd:root,env:{...process.env,SYNCPLAYER_STATE_DIR:temp},stdio:'ignore',windowsHide:true}),spawn(process.execPath,['scripts/serve.mjs'],{cwd:web,env:{...process.env,PORT:'4177',PRODUCTION:'1'},stdio:'ignore',windowsHide:true})];
let browser;const report={passed:false,production_build:JSON.parse(await readFile(join(web,'dist/version.json'),'utf8')),errors:[],live_deployment:false};
try{
  for(let i=0;i<100;i++){try{if((await fetch('http://127.0.0.1:4177')).ok)break;}catch{}await sleep(100);}
  browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:390,height:844}});page.on('pageerror',e=>report.errors.push(e.message));
  await page.addInitScript(()=>localStorage.setItem('sp-web:server','ws://127.0.0.1:18785'));
  await page.goto('http://127.0.0.1:4177');await page.locator('#name').fill('Production QA');await page.locator('#mode-create').click();await page.locator('#create').click();await page.locator('#room').waitFor({state:'visible'});
  await page.locator('#file').setInputFiles(join(web,'qa/sample.mp4'));await page.waitForFunction(()=>document.getElementById('room-status').textContent.includes('آمادهٔ تماشا'));
  await page.locator('#play').click();await page.waitForFunction(()=>!document.getElementById('video').paused);
  // End-of-file should stay at the end rather than restarting the element locally.
  await page.evaluate(()=>{const seek=document.getElementById('seek');seek.value='29.7';seek.dispatchEvent(new Event('input'));seek.dispatchEvent(new Event('change'));});
  await page.waitForFunction(()=>document.getElementById('video').currentTime>29.8);await sleep(700);assert(await page.evaluate(()=>document.getElementById('video').currentTime>29.8),'End-of-file restarted locally');
  await page.locator('#play').click();await page.waitForFunction(()=>document.getElementById('video').currentTime<3&&!document.getElementById('video').paused);
  await page.locator('#drawer-open').click();await page.locator('#settings-open').click();await page.locator('#settings').waitFor({state:'visible'});
  await page.locator('[data-close=settings]').click();
  await page.locator('#file').setInputFiles(join(web,'qa/compat.avi'));
  await page.locator('#scope-personal').click();
  await page.waitForFunction(()=>document.getElementById('video').readyState>=2&&document.getElementById('video').videoWidth===320);
  assert(await page.evaluate(()=>document.fonts.check('16px Vazirmatn')));assert.deepEqual(report.errors,[]);report.passed=true;report.checks=['Versioned production imports/catalog/styles load under CSP','Private room and local movie ready/play','End-of-file stays at end and replay restarts through server controls','Native font and settings open','Versioned bundle converts AVI locally under production CSP'];console.log('PASS production build',report.production_build.revision);
}finally{await browser?.close();for(const p of processes)p.kill();await writeFile(join(web,'qa/production-results.json'),JSON.stringify(report,null,2));await sleep(300);await rm(temp,{recursive:true,force:true,maxRetries:6,retryDelay:250}).catch(()=>{});}
