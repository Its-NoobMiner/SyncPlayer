/* Read-only production diagnostics. Never create, join or modify any room. */
import { spawn } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
const chrome = process.env.SYNCPLAYER_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const temp = await mkdtemp(join(tmpdir(), 'sp-live-readonly-'));
const child = spawn(chrome, ['--headless=new','--disable-extensions','--no-first-run','--disable-gpu','--remote-debugging-port=9246','--user-data-dir='+join(temp,'chrome'),'about:blank'], {windowsHide:true,stdio:'ignore'});
let ws, id=0;
const pending=new Map();
const send=(method,params={})=>new Promise((resolve,reject)=>{const request=++id;pending.set(request,{resolve,reject});ws.send(JSON.stringify({id:request,method,params}));});
const evaluate=async expression=>{
 const value=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
 if(value.exceptionDetails) throw Error(value.exceptionDetails.text);
 return value.result?.value;
};
try {
 let target;
 for(let i=0;i<120;i++)try{
  target=await (await fetch('http://127.0.0.1:9246/json/new?about:blank',{method:'PUT'})).json(); break;
 }catch(_){await delay(100);}
 if(!target)throw new Error('Chrome failed to start');
 ws=new WebSocket(target.webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
 ws.onmessage=event=>{const item=JSON.parse(event.data);if(item.id&&pending.has(item.id)){const promise=pending.get(item.id);pending.delete(item.id);item.error?promise.reject(Error(JSON.stringify(item.error))):promise.resolve(item.result||{});}};
 await send('Page.enable');await send('Runtime.enable');
 await send('Page.navigate',{url:'https://web.sync.sculkmc.ir/'});
 await delay(2400);
 const status=await evaluate("({url:location.href,protocol:location.protocol,ready:document.readyState,title:document.title,html:!!document.querySelector('#view-lobby'),server:document.querySelector('#server-input')?.value,style:!!document.styleSheets.length})");
 console.log('SITE',JSON.stringify(status));
 const build=await evaluate(`(async()=>({version:(await (await fetch('/version.txt',{cache:'no-store'})).text()).trim(),script:document.querySelector('script[type="module"]')?.src,stylesheet:document.querySelector('link[rel="stylesheet"]')?.href}))()`);
 console.log('LIVE_BUILD',JSON.stringify(build));
 const directory=await evaluate(`new Promise(resolve=>{
 const socket=new WebSocket('wss://web.sync.sculkmc.ir/ws');
 const timer=setTimeout(()=>{socket.close();resolve({result:'timeout'})},7000);
 socket.onopen=()=>socket.send(JSON.stringify({v:1,type:'rooms',page:0}));
 socket.onerror=()=>{clearTimeout(timer);resolve({result:'error',state:socket.readyState})};
 socket.onmessage=e=>{clearTimeout(timer);try{const msg=JSON.parse(e.data);resolve({result:'ok',type:msg.type,rooms:Array.isArray(msg.rooms)?msg.rooms.length:null});}catch(_){resolve({result:'invalid-json'})}socket.close();};
 })`);
 console.log('LIVE_WSS_READONLY',JSON.stringify(directory));
} finally {
 ws?.close();child.kill();await delay(250);await rm(temp,{recursive:true,force:true,maxRetries:5,retryDelay:200}).catch(()=>{});
}
