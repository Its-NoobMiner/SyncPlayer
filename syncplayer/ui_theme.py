"""Shared desktop styling and a pointer-positioned, non-activating time hint."""
from pathlib import Path
import sys
from PySide6.QtCore import Qt,QPoint
from PySide6.QtGui import QColor,QFont,QPalette,QGuiApplication,QPainter,QPen
from PySide6.QtWidgets import QApplication,QLabel

WIDGET_STYLE = '''
QWidget { font-family: Vazirmatn; font-size: 13px; color: #E9EDF7; }
QDialog, QMessageBox, QInputDialog { background: #10151F; }
QLabel { background: transparent; }
QTabWidget::pane { border: 1px solid #303D53; border-radius: 8px; }
QTabBar::tab { background: #172132; color: #9BA8BE; padding: 9px 20px; border: none; }
QTabBar::tab:selected { color: #EDF0FA; background: #2A3146; border-bottom: 2px solid #B2A1FF; }
QDialog#voiceSettingsDialog {background:#0D1119;}
QTabWidget#settingsTabs::pane {border:0;background:transparent;}
QTabBar::tab {border:1px solid #303B50;border-radius:10px;margin:0 4px 10px 0;padding:9px 14px;min-height:24px;}
QTabBar::tab:selected {background:#3D315B;border:1px solid #8E79C6;color:#F2EDFF;}
QTabBar::tab:hover:!selected {background:#253047;border-color:#655783;}
QFrame#settingsCard {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #1B2231,stop:1 #131A26);border:1px solid #2B3447;border-radius:16px;}
QLabel#settingsIcon {background:#302944;border:1px solid #51456A;border-radius:11px;}
QLabel#settingsFieldLabel {color:#BCC6D9;font-size:12px;padding-top:4px;}
QScrollArea#settingsScroll, QScrollArea#settingsScroll > QWidget, QWidget#settingsScrollBody {background:transparent;border:0;}

QLabel#settingsIntro { color: #9BA8BE; padding-bottom: 12px; }
QLabel#settingsHeading { color: #F0F2FF; font-size: 19px; font-weight: 600; padding-bottom: 6px; }
QLabel#sectionHeading { color: #B8A8FF; font-size: 14px; font-weight: 600; padding-top: 0; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: #10151F; }
QComboBox, QLineEdit, QDoubleSpinBox, QSpinBox { background: #192131; border: 1px solid #303D53; border-radius: 9px; padding: 9px 12px; selection-background-color: #7460BE; }
QComboBox:focus, QLineEdit:focus { border-color: #B2A1FF; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox {padding:10px 36px 10px 12px;min-height:22px;}
QComboBox:disabled {color:#647187;border-color:#283143;background:#141C29;}
QComboBox::drop-down {width:0;border:0;}
QComboBox::down-arrow {image:none;width:0;height:0;}
QAbstractSpinBox > QLineEdit {border:0;background:transparent;padding:0;}
QDoubleSpinBox::up-button,QDoubleSpinBox::down-button,QSpinBox::up-button,QSpinBox::down-button {border:0;width:0;height:0;}
QComboBox QAbstractItemView { background: #1B2435; border: 1px solid #3C4A63; selection-background-color: #3E365D; padding: 6px; outline: none; }
QPushButton { background: #202A3C; border: 1px solid #35425A; border-radius: 9px; padding: 9px 20px; min-height: 20px; }
QPushButton:hover { background: #2B3650; border-color: #75669F; }
QPushButton:pressed { background: #182132; }
QPushButton:default { background: #B2A1FF; color: #171329; border-color: #C5BAFF; font-weight: 600; }
QPushButton:default:hover { background: #C1B3FF; }
QPushButton:disabled { color: #647187; background: #19202C; border-color: #283143; }
QCheckBox { spacing: 10px; padding: 5px 0; }
QCheckBox::indicator { width: 19px; height: 19px; border-radius: 6px; background: #172132; border: 1px solid #4B5870; }
QCheckBox::indicator:checked { background: #A994F4; border: 1px solid #C6B8FF; image: url(__CHECK__); }
QCheckBox::indicator:checked:hover { background: #D8CEFF; }
QSlider { min-height: 28px; }
QSlider::groove:horizontal { background: #2C3649; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #AF9BF5; border-radius: 2px; }
QSlider::handle:horizontal { background: #E0D8FF; border: 3px solid #A994F4; width: 12px; height: 12px; margin: -7px 0; border-radius: 9px; }
QMenu { background: #151D2A; color: #E9EDF7; border: 1px solid #34415A; border-radius: 10px; padding: 7px; }
QMenu::item { padding: 9px 28px; border-radius: 6px; }
QMenu::item:selected { background: #34304C; }
QMenu::item:disabled { color: #6D7B91; }
QMenu::separator { height: 1px; background: #2A3548; margin: 6px 10px; }
QToolTip { background: #202A3B; color: #EFF1FF; border: 1px solid #52607A; border-radius: 7px; padding: 7px 10px; }
QScrollBar:vertical { background: transparent; width: 7px; margin: 0; }
QScrollBar::handle:vertical { background: #45516B; min-height: 24px; border-radius: 3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
'''

def apply_theme(app):
    if app.property('syncPlayerPremiumTheme'): return
    app.setStyle('Fusion')
    palette=QPalette()
    for role,color in ((QPalette.Window,'#10151F'),(QPalette.WindowText,'#E9EDF7'),
                       (QPalette.Base,'#192131'),(QPalette.AlternateBase,'#202A3C'),
                       (QPalette.Text,'#E9EDF7'),(QPalette.Button,'#202A3C'),(QPalette.ButtonText,'#E9EDF7'),
                       (QPalette.Highlight,'#AA95F5'),(QPalette.HighlightedText,'#171329'),
                       (QPalette.ToolTipBase,'#202A3B'),(QPalette.ToolTipText,'#EFF1FF')):
        palette.setColor(role,QColor(color))
    check=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[1]))/'assets/icons/check.svg'
    app.setPalette(palette); app.setFont(QFont('Vazirmatn',10)); app.setStyleSheet(WIDGET_STYLE.replace('__CHECK__',check.as_posix()))
    app.setProperty('syncPlayerPremiumTheme',True)

class TimeHint(QLabel):
    def __init__(self):
        super().__init__(None,Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setObjectName('timelineTimeHint')
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setTextFormat(Qt.PlainText)
        self.setFont(QFont('Segoe UI',10))
        self.setStyleSheet('QLabel { background: #202A3B; color: #F0EBFF; border: 1px solid #66708E; border-radius: 8px; padding: 7px 12px; font: 12px "Segoe UI"; }')

    def paintEvent(self,event):
        # A translucent top-level QLabel does not paint its stylesheet panel on
        # Windows. Draw the panel explicitly, then let QLabel render the text.
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor('#66708E'),1))
        painter.setBrush(QColor('#202A3B'))
        painter.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),8,8)
        painter.end()
        super().paintEvent(event)

    def show_above(self,text,point):
        self.setText(text); self.adjustSize()
        screen=QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
        area=screen.availableGeometry()
        x=max(area.left()+6,min(point.x()-self.width()//2,area.right()-self.width()-6))
        y=max(area.top()+6,point.y()-self.height()-16)
        self.move(QPoint(x,y)); self.show(); self.raise_()
