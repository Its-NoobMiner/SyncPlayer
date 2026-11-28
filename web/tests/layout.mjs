import assert from 'node:assert/strict';
import {chromium} from 'playwright';

// Run against the local dev server: npm run dev, then node tests/layout.mjs.
const browser=await chromium.launch({channel:'msedge',headless:true});
let checks=0;
try {
  for(const width of [320,360,390,540,700,820,1100,1440]) {
    const page=await browser.newPage({viewport:{width,height:850},hasTouch:true});
    await page.goto(process.env.LAYOUT_URL||'http://127.0.0.1:4173');
    await page.locator('#name').waitFor();
    await page.evaluate(()=>document.fonts.ready);
    for(const direction of ['rtl','ltr']) {
      await page.evaluate(dir=>{document.documentElement.dir=dir;},direction);
      for(const state of ['lobby','room','social','settings','apps']) {
        await page.evaluate(state=>{
          document.querySelectorAll('dialog[open]').forEach(d=>d.close());
          document.getElementById('lobby').hidden=state!=='lobby';
          document.getElementById('room').hidden=state==='lobby';
          document.getElementById('social').classList.toggle('open',state==='social');
          for(const id of ['mic','deafen','voice-unlock','people'])document.getElementById(id).hidden=state==='lobby';
          document.getElementById('movie-title').textContent='A_very_long_movie_filename_'.repeat(8);
          if(state==='settings')document.getElementById('settings').showModal();
          if(state==='apps')document.getElementById('apps-dialog').showModal();
        },state);
        await page.waitForTimeout(300); // Let the social drawer finish its transition.
        const failures=await page.evaluate(()=>{
          const errors=[];
          if(document.documentElement.scrollWidth>innerWidth+1)errors.push('page overflow');
          const visible=e=>e.checkVisibility()&&e.getBoundingClientRect().width>0;
          for(const el of document.querySelectorAll('.icon-button svg,.icon-tile svg,.empty-icon svg,.button svg')) {
            if(!visible(el))continue;
            const r=el.getBoundingClientRect(),p=el.parentElement.getBoundingClientRect();
            if(r.left<p.left-1||r.right>p.right+1||r.top<p.top-1||r.bottom>p.bottom+1)errors.push('icon outside '+el.parentElement.outerHTML.slice(0,100));
          }
          const buttons=[...document.querySelectorAll('.transport button')].filter(visible);
          for(let i=0;i<buttons.length;i++) {
            const r=buttons[i].getBoundingClientRect();
            if(r.left<0||r.right>innerWidth+1)errors.push('transport outside viewport');
            if(i&&r.left<buttons[i-1].getBoundingClientRect().right-1)errors.push('transport overlap');
          }
          for(const el of document.querySelectorAll('dialog[open]'))if(el.scrollWidth>el.clientWidth+1)errors.push('dialog overflow');
          return errors;
        });
        assert.deepEqual(failures,[],`${width} ${direction} ${state}`);
        checks++;
      }
    }
    await page.close();
  }
  console.log(`Passed ${checks} layout scenarios (8 widths, RTL/LTR, lobby/room/social/settings/apps).`);
} finally {await browser.close();}
