import assert from 'node:assert/strict';
import {chromium} from 'playwright';

const [url,address,code,fixture]=process.argv.slice(2);
const browser=await chromium.launch({channel:'chrome',headless:true});
try {
  const page=await browser.newPage({viewport:{width:1280,height:800}});
  await page.addInitScript(server=>{
    localStorage.setItem('sp-web:server',server);
    localStorage.setItem('sp-web:language','en');
  },address);
  await page.goto(url);
  await page.locator('#name').fill('Web QA');
  await page.locator('#code').fill(code);
  await page.locator('#join').click();
  await page.locator('#room').waitFor({state:'visible'});
  await page.locator('#file').setInputFiles(fixture);
  await page.waitForFunction(()=>document.querySelector('#video').videoWidth>0);
  await page.waitForFunction(()=>['Windows QA','Android QA'].every(name=>document.querySelector('#members').textContent.includes(name)));
  const snapshot=condition=>page.waitForFunction(condition,{},{timeout:30000}).then(handle=>handle.jsonValue());
  const playing=await snapshot(()=>{
    const video=document.querySelector('#video');
    return !video.paused&&video.currentTime>0.3&&video.currentTime<10 ? video.currentTime : false;
  });
  const paused=await snapshot(()=>{
    const video=document.querySelector('#video');
    return document.querySelector('#play').getAttribute('aria-label')==='Play'&&video.paused
      &&video.currentTime>=11.8&&video.currentTime<24 ? video.currentTime : false;
  });
  const resumed=await snapshot(()=>{
    const video=document.querySelector('#video');
    return !video.paused&&video.currentTime>12&&video.currentTime<25 ? video.currentTime : false;
  });
  assert.ok(resumed>=paused-0.3);
  await page.locator('#messages').getByText('QA:trio-done',{exact:true}).waitFor({state:'attached'});
  console.log(JSON.stringify({passed:true,playing,paused,resumed}));
} finally {
  await browser.close();
}
