import sys, io, base64, json, hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path.home() / '.claude/skills/game-image-text-translate/scripts'))
from _common import *
from PIL import Image, ImageDraw, ImageFont, ImageFilter

H = Path(__file__).resolve().parent
ROOT = H.parents[3]
RAW, ER, OUT = ROOT / 'build/out/world_icon/raw', ROOT / 'build/out/world_icon/er', ROOT / 'build/out/world_icon'
FONT = str(Path.home() / 'AppData/Local/Microsoft/Windows/Fonts/GmarketSansBold.otf')
SIZE, SW, W, HT, BAND = 18, 2, 166, 112, 82
SRC = {1: ('new1st_off.png', '1st season ラピス編', (69, 7)), 3: ('new2nd_off.png', '2nd season パラデイア編', (69, 7)),
       4: ('new3rd_off.png', '3rd season 異界編', (69, 11)), 6: ('new4th2_off.png', '4th season リヴォーニア編 -2-', (159, 7)),
       7: ('homeBanner_02_FFBE5th.png', 'ワールド', None)}


def erase(name, ja):
    dst = ER / name
    if dst.exists():
        return Image.open(dst).convert('RGBA')
    s = Image.open(RAW / name).convert('RGBA')
    p = (f"Edit this game UI image. Remove the text '{ja}' and the thin horizontal divider lines next to it completely, and restore "
         "what is behind them (background, artwork). Do not add any new text. Keep everything else exactly the same: characters, "
         "colors, size, position. Output only the edited image.")
    m = chat(IMG_MODEL, p, on_dark(s))
    u = m['images'][0]['image_url']['url']
    g = Image.open(io.BytesIO(base64.b64decode(u.split(',', 1)[1]))).convert('RGB').resize(s.size, Image.LANCZOS)
    oa = np.array(s); a = oa[..., 3:4]
    ER.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.concatenate([np.where(a >= 200, np.array(g), oa[..., :3]), a], 2).astype('uint8'), 'RGBA').save(dst)
    return Image.open(dst).convert('RGBA')


def band(img):
    a = np.array(img.convert('RGB')).astype(float)
    k = np.ones(HT); k[BAND + 1:] = 0.42; k[BAND - 1], k[BAND] = 0.80, 0.55
    dark = np.array([18.0, 18.0, 26.0])
    a = a * k[:, None, None] + dark * (1 - k)[:, None, None] * 0.6
    return Image.fromarray(a.clip(0, 255).astype('uint8'), 'RGB').convert('RGBA')


def label(img):
    f = ImageFont.truetype(FONT, SIZE); ko = '월드'
    l, t, r, b = f.getbbox(ko, stroke_width=SW)
    pos = (W / 2 - (l + r) / 2, 100 - (t + b) / 2)
    glow = Image.new('RGBA', img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).text(pos, ko, font=f, fill=(70, 150, 255, 255), stroke_width=SW + 2, stroke_fill=(70, 150, 255, 255))
    glow = glow.filter(ImageFilter.GaussianBlur(2))
    layer = Image.new('RGBA', img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(pos, ko, font=f, fill=(205, 238, 255, 255), stroke_width=SW, stroke_fill=(20, 70, 140, 255))
    out = img.copy(); out.alpha_composite(glow); out.alpha_composite(layer)
    return out


def main():
    base = Image.open(RAW / 'homeBanner_02.png').convert('RGBA')
    made = {5: Image.open(H / 'homeBanner_02.png').convert('RGBA')}
    for w, (name, ja, crop) in SRC.items():
        e = erase(name, ja)
        if crop:
            x, y = crop
            e = band(e.crop((x, y, x + W, y + HT)))
        out = label(e); out.putalpha(base.getchannel('A'))
        made[w] = out
    man_p = H / 'manifest.json'; man = json.loads(man_p.read_text(encoding='utf-8'))
    for w, im in sorted(made.items()):
        n = f'homeBanner_02_w{w}.png'; im.save(H / n)
        man[n] = {'ja': 'ワールド', 'ko': '월드', 'cpk': 'campaign_ui.cpk', 'world': w,
                  'sha256': hashlib.sha256((H / n).read_bytes()).hexdigest(),
                  'method': 'make_world_icons.py (jp_ui_override.js picks it by state/world_icon.txt)'}
    man_p.write_text(json.dumps(man, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    S = 3; sheet = Image.new('RGB', (len(made) * (W * S + 10) + 10, HT * S + 20), (40, 40, 50))
    for i, (w, im) in enumerate(sorted(made.items())):
        j = im.resize((W * S, HT * S), Image.LANCZOS); sheet.paste(j, (10 + i * (W * S + 10), 10), j)
    sheet.save(OUT / 'sheet_final.png'); print('made', sorted(made), '->', OUT / 'sheet_final.png')


if __name__ == '__main__':
    main()
