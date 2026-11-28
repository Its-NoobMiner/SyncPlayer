"""Immutable native glass cards; newest-first animation with bounded history."""
import ctypes,sys
from PySide6.QtCore import Qt,QTimer,QPoint,QObject,Signal,QPropertyAnimation,QEasingCurve
from PySide6.QtGui import QColor,QPainter,QPen
from PySide6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QLabel,QPushButton
from .i18n import translate
from . import i18n

class NoticeStack:
    def __init__(self,owner):self.owner=owner;self.cards=[]
    def push(self,card):
        self.cards.insert(0,card)
        while len(self.cards)>3 or sum(c.height()+10 for c in self.cards)>max(260,self.owner.height()-105):
            candidate=next((c for c in reversed(self.cards) if not c.sticky and c is not card),None)
            if candidate is None:break
            self.remove(candidate)
        card.show();self.layout(incoming=card)
        card.channel.activeChanged.emit()
    def layout(self,incoming=None):
        if not self.owner.isVisible() or self.owner.visibility()==self.owner.Visibility.Minimized:
            for card in list(self.cards):self.remove(card)
            return
        offset=0;fullscreen=self.owner.visibility()==self.owner.Visibility.FullScreen
        for card in list(self.cards):
            x=self.owner.width()-card.width()-20 if card.rtl else 20
            target=self.owner.mapToGlobal(QPoint(max(12,x),(12 if fullscreen else 74)+offset))
            card.move_to(target,enter=card is incoming);card.raise_();offset+=card.height()+10
    def remove(self,card):
        if card not in self.cards:return
        self.cards.remove(card);card.timer.stop();card.motion.stop();card.fade.stop()
        QWidget.hide(card)
        if card.channel.current is card:card.channel.current=next((c for c in self.cards if c.channel is card.channel),None)
        card.deleteLater();self.layout();card.channel.activeChanged.emit()

class NoticeCard(QWidget):
    def __init__(self,channel,message,buttons,sticky,duration,title,kind):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus|Qt.NoDropShadowWindowHint)
        self.channel=channel;self.stack=channel.stack;self.owner=channel.owner;self.sticky=sticky
        self.rtl=i18n.language=='fa';self.kind=kind;self.target=None;self.exiting=False
        self.signature=(message,title,kind,tuple(text for text,_ in buttons))
        self.duration=duration;self.setObjectName('nativeNotification')
        self.setAttribute(Qt.WA_ShowWithoutActivating);self.setAttribute(Qt.WA_TranslucentBackground)
        self.setLayoutDirection(Qt.RightToLeft if self.rtl else Qt.LeftToRight)
        self.setStyleSheet('QWidget {font-family:Vazirmatn;} QLabel {background:transparent;color:#EDF0FA;font-size:13px;} QPushButton {background:#263247;border:1px solid #40516B;border-radius:9px;padding:6px 14px;min-height:22px;} QPushButton:hover {background:#35435E;border-color:#B2A1FF;} QPushButton#noticePrimary {background:#B2A1FF;color:#171329;border-color:#C9BDFF;} QPushButton#noticeClose {background:transparent;border:0;padding:0;min-height:28px;max-width:28px;font-size:19px;color:#A5B1C6;}')
        box=QVBoxLayout(self);box.setContentsMargins(18,14,18,14);box.setSpacing(8)
        top=QHBoxLayout();top.setSpacing(10)
        icon=QLabel('!' if kind=='error' else '+' if kind=='request' else '●');icon.setFixedWidth(20)
        icon.setStyleSheet('color:'+('#FFB4AB' if kind=='error' else '#B2A1FF')+';font-size:18px;')
        top.addWidget(icon)
        heading=QLabel(title);heading.setStyleSheet('color:#F4F0FF;font-family:Vazirmatn;font-size:14px;font-weight:600;')
        heading.setAlignment((Qt.AlignRight if self.rtl else Qt.AlignLeft)|Qt.AlignVCenter|Qt.AlignAbsolute);top.addWidget(heading,1)
        if not sticky:
            close=QPushButton('×');close.setObjectName('noticeClose');close.setProperty('antiSpamExempt',True)
            close.setAccessibleName(translate('Dismiss'));close.setFixedSize(28,28);close.setFocusPolicy(Qt.NoFocus);close.clicked.connect(self.dismiss);top.addWidget(close)
        box.addLayout(top)
        self.label=QLabel(('\u200f' if self.rtl else '\u200e')+message.strip());self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(True);self.label.setAlignment((Qt.AlignRight if self.rtl else Qt.AlignLeft)|Qt.AlignVCenter|Qt.AlignAbsolute)
        self.label.setStyleSheet('color:#BFCADD;font-family:Vazirmatn;font-size:13px;');box.addWidget(self.label)
        if buttons:
            row=QHBoxLayout();row.setSpacing(8);row.addStretch()
            for index,(text,callback) in enumerate(buttons):
                button=QPushButton(text);button.setFocusPolicy(Qt.NoFocus)
                if index==0:button.setObjectName('noticePrimary')
                button.clicked.connect(lambda checked=False,callback=callback:(self.dismiss(),callback()))
                row.addWidget(button)
            box.addLayout(row)
        width=min(360 if channel.compact else 420,max(200,self.owner.width()-40))
        self.setFixedWidth(width);box.activate()
        height=box.heightForWidth(width) if box.hasHeightForWidth() else box.sizeHint().height()
        self.setFixedSize(width,max(76,height))
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.dismiss)
        self.motion=QPropertyAnimation(self,b'pos');self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.fade=QPropertyAnimation(self,b'windowOpacity');self.fade.setDuration(180)
        self.fade.finished.connect(self.fade_finished)
        self.winId();self.windowHandle().setTransientParent(self.owner)
        self.glass_enabled=self.enable_glass();self.apply_region()
    def enable_glass(self):
        if sys.platform!='win32':return False
        try:
            from ctypes import wintypes
            hwnd=wintypes.HWND(int(self.winId()));dwm=ctypes.windll.dwmapi
            dark=ctypes.c_int(1);border=ctypes.c_uint(0xFFFFFFFE)
            dwm.DwmSetWindowAttribute(hwnd,20,ctypes.byref(dark),4)
            dwm.DwmSetWindowAttribute(hwnd,34,ctypes.byref(border),4)
            # One acrylic client surface. No extended frame or second painted panel.
            class Accent(ctypes.Structure):_fields_=[('state',ctypes.c_int),('flags',ctypes.c_int),('color',ctypes.c_uint),('animation',ctypes.c_int)]
            class Data(ctypes.Structure):_fields_=[('attribute',ctypes.c_int),('data',ctypes.c_void_p),('size',ctypes.c_size_t)]
            accent=Accent(4,0,0xC0322218,0);data=Data(19,ctypes.addressof(accent),ctypes.sizeof(accent))
            return bool(ctypes.windll.user32.SetWindowCompositionAttribute(hwnd,ctypes.byref(data)))
        except (AttributeError,OSError):return False
    def apply_region(self):
        if sys.platform!='win32':return
        from ctypes import wintypes
        rect=wintypes.RECT();hwnd=wintypes.HWND(int(self.winId()))
        ctypes.windll.user32.GetWindowRect(hwnd,ctypes.byref(rect))
        create=ctypes.windll.gdi32.CreateRoundRectRgn;create.restype=wintypes.HANDLE
        diameter=round(30*self.devicePixelRatioF())
        region=create(0,0,rect.right-rect.left+1,rect.bottom-rect.top+1,diameter,diameter)
        if not ctypes.windll.user32.SetWindowRgn(hwnd,wintypes.HANDLE(region),True):ctypes.windll.gdi32.DeleteObject(wintypes.HANDLE(region))
    def showEvent(self,event):super().showEvent(event);self.apply_region()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(Qt.NoBrush if self.glass_enabled else QColor(24,34,50,242))
        p.setPen(QPen(QColor(180,193,220,100),1));p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),15,15)
    def move_to(self,target,enter=False):
        if self.exiting:return
        if target==self.target and not enter:return
        self.target=target;self.motion.stop();self.motion.setDuration(260)
        if enter:
            self.move(target+QPoint(80 if self.rtl else -80,0));self.setWindowOpacity(0)
            self.fade.setStartValue(0);self.fade.setEndValue(1);self.fade.start()
            if not self.sticky:self.timer.start(self.duration)
        self.motion.setStartValue(self.pos());self.motion.setEndValue(target);self.motion.start()
    def dismiss(self):
        if self.exiting:return
        self.exiting=True;self.timer.stop();self.motion.stop();self.fade.stop()
        self.motion.setDuration(180);self.motion.setStartValue(self.pos());self.motion.setEndValue(self.pos()+QPoint(60 if self.rtl else -60,0));self.motion.start()
        self.fade.setStartValue(self.windowOpacity());self.fade.setEndValue(0);self.fade.start()
    def fade_finished(self):
        if self.exiting:self.stack.remove(self)

class Notification(QObject):
    activeChanged=Signal()
    def __init__(self,owner,compact=False):
        super().__init__(owner);self.owner=owner;self.compact=compact;self.current=None
        if not hasattr(owner,'_notice_stack'):owner._notice_stack=NoticeStack(owner)
        self.stack=owner._notice_stack
    def present(self,message,buttons=None,sticky=False,duration=6000,title=None,kind='info'):
        title=title or translate('Connection' if self.compact else 'Notification');buttons=buttons or []
        signature=(message,title,kind,tuple(text for text,_ in buttons))
        if self.current is not None and not self.current.exiting and self.current.signature==signature:
            if not sticky:self.current.timer.start(duration)
            return
        # A live admission prompt represents the current pending request. An
        # obsolete prompt must never remain clickable after that request changes.
        if sticky:
            for previous in list(self.stack.cards):
                if previous.channel is self and previous.sticky:self.stack.remove(previous)
        card=NoticeCard(self,message,buttons,sticky,duration,title,kind);self.current=card;self.stack.push(card)
    def isVisible(self):return self.current is not None and self.current.isVisible()
    def reposition(self):self.stack.layout()
    def hide(self):
        for card in list(self.stack.cards):
            if card.channel is self:self.stack.remove(card)
    def close(self):self.hide()
    def __getattr__(self,name):
        card=self.__dict__.get('current')
        if card is not None:return getattr(card,name)
        raise AttributeError(name)
