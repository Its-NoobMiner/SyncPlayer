"""Pure configuration rendering; never contacts a service or reads a private key."""
import ipaddress,json,re
from pathlib import Path,PurePosixPath

ETC=Path('/etc/syncplayer-voice')
PORTS=dict(api=8780,tcp=8781,udp=8782,turn=13478,proxy=13479,tls=15443,https=8443,ingress=443,http=80,relay_first=55000,relay_last=55063)

def validate(config):
    for field in ('voice_domain','turn_domain'):
        if not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?',config[field]) or '..' in config[field]:raise ValueError('Invalid domain')
    if config['voice_domain']==config['turn_domain']:raise ValueError('Use two distinct DNS names')
    for field in ('public_ip','bind_ip'):ipaddress.IPv4Address(config[field])

def nginx_listeners(text):
    """Move existing HTTPS behind the local SNI router, retaining all TLS options."""
    pattern=re.compile(r'(?m)((?:^[ \t]*|[{};][ \t]*)listen[ \t]+)(443|0\.0\.0\.0:443|\*:443|\[::\]:443)(\s+[^;]*|\s*);')
    def change(match):
        address='[::1]:8443' if match[2]=='[::]:443' else '127.0.0.1:8443'
        options=match[3]
        if 'proxy_protocol' not in options:options+=' proxy_protocol'
        return match[1]+address+options+';'
    return pattern.sub(change,text)

def render(config,credentials,base=ETC):
    validate(config);p={**PORTS,**config.get('ports',{})};base=PurePosixPath(str(base).replace('\\','/'))
    voice,turn=config['voice_domain'],config['turn_domain'];public,bind=config['public_ip'],config['bind_ip']
    key,secret,turn_secret=(credentials[k] for k in ('api_key','api_secret','turn_secret'))
    # All discovery addresses are our own, even before client-side ICE enforcement.
    livekit=dict(port=p['api'],bind_addresses=['127.0.0.1'],rtc=dict(node_ip=public,use_external_ip=False,advertise_internal_ip=True,ips=dict(includes=[bind+'/32']),
        tcp_port=p['tcp'],udp_port=p['udp'],stun_servers=[f'{turn}:{p["turn"]}'],
        turn_servers=[dict(host=turn,port=443,protocol='tls',secret=turn_secret,ttl=3600)]),
        keys={key:secret},room=dict(max_participants=8,enabled_codecs=[dict(mime='audio/opus'),dict(mime='audio/red')]),logging=dict(level='warn'))
    # JSON is a strict YAML subset, avoiding templated secret quoting errors.
    coturn=f'''listening-port={p['turn']}
tcp-proxy-port={p['proxy']}
listening-ip=127.0.0.1
listening-ip={bind}
relay-ip={bind}
external-ip={public}/{bind}
min-port={p['relay_first']}
max-port={p['relay_last']}
use-auth-secret
static-auth-secret={turn_secret}
realm={turn}
fingerprint
no-cli
no-tls
no-dtls
no-tcp-relay
no-multicast-peers
denied-peer-ip=0.0.0.0-255.255.255.255
allowed-peer-ip={public}
allowed-peer-ip={bind}
user-quota=8
total-quota=128
pidfile=/tmp/turnserver.pid
log-file=stdout
simple-log
log-level=warning
'''
    router=f'''global
    maxconn 2048
defaults
    mode tcp
    timeout connect 10s
    timeout client 1h
    timeout server 1h
frontend public_tls
    bind 0.0.0.0:{p['ingress']}
    bind [::]:{p['ingress']} v6only
    tcp-request inspect-delay 5s
    tcp-request content accept if {{ req.ssl_hello_type 1 }}
    use_backend own_turn_tls if {{ req.ssl_sni -i {turn} }}
    default_backend existing_https
backend existing_https
    server nginx 127.0.0.1:{p['https']} send-proxy-v2
backend own_turn_tls
    server tls 127.0.0.1:{p['tls']} send-proxy-v2
frontend terminate_own_turn_tls
    bind 127.0.0.1:{p['tls']} accept-proxy ssl crt {base}/turn.pem ssl-min-ver TLSv1.2
    default_backend own_turn_plain
backend own_turn_plain
    server turn 127.0.0.1:{p['proxy']} send-proxy-v2
'''
    cert=base/'letsencrypt/live/syncplayer-voice'
    nginx=f'''server {{
    listen {p['http']};
    listen [::]:{p['http']};
    server_name {voice} {turn};
    location ^~ /.well-known/acme-challenge/ {{
        root /var/www/syncplayer-voice-acme;
        add_header X-SyncPlayer-ACME "voice-v4" always;
    }}
    location / {{ return 404; }}
    access_log off;
}}
server {{
    listen 127.0.0.1:{p['https']} ssl proxy_protocol;
    listen [::1]:{p['https']} ssl proxy_protocol;
    server_name {voice};
    ssl_certificate {cert}/fullchain.pem;
    ssl_certificate_key {cert}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    location / {{
        proxy_pass http://127.0.0.1:{p['api']};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
        proxy_buffering off;
        access_log off;
    }}
    access_log off;
}}
'''
    service=dict(url='wss://'+voice,api_url=f'http://127.0.0.1:{p["api"]}',api_key=key,api_secret=secret,
                 turn_host=turn,turn_port=p['turn'],turn_secret=turn_secret,bootstrap={voice:[public],turn:[public]})
    return {'livekit.yaml':json.dumps(livekit,indent=2)+'\n','turnserver.conf':coturn,'haproxy.cfg':router,
            'nginx.conf':nginx,'voice-service.json':json.dumps(service,indent=2)+'\n'}

REAL_IP='set_real_ip_from 127.0.0.1;\nset_real_ip_from ::1;\nreal_ip_header proxy_protocol;\n'
