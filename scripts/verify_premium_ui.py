"""Exercise real track menus and voice settings without opening a microphone."""
import json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSettings,QUrl,QTimer
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QMenu,QDialogButtonBox
from PySide6.QtGui import QFontDatabase
from syncplayer.app import Controller,ROOT

app=QApplication([]); QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
w=QQuickView(); w.setResizeMode(QQuickView.SizeRootObjectToView); w.resize(1200,800)
temp=tempfile.TemporaryDirectory(); c=Controller(w,QSettings(str(Path(temp.name)/'s.ini'),QSettings.IniFormat))
w.rootContext().setContextProperty('backend',c); w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml'))); w.show()
report=dict(passed=False,checks=[])
def wait(predicate):
    deadline=time.monotonic()+10
    while not predicate() and time.monotonic()<deadline: QTest.qWait(25)
    assert predicate(),c.data['error']
def passed(label): report['checks'].append(label); print('PASS:',label,flush=True)
try:
    c.update(room='UI-ACCEPTANCE'); c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')
    wait(lambda:c.data['fileLoaded'] and not c.data['hashing'] and len(c.data['tracks'])==2)
    failures=[]
    def inspect_audio():
        try:
            menu=QApplication.activePopupWidget(); assert isinstance(menu,QMenu)
            actions=menu.actions(); assert any(action.isChecked() for action in actions)
            assert any('Hz' in action.text() for action in actions)
            menu.grab().save(str(ROOT/'qa/premium-audio-menu.png'))
            chosen=next(action for action in actions if c.data['tracks'][1]['title'] in action.text())
            chosen.trigger(); menu.close()
        except Exception as exc: failures.append(str(exc)); QApplication.activePopupWidget().close()
    QTimer.singleShot(100,inspect_audio); c.showAudioTracks()
    assert not failures,failures
    wait(lambda:c.data['audioId']==c.data['tracks'][1]['id'])
    assert str(c.player.engine.aid)==c.data['audioId']
    passed('Separate audio dropdown: native checked selection, codec details and actual mpv track switch')
    c.load_subtitle(ROOT/'qa/ویدئوی آزمایشی.srt')
    wait(lambda:len(c.data['subtitleTracks'])>=2)
    def inspect_subtitles():
        try:
            menu=QApplication.activePopupWidget(); assert isinstance(menu,QMenu)
            actions=menu.actions(); assert any(action.isChecked() for action in actions)
            menu.grab().save(str(ROOT/'qa/premium-subtitle-menu.png'))
            next(action for action in actions if action.text()=='Subtitles off').trigger(); menu.close()
        except Exception as exc: failures.append(str(exc)); QApplication.activePopupWidget().close()
    QTimer.singleShot(100,inspect_subtitles); c.showSubtitleTracks()
    assert not failures,failures
    wait(lambda:c.data['subtitleId']=='no')
    passed('Separate subtitle dropdown: external subtitle, active checkmark and subtitle off')
    initial={key:c.data[key] for key in ('voiceGate','voiceMicGain','voiceOutputGain','noiseSuppression')}
    def inspect_voice():
        try:
            dialog=next(widget for widget in app.topLevelWidgets() if widget.objectName()=='voiceSettingsDialog')
            assert isinstance(dialog,QDialog)
            assert dialog.layoutDirection().name=='LeftToRight'
            assert dialog.findChild(QDialogButtonBox,"settingsButtons").button(QDialogButtonBox.Ok).text()=='Save changes'
            dialog.grab().save(str(ROOT/'qa/premium-voice-settings.png'))
            dialog.reject()
        except Exception as exc: failures.append(str(exc)); app.activeModalWidget().reject()
    QTimer.singleShot(200,inspect_voice); c.openVoiceSettings()
    assert not failures,failures
    assert all(c.data[key]==value for key,value in initial.items()) and c.voice.input is None
    passed('Premium LTR voice settings: native caption, English buttons, cancellation preserves audio state')
    report['passed']=True
finally:
    (ROOT/'qa/premium-ui.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    c.close(); w.close(); app.shutdown()
