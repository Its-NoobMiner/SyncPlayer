import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';

const web=fileURLToPath(new URL('..',import.meta.url)),port=Number(process.env.DOWNLOAD_TEST_PORT||24188);
const server=spawn(process.execPath,['scripts/serve.mjs'],{cwd:web,env:{...process.env,PORT:String(port),PRODUCTION:'1'},windowsHide:true});
let browser;
try{
  await Promise.race([once(server.stdout,'data'),once(server,'exit').then(()=>{throw new Error('Static server did not start');})]);
  browser=await chromium.launch({channel:'chrome',headless:true});
  const page=await browser.newPage({viewport:{width:320,height:760}});
  const errors=[];
  async function checkNotes(lang){
    const notes=page.locator('.android-notes [lang="'+lang+'"]');
    assert(await notes.isVisible());
    await notes.locator('summary').click();
    assert.equal(await notes.locator('li:visible').count(),3);
    await notes.locator('summary').click();
  }
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto('http://127.0.0.1:'+port);
  await page.locator('#apps-open').waitFor({state:'visible'});
  assert.equal(await page.locator('#apps-dialog').evaluate(dialog=>dialog.open),false);
  await page.locator('#apps-open img').click();
  await page.locator('#apps-dialog').waitFor({state:'visible'});
  await page.locator('#apps-links').waitFor({state:'visible'});
  assert(await page.locator('#apps-title').textContent().then(text=>text.includes('اپ')));
  await checkNotes('fa');
  for(const [id,suffix] of [['windows','-portable-x64.exe'],['android','-universal.apk']]){
    const link=page.locator('#apps-'+id),href=await link.getAttribute('href');
    assert(href.startsWith('/downloads/SyncPlayer-')&&href.endsWith(suffix));
    assert.equal(await link.getAttribute('download'),href.split('/').at(-1));
    const result=await page.request.head(new URL(href,page.url()).href);
    assert(result.ok()&&Number(result.headers()['content-length'])>0);
  }
  await page.screenshot({path:join(web,'qa/download-apps-mobile-fa.png'),animations:'disabled'});
  await page.keyboard.press('Escape');await page.locator('#apps-dialog').waitFor({state:'hidden'});
  await page.locator('#language').click();
  await page.setViewportSize({width:1280,height:820});
  await page.locator('#apps-open').click();
  await page.locator('#apps-links').waitFor({state:'visible'});
  await checkNotes('en');
  assert.equal(await page.locator('#apps-title').textContent(),'Sync Player has an app, too!');
  await page.screenshot({path:join(web,'qa/download-apps-desktop-en.png'),animations:'disabled'});
  await page.locator('.apps-dismiss').click();
  assert.deepEqual(errors,[]);
  console.log('PASS: mobile FA and desktop EN downloads popup, close controls, real portable EXE and signed APK routes');
}finally{
  await browser?.close();server.kill();
}
