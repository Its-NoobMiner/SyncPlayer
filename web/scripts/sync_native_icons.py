"""Bring the verified native QML icon paths into the web icon symbol library.

Run from any directory: python web/scripts/sync_native_icons.py
Only known SVG source icons are used, and the source files are not edited.
"""
from pathlib import Path
from xml.etree import ElementTree as ET
import re

project = Path(__file__).resolve().parents[2]
index = project / 'web' / 'index.html'
mapping = {
    'play': 'play', 'pause': 'pause', 'settings': 'settings',
    'globe': 'globe', 'mic': 'microphone', 'headphones': 'headphones',
    'volume': 'volume', 'muted': 'mute', 'fullscreen': 'fullscreen',
    'caption': 'subtitles', 'audio': 'audio', 'folder': 'open',
    'refresh': 'sync', 'back': 'back', 'forward': 'forward',
    'menu': 'menu', 'check': 'check', 'wifi': 'network',
}
text = index.read_text(encoding='utf-8')
for icon, native_name in mapping.items():
    svg = ET.parse(project / 'assets' / 'icons' / f'{native_name}.svg').getroot()
    for node in svg.iter():
        for attribute in ('stroke', 'fill'):
            if node.get(attribute, '').lower() == '#d1d1d6':
                node.set(attribute, 'currentColor')
    attributes = {key: value for key, value in svg.attrib.items() if key not in ('viewBox',)}
    parts = ['<symbol id="i-' + icon + '" viewBox="0 0 24 24"']
    for key, value in attributes.items():
        parts.append(f' {key}="{value}"')
    parts.append('>')
    for child in svg:
        parts.append(ET.tostring(child, encoding='unicode').replace('ns0:', '').replace('xmlns:ns0="http://www.w3.org/2000/svg" ', ''))
    parts.append('</symbol>')
    symbol = ''.join(parts)
    pattern = r'<symbol id="i-' + re.escape(icon) + r'"[^>]*>.*?</symbol>'
    text, found = re.subn(pattern, lambda _: symbol, text, count=1, flags=re.S)
    if found != 1:
        raise RuntimeError(f'Cannot locate web icon: {icon}')
index.write_text(text, encoding='utf-8')
print('Synced', len(mapping), 'original app icons from assets/icons/')
