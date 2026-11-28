"""Real QML input and native menus under changing room membership."""
import json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QObject,QPoint,QPointF,QSettings,QTimer,QUrl,Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMenu,QDialog,QInputDialog
from syncplayer.app import Controller,ROOT

app=QApplication([]); QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
w=QQuickView(); w.setResizeMode(QQuickView.SizeRootObjectToView); w.resize(980,760)
temp=tempfile.TemporaryDirectory(); c=Controller(w,QSettings(str(Path(temp.name)/'s.ini'),QSettings.IniFormat))
w.rootContext().setContextProperty('backend',c); w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml'))); w.show()
report=dict(passed=False,checks=[]); failures=[]
def wait(predicate):
    deadline=time.monotonic()+10
    while not predicate() and time.monotonic()<deadline: QTest.qWait(15)
    assert predicate(),'condition timed out'
def passed(label):
    report['checks'].append(label); print('PASS:',label,flush=True)
def point(item): return item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint()
def visual_find(item,name):
    if item.objectName()==name:return item
    for child in item.childItems():
        found=visual_find(child,name)
        if found is not None:return found
def members(n):
    return [dict(id='me',name='من',client='windows',owner=True,canControl=True,canSpeak=True,ready=True),
            dict(id='peer',name='دوست من',client='android',owner=False,canControl=True,canSpeak=True,ready=bool(n%2))]
try:
    c.update(room='REGRESSION',connected=True,features=True,memberId='me',isOwner=True,members=members(0))
    root=w.rootObject(); QTest.qWait(100)
    assert visual_find(root,'memberClient-me').property('text')=='Windows'
    assert visual_find(root,'memberClient-peer').property('text')=='Android'
    w.grabWindow().save(str(ROOT/'qa/client-labels-windows.png'))
    passed('Actual member cards show Windows and Android labels independently of display names')
    assert root.findChild(QObject,'noiseToggle') is None
    mic=root.findChild(QObject,'microphoneButton')
    for muted in (True,False):
        c.update(voiceMuted=muted);QTest.qWait(40)
        assert mic.property('slashed')==muted
    passed('Microphone icon has a mute slash; voice controls use the WebRTC engine')
    w.resize(980,760); root.setProperty('chatTab',True); QTest.qWait(80)
    field=root.findChild(QObject,'chatInput'); send=root.findChild(QObject,'sendChatButton')
    assert point(send).x()>point(field).x()
    sent=[]; c.net.send=lambda message:sent.append(message)
    field.setProperty('text','پیام آزمایشی'); QTest.qWait(30)
    QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(send))
    assert sent[-1]['text']=='پیام آزمایشی' and field.property('text')=='پیام آزمایشی'
    c.packet(dict(type='chat',id='server-message',clientId=sent[-1]['id'],member='me',name='QA',text='پیام آزمایشی'))
    QTest.qWait(30)
    assert field.property('text')=='' 
    passed('Send button is on the right and sends/clears the entered message')
    root.setProperty('chatTab',False); QTest.qWait(80)
    # Rebuild the delegate while its context menu is open. Blocking exec() in
    # the QML signal handler used to leave the destroyed delegate on the stack.
    for index in range(12):
        card=visual_find(root,'memberCard-peer'); assert card is not None
        QTest.mouseClick(w,Qt.RightButton,Qt.NoModifier,point(card))
        wait(lambda:isinstance(QApplication.activePopupWidget(),QMenu))
        menu=QApplication.activePopupWidget()
        c.update(members=members(index+1));QTest.qWait(40)
        assert menu.isVisible(),'Delegate replacement closed the member menu'
        menu.close();QTest.qWait(30)
    passed('Repeated actual member right-clicks survive membership delegate replacement')
    c.showMemberAudioMenu('peer','دوست من')
    menu=QApplication.activePopupWidget(); assert isinstance(menu,QMenu)
    def accept_gain():
        try:
            dialog=app.activeModalWidget(); assert isinstance(dialog,QInputDialog)
            dialog.setIntValue(75); dialog.accept()
        except Exception as exc:
            failures.append(repr(exc))
            if app.activeModalWidget():app.activeModalWidget().reject()
    QTimer.singleShot(30,lambda:c.update(members=members(32)))
    QTimer.singleShot(80,accept_gain)
    menu.actions()[0].trigger(); menu.close(); QTest.qWait(150)
    assert not failures and c.voice.peer_gains['peer']==75,failures
    def cancel_voice():
        try:
            dialog=app.activeModalWidget(); assert isinstance(dialog,QDialog)
            assert dialog.objectName()=='voiceSettingsDialog'
            dialog.reject()
        except Exception as exc:
            failures.append(repr(exc))
            if app.activeModalWidget():app.activeModalWidget().reject()
    card=visual_find(root,'memberCard-me')
    QTimer.singleShot(30,lambda:c.update(members=members(33)))
    QTimer.singleShot(100,cancel_voice)
    QTest.mouseClick(w,Qt.RightButton,Qt.NoModifier,point(card)); QTest.qWait(160)
    assert not failures and c.voice.input is None,failures
    passed('Peer volume dialog applies gain; self voice settings survive delegate updates without opening microphone')
    c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')
    wait(lambda:c.data['fileLoaded'] and not c.data['hashing'])
    c.clock.samples=[(0.,0.)]*8; c.update(playable=True,clockReady=True)
    for fullscreen in (False,True):
        if fullscreen:c.toggleFullscreen(); QTest.qWait(80)
        def over_controls():
            rectangle=w.contentItem().boundingRect().toRect() if fullscreen else c.video_rect
            return w.mapToGlobal(QPoint(rectangle.center().x(),rectangle.bottom()-20))
        for name in ('audioTracksButton','subtitleTracksButton'):
            c.cursor_position=over_controls
            c.refresh_controls()
            wait(lambda:c.full_controls.isVisible() and c.full_controls.opacity()==1.)
            QTest.qWait(550)  # A new deliberate tap after the per-control debounce.
            button=c.full_controls.rootObject().findChild(QObject,name)
            def inspect():
                try:
                    wait(lambda:isinstance(QApplication.activePopupWidget(),QMenu))
                    c.cursor_position=lambda:w.mapToGlobal(QPoint(w.width()//2,100))
                    c.refresh_controls(); assert c.data['fullscreenControls'] and c.full_controls.opacity()==1.
                    QApplication.activePopupWidget().close()
                except Exception as exc:
                    failures.append(repr(exc))
                    if QApplication.activePopupWidget():QApplication.activePopupWidget().close()
            QTimer.singleShot(60,inspect)
            QTest.mouseClick(c.full_controls,Qt.LeftButton,Qt.NoModifier,point(button))
            QTest.qWait(100); assert not failures,failures
        c.refresh_controls(); wait(lambda:not c.full_controls.isVisible())
    passed('Audio/subtitle menus keep controls visible in windowed/fullscreen; closing fades the controls out')
    report['passed']=True
finally:
    (ROOT/'qa/ui-regressions.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    c.close(); w.close(); app.shutdown()
