import base64
import hashlib
import hmac
import json
from types import SimpleNamespace

import pytest

from syncplayer.voice_rtc import VoiceService


def config(**changes):
    return dict(url='wss://voice.owned.test', api_key='key', api_secret='s'*32,
                turn_host='turn.owned.test', turn_secret='t'*32, **changes)


def test_credentials_are_room_member_scoped_and_only_own_ice():
    service=VoiceService(config())
    room=SimpleNamespace(code='ROOM',owner='owner')
    packet=service.register(SimpleNamespace(id='guest',room=room,can_speak=False))
    claims=json.loads(base64.urlsafe_b64decode(packet['token'].split('.')[1]+'=='))
    assert claims['sub']=='guest' and claims['video']['room']==packet['room']
    assert not claims['video']['canPublish'] and not claims['video']['canPublishData']
    assert claims['exp']-claims['nbf']==305
    assert packet['ice_hosts']==['turn.owned.test']
    turn=packet['ice_servers'][1]
    expected=base64.b64encode(hmac.new(b't'*32,turn['username'].encode(),hashlib.sha1).digest()).decode()
    assert turn['credential']==expected
    assert packet['room']!=service.room_name(SimpleNamespace(code='OTHER'))
    assert 'api_secret' not in packet and 'turn_secret' not in packet


@pytest.mark.parametrize('field,value',[
    ('url','wss://project.livekit.cloud'),('url','https://voice.owned.test'),
    ('api_url','http://external.test:7880'),('turn_secret','short'),
    ('turn_host',''),('turn_host','turn.test/path'),
])
def test_rejects_incomplete_or_external_service_configuration(field,value):
    values=config();values[field]=value
    with pytest.raises(ValueError):VoiceService(values)
