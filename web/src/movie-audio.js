/* A gain node changes only the movie, including on Safari where volume is fixed. */
export class MovieAudio {
  constructor(video){this.video=video;this.value=80;this.context=null;this.gain=null;}
  activate(){
    try {
      if(!this.context){const Context=window.AudioContext||window.webkitAudioContext;if(!Context)return false;const context=new Context();const source=context.createMediaElementSource(this.video),gain=context.createGain();source.connect(gain);gain.connect(context.destination);this.context=context;this.gain=gain;this.source=source;this.video.volume=1;this.set(this.value);}
      this.context.resume().catch(()=>{});return true;
    }catch{return false;}
  }
  set(value){this.value=Math.max(0,Math.min(100,Number(value)));if(this.gain)this.gain.gain.setValueAtTime(this.value/100,this.context.currentTime);else this.video.volume=this.value/100;this.video.muted=this.value===0;}
  async output(id){if(this.context){if(!this.context.setSinkId)throw Error('unsupported');await this.context.setSinkId(id);}else if(this.video.setSinkId)await this.video.setSinkId(id);else throw Error('unsupported');}
}
