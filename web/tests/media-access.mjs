import assert from 'node:assert/strict';
import {identify} from '../src/media.js';
const originalFetch=globalThis.fetch;
globalThis.location={protocol:'https:'};
const signal=new AbortController().signal;
try {
  const attempted=[];
  globalThis.fetch=async url=>{attempted.push(url.href);throw TypeError('Failed to fetch');};
  await assert.rejects(identify('http://example.test/movie.mkv',signal),/insecureMedia/);
  assert.deepEqual(attempted,['https://example.test/movie.mkv'],'Do not fall back to HTTP on a secure page');
  globalThis.fetch=async()=>{throw TypeError('Failed to fetch');};
  await assert.rejects(identify('https://example.test/movie.mkv',signal),/sourceAccess/);
  globalThis.fetch=async()=>new Response('',{status:403});
  await assert.rejects(identify('https://example.test/movie.mkv',signal),/sourceExpired/);
  globalThis.fetch=async()=>new Response(new Uint8Array(1),{status:206});
  await assert.rejects(identify('https://example.test/movie.mkv',signal),/sourceHeaders/);
  const payload=new Uint8Array([1,2,3]);
  globalThis.fetch=async(url,options)=>{
    assert.equal(url.href,'https://example.test/movie.mkv?token=signed');
    const first=options.headers.Range==='bytes=0-0';
    return new Response(first?payload.slice(0,1):payload,{status:206,headers:{'Content-Range':first?'bytes 0-0/3':'bytes 0-2/3'}});
  };
  let resolved;
  const identity=await identify('http://example.test/movie.mkv?token=signed',signal,url=>resolved=url);
  assert.deepEqual(identity,await identify(new Blob([payload]),signal));
  assert.equal(resolved,'https://example.test/movie.mkv?token=signed');
  console.log('Passed media access errors and unchanged URL/local-file identity.');
} finally {globalThis.fetch=originalFetch;delete globalThis.location;}
