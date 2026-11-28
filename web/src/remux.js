// All media reads and temporary writes happen on the viewer's device.
export async function remuxVideo(source,signal,onProgress=()=>{}) {
  const {Input,ALL_FORMATS,BlobSource,UrlSource,Output,Mp4OutputFormat,StreamTarget,Conversion}=await import('/vendor/mediabunny.js');
  signal.throwIfAborted();
  if(!navigator.storage?.getDirectory)throw new Error('localStorageUnavailable');
  const input=new Input({formats:ALL_FORMATS,source:source instanceof Blob?new BlobSource(source):new UrlSource(source,{maxCacheSize:8*1024*1024,getRetryDelay:()=>null})});
  let directory,name,writer,conversion,keep=false;
  const abort=()=>{input.dispose();void conversion?.cancel().catch(()=>{});};
  signal.addEventListener('abort',abort,{once:true});
  try {
    const video=await input.getPrimaryVideoTrack(),audio=await input.getPrimaryAudioTrack();
    // Only copy codecs the HTML player can decode; never silently drop audio.
    const probe=document.createElement('video');
    if(!video||video.codec!=='avc'||audio&&audio.codec!=='aac')throw new Error('remuxUnsupported');
    const codecs=[await video.getCodecParameterString(),audio&&await audio.getCodecParameterString()].filter(Boolean);
    if(!probe.canPlayType(`video/mp4; codecs="${codecs.join(',')}"`))throw new Error('remuxUnsupported');
    const duration=await input.computeDuration();
    directory=await navigator.storage.getDirectory();name='sp-remux-'+crypto.randomUUID()+'.mp4';
    const handle=await directory.getFileHandle(name,{create:true});writer=await handle.createWritable();
    const output=new Output({format:new Mp4OutputFormat({fastStart:'fragmented'}),target:new StreamTarget(new WritableStream({
      write:chunk=>writer.write(chunk),
    }),{chunked:true,chunkSize:1024*1024})});
    conversion=await Conversion.init({input,output,tracks:'primary',video:{codec:'avc'},audio:{codec:'aac'},showWarnings:false});
    if(!conversion.isValid||conversion.discardedTracks.length)throw new Error('remuxUnsupported');
    conversion.onProgress=progress=>onProgress(Math.round(progress*100));
    signal.throwIfAborted();await conversion.execute();signal.throwIfAborted();
    await writer.close();writer=null;
    const blob=await handle.getFile();
    const cleanup=()=>directory.removeEntry(name).catch(()=>{});
    signal.addEventListener('abort',cleanup,{once:true});keep=true;
    return {blob,duration,cleanup};
  } catch(error) {
    if(error.name==='QuotaExceededError')throw new Error('localStorageFull');
    throw error;
  } finally {
    signal.removeEventListener('abort',abort);input.dispose();
    await writer?.abort().catch(()=>{});
    if(!keep&&directory&&name)await directory.removeEntry(name).catch(()=>{});
  }
}
