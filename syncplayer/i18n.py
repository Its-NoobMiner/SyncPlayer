"""Shared keyed catalogs for QML, native widgets and Android."""
import json,sys
from pathlib import Path
from PySide6.QtCore import QLocale,Qt,QObject,QEvent
from PySide6.QtWidgets import QApplication,QWidget,QDialogButtonBox
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[1]))
CATALOG=json.loads((ROOT/'assets/strings.json').read_text(encoding='utf-8'))
REVERSE={text:k for k,v in CATALOG.items() for text in (v['en'],v['fa'],*v.get('aliases',[]))}
ERROR_KEYS={value['code']:key for key,value in CATALOG.items() if value.get('code')}
language='fa' if QLocale.system().name().startswith('fa') else 'en'
def set_language(value):
    global language
    language=value if value in ('en','fa') else 'en'
    app=QApplication.instance()
    if app:app.setLayoutDirection(Qt.RightToLeft if language=='fa' else Qt.LeftToRight)
def tr(key,*args):
    value=CATALOG.get(key,{}).get(language,key)
    for index,arg in enumerate(args):value=value.replace('{'+str(index)+'}',str(arg))
    return value
def translate(value):return tr(REVERSE[value]) if value in REVERSE else value
def error_text(value,code=""):
    if code in ERROR_KEYS:return tr(ERROR_KEYS[code])
    if value in REVERSE:return translate(value)
    return translate('Request failed. Please try again.')

class DialogLanguage(QObject):
    def focus_changed(self,old,current):
        # Only inspect fully constructed QWidget dialogs. A global event filter
        # also visits private Qt Quick objects during QML creation and can
        # dereference transient wrappers in PySide.
        dialog=current.window() if current is not None else QApplication.activeModalWidget()
        if dialog is None:return
        for box in dialog.findChildren(QDialogButtonBox):
            for button in box.buttons():
                value=button.text().replace('&','')
                if value in REVERSE:button.setText(translate(value))
_dialog_filter=None

def install_dialog_language():
    global _dialog_filter
    if _dialog_filter is None:
        _dialog_filter=DialogLanguage()
        QApplication.instance().focusChanged.connect(_dialog_filter.focus_changed)
