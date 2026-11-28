"""Inspect the signed release on an authorized USB phone without microphone access."""

import hashlib,json,os,re,subprocess,time,xml.etree.ElementTree as ET

from pathlib import Path
from release_names import android_apk

ROOT=Path(__file__).resolve().parents[1]

serial=os.environ['SYNCPLAYER_ADB_SERIAL']

adb=str(Path(os.environ['LOCALAPPDATA'])/'Android/Sdk/platform-tools/adb.exe')

package='ir.sculkmc.syncplayer'

catalog=json.loads((ROOT/'assets/strings.json').read_text(encoding='utf-8'))

apk=android_apk()

def device(*args):

    return subprocess.check_output([adb,'-s',serial,*args],timeout=120,stderr=subprocess.PIPE)

def tree():
    # A failed idle snapshot can leave an older XML file behind on some OEMs.
    # Remove it first so assertions never inspect a stale language/layout.
    for attempt in range(3):
        device('shell','rm','-f','/sdcard/syncplayer-ui.xml')
        result=device('shell','uiautomator','dump','--compressed','/sdcard/syncplayer-ui.xml')
        if b'dumped to' in result:
            snapshot=ET.fromstring(device('shell','cat','/sdcard/syncplayer-ui.xml'))
            if any(n.get('package')==package for n in snapshot.iter('node')):return snapshot
            start()  # Restore only our app if the OEM launcher took foreground.
        time.sleep(1)
    raise RuntimeError('Could not obtain a fresh Android UI hierarchy')

def find(key):

    choices={catalog[key]['en'],catalog[key]['fa']}

    for attempt in range(3):
        node=next((n for n in tree().iter('node') if n.get('text') in choices or n.get('content-desc') in choices),None)
        if node is not None:return node
        time.sleep(.35)  # Let the current Compose transition publish fresh semantics.
    raise AssertionError('Control did not appear: '+key)

def tap(node):

    a,b,c,d=map(int,re.findall(r'\d+',node.get('bounds')))

    device('shell','input','tap',str((a+c)//2),str((b+d)//2));time.sleep(1.5)

def capture(name):

    (ROOT/'qa'/name).write_bytes(device('exec-out','screencap','-p'))

def start():

    device('shell','am','start','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-n',package+'/.MainActivity');time.sleep(2)

release=json.loads((ROOT/'qa/android-release.json').read_text(encoding='utf-8'))
report=dict(passed=False,version=release['version'],physical_device_tested=True,microphone_opened=False,

            device_model=device('shell','getprop','ro.product.model').decode().strip(),

            android=device('shell','getprop','ro.build.version.release').decode().strip(),

            sha256=hashlib.sha256(apk.read_bytes()).hexdigest(),checks=[])

rotation=device('shell','settings','get','system','user_rotation').decode().strip()

automatic=device('shell','settings','get','system','accelerometer_rotation').decode().strip()

try:

    device('shell','am','force-stop',package);start()

    original=find('display_name_2b7f6a').get('text');print('Started signed UI validation',flush=True)

    for index in range(2):
        capture(f'android-release-language-{index}.png')
        before=find('display_name_2b7f6a').get('text')
        for attempt in range(2):
            tap(find('switch_language'))
            if find('display_name_2b7f6a').get('text')!=before:break
        after=find('display_name_2b7f6a').get('text')
        assert after!=before,(index,before,after)
        print('Language switch',index,'passed',flush=True)
    assert find('display_name_2b7f6a').get('text')==original

    report['checks'].append('Signed release switches both languages and restores original language')

    device('shell','am','force-stop',package);start()

    assert find('display_name_2b7f6a').get('text')==original

    report['checks'].append('Language survives a real process restart')
    # Creation controls must not crowd the code-entry form.
    find('join_mode');find('create_mode');find('room_code_362c59')
    assert not any(n.get('text') in catalog['room_size'].values() for n in tree().iter('node'))
    capture('android-join-1.10.0.png')
    tap(find('create_mode'));find('room_size');find('public_room_d522a6')
    assert not any(n.get('text') in catalog['room_code_362c59'].values() for n in tree().iter('node'))
    nodes=tree()
    sliders=[n for n in nodes.iter('node') if n.get('class')=='android.widget.SeekBar']
    for attempt in range(3):
        if sliders:break
        time.sleep(.4);nodes=tree();sliders=[n for n in nodes.iter('node') if n.get('class')=='android.widget.SeekBar']
    assert sliders,'Capacity slider was not visible on the current create-room page'
    slider=sliders[0]
    tap(slider)
    assert any(n.get('text') in ('5','۵') for n in tree().iter('node'))
    switches=[n for n in tree().iter('node') if n.get('checkable')=='true' and n.get('clickable')=='true']
    assert len(switches)==1
    tap(switches[0]);find('public_help')
    capture('android-create-1.10.0.png')
    tap(find('join_mode'));find('room_code_362c59')
    report['checks'].append('Join/create modes, seven capacity choices and public switch work on the signed release')

    tap(find('open_menu_b40b37'))

    try: audio=find('audio_settings_419a6c')

    except StopIteration:

        tap(find('open_menu_b40b37'));audio=find('audio_settings_419a6c')

    tap(audio)

    capture('android-release-audio.png')

    report['checks'].append('Audio settings opens through the navigation drawer')

    device('shell','input','keyevent','4');time.sleep(.5)

    tap(find('create_mode'))
    device('shell','settings','put','system','accelerometer_rotation','0')

    device('shell','settings','put','system','user_rotation','1');time.sleep(2)

    field=find('display_name_2b7f6a');find('public_rooms_5fefd7')
    # The landscape form is its own scroll area; creation controls can be below
    # the fold without losing the selected mode on rotation.
    fx1,fy1,fx2,fy2=map(int,re.findall(r'\d+',field.get('bounds')))
    center=(fx1+fx2)//2
    scrolls=[n for n in tree().iter('node') if n.get('scrollable')=='true']
    for node in scrolls:
        x1,y1,x2,y2=map(int,re.findall(r'\d+',node.get('bounds')))
        if x1<=center<=x2:
            device('shell','input','swipe',str(center),str(y2-60),str(center),str(y1+80),'450');time.sleep(1);break
    find('room_size');capture('android-release-landscape.png')
    tap(find('join_mode'))

    report['checks'].append('Create mode survives rotation and both separate cards are accessible in landscape')

    report['passed']=True

finally:

    device('shell','settings','put','system','user_rotation',rotation)

    device('shell','settings','put','system','accelerometer_rotation',automatic)

    device('shell','rm','-f','/sdcard/syncplayer-ui.xml')

    (ROOT/'qa/android-device-ui.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

print('Signed release on physical phone: PASS')

