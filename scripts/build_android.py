"""Build a signed APK with evidence-based device validation with persistent, external signing material."""
import hashlib,json,os,secrets,shutil,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(*args,env=None):subprocess.run(args,cwd=ROOT,env=env,check=True)
run(sys.executable,str(ROOT/'scripts/android_gradle.py'),':app:testDebugUnitTest')
private=Path.home()/'.syncplayer';private.mkdir(exist_ok=True)
key=private/'android-release.jks';credentials=private/'android-signing.json'
if not key.exists() and not credentials.exists():
    credentials.write_text(json.dumps({'password':secrets.token_urlsafe(36)}),encoding='utf-8')
    if os.name=='nt':
        account=os.environ.get('USERDOMAIN','')+'\\'+os.environ['USERNAME']
        run('icacls',str(credentials),'/inheritance:r','/grant:r',account+':F')
assert credentials.exists(),'Restore the original external Android signing credentials'
password=json.loads(credentials.read_text())['password']
env={**os.environ,'SYNCPLAYER_ANDROID_KEYSTORE':str(key),'SYNCPLAYER_ANDROID_STORE_PASSWORD':password}
if not key.exists():
    run(str(ROOT/'.tools/jdk-17/bin/keytool.exe'),'-genkeypair','-keystore',str(key),'-storetype','JKS','-alias','syncplayer','-storepass:env','SYNCPLAYER_ANDROID_STORE_PASSWORD','-keypass:env','SYNCPLAYER_ANDROID_STORE_PASSWORD','-keyalg','RSA','-keysize','3072','-validity','10000','-dname','CN=Sync Player, O=Sync Player, C=IR',env=env)
    if os.name=='nt':run('icacls',str(key),'/inheritance:r','/grant:r',os.environ.get('USERDOMAIN','')+'\\'+os.environ['USERNAME']+':F')
run(sys.executable,str(ROOT/'scripts/android_gradle.py'),':app:assembleRelease',':app:testReleaseUnitTest',':app:lintRelease',env=env)
output_dir=ROOT/'android/app/build/outputs/apk/release'
element,=json.loads((output_dir/'output-metadata.json').read_text(encoding='utf-8'))['elements']
apk=output_dir/element['outputFile']
with zipfile.ZipFile(apk) as archive:
    abis=sorted({name.split('/')[1] for name in archive.namelist() if name.startswith('lib/') and name.endswith('.so')})
sdk=Path(env.get('ANDROID_HOME',str(Path(env['LOCALAPPDATA'])/'Android/Sdk')))
env['JAVA_HOME']=str(ROOT/'.tools/jdk-17')
verification=subprocess.run([str(sdk/'build-tools/35.0.0/apksigner.bat'),'verify','--verbose','--print-certs',str(apk)],capture_output=True,text=True,env=env,check=True)
assert 'Verified using v2 scheme (APK Signature Scheme v2): true' in verification.stdout
run(str(sdk/'build-tools/35.0.0/zipalign.exe'),'-c','-P','16','4',str(apk))
interop_path=ROOT/'qa/android-interop.json'
interop=json.loads(interop_path.read_text()) if interop_path.exists() else {}
version_code=element['versionCode']
interop_current=interop.get('passed') and interop.get('versionCode')==version_code
target=ROOT/'dist'/apk.name;target.parent.mkdir(exist_ok=True);shutil.copyfile(apk,target)
physical=bool(interop_current and interop.get('physical_device_tested'))
report=dict(passed=True,artifact=apk.name,version=element['versionName'],versionCode=version_code,experimental=not physical,physical_device_tested=physical,
            device_model=interop.get('device_model'),live_microphone_tested=False,youtube_live_tested=False,
            sha256=hashlib.sha256(target.read_bytes()).hexdigest(),bytes=target.stat().st_size,
            abis=abis,min_android=8,emulator_interop=bool(interop_current and not physical),
            signature=verification.stdout.strip().splitlines(),zip_alignment_16k=True)
ui_path=ROOT/'qa/android-device-ui.json'
ui=json.loads(ui_path.read_text()) if ui_path.exists() else {}
report['signed_device_ui_tested']=bool(ui.get('passed') and ui.get('version')==report['version'] and ui.get('sha256')==report['sha256'])
(ROOT/'qa/android-release.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('Verified signed APK; physical interop:',physical,target)
