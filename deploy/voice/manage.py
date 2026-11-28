#!/usr/bin/env python3
"""Own voice infrastructure installer; never downloads an image or changes room code."""
import argparse,datetime,grp,hashlib,http.client,json,os,platform,pwd,re,secrets,shutil,socket,ssl,subprocess,sys,time
from pathlib import Path
from configuration import ETC,PORTS,REAL_IP,nginx_listeners,render,validate
from turn_check import allocate
from image_identity import image_reference,runtime_id,verify_loaded_image

HOME=Path('/opt/sync-player/voice');STATE=Path('/var/lib/syncplayer-voice')
ACME=Path('/var/www/syncplayer-voice-acme')
NGINX=Path('/etc/nginx');SYSTEMD=Path('/etc/systemd/system');BACKUPS=Path('/var/backups/syncplayer-voice')
OWN=NGINX/'conf.d/syncplayer-voice.conf';REALIP=NGINX/'conf.d/00-syncplayer-voice-realip.conf'
LABEL='ir.sculkmc.syncplayer.voice';SENSITIVE=[]

def safe(text):
    for value in SENSITIVE:
        if value:text=text.replace(value,'[private]')
    return text
def run(*args,check=True,timeout=180):
    result=subprocess.run(list(map(str,args)),capture_output=True,text=True,timeout=timeout)
    if check and result.returncode:
        details='\n'.join(value.strip() for value in (result.stdout,result.stderr) if value.strip())
        raise RuntimeError(safe(details[-6000:] or ('Command failed: '+str(args[0]))))
    return result
def write(path,text,mode=0o600):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.syncplayer-new');temp.write_text(text,encoding='utf-8',newline='\n');temp.chmod(mode);os.replace(temp,path)
def load():return json.loads((ETC/'installation.json').read_text())
def images():return json.loads((ETC/'images.lock.json').read_text())
def pem():
    cert=ETC/'letsencrypt/live/syncplayer-voice'
    write(ETC/'turn.pem',(cert/'fullchain.pem').read_text()+(cert/'privkey.pem').read_text())
def docker_args(name,entry):
    return ['docker','run','--pull=never','--network=host','--user','0:0','--cap-drop=ALL','--security-opt=no-new-privileges',
            '--read-only','--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--label',LABEL+'=1','--name','syncplayer-voice-'+name,
            '-v',str(ETC)+':'+str(ETC)+':ro','--entrypoint',entry]
def start():
    lock=images()
    for name,entry,args in [('livekit','/livekit-server',['--config',str(ETC/'livekit.yaml')]),
                            ('turn','turnserver',['-c',str(ETC/'turnserver.conf')]),
                            ('router','haproxy',['-W','-db','-f',str(ETC/'haproxy.cfg')])]:
        existing=run('docker','inspect','syncplayer-voice-'+name,check=False)
        if existing.returncode==0:
            item=json.loads(existing.stdout)[0]
            if item['Config'].get('Labels',{}).get(LABEL)!='1':raise RuntimeError('Container name belongs to another application')
            if item['State']['Running']:continue
            run('docker','rm','syncplayer-voice-'+name)
        extra=['--cap-add=NET_BIND_SERVICE'] if name in ('router','turn') else []
        base=docker_args(name,entry)
        run(*base,'-d','--restart=unless-stopped',*extra,runtime_id(lock[name]),*args)
    print('Own voice containers started.',flush=True)
def stop():
    for name in ('router','turn','livekit'):
        target='syncplayer-voice-'+name;existing=run('docker','inspect',target,check=False)
        if existing.returncode==0 and json.loads(existing.stdout)[0]['Config'].get('Labels',{}).get(LABEL)=='1':run('docker','rm','-f',target)

def wait_ready(label,probe,timeout=30):
    """A detached container ID is not evidence its listener is ready."""
    deadline=time.monotonic()+timeout
    while True:
        try:
            result=probe()
            print(label+': ready.',flush=True)
            return result
        except (OSError,RuntimeError,http.client.HTTPException) as error:
            if time.monotonic()>=deadline:
                raise RuntimeError(label+' did not become ready: '+type(error).__name__+': '+str(error)) from None
            time.sleep(.5)

def save_failure_diagnostics(error):
    """Read only our state/logs before rollback removes failed containers."""
    lines=['Installation failure: '+safe(str(error))]
    for name in ('livekit','turn','router'):
        target='syncplayer-voice-'+name
        try:
            result=run('docker','inspect',target,check=False)
            if result.returncode:continue
            item=json.loads(result.stdout)[0]
            if item['Config'].get('Labels',{}).get(LABEL)!='1':continue
            state=item.get('State',{})
            lines.append(name+': '+json.dumps({k:state.get(k) for k in ('Status','Running','ExitCode','Error','OOMKilled')}))
            logs=run('docker','logs','--tail','30',target,check=False)
            lines.extend([logs.stdout[-6000:],logs.stderr[-6000:]])
        except Exception as detail:lines.append(name+' diagnostic unavailable: '+type(detail).__name__)
    value=safe('\n'.join(lines))
    # Never retain a bearer token even if a future image logs one unexpectedly.
    value=re.sub(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+','[token]',value)
    target=STATE/'last-install-error.log'
    try:write(target,value+'\n');print('Saved service diagnostics: '+str(target),file=sys.stderr)
    except OSError:pass
    print(value[-12000:],file=sys.stderr)
def rollback():
    config=load();backup=Path(config['backup']).resolve()
    if not backup.is_relative_to(BACKUPS.resolve()):raise RuntimeError('Invalid backup location')
    originals=json.loads((backup/'files.json').read_text());expected=json.loads((STATE/'migrations.json').read_text())
    for filename,saved in originals.items():
        path=Path(filename)
        if path.resolve()!=path or not path.is_relative_to(NGINX) or Path(saved).name!=saved:raise RuntimeError('Invalid backup entry')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected.get(filename):raise RuntimeError('An HTTPS file changed after installation; refusing to overwrite it: '+filename)
    run('systemctl','disable','--now','syncplayer-voice.service','syncplayer-voice-renew.timer',check=False);stop()
    run('systemctl','stop','nginx')
    for filename,saved in originals.items():shutil.copyfile(backup/saved,filename)
    OWN.unlink(missing_ok=True);REALIP.unlink(missing_ok=True)
    for name in ('syncplayer-voice.service','syncplayer-voice-renew.service','syncplayer-voice-renew.timer'):(SYSTEMD/name).unlink(missing_ok=True)
    run('systemctl','daemon-reload');run('nginx','-t');run('systemctl','start','nginx')
    (STATE/'installed.json').unlink(missing_ok=True)
    print('Original HTTPS restored. Room data, other services and certificate backups were preserved.')
def check():
    config=load();credentials=json.loads((ETC/'credentials.json').read_text());SENSITIVE.extend(credentials.values())
    p={**PORTS,**config.get('ports',{})}
    def api_probe():
        with socket.create_connection(('127.0.0.1',p['api']),timeout=2):pass
    def https_probe():
        # Use the real domain for SNI/validation, but connect locally, avoiding
        # dependence on router hairpin NAT. Both sockets close on TLS failure.
        with socket.create_connection(('127.0.0.1',p['ingress']),timeout=3) as raw:
            with ssl.create_default_context().wrap_socket(raw,server_hostname=config['voice_domain']) as connection:
                connection.sendall(('GET / HTTP/1.1\r\nHost: '+config['voice_domain']+'\r\nConnection: close\r\n\r\n').encode())
                response=http.client.HTTPResponse(connection)
                try:
                    response.begin()
                    if response.status!=200:raise RuntimeError('HTTP '+str(response.status)+' from voice HTTPS')
                    response.read(1024)
                finally:response.close()
    wait_ready('LiveKit API',api_probe)
    wait_ready('Voice HTTPS / SNI router',https_probe)
    results={'https':True,
             'turn_udp':wait_ready('Authenticated TURN/UDP',lambda:allocate('127.0.0.1',p['turn'],config['turn_domain'],credentials['turn_secret'],expected_ip=config['public_ip'])),
             'turn_tls':wait_ready('Authenticated TURN/TLS',lambda:allocate('127.0.0.1',p['ingress'],config['turn_domain'],credentials['turn_secret'],tls_hostname=config['turn_domain'],expected_ip=config['public_ip']))}
    write(STATE/'health.json',json.dumps(results,indent=2)+'\n',0o644)
    print('PASS: own HTTPS, authenticated TURN/UDP, TURN/TLS 443 and valid certificates.',flush=True)

def challenge_check(config,port=80,wait_seconds=15):
    # Public, non-sensitive tokens belong outside the private 0700 state tree.
    challenge=ACME/'.well-known/acme-challenge'
    for directory in (ACME,ACME/'.well-known',challenge):
        if directory.is_symlink():raise RuntimeError('Refusing a symbolic certificate challenge directory')
        directory.mkdir(parents=True,exist_ok=True,mode=0o755);directory.chmod(0o755)
    name='syncplayer-'+secrets.token_hex(12);value=secrets.token_hex(20);probe=challenge/name
    write(probe,value,0o644)
    try:
        for host in (config['voice_domain'],config['turn_domain']):
            # systemctl reload returns after sending HUP, before new workers
            # necessarily serve requests. Fresh connections may still hit the
            # previous virtual host during the graceful handover.
            deadline=time.monotonic()+wait_seconds;detail='no response'
            while True:
                connection=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
                try:
                    connection.request('GET','/.well-known/acme-challenge/'+name,headers={'Host':host,'Connection':'close'})
                    response=connection.getresponse();body=response.read(1024).decode(errors='replace')
                    marker=response.getheader('X-SyncPlayer-ACME','absent')
                    detail='HTTP '+str(response.status)+'; voice route='+marker
                    if response.status==200 and body==value:break
                except (OSError,http.client.HTTPException) as error:detail=type(error).__name__
                finally:connection.close()
                if time.monotonic()>=deadline:
                    raise RuntimeError('Local certificate challenge failed for '+host+' after waiting for Nginx reload ('+detail+'). No CA request was sent. Check port-80 virtual hosts and Nginx reload errors.')
                time.sleep(.25)
    finally:probe.unlink(missing_ok=True)
    print('Certificate webroot: readable through Nginx for both domains.',flush=True)

def certificate(renew=False):
    config=load();lock=images();challenge_check(config)
    chain=ETC/'letsencrypt/live/syncplayer-voice/fullchain.pem'
    previous=chain.read_bytes() if chain.exists() else None
    def command(directory,arguments):
        directory.mkdir(parents=True,exist_ok=True,mode=0o700);directory.chmod(0o700)
        return ['docker','run','--rm','--pull=never','--network=host','--entrypoint','certbot',
                '-v',str(directory)+':/etc/letsencrypt','-v',str(ACME)+':/acme',runtime_id(lock['certbot']),
                '--logs-dir','/etc/letsencrypt/logs',*arguments]
    common=['--webroot','--webroot-path','/acme','--non-interactive','--agree-tos','--register-unsafely-without-email']
    domains=['-d',config['voice_domain'],'-d',config['turn_domain']]
    if not renew and previous is None:
        print('Checking public domain validation with the staging CA before production issuance.',flush=True)
        try:run(*command(ETC/'letsencrypt-staging',['certonly','--staging',*common,'--cert-name','syncplayer-voice-readiness',*domains]),timeout=240)
        except Exception as error:raise RuntimeError(str(error)+'\nSaved diagnostic log: '+str(ETC/'letsencrypt-staging/logs/letsencrypt.log')) from None
    args=['renew',*common,'--quiet'] if renew else ['certonly',*common,'--cert-name','syncplayer-voice',*domains]
    try:run(*command(ETC/'letsencrypt',args),timeout=240)
    except Exception as error:raise RuntimeError(str(error)+'\nSaved diagnostic log: '+str(ETC/'letsencrypt/logs/letsencrypt.log')) from None
    pem()
    if renew and chain.read_bytes()!=previous:
        run('nginx','-t');run('systemctl','reload','nginx')
        run('docker','kill','--signal=USR2','syncplayer-voice-router')
    if renew:print('Own voice certificate checked/renewed. No room data changed.')

def preflight(config):
    validate(config)
    if platform.machine() not in ('x86_64','amd64'):raise RuntimeError('This bundle is for Ubuntu x86_64')
    for command in ('docker','nginx','systemctl','ip'):
        if not shutil.which(command):raise RuntimeError('Required existing server tool missing: '+command)
    run('docker','info');run('nginx','-t')
    if '--with-http_realip_module' not in run('nginx','-V').stderr:raise RuntimeError('Nginx real-IP module required to preserve existing client addresses')
    for domain in (config['voice_domain'],config['turn_domain']):
        addresses={entry[4][0] for entry in socket.getaddrinfo(domain,None,socket.AF_INET)}
        if config['public_ip'] not in addresses:raise RuntimeError('DNS is not ready for '+domain)
    local=json.loads(run('ip','-j','-4','address').stdout)
    if not any(a['local']==config['bind_ip'] for device in local for a in device.get('addr_info',[])):raise RuntimeError('Private bind IP is not assigned to this server')
    for port,kind in [(PORTS[k],socket.SOCK_STREAM) for k in ('api','tcp','turn','proxy','tls','https')]+[(PORTS[k],socket.SOCK_DGRAM) for k in ('udp','turn')]:
        with socket.socket(socket.AF_INET,kind) as listener:
            try:listener.bind(('0.0.0.0',port))
            except OSError:raise RuntimeError('A dedicated voice port is already in use: '+str(port)) from None

def load_offline_images():
    bundle=Path(__file__).resolve().parent;lock=json.loads((bundle/'images.lock.json').read_text())
    for name,entry in lock.items():
        source=bundle/'offline'/entry['archive']
        with source.open('rb') as stream:actual='sha256:'+hashlib.file_digest(stream,'sha256').hexdigest() if hasattr(hashlib,'file_digest') else 'sha256:'+stream_digest(stream)
        if actual!=entry['archive_digest']:raise RuntimeError('Offline image checksum mismatch: '+name)
        print('Loading verified offline '+name,flush=True);run('docker','load','--input',source,timeout=300)
        item=json.loads(run('docker','image','inspect',image_reference(entry)).stdout)[0]
        entry['runtime_id']=verify_loaded_image(source,entry,item)
    return lock

def upgrade_images():
    previous=images()
    bundle=json.loads((Path(__file__).resolve().parent/'images.lock.json').read_text())
    if all(previous.get(name,{}).get('archive_digest')==entry['archive_digest'] for name,entry in bundle.items()) and previous.keys()==bundle.keys():
        check()
        return
    staged=load_offline_images()
    lock=ETC/'images.lock.json'
    try:
        stop()
        write(lock,json.dumps(staged,indent=2)+'\n')
        start()
        check()
    except Exception:
        stop()
        write(lock,json.dumps(previous,indent=2)+'\n')
        start()
        raise

def install(config):
    for path in (ETC,STATE,HOME,OWN,REALIP):
        if path.is_symlink():raise RuntimeError('Refusing a symbolic installation path: '+str(path))
    if (STATE/'installed.json').exists():
        print('Own voice configuration already exists; checking it without resetting keys or HTTPS.');check();return
    if (ETC/'installation.json').exists():
        previous=load()
        if any(previous.get(key)!=value for key,value in config.items()):raise RuntimeError('An incomplete installation has different settings; retain its backup and inspect it first')
    preflight(config)
    lock=load_offline_images()
    dump=run('nginx','-T').stdout
    if not re.search(r'include\s+/etc/nginx/conf\.d/\*\.conf\s*;',dump):raise RuntimeError('Nginx must include /etc/nginx/conf.d/*.conf inside http')
    # Nginx writes its configuration dump to stdout; warnings stay on stderr.
    active=[Path(p).resolve() for p in re.findall(r'^# configuration file (.+):$',dump,re.M)]
    changes={}
    for path in active:
        text=path.read_text();changed=nginx_listeners(text)
        if text!=changed:
            if not path.is_relative_to(NGINX):raise RuntimeError('HTTPS listener is outside /etc/nginx; manual routing review required')
            changes[path]=changed
        elif re.search(r'(?m)^\s*listen\s+(?:[^;\s]+:)?443\b',text):raise RuntimeError('Unrecognized HTTPS listener; manual routing review required')
    if not changes:raise RuntimeError('No existing HTTPS listeners found to route safely')
    for domain in (config['voice_domain'],config['turn_domain']):
        if re.search(r'(?m)^\s*server_name\s+[^;]*\b'+re.escape(domain)+r'\b',dump):raise RuntimeError('A virtual host already owns '+domain)
    for path in (OWN,REALIP,SYSTEMD/'syncplayer-voice.service'):
        if path.exists():raise RuntimeError('Voice installation path already exists; inspect it before retrying: '+str(path))
    backup=BACKUPS/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True,mode=0o700);backup.chmod(0o700)
    originals={}
    for index,path in enumerate(changes):
        saved=backup/(str(index)+'.conf');shutil.copy2(path,saved);saved.chmod(0o600);originals[str(path)]=saved.name
    write(backup/'files.json',json.dumps(originals,indent=2)+'\n')
    ETC.mkdir(mode=0o700,exist_ok=True);STATE.mkdir(mode=0o700,exist_ok=True);HOME.mkdir(parents=True,exist_ok=True)
    credentials=json.loads((ETC/'credentials.json').read_text()) if (ETC/'credentials.json').exists() else dict(api_key='sp_'+secrets.token_hex(12),api_secret=secrets.token_urlsafe(48),turn_secret=secrets.token_urlsafe(48));SENSITIVE.extend(credentials.values())
    config={**config,'backup':str(backup)}
    write(ETC/'credentials.json',json.dumps(credentials));write(ETC/'installation.json',json.dumps(config,indent=2)+'\n');write(ETC/'images.lock.json',json.dumps(lock,indent=2)+'\n')
    for name in ('manage.py','configuration.py','turn_check.py','image_identity.py'):shutil.copyfile(bundle/name,HOME/name)
    output=render(config,credentials)
    for name,value in output.items():write(ETC/name,value)
    service_user=run('systemctl','show','syncplayer','--property=User','--value',check=False).stdout.strip() or 'root'
    account=pwd.getpwnam(service_user);os.chown(ETC,0,account.pw_gid);ETC.chmod(0o750)
    os.chown(ETC/'voice-service.json',0,account.pw_gid);(ETC/'voice-service.json').chmod(0o640)
    migrated=False
    try:
        # Only our two new HTTP vhosts are installed before certificate issuance.
        write(OWN,output['nginx.conf'].split('server {',2)[0]+'server {'+output['nginx.conf'].split('server {',2)[1],0o644)
        run('nginx','-t');run('systemctl','reload','nginx');certificate()
        # Validate the actual offline router without binding public ports.
        run(*docker_args('validate','haproxy'),'--rm',runtime_id(lock['router']),'-c','-f',ETC/'haproxy.cfg')
        print('Backup: '+str(backup),flush=True)
        run('systemctl','stop','nginx');migrated=True
        for path,text in changes.items():write(path,text,path.stat().st_mode&0o777)
        write(REALIP,REAL_IP,0o644);write(OWN,output['nginx.conf'],0o644)
        run('nginx','-t');run('systemctl','start','nginx');start();check()
        write(STATE/'migrations.json',json.dumps({str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in changes},indent=2)+'\n')
        unit='''[Unit]\nDescription=Sync Player own LiveKit and TURN\nRequires=docker.service\nAfter=docker.service nginx.service network-online.target\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/bin/python3 /opt/sync-player/voice/manage.py start\nExecStop=/usr/bin/python3 /opt/sync-player/voice/manage.py stop\nTimeoutStartSec=90\n[Install]\nWantedBy=multi-user.target\n'''
        write(SYSTEMD/'syncplayer-voice.service',unit,0o644)
        write(SYSTEMD/'syncplayer-voice-renew.service','[Unit]\nDescription=Renew own voice certificate\nRequires=docker.service\nAfter=docker.service\n[Service]\nType=oneshot\nExecStart=/usr/bin/python3 /opt/sync-player/voice/manage.py renew\n',0o644)
        write(SYSTEMD/'syncplayer-voice-renew.timer','[Unit]\nDescription=Check own voice certificate daily\n[Timer]\nOnCalendar=daily\nRandomizedDelaySec=1h\nPersistent=true\n[Install]\nWantedBy=timers.target\n',0o644)
        run('systemctl','daemon-reload');run('systemctl','enable','--now','syncplayer-voice.service','syncplayer-voice-renew.timer')
        write(STATE/'installed.json',json.dumps(dict(installed=True,backup=str(backup)))+'\n')
        print('Voice infrastructure ready. Existing Sync Player room server is unchanged. No calls are recorded.',flush=True)
    except Exception as error:
        save_failure_diagnostics(error)
        run('systemctl','disable','--now','syncplayer-voice.service','syncplayer-voice-renew.timer',check=False)
        try:stop()
        except Exception:print('Container cleanup needs attention; restoring HTTPS files.',file=sys.stderr)
        if migrated:run('systemctl','stop','nginx',check=False)
        for path,saved in originals.items():shutil.copyfile(backup/saved,path)
        OWN.unlink(missing_ok=True);REALIP.unlink(missing_ok=True)
        for name in ('syncplayer-voice.service','syncplayer-voice-renew.service','syncplayer-voice-renew.timer'):(SYSTEMD/name).unlink(missing_ok=True)
        run('systemctl','daemon-reload',check=False)
        run('nginx','-t',check=False);run('systemctl','start' if migrated else 'reload','nginx',check=False)
        # Keep generated credentials/backup for inspection; a retry must be explicit.
        print('Installation failed; original HTTPS configuration restored. Backup: '+str(backup),file=sys.stderr)
        raise

def stream_digest(stream):
    value=hashlib.sha256()
    while block:=stream.read(1024*1024):value.update(block)
    return value.hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['install','start','stop','check','renew','rollback','upgrade-images'])
    parser.add_argument('--voice-domain',default='voice.sync.sculkmc.ir');parser.add_argument('--turn-domain',default='turn.sync.sculkmc.ir')
    parser.add_argument('--public-ip');parser.add_argument('--bind-ip');args=parser.parse_args()
    if os.geteuid()!=0:parser.error('Run with sudo')
    if args.action=='install':
        import fcntl
        lock=open('/run/syncplayer-voice-install.lock','w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if not args.public_ip or not args.bind_ip:parser.error('Explicit public and private IP addresses are required')
        install(dict(voice_domain=args.voice_domain,turn_domain=args.turn_domain,public_ip=args.public_ip,bind_ip=args.bind_ip))
    else:{'start':start,'stop':stop,'check':check,'renew':lambda:certificate(True),'rollback':rollback,'upgrade-images':upgrade_images}[args.action]()

if __name__=='__main__':
    try:main()
    except Exception as error:print('Voice setup: '+safe(str(error)),file=sys.stderr);sys.exit(1)
