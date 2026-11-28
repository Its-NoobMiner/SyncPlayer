"""Verified Gradle bootstrap. Android signing material stays outside source."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,urllib.request,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
version='8.13'; checksum='20f1b1176237254a6fc204d8434196fa11a4cfb387567519c61556e8710aed78'
tools=root/'.tools'; gradle=tools/f'gradle-{version}/bin/gradle.bat'
if not gradle.exists():
    tools.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='syncplayer-gradle-') as temp:
        archive=Path(temp)/'gradle.zip'
        with urllib.request.urlopen(f'https://services.gradle.org/distributions/gradle-{version}-bin.zip',timeout=60) as response,archive.open('wb') as output:shutil.copyfileobj(response,output,1024*1024)
        with archive.open('rb') as data:assert hashlib.file_digest(data,'sha256').hexdigest()==checksum,'Gradle checksum mismatch'
        with zipfile.ZipFile(archive) as zipped:zipped.extractall(tools)
sdk=Path(os.environ.get('ANDROID_HOME',str(Path(os.environ['LOCALAPPDATA'])/'Android/Sdk')))
(root/'android/local.properties').write_text('sdk.dir='+sdk.as_posix().replace(':','\\:')+'\n',newline='\n')
env={**os.environ,'ANDROID_HOME':str(sdk)}
jdk=tools/'jdk-17'
if not (jdk/'bin/java.exe').exists():
    url='https://api.github.com/repos/adoptium/temurin17-binaries/releases?per_page=10'
    releases=json.load(urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'SyncPlayer-Build'}),timeout=30))
    release=next(r for r in releases if not r['prerelease'] and any(a['name'].startswith('OpenJDK17U-jdk_x64_windows_hotspot_') and a['name'].endswith('.zip') for a in r['assets']))
    asset=next(a for a in release['assets'] if a['name'].startswith('OpenJDK17U-jdk_x64_windows_hotspot_') and a['name'].endswith('.zip'))
    checksum_asset=next(a for a in release['assets'] if a['name']==asset['name']+'.sha256.txt')
    checksum17=urllib.request.urlopen(checksum_asset['browser_download_url'],timeout=30).read().decode().split()[0]
    package=dict(link=asset['browser_download_url'],checksum=checksum17)
    with tempfile.TemporaryDirectory(prefix='syncplayer-jdk-') as temp:
        temp=Path(temp);archive=temp/'jdk.zip'
        with urllib.request.urlopen(package['link'],timeout=60) as response,archive.open('wb') as output:shutil.copyfileobj(response,output,1024*1024)
        with archive.open('rb') as content:assert hashlib.file_digest(content,'sha256').hexdigest()==package['checksum']
        with zipfile.ZipFile(archive) as zipped:zipped.extractall(temp/'jdk')
        shutil.move(str(next((temp/'jdk').iterdir())),str(jdk))
env['JAVA_HOME']=str(jdk)
java_tmp=(Path(tempfile.gettempdir())/'syncplayer-jvm-sockets').resolve();java_tmp.mkdir(exist_ok=True)
env['JAVA_OPTS']=env.get('JAVA_OPTS','')+f' -Djava.net.preferIPv4Stack=true -Djdk.net.unixdomain.tmpdir={java_tmp}'
env['JAVA_TOOL_OPTIONS']=env.get('JAVA_TOOL_OPTIONS','')+f' -Djdk.net.unixdomain.tmpdir={java_tmp.as_posix()} -Djava.net.preferIPv4Stack=true'
jvm=f'-Xmx3g -Dfile.encoding=UTF-8 -Djava.net.preferIPv4Stack=true -Djdk.net.unixdomain.tmpdir={java_tmp}'
command=[str(gradle),'--console=plain','-Dorg.gradle.jvmargs='+jvm,*sys.argv[1:]]
raise SystemExit(subprocess.call(command,cwd=root/'android',env=env))
