"""Exercise real offline server images, TLS SNI, PROXY v2 and TURN authentication.

An isolated WSL Docker daemon is required; production server is never touched.
Only this QA fixture trusts its generated local certificate authority.
"""
import datetime,importlib.util,json,os,secrets,subprocess,sys
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from verify_voice_images import docker,LINUX,ROOT,CLI
sys.path.insert(0,str(ROOT/'deploy/voice'))
from configuration import render,nginx_listeners,REAL_IP
from image_identity import image_reference,runtime_id,verify_loaded_image
from build_voice_images import build

def main():
    path=ROOT/'.tools/voice-infra-qa';path.mkdir(exist_ok=True)
    wsl_path=LINUX+'/.tools/voice-infra-qa'
    result=subprocess.run(['wsl','-d','Ubuntu-24.04','--exec','hostname','-I'],capture_output=True,text=True,check=True)
    address=next(value for value in result.stdout.split() if value.count('.')==3)
    config=dict(voice_domain='voice.owned.test',turn_domain='turn.owned.test',public_ip=address,bind_ip=address,ports={'ingress':24443,'http':18080})
    credentials=dict(api_key='sp_qa',api_secret=secrets.token_hex(32),turn_secret=secrets.token_hex(32))
    (path/'qa-credentials.json').write_text(json.dumps(credentials))
    (path/'credentials.json').write_text(json.dumps(credentials))
    (path/'installation.json').write_text(json.dumps(config))
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Sync Player local QA CA')])
    now=datetime.datetime.now(datetime.timezone.utc)
    ca=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=1)).not_valid_after(now+datetime.timedelta(days=1)).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).sign(key,hashes.SHA256())
    leaf_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    leaf=x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'voice.owned.test')])).issuer_name(name).public_key(leaf_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=1)).not_valid_after(now+datetime.timedelta(days=1)).add_extension(x509.SubjectAlternativeName([x509.DNSName(host) for host in ('voice.owned.test','turn.owned.test','existing.owned.test')]),critical=False).sign(key,hashes.SHA256())
    certificate=leaf.public_bytes(serialization.Encoding.PEM)+ca.public_bytes(serialization.Encoding.PEM)
    private=leaf_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
    cert=path/'letsencrypt/live/syncplayer-voice';cert.mkdir(parents=True,exist_ok=True)
    (cert/'fullchain.pem').write_bytes(certificate);(cert/'privkey.pem').write_bytes(private)
    (path/'ca.pem').write_bytes(ca.public_bytes(serialization.Encoding.PEM));(path/'turn.pem').write_bytes(certificate+private)
    for filename,text in render(config,credentials).items():(path/filename).write_text(text,encoding='utf-8',newline='\n')
    ready_nginx=(path/'nginx.conf').read_text()
    (path/'nginx-ready.conf').write_text(ready_nginx,encoding='utf-8',newline='\n')
    # Start with an old worker configuration: HTTPS works, but the ACME route
    # still returns 404. The check must survive a real graceful reload.
    (path/'nginx.conf').write_text(ready_nginx.replace('root /var/www/syncplayer-voice-acme;','return 404;'),encoding='utf-8',newline='\n')
    original='''server { listen 443 ssl; listen [::]:443 ssl; server_name existing.owned.test;
ssl_certificate /etc/syncplayer-voice/letsencrypt/live/syncplayer-voice/fullchain.pem;
ssl_certificate_key /etc/syncplayer-voice/letsencrypt/live/syncplayer-voice/privkey.pem;
location / { return 200 "$remote_addr / $proxy_protocol_addr"; } }
'''
    nginx='''user nginx; pid /tmp/nginx.pid; error_log stderr warn; events {}
http { access_log off; client_body_temp_path /tmp/client; proxy_temp_path /tmp/proxy;
'''+REAL_IP+nginx_listeners(original)+'''\ninclude /etc/syncplayer-voice/nginx.conf;
server { listen 18080; server_name existing.owned.test; location /private/ { root /var/lib/syncplayer-voice; } }
}\n'''
    (path/'nginx-main.conf').write_text(nginx,encoding='utf-8',newline='\n')
    roots='''from pathlib import Path
root=Path('/var/lib/syncplayer-voice-acme-qa');root.mkdir(exist_ok=True,mode=0o700)
for name,mode in [('private',0o700),('public',0o755)]:
    directory=root/name;directory.mkdir(exist_ok=True);directory.chmod(mode)
private=root/'private/private';private.mkdir(exist_ok=True);(private/'qa-token').write_text('private-token')
public=root/'public/.well-known/acme-challenge';public.mkdir(parents=True,exist_ok=True)
for directory in (root/'public/.well-known',public):directory.chmod(0o755)
(public/'qa-token').write_text('public-token');(public/'qa-token').chmod(0o644)
'''
    (path/'prepare_webroot.py').write_text(roots,encoding='utf-8',newline='\n')
    subprocess.run(['wsl','-d','Ubuntu-24.04','--exec','python3',wsl_path+'/prepare_webroot.py'],capture_output=True,check=True)
    metadata=ROOT/'.tools/voice-nginx-qa.json'
    entry=build('nginx-qa','library/nginx','1.24-alpine',json.loads(metadata.read_text()) if metadata.exists() else None)
    metadata.write_text(json.dumps(entry));docker('load','--input',LINUX+'/deploy/voice/offline/nginx-qa.tar.gz')
    lock=json.loads((ROOT/'deploy/voice/images.lock.json').read_text());lock['nginx']=entry
    for name,entry in lock.items():
        metadata=json.loads(docker('image','inspect',image_reference(entry)))[0]
        entry['runtime_id']=verify_loaded_image(ROOT/'deploy/voice/offline'/entry['archive'],entry,metadata)
    names=[]
    def launch(name,entrypoint,args,extra=()):
        container='sp-infra-qa-'+name
        old=docker('ps','-a','--filter','name=^/'+container+'$','--format','{{.ID}}').strip()
        if old:docker('rm','-f',container)
        names.append(container)
        harden=['--cap-drop=ALL','--security-opt=no-new-privileges','--read-only'] if name!='nginx' else []
        if name in ('router','turn'):harden+=['--cap-add=NET_BIND_SERVICE']
        docker('run','-d','--pull=never','--network=host','--name',container,'-v',wsl_path+':/etc/syncplayer-voice:ro','--tmpfs','/tmp:rw,nosuid,size=32m',*harden,*extra,'--entrypoint',entrypoint,runtime_id(lock[name]),*args)
    try:
        launch('livekit','/livekit-server',['--config','/etc/syncplayer-voice/livekit.yaml'])
        launch('turn','turnserver',['-c','/etc/syncplayer-voice/turnserver.conf'])
        launch('nginx','nginx',['-g','daemon off;','-c','/etc/nginx/nginx.conf'],['-v',wsl_path+'/nginx-main.conf:/etc/nginx/nginx.conf:ro',
            '-v','/var/lib/syncplayer-voice-acme-qa/private:/var/lib/syncplayer-voice:ro',
            '-v','/var/lib/syncplayer-voice-acme-qa/public:/var/www/syncplayer-voice-acme:ro'])
        launch('router','haproxy',['-W','-db','-f','/etc/syncplayer-voice/haproxy.cfg'])
        # Run checks in the same network namespace, using a local CA only here.
        check='''import sys,json,socket,ssl,time
sys.path.insert(0,"{source}")
from turn_check import allocate
credentials=json.load(open("{root}/qa-credentials.json"))
def request(host):
    context=ssl.create_default_context(cafile="{root}/ca.pem")
    with context.wrap_socket(socket.create_connection(("127.0.0.1",24443),timeout=4),server_hostname=host) as connection:
        connection.sendall(("GET / HTTP/1.1\\r\\nHost: "+host+"\\r\\nConnection: close\\r\\n\\r\\n").encode())
        reply=b""
        while True:
            block=connection.recv(8192)
            if not block:break
            reply+=block
        assert b" 200 " in reply.split(b"\\r\\n")[0],reply
        return reply
for attempt in range(20):
    try:request("voice.owned.test");break
    except (OSError,AssertionError):time.sleep(.5)
else:raise RuntimeError("SNI voice endpoint never became ready")
existing=request("existing.owned.test");assert b"127.0.0.1 / 127.0.0.1" in existing,existing
import http.client,contextlib,io,subprocess,threading
from pathlib import Path
import manage
manage.ACME=Path('/var/lib/syncplayer-voice-acme-qa/public')
connection=http.client.HTTPConnection('127.0.0.1',18080,timeout=4)
connection.request('GET','/.well-known/acme-challenge/qa-token',headers=dict(Host='voice.owned.test'))
assert connection.getresponse().status==404
connection.close()
reload_errors=[]
def reload_worker():
    try:
        time.sleep(.5)
        Path('{root}/nginx.conf').write_text(Path('{root}/nginx-ready.conf').read_text())
        subprocess.run(['{cli}','--host','{docker_socket}','exec','sp-infra-qa-nginx','nginx','-s','reload','-c','/etc/nginx/nginx.conf'],capture_output=True,check=True)
    except Exception as error:reload_errors.append(str(error))
worker=threading.Thread(target=reload_worker);worker.start()
with contextlib.redirect_stdout(io.StringIO()):manage.challenge_check(dict(voice_domain='voice.owned.test',turn_domain='turn.owned.test'),port=18080)
worker.join();assert not reload_errors,reload_errors
connection=http.client.HTTPConnection('127.0.0.1',18080,timeout=4)
connection.request('GET','/private/qa-token',headers=dict(Host='existing.owned.test'))
assert connection.getresponse().status==403
connection.close()
import struct
raw=socket.create_connection(("127.0.0.1",8443),timeout=4)
source=socket.inet_aton("203.0.113.55");destination=socket.inet_aton("127.0.0.1")
raw.sendall(b"\\r\\n\\r\\n\\x00\\r\\nQUIT\\n"+bytes([0x21,0x11])+struct.pack("!H",12)+source+destination+struct.pack("!HH",12345,8443))
with ssl.create_default_context(cafile="{root}/ca.pem").wrap_socket(raw,server_hostname="existing.owned.test") as connection:
    connection.sendall(b"GET / HTTP/1.1\\r\\nHost: existing.owned.test\\r\\nConnection: close\\r\\n\\r\\n")
    reply=b""
    while True:
        block=connection.recv(8192)
        if not block:break
        reply+=block
    assert b"203.0.113.55 / 203.0.113.55" in reply,reply
udp=allocate("127.0.0.1",13478,"turn.owned.test",credentials["turn_secret"],expected_ip="{address}")
tls=allocate("127.0.0.1",24443,"turn.owned.test",credentials["turn_secret"],tls_hostname="turn.owned.test",cafile="{root}/ca.pem",expected_ip="{address}")
# Exercise the real installer health check with a delayed router, not only
# independent probes after every service is already listening.
from unittest.mock import patch
manage.ETC=Path('{root}');manage.STATE=Path('{root}')
original_context=ssl.create_default_context
def qa_context(*args,**kwargs):
    if kwargs.get('cafile') is None:kwargs['cafile']='{root}/ca.pem'
    return original_context(*args,**kwargs)
subprocess.run(['{cli}','--host','{docker_socket}','stop','sp-infra-qa-router'],capture_output=True,check=True)
start_errors=[]
def delayed_router():
    try:
        time.sleep(1)
        subprocess.run(['{cli}','--host','{docker_socket}','start','sp-infra-qa-router'],capture_output=True,check=True)
    except Exception as error:start_errors.append(str(error))
starter=threading.Thread(target=delayed_router);starter.start()
with patch.object(ssl,'create_default_context',qa_context),contextlib.redirect_stdout(io.StringIO()):manage.check()
starter.join();assert not start_errors,start_errors
assert json.loads(Path('{root}/health.json').read_text())['https']
print(json.dumps(dict(passed=True,https_voice=True,https_existing=True,client_ip_preserved=True,acme_public_webroot=True,acme_graceful_reload=True,delayed_router_health=True,private_state_remains_inaccessible=True,turn_udp=udp,turn_tls=tls,certificate_validation=True,microphone_opened=False,production_server_changed=False)))
'''.format(source=LINUX+'/deploy/voice',root=wsl_path,address=address,cli=CLI,docker_socket=os.environ.get('SYNCPLAYER_DOCKER_QA_SOCKET','unix:///run/syncplayer-docker-qa.sock'))
        (path/'check.py').write_text(check,encoding='utf-8',newline='\n')
        process=subprocess.run(['wsl','-d','Ubuntu-24.04','--exec','python3',wsl_path+'/check.py'],capture_output=True,text=True,timeout=90)
        if process.returncode:
            for name in names:print(name+': '+docker('logs','--tail','15',name,include_stderr=True),flush=True)
            raise RuntimeError(process.stderr+process.stdout)
        report=json.loads(process.stdout)
        name='voice-infrastructure-29.json' if '29' in os.environ.get('SYNCPLAYER_DOCKER_QA_SOCKET','') else 'voice-infrastructure.json'
        (ROOT/'qa'/name).write_text(json.dumps(report,indent=2));print('PASS: actual offline SFU, existing HTTPS, SNI, PROXY v2, TURN/UDP and certificate-verified TURN/TLS.',flush=True)
    finally:
        for name in reversed(names):docker('rm','-f',name)

if __name__=='__main__':main()
