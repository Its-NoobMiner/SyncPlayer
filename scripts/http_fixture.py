"""Local ranged/throttled media origin for stream acceptance, never a proxy."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import time
import re
import mimetypes

class MediaOrigin:
    def __init__(self, path, host='127.0.0.1'):
        self.path=path; self.block=False; self.delay=0.; self.bytes=0; self.ranges=0
        origin=self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith('/403'): self.send_error(403); return
                if self.path.startswith('/404'): self.send_error(404); return
                if self.path.startswith('/html'):
                    data=b'<html>not video</html>'; self.send_response(206)
                    self.send_header('Content-Type','text/html'); self.send_header('Content-Range',f'bytes 0-0/{len(data)}')
                    self.end_headers(); self.wfile.write(data[:1]); return
                size=origin.path.stat().st_size
                match=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
                partial=match and not self.path.startswith('/no-range')
                start=int(match.group(1)) if partial else 0
                end=min(size-1,int(match.group(2))) if partial and match.group(2) else size-1
                if start>=size: self.send_error(416); return
                self.send_response(206 if partial else 200)
                self.send_header('Content-Type',mimetypes.guess_type(str(origin.path))[0] or 'application/octet-stream')
                self.send_header('Content-Length',str(end-start+1))
                if partial:
                    self.send_header('Content-Range',f'bytes {start}-{end}/{size}'); origin.ranges+=1
                self.end_headers()
                try:
                    with origin.path.open('rb') as media:
                        media.seek(start); left=end-start+1
                        while left>0:
                            while origin.block and not getattr(origin,'closed',False): time.sleep(.02)
                            if getattr(origin,'closed',False): return
                            chunk=media.read(min(left,16384))
                            if not chunk: break
                            self.wfile.write(chunk); origin.bytes+=len(chunk); left-=len(chunk)
                            if origin.delay: time.sleep(origin.delay)
                except (ConnectionError,OSError): pass
            def log_message(self,*args): pass
        self.server=ThreadingHTTPServer((host,0),Handler)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.url=f'http://{host}:{self.server.server_port}/video.avi?token=fixture-only'
    def close(self):
        self.closed=True; self.server.shutdown(); self.server.server_close()
