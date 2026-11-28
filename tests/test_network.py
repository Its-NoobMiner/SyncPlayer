import pytest
from syncplayer.network import validate_url

@pytest.mark.parametrize("url", ["wss://sync.example.com", "wss://sync.example.com:443/", "ws://127.0.0.1:8765", "ws://localhost:8765", "ws://[::1]:8765"])
def test_valid_urls(url):
    assert validate_url(url) == url

@pytest.mark.parametrize("url", ["https://sync.example.com", "ws://public.example.com", "wss://user:password@sync.example.com", "wss://", "wss://host:bad", "wss://host:0", "wss://host/path?video=1", "wss://host/#fragment", "wss://bad host"])
def test_invalid_or_insecure_urls(url):
    with pytest.raises(ValueError): validate_url(url)
