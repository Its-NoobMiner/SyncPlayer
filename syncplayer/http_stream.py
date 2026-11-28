"""Bounded metadata probe: never downloads or hashes a complete remote movie."""
import re
import urllib.request
import urllib.error
from .protocol import stream_url

class Redirects(urllib.request.HTTPRedirectHandler):
    max_redirections=5
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        stream_url(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def probe(url):
    stream_url(url)
    request=urllib.request.Request(url,headers={'Range':'bytes=0-0','Accept-Encoding':'identity','User-Agent':'SyncPlayer/1.5'})
    try:
        with urllib.request.build_opener(Redirects()).open(request,timeout=20) as response:
            match=re.fullmatch(r'bytes 0-0/(\d+)',response.headers.get('Content-Range',''))
            if response.status!=206 or not match:
                return dict(error='The host does not support seeking (Range)')
            if 'html' in response.headers.get('Content-Type','').lower():
                return dict(error='This is a web page; enter a direct video file URL')
            size=int(match.group(1))
            if not 0<size<=10**14: return dict(error='Invalid media size')
            response.read(1)
            return dict(size=size)
    except urllib.error.HTTPError as exc:
        if exc.code in (401,403,410): return dict(error='This link has expired or access is denied; use a new link')
        if exc.code==404: return dict(error='Video not found (404)')
        return dict(error=f'Video host returned an error ({exc.code})')
    except Exception:
        # Never expose exceptions containing signed URLs or redirect locations.
        return dict(error='Could not connect to the video host; check your connection and link')
