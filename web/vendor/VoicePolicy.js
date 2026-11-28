/* Fail closed: an empty ICE list must never activate SDK public STUN defaults. */
(() => {
  let hosts=new Set();
  const native=window.RTCPeerConnection;
  function validate(config) {
    const servers=config?.iceServers;
    if(!Array.isArray(servers)||!servers.length)throw new Error('Own ICE servers required');
    for(const server of servers)for(const url of [server.urls].flat()) {
      const match=/^(?:stun|stuns|turn|turns):(?:\/\/)?(\[[^\]]+\]|[^:/?]+)(?::\d+)?(?:\?transport=(?:udp|tcp))?$/.exec(url);
      if(!match||!hosts.has(match[1].replace(/^\[|\]$/g,'').toLowerCase()))throw new Error('Unapproved ICE endpoint');
    }
    return config;
  }
  window.voicePolicy={configure(allowed){hosts=new Set(allowed.map(h=>h.toLowerCase()));},validate};
  if(typeof native!=='function'){ window.voicePolicy={configure(){},validate(){throw new Error('WebRTC unavailable')}}; return; }
  class OwnedPeerConnection extends native {
    constructor(config,...rest){super(validate(config),...rest);}
    setConfiguration(config){return super.setConfiguration(validate(config));}
  }
  window.RTCPeerConnection=OwnedPeerConnection;
})();
