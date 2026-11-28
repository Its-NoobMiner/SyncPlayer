import pytest
from syncplayer.protocol import media_info,media_matches,ProtocolError

@pytest.mark.parametrize('size,duration,accepted',[(9876,120.8,True),(12345,240,False),(12345,120,True),(9876,121,False)])
def test_movie_uses_only_whole_second_duration(size,duration,accepted):
    reference=dict(sha256='a'*64,size=12345,duration=120.1)
    peer=dict(sha256='b'*64,size=size,duration=duration)
    assert media_matches(reference,peer)==accepted

def test_metadata_validated_and_never_an_identity_requirement():
    media=dict(sha256='a'*64,size=1000,duration=10,details=dict(width=1920,height=1080,fps=24,codec='h264',audioTracks=2))
    parsed=media_info(media)
    assert parsed['details']['width']==1920
    assert media_matches(parsed,{**media,'details':dict(width=1280,height=720,fps=25,codec='hevc')})
    with pytest.raises(ProtocolError):media_info({**media,'details':dict(path='private movie path')})
    with pytest.raises(ProtocolError):media_info({**media,'details':dict(fps=float('nan'))})
