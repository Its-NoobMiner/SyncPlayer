"""Versioned 1 MiB content sampling, identical for disk and HTTP Range sources."""
import hashlib
import struct
import urllib.request
from pathlib import Path
from .http_stream import Redirects
from .protocol import stream_url

BLOCK=128*1024
def ranges(size):
    if size<=0:raise ValueError('Invalid file size')
    if size<=BLOCK*8:return [(0,size)]
    return [(i*(size-BLOCK)//7,BLOCK) for i in range(8)]

def digest(size,reader):
    result=hashlib.sha256(b'SPContent/1\0'+struct.pack('!Q',size))
    for start,length in ranges(size):
        chunk=reader(start,length)
        if len(chunk)!=length:raise ValueError('Incomplete verification data')
        result.update(struct.pack('!QQ',start,length)); result.update(chunk)
    return result.hexdigest()

def local(path):
    path=Path(path); before=path.stat()
    with path.open('rb') as media:
        def read(start,length):media.seek(start); return media.read(length)
        result=digest(before.st_size,read)
    after=path.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('The file changed during verification')
    return result

def remote(url,size):
    stream_url(url); opener=urllib.request.build_opener(Redirects()); validator=None
    def read(start,length):
        nonlocal validator
        request=urllib.request.Request(url,headers={'Range':f'bytes={start}-{start+length-1}',
            'Accept-Encoding':'identity','User-Agent':'SyncPlayer/1.7'})
        try:
            with opener.open(request,timeout=20) as response:
                if response.status!=206 or response.headers.get('Content-Range')!=f'bytes {start}-{start+length-1}/{size}':
                    raise ValueError()
                current=(response.headers.get('ETag'),response.headers.get('Last-Modified'))
                if validator is not None and current!=validator:raise ValueError()
                validator=current
                return response.read(length+1)
        except Exception:raise ValueError('Verification failed; check URL validity and Range support') from None
    return digest(size,read)
