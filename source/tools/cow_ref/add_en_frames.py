
import io
import plistlib
import re
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'build'))
import port_gl_units as p

TFA = ROOT / 'build/out/cow_ref/res/image/ui/tfa'
SRC = ('exvius-data-010.zip', 'native/en/sd/resources/Ver162_resources_tutorial.cpk')
WANT = [('quest_ext3', 'tuto_help_icon1.png', 'tuto_help_icon1.png'),
        ('quest_ext3', 'tuto_help_icon2.png', 'tuto_help_icon2.png'),
        ('quest2', 'quest_event_countdownbg.png', 'tfa_countdownbg.png'),
        ('quest2', 'rule_icon1.png', 'tfa_rule_icon1.png'),
        ('quest2', 'rule_icon2.png', 'tfa_rule_icon2.png')]


def nums(s):
    return [int(v) for v in re.findall(r'-?\d+', s)]


def crop(sheet_png, f):
    x, y, w, h = nums(f['frame'])
    rot = f.get('rotated', False)
    c = sheet_png.crop((x, y, x + (h if rot else w), y + (w if rot else h)))
    if rot:
        c = c.rotate(90, expand=True)
    sw, sh = nums(f['sourceSize'])
    full = Image.new('RGBA', (sw, sh))
    ox, oy = nums(f['sourceColorRect'])[:2]
    full.paste(c, (ox, oy))
    return full


def main():
    plist_path, png_path = TFA / 'tfa.plist', TFA / 'tfa.png'
    pl = plistlib.loads(plist_path.read_bytes())
    todo = [w for w in WANT if w[2] not in pl['frames']]
    if not todo:
        print('already present')
        return
    with zipfile.ZipFile(p._GL_RELEASE / SRC[0]) as z:
        raw = z.read(SRC[1])
    names = {f'{s}.plist' for s, _, _ in todo} | {f'{s}.png' for s, _, _ in todo}
    _, ms, _ = p.read_cpk(raw, lambda n, d: d == 'image/ui/quest' and n in names)
    files = {}
    for m in ms:
        body = m['body']
        try:
            body = p.crilayla_decompress(body)
        except Exception:
            pass
        files[m['name']] = body
    sheet = Image.open(png_path).convert('RGBA')
    pieces = []
    for s, src, dst in todo:
        spl = plistlib.loads(files[f'{s}.plist'])
        pieces.append((dst, crop(Image.open(io.BytesIO(files[f'{s}.png'])).convert('RGBA'), spl['frames'][src])))
    y0 = sheet.height + 2
    out = Image.new('RGBA', (max(sheet.width, sum(i.width + 2 for _, i in pieces)), y0 + max(i.height for _, i in pieces)))
    out.paste(sheet, (0, 0))
    x = 0
    for dst, im in pieces:
        out.paste(im, (x, y0))
        pl['frames'][dst] = {'frame': f'{{{{{x},{y0}}},{{{im.width},{im.height}}}}}', 'offset': '{0,0}',
                             'rotated': False, 'sourceColorRect': f'{{{{0,0}},{{{im.width},{im.height}}}}}',
                             'sourceSize': f'{{{im.width},{im.height}}}'}
        x += im.width + 2
    assert out.width <= 2048 and out.height <= 2048, out.size
    pl['metadata']['size'] = f'{{{out.width},{out.height}}}'
    pl['metadata'].pop('smartupdate', None)
    out.save(png_path)
    plist_path.write_bytes(plistlib.dumps(pl))
    print('added', [d for _, _, d in todo], 'size', out.size)


if __name__ == '__main__':
    main()
