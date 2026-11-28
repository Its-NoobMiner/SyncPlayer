"""Real Qt views: focused commands, themed room controls and bilingual layout."""
import json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PySide6.QtWebEngineQuick import QtWebEngineQuick
QtWebEngineQuick.initialize()
from PySide6.QtCore import QObject,QPointF,QSettings,QTimer,QUrl,Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtQml import QQmlExpression,qmlContext
from PySide6.QtWidgets import QApplication,QMenu,QDialog,QComboBox,QCheckBox,QTabWidget
from PySide6.QtTest import QTest
from syncplayer.app import Controller
app=QApplication([])
QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
QFontDatabase.addApplicationFont(str(ROOT/'assets/Lalezar-Regular.ttf'))
QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn-RD-Regular.ttf'))
temp=tempfile.TemporaryDirectory();settings=QSettings(str(Path(temp.name)/'profile.ini'),QSettings.IniFormat)
settings.setValue('url','wss://127.0.0.1:1');settings.setValue('name','Abtin')
w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1080,850)
c=Controller(w,settings);w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
report=dict(passed=False,checks=[]);errors=[]
def check(label):report['checks'].append(label);print('PASS:',label,flush=True)
def point(item):return item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint()
def item(name):return w.rootObject().findChild(QObject,name)
try:
    assert w.status()!=QQuickView.Error,w.errors()
    root=w.rootObject()
    fixture=[dict(room='QA',creator='Abtin',count=1,capacity=4,full=False,ownerReserved=True)]
    c.update(publicRooms=fixture)
    for language in ('en','fa'):
        c.setLanguage(language);QTest.qWait(550)
        title=item('publicRoomsTitle')
        expression=QQmlExpression(qmlContext(title),title,'horizontalAlignment === '+('Text.AlignRight' if language=='fa' else 'Text.AlignLeft'))
        result=expression.evaluate();assert (result[0] if isinstance(result,tuple) else result),expression.error().toString()
        first=item('watchRoomCard');second=item('publicRoomCard')
        a=first.mapToItem(root,QPointF(0,0)).x();b=second.mapToItem(root,QPointF(0,0)).x()
        gap=(a-b-second.width()) if language=='fa' else (b-a-first.width())
        assert gap>=17,(language,gap)
        QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(item('createModeButton')));QTest.qWait(60)
        assert root.property('creatingRoom') and item('publicRoomSwitch').isVisible()
        panel=item('publicRoomSwitch').parentItem()
        assert 0.<panel.opacity()<1., panel.opacity()
        QTest.qWait(180)
        assert panel.opacity()==1.
        slider=item('capacitySlider')
        QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(slider));assert c.data['createCapacity']==5
        before=c.data['createPublic'];QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(item('publicRoomSwitch')))
        assert c.data['createPublic']!=before
        w.grabWindow().save(str(ROOT/f'qa/welcome-{language}-1.10.0.png'))
        QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(item('joinModeButton')));QTest.qWait(60)
        assert not root.property('creatingRoom') and not item('publicRoomSwitch').isVisible()
        w.grabWindow().save(str(ROOT/f'qa/join-{language}-1.10.0.png'))
    check('Both languages align directory cards and animate the create panel to full opacity; the panel hides in join mode')
    QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(item('lanModeButton')))
    QTest.qWait(60)
    assert root.property('localMode') and not item('publicRoomCard').isEnabled()
    assert 0.<item('publicRoomCard').opacity()<1.
    assert 0.<item('joinFields').opacity()<1.
    QTest.qWait(180)
    assert item('joinFields').opacity()==1.
    assert not item('publicRoomCard').isVisible()
    directory=item('publicRoomCard')
    samples=[]
    directory.opacityChanged.connect(lambda:samples.append(directory.opacity()))
    QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(item('internetModeButton')))
    QTest.qWait(240)
    assert not root.property('localMode') and directory.isVisible()
    assert any(0.<value<1. for value in samples),samples
    assert directory.opacity()==1.
    check('Virtual LAN and Internet mode refresh the join form and animate the returning room directory')
    c.setLanguage('en');QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(item('languageButton')))
    assert c.data['language']=='fa';c.setLanguage('en')
    check('Globe icon switches and persists language')
    for language in ('en','fa'):
        c.setLanguage(language);QTest.qWait(40)
        assert point(item('settingsButton')).x()>point(item('networkButton')).x()
    scroll=item('welcomeScroll');start=scroll.mapToScene(QPointF(25,25)).toPoint()
    QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,start)
    QTest.mouseMove(w,start+QPointF(0,100).toPoint(),100)
    assert abs(scroll.property('contentY'))<1
    QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,start+QPointF(0,100).toPoint())
    for child in root.findChildren(QObject):
        if child.inherits('QQuickFlickable'):
            expr=QQmlExpression(qmlContext(child),child,'boundsBehavior === Flickable.StopAtBounds')
            value=expr.evaluate();assert value[0] if isinstance(value,tuple) else value
    c.setLanguage('en')
    check('Settings stays rightmost in both languages; dragging panels cannot stretch or move them')
    before=c.data['proxyMode'];c.toggleProxyMode();assert c.data['proxyMode']!=before
    assert QApplication.activeModalWidget() is None and c.connection_notice.isVisible()
    notice=c.connection_notice
    QTest.qWait(260)
    assert notice.width()<=360 and notice.height()<140
    edge=w.mapToGlobal(QPointF(20,74).toPoint())
    assert abs(notice.x()-edge.x())<=1 and abs(notice.y()-edge.y())<=1
    assert notice.glass_enabled
    notice.grab().save(str(ROOT/'qa/connection-toast-1.10.0.png'))
    c.toggleProxyMode();assert c.data['proxyMode']==before
    check('Network icon toggles and persists connection mode with a nonmodal toast')
    def menu():
        try:
            popup=QApplication.activePopupWidget();assert isinstance(popup,QMenu)
            items=[a for a in popup.actions() if not a.isSeparator()]
            labels=[a.text() for a in items]
            assert len(labels)==7,labels
            assert all(a.menu() and not a.isEnabled() for a in items[3:5])
            assert all(a.isEnabled() for a in items[5:])
            assert all('...' not in label and '…' not in label for label in labels),labels
            assert all(popup.fontMetrics().horizontalAdvance(label)+70 < popup.width() for label in labels),(labels,popup.width())
            popup.grab().save(str(ROOT/'qa/media-menu-1.10.0.png'));popup.close()
        except Exception as exc:errors.append(repr(exc));QApplication.activePopupWidget().close()
    for language in ('en','fa'):
        c.setLanguage(language);QTimer.singleShot(100,menu);c.showContextMenu();assert not errors,errors
    c.setLanguage('en')
    check('Empty-player media menu offers sources and settings, with track selection disabled')
    c.update(room='QA',connected=True,features=True,canSpeak=True,voiceReady=True,voiceSupported=True)
    for muted in (True,False):
        c.update(voiceMuted=muted);QTest.qWait(30);assert item('microphoneButton').property('slashed')==muted
    assert not any(child.property('symbol') in ('menu','stop') for child in root.findChildren(QObject))
    movie_volume=c.data['volume'];mic_muted=c.data['voiceMuted']
    for deafened in (True,False):
        c.toggleDeafen();QTest.qWait(30)
        assert c.voice.deafened==deafened and item('deafenButton').property('slashed')==deafened
        assert c.data['volume']==movie_volume and c.data['voiceMuted']==mic_muted
    assert item('noiseToggle') is None and item('audioSettingsButton') is None
    assert root.property('sidebar') and not any(child.property('text')=='Room panel' for child in root.findChildren(QObject))
    def voice():
        try:
            dialog=QApplication.activeModalWidget();tabs=dialog.findChild(QTabWidget,'settingsTabs');assert tabs.count()==3
            for index in range(3):
                tabs.setCurrentIndex(index);QTest.qWait(50);dialog.grab().save(str(ROOT/f'qa/settings-tab-{index}-1.10.0.png'))
            assert not any('noise' in box.text().lower() or 'gate' in box.text().lower() for box in dialog.findChildren(QCheckBox));dialog.reject()
        except Exception as exc:errors.append(repr(exc));QApplication.activeModalWidget().reject()
    QTimer.singleShot(100,voice);c.openSettings();assert not errors,errors
    check('Microphone icon shows mute state; audio settings use WebRTC device selection without custom noise or gate processing')
    report['passed']=True
finally:
    c.close();w.close();app.shutdown()
    (ROOT/'qa/clean-ui-1.10.0.json').write_text(json.dumps(report,indent=2))
