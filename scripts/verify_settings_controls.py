"""Real settings pages, mute slider restoration, subtitle entry and tap guard."""
import json,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QSettings,QUrl,QObject,QPoint,QPointF,QRect,QTimer,Qt
from PySide6.QtGui import QColor,QFontDatabase
from PySide6.QtWidgets import QApplication,QDialog,QTabWidget,QDialogButtonBox,QAbstractSpinBox,QMenu,QPushButton
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from syncplayer.app import Controller
from syncplayer.settings_widgets import SettingsNumber,SettingsCombo
from syncplayer.i18n import tr
from syncplayer.subtitles import SubtitleSettings
app=QApplication([])
for name in ('Vazirmatn.ttf','Lalezar-Regular.ttf'):QFontDatabase.addApplicationFont(str(ROOT/'assets'/name))
temp=tempfile.TemporaryDirectory();w=QQuickView();w.resize(1100,820);w.setResizeMode(QQuickView.SizeRootObjectToView)
c=Controller(w,QSettings(str(Path(temp.name)/'profile.ini'),QSettings.IniFormat));w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
report=dict(passed=False,microphone_opened=False,checks=[]);errors=[]
def wait(predicate):
    end=time.monotonic()+12
    while not predicate() and time.monotonic()<end:QTest.qWait(20)
    assert predicate(),c.data.get('error')
def point(item):return item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint()
try:
    wait(lambda:w.status()==QQuickView.Ready)
    c.update(room='SETTINGS-QA');c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi');wait(lambda:c.data['fileLoaded'] and not c.data['hashing'])
    c.setVolume(79);c.toggleMute();QTest.qWait(80)
    volume=c.full_controls.rootObject().findChild(QObject,'volumeSlider')
    assert volume.property('value')==0 and c.data['volume']==79 and c.player.engine.mute
    c.toggleMute();QTest.qWait(80);assert volume.property('value')==79 and not c.player.engine.mute
    report['checks'].append('Mute displays zero without losing saved movie volume; unmute restores 79')
    for language in ('fa','en'):
        c.setLanguage(language)
        def inspect():
            try:
                dialog=QApplication.activeModalWidget();assert isinstance(dialog,QDialog)
                tabs=dialog.findChild(QTabWidget,'settingsTabs');assert tabs.count()==3
                assert all(not tabs.tabIcon(i).isNull() for i in range(3))
                assert len(dialog.findChildren(SettingsCombo))>=3
                for index in range(3):
                    tabs.setCurrentIndex(index);QTest.qWait(60)
                    dialog.grab().save(str(ROOT/f'qa/settings-{language}-{index}.png'))
                number=dialog.findChild(SettingsNumber,'settings-audioDelay')
                assert number.buttonSymbols()==QAbstractSpinBox.NoButtons
                number.selectAll();QTest.keyClicks(number,'1.25');number.interpretText();assert number.value()==1.25
                QTest.qWait(520);QTest.mouseClick(number.more,Qt.LeftButton);assert abs(number.value()-1.3)<.001
                assert c.voice.input is None
                dialog.reject()
            except Exception as error:
                errors.append(repr(error))
                if QApplication.activeModalWidget():QApplication.activeModalWidget().reject()
        previous=c.data['audioDelay'];QTimer.singleShot(120,inspect);c.openVoiceSettings()
        assert not errors,errors;assert c.data['audioDelay']==previous
    report['checks'].append('Three themed settings pages in both languages; editable stepper, no native branch buttons, cancel preserves state')
    def inspect_window(action):
        def visit():
            dialog=QApplication.activeModalWidget()
            try:
                assert isinstance(dialog,QDialog)
                bounds=dialog.screen().availableGeometry()
                assert bounds.contains(dialog.frameGeometry()), (bounds,dialog.frameGeometry())
                buttons=dialog.findChild(QDialogButtonBox,'settingsButtons')
                assert bounds.contains(buttons.mapToGlobal(buttons.rect().bottomRight()))
                action(dialog,bounds)
            except Exception as error:
                errors.append(repr(error))
            finally:
                if dialog:dialog.close()
        QTimer.singleShot(120,visit);c.openSubtitleSettings()
        assert not errors,errors

    def move_window(dialog,bounds):
        dialog.move(bounds.topLeft()+QPoint(34,65))

    c.settings.remove('ui/settingsWindow')
    inspect_window(move_window)
    saved=QSettings(c.settings.fileName(),QSettings.IniFormat).value('ui/settingsWindow')
    def check_saved(dialog,_bounds):
        assert dialog.frameGeometry().topLeft()==saved.topLeft(),(dialog.frameGeometry(),saved)
    inspect_window(check_saved)
    work_area=w.screen().availableGeometry()
    c.settings.setValue('ui/settingsWindow',QRect(work_area.center().x(),work_area.bottom()-200,680,670))
    inspect_window(lambda dialog,bounds:None)
    c.settings.setValue('ui/settingsWindow',QRect(100000,100000,900,900))
    inspect_window(lambda dialog,bounds:None)
    report['checks'].append('Subtitle settings fit within the Windows work area and restore the saved placement, including after an unavailable monitor')

    def check_caption_colors(dialog,_bounds):
        captions=dialog.findChild(SubtitleSettings)
        assert captions.style.border==2 and captions.style.shadow==3
        assert QColor(captions.style.outline)==QColor('black')
        picker=next(button for button in captions.findChildren(QPushButton)
                    if button.accessibleName()==tr('subtitle_color'))
        presets=captions.findChild(SettingsCombo,'subtitleColorPreset')
        assert presets.count()==8
        for color in ('#ffffff','#ffff00','#8080ff','#b2a1ff','#80cbc4','#ffb4ab','#00ffff'):
            index=presets.findData(QColor(color).name(QColor.HexArgb))
            assert index>=0,color
            presets.setCurrentIndex(index)
            presets.activated.emit(index)
            assert QColor(captions.style.color)==QColor(color)
            assert captions.style.border==2 and captions.style.shadow==3
        with patch('syncplayer.subtitles.QColorDialog.getColor',return_value=QColor('#52c1fe')):
            picker.click()
        assert QColor(captions.style.color)==QColor('#52c1fe')
        assert presets.currentData()==''

    inspect_window(check_caption_colors)
    report['checks'].append('Subtitle color picker applies white, yellow, purple and custom colors with black outline 2 and shadow 3')

    def choose_settings():
        menu=QApplication.activePopupWidget()
        try:
            assert isinstance(menu,QMenu)
            next(a for a in menu.actions() if a.text()==tr('subtitle_settings_b3ad33')).trigger();menu.close()
        except Exception as e:errors.append(repr(e));menu.close()
    def inspect_subtitles():
        dialog=QApplication.activeModalWidget()
        try:
            assert dialog.findChild(QTabWidget,'settingsTabs').currentIndex()==1;dialog.reject()
        except Exception as e:
            errors.append(repr(e))
            if dialog:dialog.reject()
    QTimer.singleShot(60,choose_settings);QTimer.singleShot(250,inspect_subtitles)
    c.showSubtitleTracks();QTest.qWait(350);assert not errors,errors
    report['checks'].append('Subtitle dropdown opens the existing subtitle settings tab')
    c.leave();QTest.qWait(100);c.actions.entries.clear()
    button=w.rootObject().findChild(QObject,'networkButton');before=c.data['proxyMode']
    for _ in range(12):QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,point(button))
    QTest.qWait(280);assert c.data['proxyMode']==before
    assert not c.actions.entries
    assert c.connection_notice.label.text()!=tr('action_cooldown')
    report['checks'].append('Twelve real local QML clicks remain responsive without counters or cooldown')
    queries=[];c.net.query=lambda *args,**kwargs:queries.append(args)
    for _ in range(17):c.refreshRooms('ws://127.0.0.1:9')
    assert len(queries)==16
    assert c.connection_notice.label.text().endswith(tr('action_cooldown'))
    for _ in range(7):c.pollRooms('ws://127.0.0.1:9')
    assert len(queries)==23
    from types import SimpleNamespace
    sent=[];c.net.send=lambda value:sent.append(value);c.clock=SimpleNamespace(ready=True)
    c.update(canControl=True,playable=True,duration=60)
    for _ in range(6):c.control('seek',2)
    assert len(sent)==6 and 'request:seek' not in c.actions.entries
    for value in range(10):c.seekTimeline(value)
    assert len(sent)==16
    report['checks'].append('A directory request burst is limited while polling, clicks and continuous timeline input work')
    report['passed']=True
finally:
    (ROOT/'qa/settings-controls.json').write_text(json.dumps(report,indent=2));c.close();w.close();app.processEvents()
print(json.dumps(report,indent=2))
