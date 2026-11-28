import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {chromium} from 'playwright';
let redirects=0;
const bytes=new Uint8Array(1200000).fill(42);
const server=createServer((req,res)=>{
  if(req.url==='/blocked') {res.writeHead(302,{Location:'/media'}).end();return;}
  const cors={'Access-Control-Allow-Origin':'*','Access-Control-Expose-Headers':'Content-Range,ETag'};
  if(req.url==='/redirect') {redirects++;res.writeHead(302,{...cors,Location:'/second'}).end();return;}
  if(req.url==='/second') {res.writeHead(307,{...cors,Location:'/media?token=stable'}).end();return;}
  const match=/bytes=(\d+)-(\d+)/.exec(req.headers.range||'');
  if(!match){res.writeHead(400,cors).end();return;}
  const start=Number(match[1]),end=Number(match[2]);
  res.writeHead(206,{...cors,'Content-Length':end-start+1,'Content-Range':`bytes ${start}-${end}/${bytes.length}`,ETag:'"same-file"'}).end(bytes.subarray(start,end+1));
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const origin=`http://127.0.0.1:${server.address().port}`;
const browser=await chromium.launch({channel:'msedge',headless:true});
try {
  const page=await browser.newPage();await page.goto('http://127.0.0.1:4173');
  const result=await page.evaluate(async origin=>{
    const {identify}=await import('/src/media.js');let resolved;
    const controller=new AbortController();
    const indirect=await identify(origin+'/redirect',controller.signal,url=>resolved=url);
    const direct=await identify(resolved,controller.signal);
    let blocked='';try{await identify(origin+'/blocked',controller.signal);}catch(error){blocked=error.message;}
    return {indirect,direct,resolved,blocked};
  },origin);
  assert.deepEqual(result.indirect,result.direct);
  assert.equal(result.resolved,origin+'/media?token=stable');
  assert.equal(redirects,1,'Repeated range reads must not revisit the redirector');
  assert.equal(result.blocked,'sourceAccess','A redirector without CORS must not be mistaken for a codec error');
  console.log('PASS: actual cross-origin 302 → 307 → 206, stable final URL, identical identity, blocked redirect CORS diagnosis.');
} finally {await browser.close();await new Promise(resolve=>server.close(resolve));}
