"""DPAPI-protected room tickets; no bearer credentials in logs or source."""
import base64,ctypes,json,sys
from ctypes import wintypes
def protect(value,decode=False):
    if sys.platform!='win32':raise RuntimeError('Protected Windows credential storage requires DPAPI')
    class Blob(ctypes.Structure):_fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
    raw=base64.b64decode(value) if decode else value.encode('utf-8')
    buffer=(ctypes.c_ubyte*len(raw)).from_buffer_copy(raw);source=Blob(len(raw),buffer);target=Blob()
    api=ctypes.windll.crypt32.CryptUnprotectData if decode else ctypes.windll.crypt32.CryptProtectData
    if not api(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target)):raise ctypes.WinError()
    try:
        result=ctypes.string_at(target.data,target.size)
        return result.decode('utf-8') if decode else base64.b64encode(result).decode('ascii')
    finally:ctypes.windll.kernel32.LocalFree(target.data)
class Tickets:
    def __init__(self,settings):self.settings=settings
    def read(self):
        try:return json.loads(protect(self.settings.value('rooms/tickets',''),True))
        except (ValueError,OSError,RuntimeError,UnicodeError):return {}
    def get(self,url,code):return self.read().get(url,{}).get(code,'')
    def save(self,url,room,token):
        values=self.read();values.setdefault(url,{})[room]=token
        self.settings.setValue('rooms/tickets',protect(json.dumps(values)))
        self.settings.setValue('rooms/lastServer',url);self.settings.setValue('rooms/lastCode',room);self.settings.sync()
