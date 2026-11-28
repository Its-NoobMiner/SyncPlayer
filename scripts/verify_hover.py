"""Pixel-level text legibility under hover, using actual Qt Quick controls."""
import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QObject,QPoint,QPointF,QSettings,QUrl
from PySide6.QtGui import QFontDatabase,QColor
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from syncplayer.app import Controller,ROOT
app=QApplication([]);QFontDatabase.addApplicationFont(str(ROOT/'assets/Vazirmatn.ttf'))
temp=tempfile.TemporaryDirectory();w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1100,780)
c=Controller(w,QSettings(str(Path(temp.name)/'s.ini'),QSettings.IniFormat));w.rootContext().setContextProperty('backend',c)
w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));c.update(room='HOVER',connected=True);w.show();w.raise_();w.requestActivate()
assert QTest.qWaitForWindowExposed(w), 'Hover fixture must be exposed before pointer input'
QTest.qWait(300)
report=dict(passed=False,checks=[])
def capture(button):
    image=w.grabWindow();ratio=image.width()/w.width();point=button.mapToScene(QPointF(0,0))
    return image.copy(round(point.x()*ratio),round(point.y()*ratio),round(button.width()*ratio),round(button.height()*ratio))
def ink(image,color):
    # Include antialiased text edges at 13px; an exact-color count rejects
    # readable glyphs that contain few fully covered interior pixels.
    return sum(1 for y in range(image.height()) for x in range(image.width()) if sum(abs(a-b) for a,b in zip(image.pixelColor(x,y).getRgb()[:3],color.getRgb()[:3]))<110)
try:
    normal=next(b for b in w.rootObject().findChildren(QObject) if b.property('text')=='Leave')
    primary=w.rootObject().findChild(QObject,'mediaOpenButton')
    for label,button in [('normal',normal),('primary',primary)]:
        QTest.mouseMove(w,QPoint(2,2));QTest.qWait(200);before=capture(button)
        color=button.property('contentItem').property('color')
        QTest.mouseMove(w,button.mapToScene(QPointF(button.width()/2,button.height()/2)).toPoint());QTest.qWait(200)
        assert button.property('hovered');after=capture(button)
        assert ink(before,color)>10 and ink(after,color)>=ink(before,color)*.8
        before.save(str(ROOT/f'qa/hover-{label}-before.png'));after.save(str(ROOT/f'qa/hover-{label}-after.png'))
        report['checks'].append(label+' button retains visible text under actual mouse hover')
    report['passed']=True;print('PASS: Basic-style hover preserves normal and primary button text pixels')
finally:
    (ROOT/'qa/hover.json').write_text(json.dumps(report,indent=2),encoding='utf-8');c.close();w.close();app.shutdown()
