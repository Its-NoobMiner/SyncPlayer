from .i18n import tr,translate
from .settings_widgets import SettingsCombo,SettingsNumber,SettingsCard,PanelTabs
"""Shaped mixed-direction text subtitles and a small, draggable layered window.

The layer is only the subtitle's bounding box, never an oversized Quick/video
surface. Native ASS styling and image subtitles can stay with mpv.
"""
from dataclasses import dataclass,asdict,replace
import math,re
from PySide6.QtCore import Qt,QPoint,QPointF,QRect,Signal
from PySide6.QtGui import QColor,QFont,QPainter,QPen,QIcon,QPixmap,QTextDocument,QTextCursor,QTextCharFormat,QTextBlockFormat,QTextOption
from PySide6.QtWidgets import QApplication,QWidget,QDialog,QVBoxLayout,QFormLayout,QSpinBox,QDoubleSpinBox,QPushButton,QColorDialog,QDialogButtonBox,QComboBox,QCheckBox,QLabel,QFontComboBox,QScrollArea,QHBoxLayout,QSlider

@dataclass
class SubtitleStyle:
    size:int=40
    color:str='#FFFFFFFF'
    outline:str='#FF000000'
    border:float=2.
    shadow:float=3.
    shadowColor:str='#80000000'
    background:str='#00000000'
    font:str='Lalezar'
    x:float=50.
    y:float=98.0555556
    direction:str='auto'
    nativeAss:bool=False
    textOrder:str='standard'
    @classmethod
    def read(cls,settings):
        # Apply the requested uniform preset once, leaving voice/profile intact.
        if int(settings.value('subtitle/presetVersion',0))<2:
            settings.setValue('subtitle/presetVersion',2)
        style=cls()
        for key,default in asdict(style).items():
            value=settings.value('subtitle/'+key,default)
            try:
                if isinstance(default,bool):value=str(value).lower() in ('true','1')
                elif isinstance(default,(int,float)):
                    value=type(default)(value)
                    if not math.isfinite(value):continue
                else:value=str(value)
                setattr(style,key,value)
            except (ValueError,TypeError):pass
        style.size=max(12,min(100,style.size));style.x=max(0,min(100,style.x));style.y=max(0,min(100,style.y))
        style.border=max(0,min(8,style.border))
        style.shadow=max(0,min(12,style.shadow))
        if style.textOrder not in ('standard','legacy'):style.textOrder='standard'
        for key in ('color','outline','background','shadowColor'):
            if not QColor(getattr(style,key)).isValid():setattr(style,key,getattr(cls(),key))
        if style.direction not in ('auto','rtl','ltr'):style.direction='auto'
        return style
    def save(self,settings):
        for key,value in asdict(self).items():settings.setValue('subtitle/'+key,value)

def legacy_order(text):
    # In visually ordered captions, a sentence terminator can be stranded
    # between the final Persian phrase and a Latin run on the same line.
    return bool(re.search(r'[\u0600-\u06ff][؟!]\s+[A-Za-z]+\s+[\u0600-\u06ff]',text))

def caption_document(text,style,width,height,minimum_scale=.3):
    # Preserve meaningful Unicode direction controls. Legacy subtitle producers
    # placed RTL runs in LTR paragraph order; shape runs, never reverse words.
    scale=max(minimum_scale,height/720.)
    font=QFont(style.font);font.setPixelSize(max(8,round(style.size*scale)));font.setWeight(QFont.Normal)
    doc=QTextDocument();doc.setUndoRedoEnabled(False);doc.setDefaultFont(font);doc.setDocumentMargin(max(5,(style.border+style.shadow)*scale+3))
    doc.setPlainText(text)
    cursor=QTextCursor(doc);cursor.select(QTextCursor.Document)
    char=QTextCharFormat();char.setForeground(QColor(style.color))
    if style.border>0:char.setTextOutline(QPen(QColor(style.outline),style.border*2*scale,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    cursor.mergeCharFormat(char)
    block=doc.firstBlock()
    while block.isValid():
        rtl=style.textOrder!='legacy' and (style.direction=='rtl' or (style.direction=='auto' and bool(re.search('[\u0590-\u08ff]',block.text()))))
        fmt=QTextBlockFormat();fmt.setAlignment(Qt.AlignHCenter);fmt.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        QTextCursor(block).setBlockFormat(fmt);block=block.next()
    option=doc.defaultTextOption();option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere);doc.setDefaultTextOption(option)
    doc.setTextWidth(max(50,width*.92));doc.documentLayout().documentSize()
    doc.setTextWidth(min(max(50,width*.92),math.ceil(doc.idealWidth())+2))
    doc.documentLayout().documentSize()
    return doc

def paint_caption(painter,doc,style,scale=1.):
    # Qt's text outline is stroked over its fill. Lalezar has narrow counters:
    # drawing that once eats the white face. Match Android: outline, then fill.
    if style.shadow>0:
        shadow=doc.clone();cursor=QTextCursor(shadow);cursor.select(QTextCursor.Document)
        fmt=QTextCharFormat();fmt.setForeground(QColor(style.shadowColor));fmt.setTextOutline(QPen(QColor(style.shadowColor),style.border*2*scale))
        cursor.mergeCharFormat(fmt);painter.save();painter.translate(style.shadow*scale,style.shadow*scale);shadow.drawContents(painter);painter.restore()
    doc.drawContents(painter)
    face=doc.clone();cursor=QTextCursor(face);cursor.select(QTextCursor.Document)
    fmt=QTextCharFormat();fmt.setForeground(QColor(style.color));fmt.setTextOutline(QPen(Qt.NoPen))
    cursor.mergeCharFormat(fmt);face.drawContents(painter)

class SubtitleLayer(QWidget):
    moved=Signal(float,float)
    editFinished=Signal(bool)
    def __init__(self,owner,style):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground);self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName('subtitleOverlay');self.style=style;self.text='';self.video=QRect();self.editing=False
        self.doc=None;self.drag=None;self.original=None;self.active=False;self.safe=QRect();self.layout_valid=False
        self.obstruction_progress=0.
        self.normal_top=self.clear_top=0
        self.winId();self.windowHandle().setTransientParent(owner)
    def setText(self,text):
        if text!=self.text:self.text=text;self.relayout()
    def configure(self,video,active,obstruction=None,progress=1.):
        safe=QRect(video)
        if obstruction is not None and safe.intersects(obstruction):
            safe.setBottom(min(safe.bottom(),obstruction.top()-12))
        changed=video!=self.video or safe!=self.safe;self.video=video;self.safe=safe
        self.active=active
        self.obstruction_progress=progress if obstruction is not None else 0.
        if changed:self.relayout()
        elif self.layout_valid:self.move(self.x(),self.caption_top())
        self.setVisible(bool(active and self.layout_valid and (self.text or self.editing)))
    def caption_top(self):
        return round(self.normal_top+(self.clear_top-self.normal_top)*self.obstruction_progress)
    def relayout(self):
        self.layout_valid=False
        if self.video.isEmpty() or self.safe.isEmpty():self.hide();return
        value=self.text or ('Subtitle — drag to move' if self.editing else '')
        inset=max(4,round(self.video.height()*.015))
        picture=self.video.adjusted(inset,inset,-inset,-inset)
        allowed=self.safe.adjusted(inset,inset,-inset,-inset)
        if allowed.isEmpty():self.hide();return
        scale=1.
        for _ in range(8):
            self.doc=caption_document(value,self.style,allowed.width(),self.video.height()*scale,minimum_scale=0)
            size=self.doc.size().toSize();width=size.width()+4;height=size.height()+4
            if width<=allowed.width() and height<=allowed.height():break
            scale*=min(allowed.width()/width,allowed.height()/height)*.95
        width=min(width,allowed.width());height=min(height,allowed.height())
        x=self.video.x()+self.video.width()*self.style.x/100-width/2
        # Anchor the bottom of the entire cue; extra lines grow upward.
        y=self.video.y()+self.video.height()*self.style.y/100-height
        x=max(allowed.left(),min(x,allowed.right()+1-width))
        self.normal_top=max(picture.top(),min(y,picture.bottom()+1-height))
        self.clear_top=max(allowed.top(),min(y,allowed.bottom()+1-height))
        self.setGeometry(round(x),self.caption_top(),width,height);self.layout_valid=True;self.update()
        self.setVisible(bool(self.active and value))
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode_Source);painter.fillRect(self.rect(),Qt.transparent);painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        if QColor(self.style.background).alpha()>0:
            painter.setPen(Qt.NoPen);painter.setBrush(QColor(self.style.background));painter.drawRoundedRect(self.rect(),7,7)
        if self.doc:paint_caption(painter,self.doc,self.style,self.video.height()/720.)
        if self.editing:
            painter.fillRect(self.rect(),QColor(30,30,40,50))
            painter.setPen(QPen(QColor('#B2A1FF'),1,Qt.DashLine));painter.setBrush(Qt.NoBrush);painter.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),6,6)
    def edit(self):
        self.original=(self.style.x,self.style.y);self.editing=True
        self.setWindowFlag(Qt.WindowTransparentForInput,False);self.setWindowFlag(Qt.WindowDoesNotAcceptFocus,False)
        self.setAttribute(Qt.WA_ShowWithoutActivating,False);self.setCursor(Qt.OpenHandCursor)
        self.relayout();self.show();self.raise_();self.activateWindow();self.setFocus()
        self.setToolTip(tr('drag_the_subtitle_enter_to_save_esc__c9f431'))
    def finish(self,save=True):
        if not self.editing:return
        if not save and self.original:self.style.x,self.style.y=self.original
        self.editing=False;self.drag=None;self.releaseMouse();self.unsetCursor()
        self.setWindowFlag(Qt.WindowTransparentForInput,True);self.setWindowFlag(Qt.WindowDoesNotAcceptFocus,True)
        self.setAttribute(Qt.WA_ShowWithoutActivating);self.relayout();self.editFinished.emit(save)
    def mousePressEvent(self,event):
        if self.editing and event.button()==Qt.LeftButton:
            self.drag=event.globalPosition().toPoint()-self.pos();self.setCursor(Qt.ClosedHandCursor);self.grabMouse()
    def mouseMoveEvent(self,event):
        if self.drag is None:return
        point=event.globalPosition().toPoint()-self.drag
        self.style.x=max(0,min(100,(point.x()+self.width()/2-self.video.x())/self.video.width()*100))
        self.style.y=max(0,min(100,(point.y()+self.height()-self.video.y())/self.video.height()*100))
        self.relayout()
    def mouseReleaseEvent(self,event):
        if self.drag is not None:
            self.drag=None;self.releaseMouse();self.setCursor(Qt.OpenHandCursor);self.moved.emit(self.style.x,self.style.y)
    def mouseDoubleClickEvent(self,event):self.finish(True)
    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:self.finish(False)
        elif event.key() in (Qt.Key_Return,Qt.Key_Enter):self.finish(True)
        else:super().keyPressEvent(event)

class SubtitlePreview(QWidget):
    def __init__(self,style):super().__init__();self.style=style;self.setMinimumHeight(100)
    def paintEvent(self,event):
        painter=QPainter(self);painter.fillRect(self.rect(),QColor('#080B10'))
        doc=caption_document('پس تو مأمور FBI نیستی؟\nHello — سلام',self.style,self.width(),400)
        painter.translate((self.width()-doc.size().width())/2,(self.height()-doc.size().height())/2);paint_caption(painter,doc,self.style,400/720.)

class SubtitleOrderDialog(QDialog):
    chosen=Signal(str)
    def __init__(self,text,style):
        super().__init__();self.setWindowTitle(tr('subtitle_text_order_dee3ba'));self.setAttribute(Qt.WA_DeleteOnClose)
        layout=QVBoxLayout(self);intro=QLabel(tr('choose_the_correct_reading_order_sav_dfb40f'));layout.addWidget(intro)
        for mode,title in [('standard',tr('standard_unicode_e17159')),('legacy',tr('legacy_mixed_text_ea68df'))]:
            preview=QLabel();preview.setMinimumHeight(85)
            doc=caption_document(text,replace(style,textOrder=mode),500,400)
            from PySide6.QtGui import QPixmap
            pix=QPixmap(510,100);pix.fill(QColor('#080B10'));p=QPainter(pix);p.translate((510-doc.size().width())/2,10);paint_caption(p,doc,style,400/720.);p.end();preview.setPixmap(pix);layout.addWidget(preview)
            button=QPushButton(title);button.clicked.connect(lambda checked=False,m=mode:(self.chosen.emit(m),self.accept()));layout.addWidget(button)
        later=QPushButton(tr('decide_later_892c45'));later.clicked.connect(self.reject);layout.addWidget(later)

class SubtitleFontChoice(SettingsCombo):
    pass

class SubtitleSettings(QWidget):
    changed=Signal(object)
    def __init__(self,style):
        super().__init__();self.setWindowTitle(tr('subtitles_0ee695'));self.setLayoutDirection(QApplication.layoutDirection())
        self.style=replace(style)
        layout=QVBoxLayout(self);layout.setContentsMargins(20,18,20,18)
        self.preview=SubtitlePreview(self.style);layout.addWidget(self.preview)
        tabs=PanelTabs();layout.addWidget(tabs)
        def page(title):
            scroll=QScrollArea();scroll.setObjectName('settingsScroll');scroll.setWidgetResizable(True)
            body=SettingsCard('','subtitles');form=QFormLayout();form.setVerticalSpacing(10);form.setRowWrapPolicy(QFormLayout.WrapAllRows);body.body.addLayout(form)
            scroll.setWidget(body);tabs.addTab(scroll,title);return form
        basic=page(tr('appearance_3907fa'));advanced=page(tr('advanced_9f088d'))
        basic.setRowWrapPolicy(QFormLayout.WrapAllRows);basic.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        def changed():self.preview.update();self.changed.emit(self.style)
        def number(form,label,key,low,high,step=1):
            field=SettingsNumber();field.setObjectName('subtitle-'+key);field.setRange(low,high);field.setSingleStep(step);field.setValue(getattr(self.style,key));field.setDecimals(1)
            field.valueChanged.connect(lambda value:(setattr(self.style,key,value),changed()));form.addRow(label,field)
        def color(form,label,key):
            button=QPushButton();button.setFixedSize(126,40);button.setAccessibleName(label)
            presets=None
            if key=='color':
                presets=SettingsCombo()
                presets.setObjectName('subtitleColorPreset')
                presets.setAccessibleName(label)
                for name,value in (
                    ('caption_purple','#8080FF'),('white_3495e7','#FFFFFF'),
                    ('yellow_19dd83','#FFFF00'),('caption_lavender','#B2A1FF'),
                    ('caption_mint','#80CBC4'),('caption_coral','#FFB4AB'),('caption_cyan','#00FFFF'),
                ):
                    sample=QPixmap(22,14);sample.fill(QColor(value))
                    presets.addItem(QIcon(sample),tr(name),QColor(value).name(QColor.HexArgb))
                presets.addItem(tr('caption_custom_color'),'')
                button.setToolTip(tr('caption_custom_color'))
            def sync_preset():
                if presets is not None:
                    index=presets.findData(QColor(getattr(self.style,key)).name(QColor.HexArgb))
                    presets.setCurrentIndex(index if index>=0 else presets.count()-1)
            def swatch():
                pix=QPixmap(76,20);pix.fill(QColor('#2B3447'));p=QPainter(pix)
                for x in range(0,76,5):
                    for y in range(0,20,5):
                        if (x//5+y//5)%2:p.fillRect(x,y,5,5,QColor('#536078'))
                p.fillRect(pix.rect(),QColor(getattr(self.style,key)));p.end();button.setIcon(QIcon(pix));button.setIconSize(pix.size())
            swatch();sync_preset()
            def apply(value):
                setattr(self.style,key,value.name(QColor.HexArgb));swatch();sync_preset();changed()
            def choose():
                value=QColorDialog.getColor(QColor(getattr(self.style,key)),self,label,QColorDialog.ShowAlphaChannel)
                if value.isValid():apply(value)
                else:sync_preset()
            button.clicked.connect(choose)
            if presets is None:
                form.addRow(label,button)
                return
            def select_preset(index):
                value=presets.itemData(index)
                if value:apply(QColor(value))
                else:choose()
            presets.activated.connect(select_preset)
            row=QHBoxLayout();row.addWidget(presets,1);row.addWidget(button)
            form.addRow(label,row)
        face=SubtitleFontChoice();face.setObjectName('subtitleFontCombo')
        for label,family in [('Vazirmatn','Vazirmatn'),(tr('rounded_dots_font'),'Vazirmatn RD'),(tr('system_font'),QApplication.font().family()),(tr('classic_serif'),'Times New Roman'),('Lalezar-Regular.ttf','Lalezar')]:face.addItem(label,family)
        if face.findData(self.style.font)<0:face.addItem(self.style.font,self.style.font)
        face.setCurrentIndex(face.findData(self.style.font));face.currentIndexChanged.connect(lambda _:(setattr(self.style,'font',face.currentData()),changed()));basic.addRow(tr('subtitle_font'),face)
        color(basic,tr('subtitle_color'),'color')
        size=QSlider(Qt.Horizontal);size.setObjectName('subtitleSizeSlider');size.setRange(12,100);size.setValue(round(self.style.size));size.setAccessibleName(tr('subtitle_size'))
        def resize_caption(value):self.style.size=value;size.setToolTip(str(value)+' px');changed()
        size.valueChanged.connect(resize_caption);basic.addRow(tr('subtitle_size'),size)
        number(advanced,tr('bottom_anchor_84ec25'),'y',0,100);number(advanced,tr('horizontal_anchor_fa366c'),'x',0,100)
        align=QWidget();grid=QVBoxLayout(align);grid.setContentsMargins(0,0,0,0)
        for row,y in enumerate((0.,50.,98.0555556)):
            line=QHBoxLayout();grid.addLayout(line)
            for col,x in enumerate((0.,50.,100.)):
                label=('Top','Middle','Bottom')[row]+' '+('left','center','right')[col]
                button=QPushButton(translate(label));button.setMinimumWidth(0)
                def position(checked=False,x=x,y=y):
                    self.style.x=x;self.style.y=y;changed()
                    # Keep numeric anchors in sync with the alignment presets.
                    for label,key in ((tr('bottom_anchor_84ec25'),'y'),(tr('horizontal_anchor_fa366c'),'x')):
                        for i in range(advanced.rowCount()):
                            item=advanced.itemAt(i,QFormLayout.LabelRole)
                            if item and isinstance(item.widget(),QLabel) and item.widget().text()==label:
                                advanced.itemAt(i,QFormLayout.FieldRole).widget().setValue(getattr(self.style,key))
                button.clicked.connect(position);line.addWidget(button)
        advanced.addRow(tr('alignment_9d5978'),align)
        label=QLabel(tr('default_lalezar_white_bottom_center__1a7cf5'));label.setWordWrap(True);advanced.addRow(label)
        number(advanced,tr('outline_width_ce0443'),'border',0,8,.2);color(advanced,tr('outline_color_375b9b'),'outline');number(advanced,tr('shadow_distance_4dd904'),'shadow',0,12,.5);color(advanced,tr('shadow_color_opacity_e64d11'),'shadowColor');color(advanced,tr('background_opacity_3bf240'),'background')
        direction=SettingsCombo()
        for title,key in [(tr('automatic_d461a4'),'auto'),(tr('right_to_left_909fb8'),'rtl'),(tr('left_to_right_d6c332'),'ltr')]:direction.addItem(title,key)
        direction.setCurrentIndex(max(0,direction.findData(self.style.direction)));direction.currentIndexChanged.connect(lambda _:(setattr(self.style,'direction',direction.currentData()),changed()));advanced.addRow(tr('paragraph_direction_f75b55'),direction)
        order=SettingsCombo();order.addItem(tr('standard_unicode_e17159'),'standard');order.addItem(tr('legacy_mixed_text_ea68df'),'legacy');order.setCurrentIndex(max(0,order.findData(self.style.textOrder)));order.currentIndexChanged.connect(lambda _:(setattr(self.style,'textOrder',order.currentData()),changed()));advanced.addRow(tr('text_order_c69361'),order)
        ass=QCheckBox(tr('keep_original_ass_styling_981770'));ass.setChecked(self.style.nativeAss);ass.toggled.connect(lambda value:(setattr(self.style,'nativeAss',value),changed()));advanced.addRow(ass)
        help=QLabel(tr('move_with_the_mouse_player_menu_move_07f00b'));help.setWordWrap(True);layout.addWidget(help)
