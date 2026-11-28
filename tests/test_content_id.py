import sys
from pathlib import Path
import pytest
from syncplayer.content_id import local,remote,ranges,BLOCK
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from http_fixture import MediaOrigin

def test_disk_and_http_share_bounded_fingerprint_and_reject_inconsistent_ranges(tmp_path):
    media=tmp_path/'original.bin'; media.write_bytes(bytes(range(256))*(BLOCK*17//256))
    origin=MediaOrigin(media)
    try:
        expected=local(media)
        assert remote(origin.url,media.stat().st_size)==expected
        assert origin.bytes==BLOCK*8
        renamed=tmp_path/'different-name.bin'; renamed.write_bytes(media.read_bytes())
        assert local(renamed)==expected
        with renamed.open('r+b') as file:file.seek(ranges(media.stat().st_size)[4][0]); file.write(b'changed')
        assert local(renamed)!=expected
        with pytest.raises(ValueError):remote(origin.url.replace('/video.avi','/no-range'),media.stat().st_size)
    finally:origin.close()

def test_small_file_sample_is_read_once(tmp_path):
    media=tmp_path/'small.bin'; media.write_bytes(b'sample')
    assert ranges(6)==[(0,6)] and len(local(media))==64
