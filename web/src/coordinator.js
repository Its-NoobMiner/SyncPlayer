export const capabilities = ['permissions','chat','webrtc-voice-v1','http-stream-sync','hybrid-media-v1','pause-cache-v1','persistent-rooms-v1','chat-reply-v1','client-web'];
const now = () => performance.now()/1000;
const gatedRequests = new Set(['request:join','request:directory','request:media','request:permissions','request:admission']);
export class RequestGate {
  constructor(notify=()=>{}) { this.items=new Map(); this.notify=notify; }
  allow(key, continuous=false) {
    if(continuous || !gatedRequests.has(key)) return true;
    const time=performance.now(), item=this.items.get(key)||{requests:[],notice:-Infinity};
    item.requests=item.requests.filter(t=>time-t<10000);
    this.items.set(key,item);
    if(item.requests.length>=16) {
      if(time-item.notice>=8000){item.notice=time;this.notify();}
      return false;
    }
    item.requests.push(time);
    return true;
  }
}
export class Coordinator extends EventTarget {
  constructor(notify) { super(); this.gate=new RequestGate(notify); this.offset=0; this.samples=[]; this.rtt=0; this.id=''; this.room=''; this.socket=null; this.epoch=0; }
  emit(type,data={}) { this.dispatchEvent(new CustomEvent(type,{detail:data})); }
  on(type,callback) { this.addEventListener(type,e=>callback(e.detail)); }
  get time() { return now()+this.offset; }
  get synced() { return this.samples.length>=3; }
  send(type,payload={}) {
    if(this.socket?.readyState!==WebSocket.OPEN) return false;
    const text=JSON.stringify({v:1,type,...payload});
    if(new TextEncoder().encode(text).length>8192) return false;
    this.socket.send(text); return true;
  }
  request(type,payload={},key=type,continuous=false) { return this.gate.allow('request:'+key,continuous)&&this.send(type,payload); }
  connect(url,options) {
    if(!this.gate.allow('request:join')) return false;
    const address=new URL(url);
    if(!['ws:','wss:'].includes(address.protocol)||address.username||address.password||address.hash||address.search) throw new Error('server');
    this.close(); this.url=address.href; this.samples=[];
    const epoch=++this.epoch, socket=this.socket=new WebSocket(this.url);
    socket.onopen=()=> {
      if(epoch!==this.epoch) return;
      this.send('join',{...options,capabilities}); this.ping();
      this.timer=setInterval(()=>this.ping(),1000);
    };
    socket.onmessage=e=> {
      if(epoch!==this.epoch) return;
      let packet; try {packet=JSON.parse(e.data);} catch {return;}
      if(packet.v!==1) return;
      if(packet.type==='pong') {
        const received=now(), rtt=Math.max(0,received-packet.t0-(packet.t2-packet.t1));
        this.samples.push([rtt,((packet.t1-packet.t0)+(packet.t2-received))/2]); this.samples=this.samples.slice(-30);
        const best=[...this.samples].sort((a,b)=>a[0]-b[0]).slice(0,Math.max(1,Math.min(5,Math.floor(this.samples.length/3))));
        this.offset=best.reduce((s,x)=>s+x[1],0)/best.length; this.rtt=rtt;
      }
      if(packet.type==='joined') {this.id=packet.id; this.room=packet.room;}
      this.emit(packet.type,packet);
    };
    socket.onerror=()=> {if(epoch===this.epoch)this.emit('network_error');};
    socket.onclose=()=> {if(epoch===this.epoch){clearInterval(this.timer);this.emit('disconnected');}};
    return true;
  }
  ping(){this.send('ping',{t0:now()});}
  control(action,position=0,continuous=false) { if(!this.synced)return false; return this.request('control',{id:crypto.randomUUID(),action,position:Math.max(0,position)},action==='seek'?'seek':'transport',continuous); }
  close(){++this.epoch;clearInterval(this.timer);this.socket?.close();this.socket=null;this.room='';this.id='';}
  static directory(url,page=0){return this.query(url,"rooms",{page});}
  static query(url,type,payload) {
    return new Promise((resolve,reject)=>{
      const ws=new WebSocket(url), timer=setTimeout(()=>{ws.close();reject(new Error('network'));},8000);
      ws.onopen=()=>ws.send(JSON.stringify({v:1,type,...payload}));
      ws.onmessage=e=>{try{const p=JSON.parse(e.data);if(p.type===type){clearTimeout(timer);ws.close();resolve(p);}}catch{}};
      ws.onerror=()=>{clearTimeout(timer);ws.close();reject(new Error('network'));};
    });
  }
}
