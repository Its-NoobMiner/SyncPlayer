import importlib.util,json
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('voice_configuration',ROOT/'deploy/voice/configuration.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

@pytest.mark.parametrize('listen',['443 ssl','0.0.0.0:443 ssl http2','*:443 ssl','[::]:443 ssl ipv6only=on'])
def test_moves_only_https_to_loopback_and_preserves_options(listen):
    source='server { listen '+listen+'; server_name existing.test; }\nserver { listen 80; }'
    updated=module.nginx_listeners(source)
    assert ':8443' in updated and 'proxy_protocol;' in updated and 'listen 80;' in updated
    assert 'server_name existing.test' in updated
    assert module.nginx_listeners(updated)==updated
    for option in ('ssl','http2','ipv6only=on'):
        if option in listen:assert option in updated

def test_renderer_uses_own_endpoints_and_server_ports_without_windows_paths():
    config=dict(voice_domain='voice.owned.test',turn_domain='turn.owned.test',public_ip='203.0.113.10',bind_ip='192.168.1.10')
    credentials=dict(api_key='k',api_secret='s'*32,turn_secret='t'*32)
    values=module.render(config,credentials)
    livekit=json.loads(values['livekit.yaml'])
    assert livekit['rtc']['use_external_ip'] is False
    assert livekit['rtc']['node_ip']==config['public_ip']
    assert livekit['rtc']['advertise_internal_ip'] is True
    assert livekit['rtc']['ips']['includes']==[config['bind_ip']+'/32']
    assert livekit['rtc']['stun_servers']==['turn.owned.test:13478']
    assert livekit['rtc']['tcp_port']==8781 and livekit['rtc']['udp_port']==8782
    assert livekit['bind_addresses']==['127.0.0.1']
    assert all('\\' not in value for name,value in values.items() if name!='livekit.yaml' and name!='voice-service.json')
    assert 'send-proxy-v2' in values['haproxy.cfg'] and 'accept-proxy ssl' in values['haproxy.cfg']
    assert values['turnserver.conf'].count('allowed-peer-ip=')==2
    assert 'denied-peer-ip=0.0.0.0-255.255.255.255' in values['turnserver.conf']
    assert json.loads(values['voice-service.json'])['turn_port']==13478
    assert 'root /var/www/syncplayer-voice-acme;' in values['nginx.conf']
    assert '/var/lib/syncplayer-voice/acme' not in values['nginx.conf']

@pytest.mark.parametrize('domain',['host; command','https://host.test','host..test','../../path','host.test\nother'])
def test_rejects_invalid_domain_configuration(domain):
    with pytest.raises(ValueError):module.validate(dict(voice_domain=domain,turn_domain='turn.owned.test',public_ip='203.0.113.10',bind_ip='192.168.1.2'))
