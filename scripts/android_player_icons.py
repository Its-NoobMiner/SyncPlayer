"""Generate Android vectors from the exact SVGs used by the desktop player."""
import sys,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'android/app/build/generated/sharedResources/drawable'
out.mkdir(parents=True,exist_ok=True)
NS='http://schemas.android.com/apk/res/android';ET.register_namespace('android',NS)
def attr(**values):return {f'{{{NS}}}{k}':str(v) for k,v in values.items()}
def walk(node,inherited,vector):
    style={**inherited,**node.attrib};tag=node.tag.rsplit('}',1)[-1];path=None
    f=lambda key,default=0:float(style.get(key,default))
    if tag=='path':path=style['d'].replace('0 0013 0','0 0 0 13 0')
    elif tag in ('circle','ellipse'):
        x,y=f('cx'),f('cy');rx=f('r') if tag=='circle' else f('rx');ry=f('r') if tag=='circle' else f('ry')
        path=f'M{x-rx},{y}a{rx},{ry} 0 1 0 {rx*2},0a{rx},{ry} 0 1 0 {-rx*2},0'
    elif tag=='rect':
        x,y,w,h=f('x'),f('y'),f('width'),f('height');rx=min(f('rx'),w/2,h/2)
        path=f'M{x+rx},{y}H{x+w-rx}Q{x+w},{y} {x+w},{y+rx}V{y+h-rx}Q{x+w},{y+h} {x+w-rx},{y+h}H{x+rx}Q{x},{y+h} {x},{y+h-rx}V{y+rx}Q{x},{y} {x+rx},{y}Z'
    if path:
        color=lambda key,default:'#00000000' if style.get(key,default)=='none' else '#FF'+style.get(key,default).lstrip('#')
        ET.SubElement(vector,'path',attr(pathData=path,fillColor=color('fill','none'),strokeColor=color('stroke','#d1d1d6'),strokeWidth=style.get('stroke-width','1.5'),strokeLineCap=style.get('stroke-linecap','round'),strokeLineJoin=style.get('stroke-linejoin','round')))
    for child in node:walk(child,style,vector)
for source in (ROOT/'assets/icons').glob('*.svg'):
    svg=ET.parse(source).getroot();vector=ET.Element('vector',attr(width='24dp',height='24dp',viewportWidth=24,viewportHeight=24));walk(svg,{},vector)
    ET.ElementTree(vector).write(out/('sp_'+source.stem+'.xml'),encoding='utf-8',xml_declaration=True)
print('Android vectors generated from canonical player SVGs')
