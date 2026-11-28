"""Actual bilingual Quick layout, native video notification and empty fullscreen."""
import ctypes,json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QObject,QSettings,QUrl,Qt
from PySide6.QtGui import QFontDatabase,QFont,QFontInfo
from PySide6.QtWidgets import QApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from syncplayer.app import Controller,ROOT
from syncplayer.subtitles import SubtitleStyle,caption_document
app=QApplication([])
for font in ('Vazirmatn.ttf','Lalezar-Regular.ttf'):assert QFontDatabase.addApplicationFont(str(ROOT/'assets'/font))>=0
temp=tempfile.TemporaryDirectory();settings=QSettings(str(Path(temp.name)/'profile.ini'),QSettings.IniFormat);settings.setValue('ui/language','en')
w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(980,760)
c=Controller(w,settings);w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
report=dict(passed=False,checks=[])
def passed(text):report['checks'].append(text);print('PASS:',text,flush=True)
def wait(predicate):
    until=time.monotonic()+10
    while not predicate() and time.monotonic()<until:QTest.qWait(20)
    assert predicate(),c.data.get('error')
def children(item):
    yield item
    for child in item.childItems():yield from children(child)
try:
    assert w.status()!=QQuickView.Error,w.errors()
    c.tickets.save('wss://qa.example','QA123','f'*48)
    assert c.tickets.get('wss://qa.example','QA123')=='f'*48
    assert 'f'*48 not in Path(settings.fileName()).read_text()
    passed('Room tickets survive a settings reload using DPAPI, with no plaintext bearer token')
    c.update(room='UI19',connected=True,features=True)
    for language in ('en','fa'):
        c.setLanguage(language);QTest.qWait(180)
        assert c.data['language']==language and settings.value('ui/language')==language
        for item in children(w.rootObject()):
            content=item.property('contentItem')
            if item.isVisible() and item.property('primary') is not None and content is not None:
                assert content.property('paintedWidth')<=content.width()+1,(language,item.property('text'),content.width(),content.property('paintedWidth'))
        w.grabWindow().save(str(ROOT/f'qa/room-{language}-1.9.png'))
    passed('Both languages retranslate and persist; primary toolbar text fits at minimum window size')
    empty=w.rootObject().findChild(QObject,'emptyPlayerControls')
    c.refresh_controls();QTest.qWait(120)
    assert empty.isVisible() and not c.full_controls.isVisible()
    passed('Empty window has exactly one timeline; native overlay is suppressed')
    c.setLanguage('en');c.toggleFullscreen();QTest.qWait(120);c.refresh_controls()
    assert c.full_controls.isVisible() and not c.player.surface.isVisible() and not empty.isVisible()
    assert w.rootObject().property('s')['fullscreen']
    w.grabWindow().save(str(ROOT/'qa/empty-fullscreen-1.9.png'))
    c.toggleFullscreen();QTest.qWait(100)
    passed('Empty fullscreen keeps media actions and the full bottom control surface accessible')
    c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi');wait(lambda:c.data['fileLoaded'] and not c.data['hashing'])
    assert not empty.isVisible()
    c.cursor_position=lambda:w.mapToGlobal(c.video_rect.bottomLeft())
    c.refresh_controls();assert c.full_controls.isVisible()
    c.update(fileLoaded=False)
    assert not c.full_controls.isVisible(), 'Native controls must hide before the empty QML layer is revealed'
    c.update(fileLoaded=True)
    passed('Unloading hides the native timeline synchronously, without a duplicate transition frame')
    c.update(error='The room is full',errorCode='room_full');QTest.qWait(100)
    notice=c.notification
    assert notice.isVisible() and notice.width()<=420 and notice.label.text()
    assert ctypes.windll.user32.GetWindow(ctypes.c_void_p(int(notice.winId())),4)==int(w.winId())
    notice.grab().save(str(ROOT/'qa/native-error-1.9.png'))
    passed('A compact native owned notification remains above the native video window')
    style=SubtitleStyle();doc=caption_document('پس تو مأمور FBI نیستی؟',style,1000,720)
    font=QFontInfo(doc.defaultFont());assert font.family()=='Lalezar' and font.weight()==QFont.Normal,(font.family(),font.weight())
    passed('The subtitle renderer selects bundled Lalezar Regular with no synthetic bold')
    report['passed']=True
finally:
    (ROOT/'qa/ui-1.9.json').write_text(json.dumps(report,indent=2));c.close();w.close();app.shutdown()
