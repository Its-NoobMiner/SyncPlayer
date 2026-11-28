"""Keep Linux deployment text executable after packaging from Windows."""
from pathlib import Path

def archive_bytes(path: Path, root: Path) -> bytes:
    data = path.read_bytes()
    if path.suffix in ('.sh','.service','.conf','.txt') and path.resolve().is_relative_to((root / 'deploy').resolve()):
        return data.removeprefix(b'\xef\xbb\xbf').replace(b'\r\n', b'\n').replace(b'\r', b'\n')
    return data
