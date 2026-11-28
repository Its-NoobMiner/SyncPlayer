import { identify } from './media.js';

const MiB=1024*1024;

export async function compatibleVideo(source,identity,signal){
  // shortcut: conversion output lives in memory, use streamed playback for larger sources.
  if(identity.size>256*MiB)throw new Error('Input too large');
  signal.throwIfAborted();
  let file=source;
  if(!(file instanceof Blob)){
    const response=await fetch(source,{signal});
    if(!response.ok||!response.body)throw new Error('Download failed');
    const reader=response.body.getReader(),chunks=[];
    let size=0;
    try{
      for(;;){
        const {done,value}=await reader.read();
        if(done)break;
        size+=value.byteLength;
        if(size>identity.size)throw new Error('Media changed');
        chunks.push(value);
      }
    }finally{await reader.cancel();}
    file=new Blob(chunks);
    const actual=await identify(file,signal);
    if(actual.size!==identity.size||actual.fingerprint!==identity.fingerprint)throw new Error('Media changed');
  }
  const {FFmpeg}=await import('/vendor/ffmpeg/api/index.js');
  signal.throwIfAborted();
  const ffmpeg=new FFmpeg(),abort=()=>ffmpeg.terminate();
  signal.addEventListener('abort',abort,{once:true});
  try{
    await ffmpeg.load({coreURL:location.origin+'/vendor/ffmpeg/core/ffmpeg-core.js'});
    await ffmpeg.createDir('/input');
    await ffmpeg.mount('WORKERFS',{blobs:[{name:'movie',data:file}]},'/input');
    const input='/input/movie';
    // This build reports -1 even after writing successful ffprobe output.
    await ffmpeg.ffprobe(['-v','error','-show_entries','format=duration','-of','csv=p=0',input,'-o','duration.txt'],15000);
    const duration=Number(await ffmpeg.readFile('duration.txt','utf8'));
    if(!Number.isFinite(duration)||duration<=0)throw new Error('Invalid duration');
    const output='movie.mp4';
    if(await ffmpeg.exec(['-i',input,'-map','0:v:0','-map','0:a:0?','-sn',
      '-vf',"scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
      '-c:v','libx264','-preset','ultrafast','-crf','23','-pix_fmt','yuv420p',
      '-c:a','aac','-ac','2','-movflags','+faststart','-fs',String(192*MiB),output],300000)!==0)throw new Error('Conversion failed');
    await ffmpeg.ffprobe(['-v','error','-show_entries','format=duration','-of','csv=p=0',output,'-o','converted.txt'],15000);
    const convertedDuration=Number(await ffmpeg.readFile('converted.txt','utf8'));
    if(!Number.isFinite(convertedDuration)||Math.abs(convertedDuration-duration)>.3)throw new Error('Incomplete conversion');
    const bytes=await ffmpeg.readFile(output);
    return {blob:new Blob([bytes],{type:'video/mp4'}),duration};
  }finally{
    signal.removeEventListener('abort',abort);ffmpeg.terminate();
  }
}
