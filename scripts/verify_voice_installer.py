"""Linux-only fault injection of the real installer, with all effects confined to tmp.

Docker/systemd/CA calls are simulated here. Actual container/TLS/TURN execution
is covered separately by verify_voice_infra.py.
"""
import contextlib,hashlib,importlib.util,io,json,os,sys,tempfile,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
SOURCE=Path(__file__).resolve().parents[1]/'deploy/voice'
sys.path.insert(0,str(SOURCE))
import manage

def challenge_reload_regressions():
    with tempfile.TemporaryDirectory(prefix='syncplayer-challenge-qa-') as temporary:
        root=Path(temporary);requests=[];fail=[False]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                requests.append(self.headers['Host'])
                path=root/self.path.lstrip('/')
                if fail[0] or len(requests)<3:
                    self.send_response(404);self.end_headers();return
                self.send_response(200);self.send_header('X-SyncPlayer-ACME','voice-v4');self.end_headers();self.wfile.write(path.read_bytes())
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        config=dict(voice_domain='voice.owned.test',turn_domain='turn.owned.test')
        try:
            with patch.object(manage,'ACME',root):
                manage.challenge_check(config,server.server_port,wait_seconds=2)
                assert requests[:3]==['voice.owned.test']*3 and requests[-1]=='turn.owned.test'
                assert not list((root/'.well-known/acme-challenge').iterdir())
                fail[0]=True
                try:manage.challenge_check(config,server.server_port,wait_seconds=0)
                except RuntimeError as error:assert 'HTTP 404' in str(error) and 'voice route=absent' in str(error)
                else:raise AssertionError('Permanent routing failure was accepted')
                assert not list((root/'.well-known/acme-challenge').iterdir())
        finally:server.shutdown();server.server_close();thread.join()

def certificate_regressions():
    try:manage.run(sys.executable,'-c','import sys; print("Domain: voice.owned.test; Detail: challenge rejected"); print("CA failed",file=sys.stderr); sys.exit(1)')
    except RuntimeError as error:
        assert 'Detail: challenge rejected' in str(error) and 'CA failed' in str(error)
    else:raise AssertionError('Certificate diagnostics were hidden')
    with tempfile.TemporaryDirectory(prefix='syncplayer-cert-qa-') as temporary:
        root=Path(temporary);calls=[]
        with patch.multiple(manage,ETC=root,ACME=root/'public',load=lambda:dict(voice_domain='voice.owned.test',turn_domain='turn.owned.test'),images=lambda:dict(certbot=dict(image_id='sha256:'+'1'*64,runtime_id='sha256:'+'1'*64)),challenge_check=lambda config:None,pem=lambda:None,run=lambda *args,**kwargs:calls.append(args)):
            manage.certificate()
        assert len(calls)==2 and '--staging' in calls[0] and '--staging' not in calls[1]
        assert str(root/'letsencrypt-staging')+':/etc/letsencrypt' in calls[0]
        assert str(root/'letsencrypt')+':/etc/letsencrypt' in calls[1]
        assert all('/etc/letsencrypt/logs' in call for call in calls)
        assert all(str(root/'public')+':/acme' in call for call in calls)

def readiness_regressions():
    attempts=[];clock=[0]
    def sleep(seconds):clock[0]+=seconds
    def delayed():
        attempts.append(1)
        if len(attempts)<3:raise ConnectionRefusedError('listener starting')
        return {'ready':True}
    with patch.object(manage.time,'monotonic',lambda:clock[0]),patch.object(manage.time,'sleep',sleep):
        assert manage.wait_ready('Delayed router',delayed,timeout=2)=={'ready':True}
        assert len(attempts)==3
        def failed():raise ConnectionRefusedError('listener stopped')
        try:manage.wait_ready('Voice HTTPS',failed,timeout=1)
        except RuntimeError as error:assert 'Voice HTTPS' in str(error) and 'listener stopped' in str(error)
        else:raise AssertionError('Unavailable service was accepted')
    with tempfile.TemporaryDirectory(prefix='syncplayer-diagnostics-qa-') as temporary:
        secret='fixture-private-secret';token='eyJabc.def.signature'
        def run(*args,**kwargs):
            if args[1]=='inspect':return SimpleNamespace(returncode=0,stdout=json.dumps([dict(Config=dict(Labels={manage.LABEL:'1'}),State=dict(Status='exited',ExitCode=1,Error='fixture failure'))]))
            return SimpleNamespace(stdout='fixture log '+secret+' '+token,stderr='')
        with patch.multiple(manage,STATE=Path(temporary),SENSITIVE=[secret],run=run):manage.save_failure_diagnostics(RuntimeError('fixture'))
        log=(Path(temporary)/'last-install-error.log').read_text()
        assert 'exited' in log and 'fixture failure' in log and secret not in log and token not in log
        assert (Path(temporary)/'last-install-error.log').stat().st_mode&0o777==0o600

def scenario(failure=None,retry=False):
    with tempfile.TemporaryDirectory(prefix='syncplayer-installer-qa-') as temporary:
        root=Path(temporary);bundle=root/'bundle';bundle.mkdir();(bundle/'offline').mkdir()
        for name in ('manage.py','configuration.py','turn_check.py','image_identity.py'):(bundle/name).write_bytes((SOURCE/name).read_bytes())
        lock={}
        for name in ('livekit','turn','router','certbot'):
            data=(name+' fixture').encode();(bundle/'offline'/name).write_bytes(data)
            lock[name]=dict(archive=name,archive_digest='sha256:'+hashlib.sha256(data).hexdigest(),image_id='sha256:'+name,repository='qa/'+name,tag='test')
        (bundle/'images.lock.json').write_text(json.dumps(lock))
        for name,relative in dict(ETC='etc',STATE='state',HOME='opt',NGINX='nginx',SYSTEMD='systemd',BACKUPS='backups').items():setattr(manage,name,root/relative)
        manage.OWN=manage.NGINX/'conf.d/syncplayer-voice.conf';manage.REALIP=manage.NGINX/'conf.d/00-syncplayer-voice-realip.conf'
        manage.NGINX.mkdir();original=manage.NGINX/'site.conf';text='server { listen 443 ssl; server_name existing.test; }\n';original.write_text(text)
        calls=[]
        def run(*args,**kwargs):
            calls.append(args)
            if args[:2]==('nginx','-T'):output='# configuration file '+str(original)+':\ninclude /etc/nginx/conf.d/*.conf;\n'+original.read_text()
            elif args[:3]==('docker','image','inspect'):output='[{"Architecture":"amd64","Os":"linux"}]'
            elif args[:3]==('systemctl','show','syncplayer'):output='root\n'
            else:output=''
            if failure=='enable' and args[:2]==('systemctl','enable'):raise RuntimeError('Injected enable failure')
            return SimpleNamespace(stdout=output,stderr='',returncode=0)
        def certificate():
            if failure=='certificate':raise RuntimeError('Injected CA failure')
        def start():
            if failure=='start':raise RuntimeError('Injected container failure')
        manage.__file__=str(bundle/'manage.py');manage.run=run;manage.preflight=lambda config:None;manage.certificate=certificate;manage.start=start;manage.stop=lambda:None;manage.check=lambda:None
        manage.verify_loaded_image=lambda source,entry,item:'sha256:'+hashlib.sha256(entry['archive'].encode()).hexdigest()
        config=dict(voice_domain='voice.owned.test',turn_domain='turn.owned.test',public_ip='203.0.113.10',bind_ip='192.168.1.10')
        if failure:
            try:manage.install(config)
            except RuntimeError:pass
            else:raise AssertionError('Injected installation failure was ignored')
            assert original.read_text()==text
            assert not manage.OWN.exists() and not manage.REALIP.exists()
            assert not (manage.SYSTEMD/'syncplayer-voice.service').exists()
            assert not (manage.STATE/'installed.json').exists()
            assert (manage.ETC/'credentials.json').stat().st_mode&0o777==0o600
            if retry:
                credentials=(manage.ETC/'credentials.json').read_bytes();failure=None
                manage.install(config);assert (manage.ETC/'credentials.json').read_bytes()==credentials
        else:
            manage.install(config);before=(manage.ETC/'credentials.json').read_bytes();count=len(calls)
            manage.install(config);assert len(calls)==count and (manage.ETC/'credentials.json').read_bytes()==before
        if not failure:
            assert '127.0.0.1:8443' in original.read_text() and 'proxy_protocol' in original.read_text()
            assert (manage.STATE/'installed.json').exists()
            assert (manage.ETC/'voice-service.json').stat().st_mode&0o777==0o640
            migrated=original.read_text();original.write_text(migrated+'# a later administrator edit\n')
            try:manage.rollback()
            except RuntimeError:pass
            else:raise AssertionError('Rollback overwrote a later administrator edit')
            original.write_text(migrated);manage.rollback()
            assert original.read_text()==text and not manage.OWN.exists() and not manage.REALIP.exists()
            assert not (manage.STATE/'installed.json').exists()

def main():
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
        certificate_regressions()
        challenge_reload_regressions()
        readiness_regressions()
        scenario('certificate');scenario('start',retry=True);scenario('enable');scenario()
    print(json.dumps(dict(passed=True,ca_failure_rollback=True,container_failure_rollback=True,service_failure_rollback=True,retry_preserves_keys=True,repeat_install_idempotent=True,manual_rollback=True,protects_later_administrator_edits=True)))
if __name__=='__main__':main()
