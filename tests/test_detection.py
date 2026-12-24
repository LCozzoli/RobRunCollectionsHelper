"""Recognition on the sample screenshots: the expected objects in the expected zones, also with every panel title
and tab caption painted over (the bag and the trunk are found from their slots, whatever the game language).
Items whose icon changes with the stack size must be recognized in every form."""
import json, sys, time
try:  # Windows writes redirected output in cp1252, which lacks some characters
    sys.stdout.reconfigure(encoding='utf-8', errors='replace'); sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except AttributeError:
    pass
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC, SAMPLES, OUT = ROOT/'src', ROOT/'tests'/'samples', ROOT/'tests'/'output'
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(SRC))
from detector import Detector

EXPECTED = json.loads((SAMPLES/'expected.json').read_text(encoding='utf-8'))


def identity(result):
    return {'objects': sorted([d.item['id'], d.location] for d in result.detections), 'zones': result.zone_labels}


def without_titles(path, result):
    """The same capture with the text above each grid painted over."""
    image = Image.open(path).convert('RGB')
    draw = ImageDraw.Draw(image)
    for key, (x1, y1, x2, y2) in result.zones.items():
        scale = (x2-x1)/373
        vehicle = result.zone_labels.get(key) == 'Car trunk'
        top = y1-round((62 if vehicle else 0)*scale)
        draw.rectangle((x1, top-round(48*scale), x2, top-round(4*scale)), fill=(44, 45, 44))
        if vehicle:  # tab captions, keeping the lime active tab
            draw.rectangle((x1+round(20*scale), top+round(16*scale), x1+round(60*scale), top+round(36*scale)), fill=(181, 230, 50))
            draw.rectangle((x1+round(95*scale), top+round(16*scale), x1+round(170*scale), top+round(36*scale)), fill=(40, 40, 40))
    blank = OUT/(path.stem+'-no-text.jpg')
    image.save(blank, quality=92)
    return blank


def with_icons(path, box, icons):
    """The same capture with (icon, column, row, rows) drawn in the empty slots of a grid, at the game's scale."""
    image = Image.open(path).convert('RGB')
    pitch, scale = (box[2]-box[0])/6, (box[2]-box[0])/373*.406
    for name, column, row, rows in icons:
        with Image.open(SRC/'data'/'icons'/f'{name}.png') as source:
            icon = source.convert('RGBA')
        icon = icon.resize((round(icon.width*scale), round(icon.height*scale)), Image.Resampling.LANCZOS)
        image.paste(icon, (round(box[0]+(column+.5)*pitch-icon.width/2), round(box[1]+(row+rows/2)*pitch-icon.height/2)), icon)
    return image


detector = Detector(SRC/'data')
report, total = [], 0.
for name, expected in EXPECTED.items():
    path = SAMPLES/name
    started = time.perf_counter()
    result = detector.analyze(path)
    seconds = time.perf_counter()-started
    total += seconds
    assert identity(result) == expected, f'{name}: {identity(result)} != {expected}'
    blank = without_titles(path, result)
    try:
        assert identity(detector.analyze(blank)) == expected, f'{name}: result depends on the titles'
    finally:
        blank.unlink()
    print(f'PASS: {name:<20} {len(expected["objects"]):>2} objects  {seconds:.2f} s', flush=True)
    report.append({'sample': name, 'objects': len(expected['objects']), 'seconds': round(seconds, 2)})
# Every form of the items that look different once stacked, and the redrawn toy_3, in an empty trunk.
stacked = {key: [key, *item['stack_icons']] for key, item in detector.items.items() if item.get('stack_icons')}
assert set(stacked) == {'alcohol_box_1', 'car_spare_parts_1', 'jewelry_pouch_1'}
path = SAMPLES/'trunk_1080.jpg'
icons = [(name, column, row, 1) for row, names in enumerate(stacked.values()) for column, name in enumerate(names)]
result = detector.analyze(with_icons(path, detector.analyze(path).zones['trunk'], icons+[('toy_3', 4, 0, 2)]))
wanted = sorted([(key, (column, row, 1, 1)) for row, (key, names) in enumerate(stacked.items()) for column in range(len(names))]
                +[('toy_3', (4, 0, 1, 2))])
found = sorted((d.item['id'], d.cells) for d in result.detections)
assert found == wanted, f'stacked icons: {found} != {wanted}'
print(f'PASS: stacked icons        {len(found):>2} objects', flush=True)
(OUT/'test_detection.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(f'ALL DETECTION CHECKS PASSED  ({total:.2f} s for {len(EXPECTED)} screenshots)', flush=True)
