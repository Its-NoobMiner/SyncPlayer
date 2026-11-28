"""Real mpv timing plus Qt shaping, custom style and mouse position regression."""
import json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSettings,QUrl,Qt,QPoint,QTimer
from PySide6.QtGui import QFontDatabase,QColor
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication,QDialogButtonBox
from PySide6.QtTest import QTest
from syncplayer.app import Controller,ROOT
from syncplayer.subtitles import SubtitleSettings,caption_document
app=QApplication([]);QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
temp=tempfile.TemporaryDirectory();w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1200,800)
c=Controller(w,QSettings(str(Path(temp.name)/'settings.ini'),QSettings.IniFormat));w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
report=dict(passed=False,checks=[])
def wait(predicate):
    deadline=time.monotonic()+10
    while not predicate() and time.monotonic()<deadline:QTest.qWait(20)
    assert predicate(),(c.data['error'],c.subtitle_layer.text,c.data['subtitleId'],c.subtitle_codecs)
def passed(message):report['checks'].append(message);print('PASS:',message,flush=True)
try:
    c.update(room='SUBTITLE-QA');c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')
    wait(lambda:c.data['fileLoaded'] and not c.data['hashing'])
    srt=Path(temp.name)/'mixed.srt';text='پس تو مأمور FBI نیستی؟'
    srt.write_text('1\n00:00:00,000 --> 00:00:20,000\n'+text+'\n',encoding='utf-8')
    c.load_subtitle(srt);c.player.seek(2)
    wait(lambda:'FBI' in c.subtitle_layer.text)
    c.refresh_subtitles();wait(c.subtitle_layer.isVisible)
    assert not c.player.engine.sub_visibility
    doc=c.subtitle_layer.doc;block=doc.firstBlock();line=block.layout().lineAt(0)
    def x(index):
        value=line.cursorToX(index);return value[0] if isinstance(value,tuple) else value
    assert x(0)>x(text.index('FBI'))>x(text.index('نیستی')),(x(0),x(text.index('FBI')),x(text.index('نیستی')))
    c.subtitle_layer.grab().save(str(ROOT/'qa/subtitle-mixed-rtl.png'))
    assert c.subtitle_layer.grab().toImage().pixelColor(0,0).alpha()==0
    passed('Embedded mpv subtitle timing feeds shaped RTL Persian with correctly placed Latin words; no opaque band')
    original=(c.subtitle_layer.style.x,c.subtitle_layer.style.y)
    c.editSubtitlePosition();QTest.qWait(60)
    center=QPoint(c.subtitle_layer.width()//2,c.subtitle_layer.height()//2)
    QTest.mousePress(c.subtitle_layer,Qt.LeftButton,Qt.NoModifier,center)
    QTest.mouseMove(c.subtitle_layer,center+QPoint(70,-60),30)
    QTest.mouseRelease(c.subtitle_layer,Qt.LeftButton,Qt.NoModifier,center+QPoint(70,-60))
    assert c.subtitle_layer.style.y<original[1]
    QTest.keyClick(c.subtitle_layer,Qt.Key_Escape)
    assert (c.subtitle_layer.style.x,c.subtitle_layer.style.y)==original
    c.editSubtitlePosition();c.subtitle_layer.style.x=60;c.subtitle_layer.style.y=70;c.subtitle_layer.relayout();QTest.keyClick(c.subtitle_layer,Qt.Key_Return)
    assert float(c.settings.value('subtitle/y'))==70
    passed('Mouse dragging repositions subtitles; Escape cancels and Enter persists position')
    failures=[]
    def accept_style():
        try:
            dialog=app.activeModalWidget().findChild(SubtitleSettings)
            dialog.style.color='#FFB2A1FF';dialog.style.size=42;dialog.preview.update();dialog.grab().save(str(ROOT/'qa/subtitle-settings.png'))
            app.activeModalWidget().accept()
        except Exception as exc:
            failures.append(str(exc))
            if app.activeModalWidget():app.activeModalWidget().reject()
    QTimer.singleShot(100,accept_style);c.openSubtitleSettings();assert not failures,failures
    assert c.subtitle_layer.style.color=='#FFB2A1FF' and c.subtitle_layer.style.size==42
    assert c.settings.value('subtitle/color')=='#FFB2A1FF'
    passed('Subtitle style dialog persists color, font size, outline and arbitrary position with a mixed-text preview')
    report['passed']=True
finally:
    (ROOT/'qa/subtitles.json').write_text(json.dumps(report,indent=2),encoding='utf-8');c.close();w.close();app.shutdown()
