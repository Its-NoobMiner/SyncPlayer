"""Authenticated TURN allocation checks. No media or microphone is involved."""
import base64,hashlib,hmac,os,socket,ssl,struct,time
COOKIE=0x2112A442

def attribute(kind,value):return struct.pack('!HH',kind,len(value))+value+b'\0'*((-len(value))%4)
def packet(kind,attributes,key=None):
    transaction=os.urandom(12);body=b''.join(attribute(k,v) for k,v in attributes)
    header=struct.pack('!HHI12s',kind,len(body)+(24 if key else 0),COOKIE,transaction)
    if key:body+=attribute(8,hmac.new(key,header+body,hashlib.sha1).digest())
    return header+body,transaction
def decode(raw,transaction):
    if len(raw)<20:raise RuntimeError('Incomplete TURN response')
    kind,size,cookie,tid=struct.unpack('!HHI12s',raw[:20])
    if cookie!=COOKIE or tid!=transaction or len(raw)!=20+size:raise RuntimeError('Invalid TURN response')
    values={};offset=20
    while offset<len(raw):
        k,n=struct.unpack('!HH',raw[offset:offset+4]);offset+=4
        if offset+n>len(raw):raise RuntimeError('Incomplete TURN attribute')
        values[k]=raw[offset:offset+n];offset+=n+(-n)%4
    return kind,values

def allocate(host,port,realm,secret,*,tls_hostname=None,cafile=None,expected_ip=None):
    username=f'{int(time.time())+120}:syncplayer-health'
    password=base64.b64encode(hmac.new(secret.encode(),username.encode(),hashlib.sha1).digest()).decode()
    key=hashlib.md5((username+':'+realm+':'+password).encode()).digest()
    transport=socket.create_connection((host,port),timeout=7) if tls_hostname else socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    if tls_hostname:transport=ssl.create_default_context(cafile=cafile).wrap_socket(transport,server_hostname=tls_hostname)
    transport.settimeout(7)
    def exact(n):
        data=b''
        while len(data)<n:
            part=transport.recv(n-len(data))
            if not part:raise RuntimeError('TURN stream closed')
            data+=part
        return data
    def exchange(kind,attrs,integrity=None):
        request,tid=packet(kind,attrs,integrity)
        if tls_hostname:
            transport.sendall(request);head=exact(20);raw=head+exact(struct.unpack('!H',head[2:4])[0])
        else:
            transport.sendto(request,(host,port));raw=transport.recv(65535)
        return decode(raw,tid)
    try:
        code,challenge=exchange(3,[(0x19,b'\x11\0\0\0')])
        if code!=0x113 or challenge.get(0x14)!=realm.encode() or 0x15 not in challenge:raise RuntimeError('TURN authentication challenge failed')
        auth=[(6,username.encode()),(0x14,realm.encode()),(0x15,challenge[0x15])]
        code,response=exchange(3,[(0x19,b'\x11\0\0\0'),*auth],key)
        if code!=0x103 or 0x16 not in response:raise RuntimeError('Authenticated TURN allocation failed')
        relay=response[0x16]
        if len(relay)!=8 or relay[1]!=1:raise RuntimeError('Expected an IPv4 relay')
        address=socket.inet_ntoa(bytes(a^b for a,b in zip(relay[4:],struct.pack('!I',COOKIE))))
        if expected_ip and address!=expected_ip:raise RuntimeError('TURN advertised the wrong public address')
        exchange(4,[(0x0d,struct.pack('!I',0)),*auth],key)
        return {'authenticated':True,'tls_verified':bool(tls_hostname),'relay_ip':address}
    finally:transport.close()
