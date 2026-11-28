import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {execFileSync} from 'node:child_process';
// Generate a short real H.264/AAC MKV; padding tests the previous size limit,
// not the throughput of an entire feature-length movie.
execFileSync('C:/FFmpeg/bin/ffmpeg.exe',['-v','error','-y','-f','lavfi','-i','testsrc2=size=640x360:rate=24','-f','lavfi','-i','sine=frequency=440','-t','4','-c:v','libx264','-c:a','aac','qa/remux.mkv'],{windowsHide:true});
const browser=await chromium.launch({channel:'msedge',headless:true});
try {
 const page=await browser.newPage();
 await page.goto('http://127.0.0.1:4173');
 const bytes=await readFile('qa/remux.mkv');
 await page.route('**/qa/remux.mkv',route=>route.fulfill({body:bytes,contentType:'video/x-matroska'}));
 const result=await page.evaluate(async()=>{
  const {remuxVideo}=await import('/src/remux.js');
  const file=await(await fetch('/qa/remux.mkv')).blob();
  const input=new Blob([file,new Uint8Array(257*1024*1024)]);
  const abort=new AbortController();let progress=0;
  const out=await remuxVideo(input,abort.signal,p=>progress=p);
  const v=document.createElement('video');v.muted=true;document.body.append(v);v.src=URL.createObjectURL(out.blob);
  await new Promise((resolve,reject)=>{v.onloadeddata=resolve;v.onerror=()=>reject(Error(v.error.message));setTimeout(()=>reject(Error('timeout')),15000)});
  await v.play();v.currentTime=2;
  await new Promise(resolve=>v.onseeked=resolve);
  const result={inputSize:input.size,size:out.blob.size,duration:v.duration,width:v.videoWidth,seek:v.currentTime,progress};
  URL.revokeObjectURL(v.src);v.remove();await out.cleanup();abort.abort();
  const cancelled=new AbortController();
  let rejected=false;
  try{await remuxVideo(file,cancelled.signal,()=>cancelled.abort());}catch{rejected=true;}
  if(!rejected)throw Error('Cancellation did not reject');
  const directory=await navigator.storage.getDirectory();
  for await(const name of directory.keys())if(name.startsWith('sp-remux-'))throw Error('Temporary file leaked: '+name);
  return result;
 });
 assert(result.inputSize>256*1024*1024);assert(result.width>0);assert(result.seek>=2);assert(result.progress===100);console.log(result);
}finally{await browser.close()}
