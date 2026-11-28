"""Settings controls using the player's cards, spacing and icon language."""
import sys
from pathlib import Path
from PySide6.QtCore import Qt,QPointF,QEvent,QPropertyAnimation,QEasingCurve
from PySide6.QtGui import QIcon,QPainter,QPen,QColor
from PySide6.QtWidgets import QDialog,QMenu,QTabWidget,QGraphicsOpacityEffect,QFrame,QComboBox,QDoubleSpinBox,QAbstractSpinBox,QToolButton,QVBoxLayout,QHBoxLayout,QLabel
from .i18n import tr

ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[1]))

class PanelDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.reveal=QPropertyAnimation(self,b'windowOpacity',self)
        self.reveal.setDuration(200)
        self.reveal.setEasingCurve(QEasingCurve.OutCubic)
        self.reveal.setStartValue(0.)
        self.reveal.setEndValue(1.)

    def showEvent(self,event):
        super().showEvent(event)
        if not event.spontaneous():
            self.reveal.start()

    def hideEvent(self,event):
        self.reveal.stop()
        self.setWindowOpacity(1.)
        super().hideEvent(event)

class PanelMenu(QMenu):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.reveal=QPropertyAnimation(self,b'windowOpacity',self)
        self.reveal.setDuration(160)
        self.reveal.setStartValue(0.)
        self.reveal.setEndValue(1.)
        self.reveal.setEasingCurve(QEasingCurve.OutCubic)

    def showEvent(self,event):
        super().showEvent(event)
        self.reveal.start()

    def hideEvent(self,event):
        self.reveal.stop()
        self.setWindowOpacity(1.)
        super().hideEvent(event)

class PanelTabs(QTabWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.currentChanged.connect(self.reveal_page)

    def reveal_page(self,index):
        page=self.widget(index)
        if page is None or not self.isVisible():
            return
        effect=QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        effect.setOpacity(.25)
        animation=QPropertyAnimation(effect,b'opacity',effect)
        animation.setDuration(170)
        animation.setEndValue(1.)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.finished.connect(lambda:page.setGraphicsEffect(None))
        animation.start()

class SettingsCombo(QComboBox):
    def __init__(self,parent=None):
        super().__init__(parent);self.setMinimumHeight(44)
        self.currentTextChanged.connect(self.setToolTip)
        self.padding()
    def padding(self):
        self.setStyleSheet('QComboBox {padding:10px 12px 10px 36px;}' if self.layoutDirection()==Qt.RightToLeft else 'QComboBox {padding:10px 36px 10px 12px;}')
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.LayoutDirectionChange:self.padding()
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#B2A1FF' if self.isEnabled() else '#59657A'),1.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        x=18 if self.layoutDirection()==Qt.RightToLeft else self.width()-18;y=self.height()/2
        p.drawLine(QPointF(x-4,y-2),QPointF(x,y+2));p.drawLine(QPointF(x,y+2),QPointF(x+4,y-2))

class SettingsNumber(QDoubleSpinBox):
    def __init__(self,parent=None):
        super().__init__(parent);self.setButtonSymbols(QAbstractSpinBox.NoButtons);self.setMinimumHeight(44)
        self.setLayoutDirection(Qt.LeftToRight)
        self.setStyleSheet('QDoubleSpinBox {padding:8px 80px 8px 12px;} QDoubleSpinBox > QLineEdit {border:0;background:transparent;padding:0;}')
        self.less=QToolButton(self);self.more=QToolButton(self)
        for button,text,key,callback in ((self.less,'−','setting_less',self.stepDown),(self.more,'+','setting_more',self.stepUp)):
            button.setText(text);button.setAccessibleName(tr(key));button.setToolTip(tr(key));button.setFocusPolicy(Qt.NoFocus)
            button.setStyleSheet('QToolButton {background:#253047;color:#D9D0F7;border:1px solid #3F4C67;border-radius:8px;font-size:17px;} QToolButton:hover {background:#3D315B;border-color:#B2A1FF;} QToolButton:pressed {background:#4D3B78;} QToolButton:disabled {color:#536078;border-color:#2C3649;}')
            button.clicked.connect(callback)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.less.setGeometry(self.width()-74,(self.height()-30)//2,30,30)
        self.more.setGeometry(self.width()-38,(self.height()-30)//2,30,30)

class SettingsCard(QFrame):
    def __init__(self,title,icon='settings',hint='',parent=None):
        super().__init__(parent);self.setObjectName('settingsCard')
        self.body=QVBoxLayout(self);self.body.setContentsMargins(18,18,18,18);self.body.setSpacing(12)
        if title:
            row=QHBoxLayout();row.setSpacing(12)
            mark=QLabel();mark.setObjectName('settingsIcon');mark.setFixedSize(40,40);mark.setAlignment(Qt.AlignCenter)
            mark.setPixmap(QIcon(str(ROOT/'assets/icons'/f'{icon}.svg')).pixmap(23,23));row.addWidget(mark)
            title_label=QLabel(title);title_label.setObjectName('sectionHeading');row.addWidget(title_label,1);self.body.addLayout(row)
        if hint:
            help=QLabel(hint);help.setObjectName('settingsIntro');help.setWordWrap(True);self.body.addWidget(help)
    def field(self,title,widget):
        label=QLabel(title);label.setObjectName('settingsFieldLabel');label.setBuddy(widget)
        self.body.addWidget(label);self.body.addWidget(widget)
