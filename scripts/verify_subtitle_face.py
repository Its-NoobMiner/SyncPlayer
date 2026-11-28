"""Lalezar's white face must remain intact under an outline, as on Android."""
import json,sys
from dataclasses import replace
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase,QImage,QColor,QPainter,QFontInfo
from syncplayer.subtitles import SubtitleStyle,caption_document,paint_caption
app=QApplication([])
font=QFontDatabase.addApplicationFont(str(ROOT/'assets/Lalezar-Regular.ttf'))
assert QFontDatabase.applicationFontFamilies(font)==['Lalezar']
style=SubtitleStyle(shadow=0)
text='پس تو مأمور FBI نیستی؟\nصدای من رو می‌شنوی؟'
def render(mode):
    current=replace(style,border=0) if mode=='reference' else style
    doc=caption_document(text,current,1000,720)
    assert QFontInfo(doc.defaultFont()).family()=='Lalezar'
    image=QImage(1100,180,QImage.Format_ARGB32);image.fill(QColor('#080B10'))
    painter=QPainter(image)
    if mode=='after':paint_caption(painter,doc,current)
    else:doc.drawContents(painter)
    painter.end();image.save(str(ROOT/f'qa/lalezar-{mode}.png'))
    return sum(image.pixelColor(x,y).red()>235 and image.pixelColor(x,y).green()>235 and image.pixelColor(x,y).blue()>235 for y in range(image.height()) for x in range(image.width()))
before,after,reference=(render(mode) for mode in ('before','after','reference'))
assert after>=reference*.95,(before,after,reference)
assert after>before*1.5,(before,after,reference)
(ROOT/'qa/subtitle-face.json').write_text(json.dumps(dict(passed=True,font='Lalezar Regular',before_white_pixels=before,after_white_pixels=after,unoutlined_white_pixels=reference,method='stroke then fill; no synthetic bold'),indent=2))
print('PASS: Lalezar white glyph coverage preserved under outline',before,after,reference)
