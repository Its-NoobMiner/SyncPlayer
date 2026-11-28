const block=128*1024;
export const ranges=size=>size<=block*8?[[0,size]]:Array.from({length:8},(_,i)=>[Math.floor(i*(size-block)/7),block]);
const integers=(...values)=>{const out=new Uint8Array(values.length*8),v=new DataView(out.buffer);values.forEach((x,i)=>v.setBigUint64(i*8,BigInt(x)));return out;};
export async function fingerprint(size,read) {
  const parts=[new TextEncoder().encode('SPContent/1\0'),integers(size)];
  for(const [start,length] of ranges(size)) {const chunk=await read(start,length);if(chunk.byteLength!==length)throw new Error('range');parts.push(integers(start,length),new Uint8Array(chunk));}
  const joined=new Uint8Array(parts.reduce((n,p)=>n+p.length,0));let offset=0;for(const p of parts){joined.set(p,offset);offset+=p.length;}
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',joined))].map(x=>x.toString(16).padStart(2,'0')).join('');
}
export async function identify(source,signal,onResolved=()=>{}) {
  if(source instanceof Blob) return {size:source.size,fingerprint:await fingerprint(source.size,(s,n)=>source.slice(s,s+n).arrayBuffer())};
  const url=new URL(source);if(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.hash)throw new Error('link');
  const upgraded=globalThis.location?.protocol==='https:'&&url.protocol==='http:';
  if(upgraded)url.protocol='https:';
  let first;
  try{first=await fetch(url,{headers:{Range:'bytes=0-0'},signal,redirect:'follow'});}
  catch(error){if(signal?.aborted)throw error;throw new Error(upgraded?'insecureMedia':'sourceAccess');}
  if(!first.ok){await first.body?.cancel();throw new Error('sourceExpired');}
  if(first.status===206&&!first.headers.get('Content-Range')){await first.body?.cancel();throw new Error('sourceHeaders');}
  const match=/^bytes 0-0\/(\d+)$/.exec(first.headers.get('Content-Range')||'');
  if(first.status!==206||!match) {await first.body?.cancel();throw new Error('range');}
  await first.arrayBuffer();const size=Number(match[1]);
  if(!Number.isSafeInteger(size)||size<=0||size>1e14)throw new Error('range');
  const validator=first.headers.get('ETag')||first.headers.get('Last-Modified');
  // Signed redirect links may issue a different URL for each request. Pin the
  // successful final URL for all reads and for playback without changing identity.
  const resolved=new URL(first.url||url.href);
  if(!['http:','https:'].includes(resolved.protocol)||resolved.username||resolved.password)throw new Error('link');
  onResolved(resolved.href);
  return {size,fingerprint:await fingerprint(size,async(start,length)=>{
    const end=start+length-1,response=await fetch(resolved,{headers:{Range:`bytes=${start}-${end}`},signal});
    if(response.status!==206||response.headers.get('Content-Range')!==`bytes ${start}-${end}/${size}`||(validator&&(response.headers.get('ETag')||response.headers.get('Last-Modified'))!==validator)){await response.body?.cancel();throw new Error('range');}
    return response.arrayBuffer();
  })};
}
export function parseCaptions(text) {
  const time=s=>{const p=s.replace(',','.').split(':').map(Number);return p.reduce((sum,n)=>sum*60+n,0);};
  return text.replace(/^\uFEFF/,'').replace(/\r/g,'').split(/\n\s*\n/).flatMap(part=>{
    const lines=part.split('\n'),i=lines.findIndex(x=>x.includes('-->'));if(i<0)return [];
    const match=/([\d:. ,]+)\s*-->\s*([\d:.,]+)/.exec(lines[i]);if(!match)return [];
    const start=time(match[1].trim()),end=time(match[2].trim()),body=lines.slice(i+1).join('\n').replace(/<[^>]*>/g,'').trimEnd();
    return Number.isFinite(start)&&Number.isFinite(end)&&end>start?[{start,end,text:body}]:[];
  }).sort((a,b)=>a.start-b.start);
}

