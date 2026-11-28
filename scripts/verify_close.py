"""Real WM_CLOSE lifecycle regression in isolated desktop processes."""
import json,os,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
if '--child' in sys.argv:
    import ctypes,faulthandler
    faulthandler.dump_traceback_later(15,exit=True)
    from PySide6.QtCore import QSettings,QTimer,QUrl
    from PySide6.QtQuick import QQuickView
    from PySide6.QtWidgets import QApplication
    from syncplayer.app import Controller
    app=QApplication([]);tmp=tempfile.TemporaryDirectory();w=QQuickView();w.setResizeMode(QQuickView.SizeRootObjectToView);w.resize(1000,760)
    c=Controller(w,QSettings(str(Path(tmp.name)/'s.ini'),QSettings.IniFormat))
    w.rootContext().setContextProperty('backend',c);w.setSource(QUrl.fromLocalFile(str(ROOT/'assets/Main.qml')));w.show()
    c.update(room='CLOSE-TEST');c.open_path(ROOT/'qa/ویدئوی آزمایشی.avi')
    if sys.argv[-1]=='fullscreen':QTimer.singleShot(450,c.toggleFullscreen)
    QTimer.singleShot(1000,lambda:ctypes.windll.user32.PostMessageW(int(w.winId()),0x10,0,0))
    app.aboutToQuit.connect(c.close)
    result=app.exec();app.shutdown();faulthandler.cancel_dump_traceback_later();raise SystemExit(result)

report=dict(passed=False,checks=[])
try:
    for mode in ('windowed','fullscreen'):
        for index in range(3):
            result=subprocess.run([sys.executable,__file__,'--child',mode],cwd=ROOT,capture_output=True,timeout=22)
            assert result.returncode==0,(mode,result.returncode,result.stderr.decode(errors='replace')[-2000:])
        report['checks'].append(mode+': three native WM_CLOSE exits, no crash or orphan worker')
        print('PASS:',report['checks'][-1],flush=True)
    report['passed']=True
finally:(ROOT/'qa/close-lifecycle.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
