"""Actual mpv picture bounds, multiline cues and controls, at different aspect ratios."""
import json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPoint,QRect,QSettings,QUrl
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from syncplayer.app import Controller,ROOT

app=QApplication([]);QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
temp=tempfile.TemporaryDirectory();w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1200,850)
c=Controller(w,QSettings(str(Path(temp.name)/'settings.ini'),QSettings.IniFormat))
w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
report=dict(passed=False,checks=[])
def wait(predicate):
    deadline=time.monotonic()+12
    while not predicate() and time.monotonic()<deadline:QTest.qWait(20)
    assert predicate(),c.data['error']
def passed(text):report['checks'].append(text);print('PASS:',text,flush=True)
try:
    c.update(room='BOUNDS-QA');c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')
    wait(lambda:c.data['fileLoaded'] and not c.data['hashing'])
    cue='پس تو مأمور FBI نیستی؟\nاین خط آخر هم باید داخل خود تصویر بماند.'
    srt=Path(temp.name)/'bounds.srt';srt.write_text('1\n00:00:00,000 --> 00:00:35,000\n'+cue+'\n',encoding='utf-8')
    c.load_subtitle(srt);c.player.seek(2);wait(lambda:'FBI' in c.subtitle_layer.text)
    layer=c.subtitle_layer;layer.style.y=100;layer.style.size=70;anchor=(layer.style.x,layer.style.y)
    for fullscreen in (False,True):
        if fullscreen:c.toggleFullscreen();QTest.qWait(150)
        for aspect in (2.39,16/9,4/3,9/16):
            c.player.engine.video_aspect_override=aspect;QTest.qWait(150)
            for controls in (False,True,False):
                rect=QRect(0,0,w.width(),w.height()) if fullscreen else c.video_rect
                p=QPoint(rect.center().x(),rect.bottom()-15 if controls else rect.center().y())
                c.cursor_position=lambda p=p:w.mapToGlobal(p)
                original_top=layer.y()
                c.refresh_controls()
                if controls and fullscreen and aspect==4/3:
                    deadline=time.monotonic()+1
                    while c.full_controls.opacity()<.25 and time.monotonic()<deadline:QTest.qWait(3)
                    alpha=c.full_controls.opacity()
                    assert .25<=alpha<.85,alpha
                    middle_top=layer.y()
                wait(lambda:c.full_controls.opacity()==1. if controls else not c.full_controls.isVisible())
                if controls and fullscreen and aspect==4/3:
                    assert layer.y()<middle_top<original_top,(layer.y(),middle_top,original_top)
                    passed('Subtitle moves through intermediate positions during the playback controls fade')
                if not layer.isVisible():
                    wait(lambda:layer.isVisible())
                assert c.full_controls.isVisible()==controls
                assert abs(layer.video.width()/layer.video.height()-aspect)<.02,(aspect,layer.video)
                assert layer.isVisible() and layer.video.contains(layer.geometry()),(aspect,layer.video,layer.geometry())
                if controls:
                    bar=QRect(c.full_controls.mapToGlobal(QPoint(0,0)),c.full_controls.size())
                    assert not layer.geometry().intersects(bar),(layer.geometry(),bar)
                assert anchor==(layer.style.x,layer.style.y),'Temporary lift changed stored position'
        passed(('Fullscreen' if fullscreen else 'Windowed')+': 21:9, 16:9, 4:3 and portrait multiline cues stay inside picture and above entire controls')
    # An unusually long cue is bounded as one block, even at maximum size.
    layer.style.size=100;layer.setText((cue+'\n')*12);c.refresh_subtitles()
    assert layer.video.contains(layer.geometry()) and layer.safe.contains(layer.geometry())
    passed('Oversized multiline text fits/clips inside safe picture bounds without changing stored coordinates')
    if c.data['fullscreen']:c.toggleFullscreen();QTest.qWait(100)
    c.player.engine.video_aspect_override=16/9
    ass=Path(temp.name)/'native.ass'
    ass.write_text('[Script Info]\nScriptType: v4.00+\nPlayResX: 1280\nPlayResY: 720\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\nStyle: Default,Vazirmatn,48,&H00FF00FF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,2,20,20,16,1\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\nDialogue: 0,0:00:00.00,0:00:35.00,Default,,0,0,0,,Native ASS\\NSecond line\n',encoding='utf-8')
    layer.style.nativeAss=True;c.load_subtitle(ass);c.player.seek(2)
    wait(lambda:c.selected_subtitle_codec=='ass' or 'ass' in c.subtitle_codecs.values())
    overlap_cases=set()
    for height in (760,900):
        w.resize(1200,height);QTest.qWait(200)
        for controls in (False,True,False):
            rect=c.video_rect;p=QPoint(rect.center().x(),rect.bottom()-15 if controls else rect.center().y())
            c.cursor_position=lambda p=p:w.mapToGlobal(p);c.refresh_controls()
            wait(lambda:c.full_controls.opacity()==1. if controls else not c.full_controls.isVisible())
            assert c.player.engine.sub_visibility
            overlap=c.player.picture_rect(rect).intersects(c.full_controls.geometry())
            if controls:overlap_cases.add(overlap)
            if controls and overlap:
                assert c.player.engine.sub_pos<100
            else:
                assert c.player.engine.sub_pos==100
    assert overlap_cases=={False,True}
    assert not c.player.engine.sub_use_margins and not c.player.engine.sub_ass_force_margins
    passed('Native ASS preserves style, stays out of letterbox margins and lifts/restores with controls')
    report['passed']=True
finally:
    (ROOT/'qa/subtitle-bounds.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    c.close();w.close();app.shutdown()
