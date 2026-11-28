import pytest
from syncplayer.app import Controller

@pytest.mark.parametrize('url',[
    'https://www.youtube.com/watch?v=M7lc1UVf-VE&t=10',
    'https://youtu.be/M7lc1UVf-VE?si=share',
    'https://m.youtube.com/shorts/M7lc1UVf-VE',
    'https://www.youtube-nocookie.com/embed/M7lc1UVf-VE',
])
def test_supported_official_link(url):
    assert Controller.youtube_video_id(url)=='M7lc1UVf-VE'

@pytest.mark.parametrize('url',[
    'https://evil.example/youtube.com/watch?v=M7lc1UVf-VE',
    'https://youtube.com.evil.example/watch?v=M7lc1UVf-VE',
    'javascript:youtube.com/watch?v=M7lc1UVf-VE',
    'https://user@youtube.com/watch?v=M7lc1UVf-VE',
    'https://www.youtube.com/watch?v=short',
])
def test_rejects_lookalike_or_invalid_links(url):
    assert not Controller.youtube_video_id(url)
