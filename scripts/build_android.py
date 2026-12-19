"""Build a signed APK with evidence-based device validation with persistent, external signing material."""
import hashlib,json,os,shutil,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(*args,env=None):subprocess.run(args,cwd=ROOT,env=env,check=True)
certificate='00cd4d26239605d3b5845453c4d7b964a45dc2e7e772f940fbe8222cec061f9d'
private=Path.home()/'.syncplayer'
key=private/'android-release.jks';credentials=private/'android-signing.json'
if not key.is_file() or not credentials.is_file():
    sys.exit('Restore android-release.jks and android-signing.json in ~/.syncplayer before building a release.')
password=json.loads(credentials.read_text())['password']
env={**os.environ,'SYNCPLAYER_ANDROID_KEYSTORE':str(key),'SYNCPLAYER_ANDROID_STORE_PASSWORD':password}
cert=subprocess.check_output([str(ROOT/'.tools/jdk-17/bin/keytool.exe'),'-exportcert','-keystore',str(key),
    '-alias','syncplayer','-storepass:env','SYNCPLAYER_ANDROID_STORE_PASSWORD'],env=env)
if hashlib.sha256(cert).hexdigest()!=certificate:
    sys.exit('Signing certificate differs from SyncPlayer Android 1.11.2.')
run(sys.executable,str(ROOT/'scripts/android_gradle.py'),':app:testDebugUnitTest')
run(sys.executable,str(ROOT/'scripts/android_gradle.py'),':app:assembleRelease',':app:testReleaseUnitTest',':app:lintRelease',env=env)
output_dir=ROOT/'android/app/build/outputs/apk/release'
element,=json.loads((output_dir/'output-metadata.json').read_text(encoding='utf-8'))['elements']
apk=output_dir/element['outputFile']
with zipfile.ZipFile(apk) as archive:
    abis=sorted({name.split('/')[1] for name in archive.namelist() if name.startswith('lib/') and name.endswith('.so')})
sdk=Path(env.get('ANDROID_HOME',str(Path(env['LOCALAPPDATA'])/'Android/Sdk')))
env['JAVA_HOME']=str(ROOT/'.tools/jdk-17')
verification=subprocess.run([str(sdk/'build-tools/35.0.0/apksigner.bat'),'verify','--verbose','--print-certs',str(apk)],capture_output=True,text=True,env=env,check=True)
if 'Signer #1 certificate SHA-256 digest: '+certificate not in verification.stdout.splitlines():
    sys.exit('Unexpected APK signer. Release stopped.')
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
