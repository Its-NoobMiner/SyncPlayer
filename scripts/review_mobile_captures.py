"""Make contact sheets from only the current successful physical-device run."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

qa = Path(__file__).resolve().parents[1] / 'qa'
report = json.loads((qa / 'android-mobile-player.json').read_text())
assert report['passed'], 'Review captures only after a successful run'
font = ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf', 18)
names = report['screenshots']
for start in range(0, len(names), 10):
    sheet = Image.new('RGB', (1600, 820), (17, 23, 34))
    draw = ImageDraw.Draw(sheet)
    for index, name in enumerate(names[start:start + 10]):
        capture = Image.open(qa / f'mobile-{name}.png').convert('RGB')
        capture.thumbnail((310, 365))
        x, y = index % 5 * 320, index // 5 * 410
        sheet.paste(capture, (x + (320 - capture.width) // 2, y + 35))
        draw.text((x + 5, y + 5), name, font=font, fill='white')
    sheet.save(qa / f'mobile-11004-review-{start // 10 + 1}.png')
print(f'Prepared {len(names)} current captures for visual review')
