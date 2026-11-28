"""Pointer-level regression acceptance for native video overlays and window chrome."""
import ctypes
import json
from pathlib import Path
import sys
import tempfile
import time
import faulthandler
faulthandler.dump_traceback_later(90,exit=True)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QObject,QPoint,QPointF,QSettings,QTimer,QUrl,Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMenu
from syncplayer.app import Controller,ROOT

app=QApplication([])
QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1100,760)
temp=tempfile.TemporaryDirectory()
c=Controller(w,QSettings(str(Path(temp.name)/'s.ini'),QSettings.IniFormat))
w.rootContext().setContextProperty('backend',c)
w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')))
assert w.status()!=QQuickView.Error,w.errors()
w.setPosition(app.primaryScreen().availableGeometry().topLeft()+QPoint(20,20))
w.show()
report=dict(passed=False,checks=[])

def wait_for(predicate,timeout=4000):
    deadline=time.monotonic()+timeout/1000
    while not predicate() and time.monotonic()<deadline: QTest.qWait(10)
    assert predicate(),'condition timed out'

def passed(label):
    report['checks'].append(label);print('PASS:',label,flush=True)

def native_frame():
    assert not w.flags() & Qt.FramelessWindowHint
    if sys.platform=='win32':
        from ctypes import wintypes
        hwnd=int(w.winId());style=ctypes.windll.user32.GetWindowLongW(hwnd,-16)&0xffffffff
        required=0x00c00000|0x00080000|0x00040000|0x00020000|0x00010000
        assert style&required==required,hex(style)
        frame=wintypes.RECT();client=wintypes.POINT(0,0)
        ctypes.windll.user32.GetWindowRect(hwnd,ctypes.byref(frame))
        ctypes.windll.user32.ClientToScreen(hwnd,ctypes.byref(client))
        assert client.y-frame.top>=20,(frame.top,client.y)
        assert not w.icon().isNull()
        if w.visibility()==w.Visibility.Windowed:
            mid_x=(frame.left+frame.right)//2
            mid_y=(frame.top+frame.bottom)//2
            edges=((frame.left+2,mid_y,10),(frame.right-2,mid_y,11),
                   (mid_x,frame.top+2,12),(mid_x,frame.bottom-2,15))
            for x,y,expected in edges:
                hit=ctypes.windll.user32.SendMessageW(hwnd,0x84,0,((y&0xffff)<<16)|(x&0xffff))
                assert hit==expected,(x,y,hit,expected)
        return frame.left,frame.top,frame.right,frame.bottom


def exercise(label):
    view=c.full_controls
    assert QTest.qWaitForWindowExposed(view,4000)
    QTest.qWait(100)
    root=view.rootObject()
    volume=root.findChild(QObject,'volumeSlider')
    mute=root.findChild(QObject,'muteButton')
    slash=mute.findChild(QObject,'muteSlash')
    timeline=root.findChild(QObject,'fullscreenTimeline')
    assert volume.property('height')>=30
    assert volume.property('width')>=70
    def point(item,x=.5): return item.mapToScene(QPointF(item.width()*x,item.height()/2)).toPoint()
    c.setVolume(80)
    QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,point(volume,.2))
    wait_for(lambda:c.data['volume']<40)
    old=c.data['volume']
    QTest.mousePress(view,Qt.LeftButton,Qt.NoModifier,point(volume,.2))
    QTest.mouseMove(view,point(volume,.75),20)
    QTest.mouseRelease(view,Qt.LeftButton,Qt.NoModifier,point(volume,.75))
    wait_for(lambda:c.data['volume']>60)
    assert c.data['volume']>old+30
    assert round(float(c.player.engine.volume))==c.data['volume']
    passed(label+': actual mouse click and drag change engine volume')
    QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,point(mute))
    wait_for(lambda:c.data['muted'] and bool(slash.property('visible')))
    assert c.player.engine.mute
    view.grabWindow().save(str(ROOT/'qa'/('controls-muted-'+label+'.png')))
    QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,point(mute))
    wait_for(lambda:not c.data['muted'] and not bool(slash.property('visible')))
    assert not c.player.engine.mute
    passed(label+': mute/unmute updates engine and visible diagonal slash')
    # Observe the exact hover event point; the user's live cursor may move
    # independently while the test waits for Qt painting.
    hover_points=[];show_above=c.time_hint.show_above
    def recorded(text,position):
        hover_points.append(QPoint(position));show_above(text,position)
    c.time_hint.show_above=recorded
    QTest.mouseMove(view,point(timeline,.25),20)
    QTest.qWait(80)
    assert c.last_timeline_hover.startswith('00:00:'), c.last_timeline_hover
    assert c.time_hint.isVisible()
    from PySide6.QtGui import QCursor
    cursor=hover_points[-1];hint=c.time_hint.geometry()
    from PySide6.QtGui import QGuiApplication
    area=(QGuiApplication.screenAt(cursor) or app.primaryScreen()).availableGeometry()
    expected_x=max(area.left()+6,min(cursor.x()-hint.width()//2,area.right()-hint.width()-6))
    expected_y=max(area.top()+6,cursor.y()-hint.height()-16)
    assert abs(hint.x()-expected_x)<=2 and abs(hint.y()-expected_y)<=2,(hint,cursor)
    assert '#202A3B' in c.time_hint.styleSheet()
    preview=c.time_hint.grab()
    assert preview.toImage().pixelColor(10,10).alpha()==255, 'Time preview must have an opaque dark panel'
    preview.save(str(ROOT/'qa'/('premium-timeline-'+label+'.png')))
    QTest.mouseMove(view,point(timeline,.75),20)
    QTest.qWait(80)
    assert c.last_timeline_hover.startswith('00:00:'), c.last_timeline_hover
    assert view.height()==104
    passed(label+': native time preview follows pointer; overlay has no reserved band')
    # Each bitmap's rectangle is centered in the actual clickable button bounds.
    for button in root.findChildren(QObject):
        if button.property('symbol') is not None:
            picture=button.findChild(QObject,'buttonIcon')
            center=picture.mapToItem(button,QPointF(picture.width()/2,picture.height()/2))
            # Qt rounds odd-sized SVG paint bounds to half pixels; allow that
            # single physical pixel while rejecting any visibly off-centre icon.
            assert abs(center.x()-button.width()/2)<=.51
            assert abs(center.y()-button.height()/2)<=.51
    passed(label+': icons centered in clickable controls')


def exercise_reveal(label, rectangle):
    view=c.full_controls
    center=rectangle.center()
    bottom=QPoint(center.x(),rectangle.bottom()-30)

    def at(point):
        c.cursor_position=lambda:w.mapToGlobal(point)
        c.refresh_controls()

    def inspect_menu():
        popup=QApplication.activePopupWidget()
        try:
            assert isinstance(popup,QMenu) and popup.objectName()=='mediaMenu'
            items=[a for a in popup.actions() if not a.isSeparator()]
            assert len(items)==7
            assert all(a.isEnabled() and a.menu().actions() for a in items[3:5])
            assert all(a.isEnabled() and a.menu() is None for a in items[5:])
            assert not view.isVisible() and view.opacity()==0.
            at(bottom)
            assert not view.isVisible() and not c.data['fullscreenControls']
            at(center)
        except Exception as exc:
            failures.append(repr(exc))
        finally:
            if popup:popup.close()

    at(center)
    wait_for(lambda:not view.isVisible())
    failures=[]
    QTimer.singleShot(80,inspect_menu)
    QTest.mouseClick(c.player.surface,Qt.RightButton,Qt.NoModifier,
                     c.player.surface.mapFromGlobal(w.mapToGlobal(center)))
    assert not failures, failures

    at(bottom)
    wait_for(lambda:0.<view.opacity()<1.,500)
    wait_for(lambda:view.opacity()==1.)
    exercise(label)

    volume=view.rootObject().findChild(QObject,'volumeSlider')
    handle=volume.mapToScene(QPointF(volume.width()*.5,volume.height()*.5)).toPoint()
    QTest.mousePress(view,Qt.LeftButton,Qt.NoModifier,handle)
    try:
        at(center);QTest.qWait(180)
        assert view.rootObject().property('interacting') and view.opacity()==1.
    finally:
        QTest.mouseRelease(view,Qt.LeftButton,Qt.NoModifier,handle)
    c.refresh_controls()
    wait_for(lambda:not view.isVisible())
    at(bottom)
    wait_for(lambda:view.opacity()==1.)

    # The same menu must also work over the native controls and hide them.
    QTimer.singleShot(80,inspect_menu)
    QTest.mouseClick(view,Qt.RightButton,Qt.NoModifier,QPoint(15,15))
    assert not failures and not view.isVisible(), failures

    at(bottom)
    wait_for(lambda:view.opacity()==1.)
    at(center)
    wait_for(lambda:0.<view.opacity()<1.,500)
    at(bottom)
    wait_for(lambda:view.opacity()==1.)
    at(center)
    wait_for(lambda:not view.isVisible())
    assert view.opacity()==0. and not c.time_hint.isVisible()
    passed(label+': right-click shows only the media menu, bottom hover fades the dock in and out')

try:
    wait_for(w.isExposed)
    native_frame();passed('Native caption, app icon, system menu, minimize/maximize/close and real top frame')
    c.update(room='POINTER-TEST')
    c.setVolume(0)
    c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')
    wait_for(lambda:c.data['fileLoaded'] and not c.data['hashing'],10000)
    c.clock.samples=[(0.,0.)]*8
    c.update(playable=True,clockReady=True)
    QTest.qWait(100)
    hwnd=int(c.player.surface.winId())
    geometry=c.player.surface.geometry()
    exercise_reveal('windowed',c.video_rect)
    assert c.player.surface.geometry()==geometry
    normal_geometry=w.geometry()
    normal_frame=native_frame()
    c.toggleFullscreen();QTest.qWait(100)
    exercise_reveal('fullscreen',w.contentItem().boundingRect().toRect())
    c.toggleFullscreen();QTest.qWait(150)
    native_frame();assert int(c.player.surface.winId())==hwnd
    passed('Native title bar and all window buttons restored after fullscreen; video HWND preserved')
    c.player.engine.pause=False
    playback_position=c.player.position
    for iteration in range(5):
        assert w.geometry()==normal_geometry,(iteration,w.geometry(),normal_geometry)
        assert native_frame()==normal_frame
        if iteration<4:
            c.toggleFullscreen();wait_for(lambda:w.visibility()==w.Visibility.FullScreen)
            c.toggleFullscreen();QTest.qWait(130)
    assert c.player.position>playback_position+.2
    passed('Repeated fullscreen cycles keep the native frame and all four resize edges intact')

    w.resize(normal_geometry.width()-80,normal_geometry.height()-60)
    wait_for(lambda:w.width()==normal_geometry.width()-80 and w.height()==normal_geometry.height()-60)
    resized_geometry=w.geometry()
    resized_frame=native_frame()
    w.showMaximized();wait_for(lambda:w.visibility()==w.Visibility.Maximized)
    c.toggleFullscreen();wait_for(lambda:w.visibility()==w.Visibility.FullScreen)
    c.toggleFullscreen();wait_for(lambda:w.visibility()==w.Visibility.Maximized)
    w.showNormal();QTest.qWait(150)
    assert w.geometry()==resized_geometry,(w.geometry(),resized_geometry)
    assert native_frame()==resized_frame
    assert int(c.player.surface.winId())==hwnd
    passed('Resize and a maximized fullscreen cycle preserve the correct normal size and video window')
    report['passed']=True
except Exception as exc:
    report['error']=repr(exc)
    raise
finally:
    (ROOT/'qa/pointer-controls-1.10.0.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    c.close();w.close();app.shutdown()
