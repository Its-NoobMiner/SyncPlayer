"""Bilingual glass overlays, bounded stacking and request cancellation."""
import json,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QSettings,QUrl,Qt,QObject,QPointF
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtTest import QTest
from syncplayer.app import Controller
from syncplayer.i18n import tr,translate
app=QApplication([]);QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
temp=tempfile.TemporaryDirectory();w=QQuickView();w.resize(1100,820);w.setResizeMode(QQuickView.SizeRootObjectToView)
c=Controller(w,QSettings(str(Path(temp.name)/'qa.ini'),QSettings.IniFormat));w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
report=dict(passed=False,checks=[])
try:
    QTest.qWait(150)
    form=w.rootObject().findChild(QObject,'watchRoomCard')
    baseline=form.mapToScene(QPointF(0,0)).y()
    for language in ('fa','en'):
        c.setLanguage(language)
        c.admission.present(tr('join_request_message','Arman'),[(translate('Accept'),lambda:None),(translate('Decline'),lambda:None)],sticky=True,title=tr('request_to_join_dc80ec'),kind='request')
        c.update(error='The room is full',errorCode='room_full')
        c.connection_notice.present(tr('network_direct'),buttons=[],duration=10000)
        QTest.qWait(300)
        notices=[c.connection_notice,c.notification,c.admission]
        for first,second in zip(notices,notices[1:]):assert first.geometry().bottom()<second.geometry().top()
        assert form.mapToScene(QPointF(0,0)).y()==baseline,'Notification shifted the form'
        for n in notices:
            assert n.width()<=420 and n.label.text()
            assert n.geometry().top()>=w.y()+70
            assert n.layoutDirection()==(Qt.RightToLeft if language=='fa' else Qt.LeftToRight)
            assert n.glass_enabled,'Windows compositor blur was not enabled'
            import ctypes
            from ctypes import wintypes
            rect=wintypes.RECT();ctypes.windll.user32.GetWindowRect(wintypes.HWND(int(n.winId())),ctypes.byref(rect))
            assert abs(rect.bottom-rect.top-n.height()*n.devicePixelRatioF())<=2,'Native backdrop extends below the card'
            n.grab().save(str(ROOT/f'qa/notice-{language}-{n.kind}.png'))
        w.grabWindow().save(str(ROOT/f'qa/notice-lane-{language}.png'))
        report['checks'].append(language+': native glass blur, RTL/LTR, stacked overlays and no content reflow')
        for n in notices:n.hide()
        c.update(error='');QTest.qWait(40);assert form.mapToScene(QPointF(0,0)).y()==baseline
    for i in range(20):
        c.connection_notice.present('Notice '+str(i),buttons=[],duration=10000);QTest.qWait(12)
    QTest.qWait(300)
    assert len(c.connection_notice.stack.cards)<=3
    assert c.connection_notice.label.text().endswith('Notice 19')
    active=list(c.connection_notice.stack.cards)
    for first,second in zip(active,active[1:]):assert first.geometry().bottom()<second.geometry().top()
    old=active[-1];old.dismiss()
    c.connection_notice.present('Fresh notice',buttons=[],duration=10000);QTest.qWait(300)
    assert c.connection_notice.isVisible() and c.connection_notice.label.text().endswith('Fresh notice')
    count=len(c.connection_notice.stack.cards)
    for _ in range(8):c.connection_notice.present('Fresh notice',buttons=[],duration=10000)
    assert len(c.connection_notice.stack.cards)==count
    report['checks'].append('20 rapid replacements: bounded newest-first cards, independent timers, no stale exit and identical-message coalescing')
    for i in range(6):c.admission.present('Request '+str(i),sticky=True)
    assert sum(card.sticky for card in c.admission.stack.cards)==1
    assert len(c.admission.stack.cards)<=3
    report['checks'].append('Obsolete admission cards are replaced; native backdrop matches each card size')
    c.update(joining=True,pendingRoom='ROOMA');c.cancelJoin()
    assert not c.data['joining'] and not c.data['pendingRoom']
    c.update(joining=True);c.expire_join();assert not c.data['joining'] and c.data['errorCode']=='request_expired'
    report['checks'].append('Cancel and local request deadline release the pending join state')
    report['passed']=True
finally:
    (ROOT/'qa/notifications.json').write_text(json.dumps(report,indent=2));c.close();w.close();app.processEvents()
print(json.dumps(report,indent=2))
