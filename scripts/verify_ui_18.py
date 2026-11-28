"""Real bidi glyph positions, per-content choices, profile and wheel regression."""
import hashlib,json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSettings,QPoint,QPointF,QUrl,Qt
from PySide6.QtGui import QFontDatabase,QWheelEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from syncplayer.app import Controller,ROOT
from syncplayer.subtitles import SubtitleStyle,SubtitleSettings,caption_document
app=QApplication([])
assert QFontDatabase.addApplicationFont(str(ROOT/'assets/Lalezar-Regular.ttf'))>=0
temp=tempfile.TemporaryDirectory();settings=QSettings(str(Path(temp.name)/'s.ini'),QSettings.IniFormat)
w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1200,820)
c=Controller(w,settings);w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
report=dict(passed=False,checks=[])
def passed(message):report['checks'].append(message);print('PASS:',message,flush=True)
def wait(predicate):
    deadline=time.monotonic()+10
    while not predicate() and time.monotonic()<deadline:QTest.qWait(20)
    assert predicate(),c.data['error']
try:
    style=SubtitleStyle.read(settings)
    assert style.font=='Lalezar' and style.color=='#FFFFFFFF' and not style.nativeAss
    for mode,text in [('standard','پس تو مأمور FBI نیستی؟'),('legacy','نیستی؟ FBI پس تو مأمور')]:
        doc=caption_document(text,SubtitleStyle(textOrder=mode),1100,720);line=doc.firstBlock().layout().lineAt(0)
        def x(word):return line.cursorToX(text.index(word))[0]
        assert x('پس')>x('FBI')>x('نیستی'),(mode,x('پس'),x('FBI'),x('نیستی'))
    passed('Original legacy cue and logical Unicode cue both place Persian/Latin runs in the intended order without word reversal')
    preserved='\u200fسلام FBI\u200e';assert caption_document(preserved,style,1000,720).toPlainText()==preserved
    passed('Meaningful Unicode bidi marks are preserved')
    c.saveName('QA draft');assert QSettings(settings.fileName(),QSettings.IniFormat).value('name')=='QA draft'
    passed('Draft display name persists without joining a room')
    c.update(room='UI-18');c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi');wait(lambda:c.data['fileLoaded'] and not c.data['hashing'])
    path=Path(temp.name)/'legacy.srt';raw='1\n00:00:00,000 --> 00:00:35,000\nنیستی؟ FBI پس تو مأمور\n';path.write_text(raw,encoding='utf-8')
    c.load_subtitle(path);c.player.seek(2);wait(lambda:c.subtitle_layer.style.textOrder=='legacy')
    key=c.subtitle_key();assert key and str(path) not in key
    renamed=path.with_name('different-name.srt');renamed.write_bytes(path.read_bytes());c.load_subtitle(renamed);c.player.seek(3)
    wait(lambda:c.subtitle_key()==key and c.subtitle_layer.style.textOrder=='legacy')
    passed('Loaded subtitle bytes select legacy text order without a playback prompt')
    c.setVolume(50);QTest.qWait(100)
    volume=w.rootObject().findChild(type(c),'volumeSlider') if False else None
    def find(item,name):
        if item.objectName()==name:return item
        for child in item.childItems():
            result=find(child,name)
            if result is not None:return result
    c.cursor_position=lambda:w.mapToGlobal(c.video_rect.bottomLeft()+QPoint(30,-20))
    c.refresh_controls();wait(lambda:c.full_controls.opacity()==1.)
    view=c.full_controls;volume=find(view.rootObject(),'volumeSlider');assert volume is not None
    point=volume.mapToScene(QPointF(volume.width()/2,volume.height()/2));global_point=view.mapToGlobal(point.toPoint())
    for delta in (60,60,120,-120):
        event=QWheelEvent(point,QPointF(global_point),QPoint(),QPoint(0,delta),Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
        app.sendEvent(view,event);QTest.qWait(30)
    assert c.data['volume']==55,c.data['volume']
    passed('Real wheel events accumulate high-resolution deltas, change volume by 5 points per notch and do not double-fire')
    dialog=SubtitleSettings(style);dialog.show();QTest.qWait(80);dialog.grab().save(str(ROOT/'qa/subtitle-settings-1.8.png'));dialog.close()
    w.grabWindow().save(str(ROOT/'qa/ui-1.8.png'))
    report['passed']=True
finally:
    (ROOT/'qa/ui-1.8.json').write_text(json.dumps(report,indent=2));c.close();w.close();app.shutdown()
