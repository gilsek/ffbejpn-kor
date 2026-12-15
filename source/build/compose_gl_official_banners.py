# GL 공식 원본 배너 13장 합성 (640x320, Pillow) - v2
# 소스: build/out/gl_official_sources/ (공식 3D CG·페인팅 VC·픽셀 비네트 VC만, AI 생성 0%)
# 프레임: 99100018_list.png 공식 금박 테두리 추출 + 상단 밴드를 상하 반전해 하단 밴드 교체(원본 텍스트 찌꺼기 0)
# 로고: 99100018_list.png 공식 FFBE 한국어 로고 연결 컴포넌트 추출 (픽업 줄 컴포넌트만 제거, 행 컷오프 없음)
# 폰트: TT_RodinCattleya-B.ttf (공식 한국어 폰트, 한글 글리프 포함 확인)
# 레이아웃: L(좌 로고·우 캐릭터·우하단 이름판) / R(우 로고·좌 캐릭터·좌하단 이름판) / C(좌 로고·우 캐릭터 65%·좌하단 이름판)
# 엘레나: 성광의 엘레나 LB 무비(.usm)에서 ffmpeg 10시점 샘플링 결과 2.4s 컷에 눈·코·입 전체 얼굴 존재 -> cg_t02 사용(파일 없으면 ElenaRE_cg1 폴백, 이름 동일 캐릭터라 일치 유지)
# 출력: build/out/gl_official_composed/ 13장 + preview_13.jpg (3열 그리드)
# 실행: python -I -X utf8 build/compose_gl_official_banners.py
# v3 마감: 금박 프레임 밴드 재구축+내부 클리핑(끊김/삐져나옴 0) / 미러 연장 배경+글로우·빛줄기·입자 / 이름판 백플레이트+광선 / 픽셀 2배 정수배
import os
import random
from collections import deque

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "build", "out", "gl_official_sources")
REF = os.path.join(ROOT, "build", "out", "jp_offline", "engine", "static",
                   "client", "files", "ko", "season_art", "99100018_list.png")
FONT = os.path.join(ROOT, "build", "out", "ios_stage", "fonts", "TT_RodinCattleya-B.ttf")
OUT = os.path.join(ROOT, "build", "out", "gl_official_composed")
W, H = 640, 320
VC_INNER = (15, 34, 177, 240)  # VC 카드 금박 액자 안쪽 순수 장면 (192x256 기준, 실측 검증)
# 공식 프레임 실측 (99100018): 외곽 (31,16)-(609,304), 내부 개구부 (40,24)-(600,296)
FRAME_OUTER = (31, 16, 609, 304)
FRAME_INNER = (40, 24, 600, 296)


def load(name):
    return Image.open(os.path.join(SRC, name)).convert("RGB")


# ---------- 공식 금박 프레임 재구축 (99100018 깨끗한 직선 구간 스트레치) ----------
def extract_frame():
    """v2의 금박 픽셀 마스크 추출은 어두운 금박·안쪽 검정선에서 끊김이 생겼다.
    v3: 깨끗한 상단 직선 밴드(300px)를 전폭으로, 좌측 직선 밴드를 전고로 스트레치해
    끊김 없는 4면을 만들고, 우하단 모서리 휘장만 금박 마스크로 추출해 좌우 대칭 이식한다."""
    ref = Image.open(REF).convert("RGBA")
    fw, fh = ref.size
    ox0, oy0, ox1, oy1 = FRAME_OUTER
    ix0, iy0, ix1, iy1 = FRAME_INNER
    frame = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    # 상단 직선 밴드 x250-550,y16-24 (배지·머리카락 없는 깨끗 구간, 8px 단면 그대로) -> 전폭 스트레치
    top_seg = ref.crop((250, oy0, 550, iy0))
    top = top_seg.resize((ox1 - ox0, iy0 - oy0), Image.LANCZOS)
    frame.paste(top, (ox0, oy0))
    # 하단 밴드: 상단 밴드 상하 반전 (원본 하단 텍스트 찌꺼기 원천 차단)
    frame.paste(top.transpose(Image.FLIP_TOP_BOTTOM), (ox0, iy1))
    # 좌측 직선 밴드 x31-40,y80-220 (배지 아래 깨끗 구간) -> 전고 스트레치, 우측은 좌우 반전 사본
    left_seg = ref.crop((ox0, 80, ix0, 220))
    left = left_seg.resize((ix0 - ox0, iy1 - iy0), Image.LANCZOS)
    frame.paste(left, (ox0, iy0))
    frame.paste(left.transpose(Image.FLIP_LEFT_RIGHT), (ix1, iy0))
    # 하단 모서리 휘장: 우하단 금박 필리그리만 추출 (흰 텍스트·파란 장면 제외) + 작은 컴포넌트 제거
    patch_box = (ox1 - 84, iy1 - 66, ox1, iy1)  # (525,230)-(609,296)
    patch = ref.crop(patch_box)
    pw, ph = patch.size
    pp = patch.load()
    omask = Image.new("L", (pw, ph), 0)
    op = omask.load()
    for yy in range(ph):
        for xx in range(pw):
            r, g, b, _a = pp[xx, yy]
            if r > 105 and (r - b) > 26 and (g - b) > 8:  # 밝은 금박
                op[xx, yy] = 255
    visited = [[False] * pw for _ in range(ph)]
    for sy in range(ph):
        for sx in range(pw):
            if op[sx, sy] and not visited[sy][sx]:
                comp = []
                dq = deque([(sx, sy)])
                visited[sy][sx] = True
                while dq:
                    cx, cy = dq.popleft()
                    comp.append((cx, cy))
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < pw and 0 <= ny < ph and op[nx, ny] and not visited[ny][nx]:
                            visited[ny][nx] = True
                            dq.append((nx, ny))
                if len(comp) < 8:
                    for cx, cy in comp:
                        op[cx, cy] = 0
    orn = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    orn.paste(patch.convert("RGB"), (0, 0), omask)
    frame.alpha_composite(orn, (patch_box[0], patch_box[1]))
    frame.alpha_composite(orn.transpose(Image.FLIP_LEFT_RIGHT), (ox0, patch_box[1]))
    return frame


def clip_to_frame(base):
    """장면 전체를 프레임 내부 개구부로 정확히 클리핑. 프레임 바깥은 완전 투명(alpha=0)."""
    out = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ix0, iy0, ix1, iy1 = FRAME_INNER
    out.paste(base.crop(FRAME_INNER), (ix0, iy0))
    return out


# ---------- 공식 로고 추출 (99100018, 연결 컴포넌트 기반) ----------
def extract_logo():
    """FFBE 한국어 로고(FINAL FANTASY / 파이널 판타지 브레이브 엑스비어스 / BRAVE EXVIUS)를
    연결 컴포넌트로만 골라 픽업 줄 컴포넌트만 제거한다. 행 컷오프는 쓰지 않으므로
    BRAVE EXVIUS 하단 흰 외곽선까지 잘리지 않는다.
    소스 선정(실측): 99100001은 장식 문양이 로고-픽업 사이를 잇는 단일 컴포넌트로 합쳐지고,
    99100017은 우측 캐릭터가 BRAVE-픽업을 잇는 병합 컴포넌트가 생겨 분리 제거가 불가능하다.
    99100018만 로고 전체가 1개 컴포넌트, 픽업 줄이 별도 컴포넌트들로 깨끗이 분리된다
    (외곽선 사이 빈 행 3줄, 검은 채움 사이 12줄). 로컬 투명 한국어 로고 원본은 없어
    (window_logo 영문+배경 그라데이션, ffbe_logo_8th/9th 한 줄형+부가 문구, title 로고 백지 일러스트) 이를 쓴다.
    후보 마스크: 중성 검정 채움(max<90, 색범위<22) 또는 중성 흰 외곽선(min>175, 색범위<22).
    남색 배경·라벤더 광선은 색범위가 커서 후보에서 빠지므로 배경 잔해가 없다."""
    ref = Image.open(REF).convert("RGB")
    crop = ref.crop((74, 80, 286, 220))  # 로고 3줄 + 픽업 줄 전체 포함 (컴포넌트 분리용, 여유 4px 이상)
    w, h = crop.size
    px = crop.load()
    cand = Image.new("L", (w, h), 0)
    cp = cand.load()
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y][:3]
            mx, mn = max(r, g, b), min(r, g, b)
            if (mx < 90 and mx - mn < 22) or (mn > 175 and mx - mn < 22):
                cp[x, y] = 255
    # 연결 컴포넌트 수집 (10px 미만 스펙 제거)
    visited = [[False] * w for _ in range(h)]
    comps = []  # (miny, minx, maxy, maxx, [pixels])
    for sy in range(h):
        for sx in range(w):
            if cp[sx, sy] and not visited[sy][sx]:
                comp = []
                dq = deque([(sx, sy)])
                visited[sy][sx] = True
                minx = maxx = sx
                miny = maxy = sy
                while dq:
                    x, y = dq.popleft()
                    comp.append((x, y))
                    minx, maxx = min(minx, x), max(maxx, x)
                    miny, maxy = min(miny, y), max(maxy, y)
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if 0 <= nx < w and 0 <= ny < h and cp[nx, ny] and not visited[ny][nx]:
                            visited[ny][nx] = True
                            dq.append((nx, ny))
                if len(comp) >= 10:
                    comps.append((miny, minx, maxy, maxx, comp))
    # 세로 구간 겹침으로 줄(band) 클러스터링: 로고 3줄은 외곽선이 닿아 1개 band,
    # 픽업 줄은 다음 band. 로고 band(높이 60px 이상) 아래 최대 간격이 픽업과의 분리선이므로
    # 그 아래 band 컴포넌트만 제거하고 위는 전부 남긴다 (픽셀 행 절단 아님).
    comps.sort(key=lambda c: (c[0], c[1]))
    bands = []  # [top, bottom, [comp indices]]
    for i, (miny, _minx, maxy, _maxx, _c) in enumerate(comps):
        if bands and miny <= bands[-1][1]:
            bands[-1][1] = max(bands[-1][1], maxy)
            bands[-1][2].append(i)
        else:
            bands.append([miny, maxy, [i]])
    keep = set()
    last_keep_band = len(bands) - 1
    best_gap, best_at = -1, len(bands) - 1
    for i in range(len(bands) - 1):
        if bands[i][1] - bands[i][0] + 1 < 60:
            continue
        gap = bands[i + 1][0] - bands[i][1] - 1
        if gap > best_gap:
            best_gap, best_at = gap, i
    if bands:
        last_keep_band = best_at if best_gap >= 0 else len(bands) - 1
    for bi in range(last_keep_band + 1):
        keep.update(bands[bi][2])
    # 알파: 유지 컴포넌트 255 + 외곽 1px 안티얼리어스 프린지(색범위<40인 인접 픽셀) 160
    alpha = Image.new("L", (w, h), 0)
    ap = alpha.load()
    kept_mask = Image.new("L", (w, h), 0)
    kp = kept_mask.load()
    for ci in keep:
        for x, y in comps[ci][4]:
            kp[x, y] = 255
    dil = kept_mask.filter(ImageFilter.MaxFilter(3)).load()
    for y in range(h):
        for x in range(w):
            if kp[x, y]:
                ap[x, y] = 255
            elif dil[x, y]:
                r, g, b = px[x, y][:3]
                if max(r, g, b) - min(r, g, b) < 40:
                    ap[x, y] = 160
    logo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    logo.paste(crop, (0, 0), alpha)
    # 알파 bbox로 트림 (+2px 여유) - 배치 좌표 예측 가능하게
    bx = alpha.getbbox()
    if bx:
        x0, y0 = max(0, bx[0] - 2), max(0, bx[1] - 2)
        x1, y1 = min(w, bx[2] + 2), min(h, bx[3] + 2)
        logo = logo.crop((x0, y0, x1, y1))
    # 검수용: 검은 배경 합성본 저장 (잘림·잔해 육안 확인용)
    os.makedirs(OUT, exist_ok=True)
    chk = logo.resize((logo.width * 3, logo.height * 3), Image.NEAREST)
    sheet = Image.new("RGBA", (chk.width + 16, chk.height + 16), (0, 0, 0, 255))
    sheet.alpha_composite(chk, (8, 8))
    sheet.convert("RGB").save(os.path.join(OUT, "_logo_check.png"))
    print("logo bands:", [(b[0], b[1], len(b[2])) for b in bands],
          "keep_band<=", last_keep_band, "logo size:", logo.size)
    return logo


FRAME = None
LOGO = None


def get_frame_logo():
    global FRAME, LOGO
    if FRAME is None:
        FRAME = extract_frame()
        LOGO = extract_logo()
    return FRAME, LOGO


# ---------- 그라데이션 텍스트 (공식 폰트, 외곽선+그림자+광택 그라데이션) ----------
def draw_styled_text(base, xy, text, font, top=(255, 255, 255), bottom=(214, 196, 150),
                     stroke=(16, 12, 6), stroke_w=5, anchor="la", shadow=(3, 4),
                     glow=None, glow_w=8):
    x, y = xy
    tmp = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    d.text((x, y), text, font=font, fill=(255, 255, 255, 255),
           stroke_width=stroke_w, stroke_fill=(255, 255, 255, 255), anchor=anchor)
    sil = tmp.getchannel("A")
    bx = sil.getbbox()
    if bx is None:
        return
    if glow is not None:  # 외곽 발광 글로우 (공식 픽업 문구식 2중 테두리 바깥층)
        gl = Image.new("RGBA", base.size, (0, 0, 0, 0))
        ImageDraw.Draw(gl).text((x, y), text, font=font, fill=glow + (255,),
                                stroke_width=stroke_w + glow_w, stroke_fill=glow + (255,), anchor=anchor)
        gl = gl.filter(ImageFilter.GaussianBlur(max(1.0, glow_w * 0.7)))
        gl.putalpha(gl.getchannel("A").point(lambda v: int(v * 0.5)))
        base.alpha_composite(gl)
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, 110), (0, 0), sil.filter(ImageFilter.GaussianBlur(2)))
    base.alpha_composite(sh, (shadow[0], shadow[1]))
    ol = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(ol).text((x, y), text, font=font, fill=(0, 0, 0, 0),
                            stroke_width=stroke_w, stroke_fill=stroke + (255,), anchor=anchor)
    base.alpha_composite(ol)
    inner = Image.new("L", base.size, 0)
    ImageDraw.Draw(inner).text((x, y), text, font=font, fill=255, anchor=anchor)
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    gy0, gy1 = bx[1], bx[3]
    for yy in range(gy0, gy1):
        t = (yy - gy0) / max(1, (gy1 - gy0))
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,)
        gd.line([(0, yy), (W, yy)], fill=c)
    filled = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    filled.paste(grad, (0, 0), inner)
    base.alpha_composite(filled)


def fit_font(text, max_w, start=40, min_size=18):
    d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    size = start
    while size > min_size and d.textlength(text, font=ImageFont.truetype(FONT, size)) > max_w:
        size -= 2
    return ImageFont.truetype(FONT, size)


# ---------- 합성 공통 ----------
def cover_crop(img, scale, cx0, cy0):
    """src 좌표 (cx0,cy0)부터 640/scale x 320/scale 창을 잘라 640x320으로 리사이즈."""
    cw = int(round(W / scale))
    ch = int(round(H / scale))
    cx0 = max(0, min(img.width - cw, int(round(cx0))))
    cy0 = max(0, min(img.height - ch, int(round(cy0))))
    return img.crop((cx0, cy0, cx0 + cw, cy0 + ch)).resize((W, H), Image.LANCZOS)


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def theme_gradient(theme, logo_side):
    """logo_side='left'면 좌측 강->우측 약, 'right'면 반대."""
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for x in range(W):
        t = x / W if logo_side == "left" else 1 - x / W
        a = int(215 * (1 - smoothstep((t - 0.05) / 0.62)) + 30 * smoothstep((t - 0.05) / 0.62))
        gd.line([(x, 0), (x, H)], fill=theme + (a,))
    return grad


def bottom_shade(base, side):
    """이름판 쪽 하단을 어둡게. side='left'/'right'/'both'."""
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(H - 86, H):
        t = (y - (H - 86)) / 86.0
        a = int(120 * t * t)
        if side in ("left", "both"):
            sd.line([(0, y), (W // 2 + 60, y)], fill=(0, 0, 0, a))
        if side in ("right", "both"):
            sd.line([(W // 2 - 60, y), (W, y)], fill=(0, 0, 0, a))
    base.alpha_composite(shade)


def lighten(color, amt):
    """color를 흰색 쪽으로 amt(0-1) 비율 혼합."""
    return tuple(int(color[i] + (255 - color[i]) * amt) for i in range(3))


def mix_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def cover_to_canvas(img):
    """img를 종횡비 유지로 640x320 전면 커버 크롭."""
    s = max(W / img.width, H / img.height)
    r = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    x = (r.width - W) // 2
    y = (r.height - H) // 2
    return r.crop((x, y, x + W, y + H))


def _ellipse_mask(cx, cy, rx, ry, blur):
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=255)
    return m.filter(ImageFilter.GaussianBlur(blur))


def atmosphere(base, theme, logo_side, seed=7, particle_color=None):
    """로고 쪽 배경 마감: 방사형 글로우 + 대각선 빛줄기 + 빛 입자 + 딥 비네팅.
    logo_side='left'/'right'는 로고가 있는 쪽. base(RGBA)에 직접 합성한다."""
    glow_c = lighten(theme, 0.45) if particle_color is None else particle_color
    # 1) 대각선 빛 줄기 (로고 뒤에서 비스듬히)
    streak = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(streak)
    if logo_side == "left":
        sd.line([(-20, 250), (330, 30)], fill=glow_c + (52,), width=30)
        sd.line([(-20, 290), (290, 60)], fill=glow_c + (30,), width=12)
    else:
        sd.line([(W + 20, 250), (W - 350, 30)], fill=glow_c + (52,), width=30)
        sd.line([(W + 20, 290), (W - 310, 60)], fill=glow_c + (30,), width=12)
    base.alpha_composite(streak.filter(ImageFilter.GaussianBlur(10)))
    # 2) 로고 뒤 다크 백킹 (밝은 배경 위 흰 로고 가독성 확보) + 방사형 발광
    cx = 150 if logo_side == "left" else W - 150
    dark_c = mix_color(theme, (6, 5, 10), 0.55)
    back_layer = Image.new("RGBA", (W, H), dark_c + (255,))
    bm = _ellipse_mask(cx, 105, 195, 125, 42).point(lambda v: int(v * 0.48))
    base.paste(back_layer, (0, 0), bm)
    glow_layer = Image.new("RGBA", (W, H), glow_c + (255,))
    gm = _ellipse_mask(cx, 105, 175, 130, 55).point(lambda v: int(v * 0.34))
    base.paste(glow_layer, (0, 0), gm)
    # 3) 미세 빛 입자 15-30개 (로고 쪽 영역, 시드 고정해 재실행 시 동일)
    rng = random.Random(seed)
    pl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pl)
    if logo_side == "left":
        rx0, rx1 = 46, 308
    else:
        rx0, rx1 = W - 308, W - 46
    for _ in range(rng.randint(18, 26)):
        x = rng.uniform(rx0, rx1)
        y = rng.uniform(32, 288)
        r = rng.choice([1, 1, 2, 2, 3])
        a = rng.randint(55, 165)
        c = mix_color(glow_c, (255, 255, 255), rng.uniform(0.15, 0.75))
        pd.ellipse([x - r, y - r, x + r, y + r], fill=c + (a,))
        if r >= 2 and rng.random() < 0.35:  # 작은 십자 스파클
            ln = r * 3
            pd.line([(x - ln, y), (x + ln, y)], fill=c + (a // 2,), width=1)
            pd.line([(x, y - ln), (x, y + ln)], fill=c + (a // 2,), width=1)
    base.alpha_composite(pl.filter(ImageFilter.GaussianBlur(0.6)))
    # 4) 딥 비네팅 (가장자리만 어둡게, 중앙·얼굴은 보존)
    vm = _ellipse_mask(W // 2, H // 2, 440, 235, 85)
    dark = Image.new("RGBA", (W, H), (4, 3, 8, 255))
    base.paste(dark, (0, 0), vm.point(lambda v: int((255 - v) * 0.52)))
    return base


def compose_cg(cg_path, face, scale, target, theme, flip=False):
    """캐릭터 우측 기준 합성. face=(fx,fy) 소스 얼굴 중심, target=(tx,ty) 배너 내 얼굴 위치.
    Layout R은 호출 측에서 캔버스 전체를 좌우 반전해 캐릭터를 좌측으로 옮긴다."""
    img = load(cg_path)
    if flip:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    fx, fy = face
    tx, ty = target
    fg = cover_crop(img, scale, fx - tx / scale, fy - ty / scale)
    fg = fg.filter(ImageFilter.UnsharpMask(radius=1.4, percent=55, threshold=2))
    # 배경: 전경의 좌우 반전본을 크게 블러+다크닝해 가장자리 질감을 부드럽게 미러 연장 (단색 그라데이션 대체)
    bg = fg.transpose(Image.FLIP_LEFT_RIGHT).filter(ImageFilter.GaussianBlur(21))
    bg = ImageOps.autocontrast(bg, cutoff=0)
    bg = Image.blend(bg, Image.new("RGB", (W, H), theme), 0.22)
    bg = Image.blend(bg, Image.new("RGB", (W, H), (12, 10, 16)), 0.38)
    canvas = bg.convert("RGBA")
    mask = Image.new("L", (W, H), 255)
    mp = mask.load()
    for x in range(W):
        a = int(255 * smoothstep((x - 110) / 200.0))
        for y in range(H):
            mp[x, y] = a
    canvas.paste(fg.convert("RGBA"), (0, 0), mask)
    atmosphere(canvas, theme, "left", seed=sum(cg_path.encode()) % 10000)
    return canvas


def vc_inner(vc_rel):
    """VC 카드(192x256)에서 금박 액자를 잘라낸 순수 내부 장면만 추출."""
    return load(vc_rel).crop(VC_INNER)


def avg_color(img):
    return tuple(int(v) for v in ImageStat.Stat(img.resize((1, 1))).mean)


def compose_side_art(inner, theme, side, pixel=False, fg_w=410, focus_y=0.5, focus_x=0.5, y_shift=0, pix_k=2,
                     particle_color=None, seed=7):
    """한쪽에 장면을 풀블리드(픽셀이면 정수배 Nearest), 반대쪽은 장면 미러 연장 블러 배경 + 빛 효과.
    side='right'(캐릭터 우측, L/C) 또는 'left'(캐릭터 좌측, R)."""
    iw, ih = inner.size
    if pixel:
        fg_w = iw * pix_k  # v3: 3배 뭉개짐 제거, 2배 정수배로 도트 선명 유지 (162->324px)
        scaled = inner.resize((iw * pix_k, ih * pix_k), Image.NEAREST)  # 정수배 Nearest, 도트 보존
    else:
        k = fg_w / iw
        scaled = inner.resize((fg_w, int(round(ih * k))), Image.LANCZOS)
        scaled = scaled.filter(ImageFilter.UnsharpMask(radius=1.3, percent=85, threshold=2))
    # 배경: 장면 반전본을 커버+블러(픽셀 10 / 페인팅 18)+테마 틴트+다크닝해 로고 쪽으로 부드럽게 연장
    logo_side = "left" if side == "right" else "right"
    bg = cover_to_canvas(scaled.transpose(Image.FLIP_LEFT_RIGHT))
    bg = bg.filter(ImageFilter.GaussianBlur(10 if pixel else 18))
    bg = Image.blend(bg, Image.new("RGB", (W, H), theme), 0.30)
    bg = Image.blend(bg, Image.new("RGB", (W, H), (12, 10, 14)), 0.30)
    canvas = bg.convert("RGBA")
    # 전경: fg_w x H 영역을 장면 중앙 기준으로 크롭해 배치, 안쪽 가장자리는 페이드
    sw, sh = scaled.size
    cx = max(0, min(sw - fg_w, int(sw * focus_x - fg_w // 2)))
    cy = max(0, min(sh - H, int(sh * focus_y - H // 2)))
    fg = scaled.crop((cx, cy, cx + fg_w, cy + H))
    mask = Image.new("L", (fg_w, H), 255)
    mp = mask.load()
    fade = 110
    for i in range(fg_w):
        if side == "right":
            a = int(255 * smoothstep(i / fade)) if i < fade else 255
        else:
            a = int(255 * smoothstep((fg_w - 1 - i) / fade)) if (fg_w - 1 - i) < fade else 255
        for y in range(H):
            mp[i, y] = a
    x0 = W - fg_w if side == "right" else 0
    canvas.paste(fg.convert("RGBA"), (x0, y_shift), mask)
    atmosphere(canvas, theme, logo_side, seed=seed, particle_color=particle_color)
    return canvas


def compose_elena(rel, crop_box, fy, theme):
    """엘레나 전용(R): 얼굴 영역(눈·코·입·턱 전체)을 260x260으로 축소해 좌상단에 부드럽게 페이드 배치.
    세로 무비 프레임 원본은 얼굴 세로폭이 커서 커버 크롭으로는 눈 또는 입이 잘림 -> 영역 크롭+축소로 전체 보존."""
    img = load(rel)
    bg = cover_crop(img, 1.0, 0, max(0, min(img.height - H, fy - H // 2)))
    bg = bg.filter(ImageFilter.GaussianBlur(21))
    bg = ImageOps.autocontrast(bg, cutoff=0)
    bg = Image.blend(bg, Image.new("RGB", (W, H), theme), 0.20)
    bg = Image.blend(bg, Image.new("RGB", (W, H), (12, 12, 20)), 0.42)
    canvas = bg.convert("RGBA")
    fg = img.crop(crop_box).resize((260, 260), Image.LANCZOS)
    fg = fg.filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2))
    mask = Image.new("L", (260, 260), 0)
    ImageDraw.Draw(mask).rectangle([28, 28, 231, 231], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(16))
    canvas.paste(fg.convert("RGBA"), (72, 8), mask)  # v3: 좌테두리 답답함 해소, 얼굴을 우측으로 이동
    atmosphere(canvas, theme, "right", seed=1202, particle_color=(175, 205, 255))
    return canvas


# ---------- 레이아웃별 로고/픽업/이름판 ----------
def draw_nameplate(base, sub_xy, name_xy, sub, name, sub_font, name_font, anchor, theme):
    """부제+이름 뒤 반투명 다크 백플레이트(좌우로 부드럽게 퍼짐) + 이름 아래 황금/테마 광선 라인."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    sb = tmp.textbbox(sub_xy, sub, font=sub_font, anchor=anchor, stroke_width=3)
    nb = tmp.textbbox(name_xy, name, font=name_font, anchor=anchor, stroke_width=5)
    x0 = min(sb[0], nb[0]) - 18
    x1 = max(sb[2], nb[2]) + 18
    y0 = min(sb[1], nb[1]) - 9
    y1 = max(sb[3], nb[3]) + 11
    x0 = max(FRAME_INNER[0] + 2, x0)
    x1 = min(FRAME_INNER[2] - 2, x1)
    y0 = max(FRAME_INNER[1] + 2, y0)
    y1 = min(FRAME_INNER[3] - 2, y1)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([x0, y0, x1, y1], radius=12, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(6))
    plate = Image.new("RGBA", (W, H), (10, 7, 4, 255))
    plate.putalpha(mask.point(lambda v: int(v * 0.58)))
    base.alpha_composite(plate)
    # 광선 라인: 이름 하단, 테마색+골드 혼합, 글로우 사본 먼저 깔고 선명선 위에
    line_c = mix_color(theme, (255, 214, 140), 0.55)
    ly = min(y1 - 5, nb[3] + 4)
    lx0, lx1 = x0 + 14, x1 - 14
    for width, alpha, blur in ((7, 110, 5), (3, 255, 0)):
        ln = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ln).line([(lx0, ly), (lx1, ly)], fill=line_c + (alpha,), width=width)
        if blur:
            ln = ln.filter(ImageFilter.GaussianBlur(blur))
        base.alpha_composite(ln)


def add_layout(base, layout, subtitle, name, max_name_w=330, theme=(214, 180, 120)):
    """base는 캐릭터 우측 기준(L/C) 또는 좌측 기준(R, compose_side_art로 이미 배치된 경우) 모두 가능.
    layout='R'인 CG 베이스는 호출 측에서 먼저 좌우 반전한다(픽셀/페인팅은 side_art가 직접 배치)."""
    base = clip_to_frame(base)  # 프레임 내부 클리핑 (삐져나옴 0)
    frame, logo = get_frame_logo()
    lw = 200
    lh = int(logo.height * lw / logo.width)
    lg = logo.resize((lw, lh), Image.LANCZOS).filter(
        ImageFilter.UnsharpMask(radius=1.2, percent=50, threshold=2))
    pickup_font = ImageFont.truetype(FONT, 34)
    sub_font = ImageFont.truetype(FONT, 19)
    name_font = fit_font(name, max_name_w)
    gold = dict(top=(255, 232, 180), bottom=(238, 196, 112))  # 부제: 선명 금색/연노랑
    # 픽업 소환: 핑크빛 상단 -> 골드/테마색 하단 그라데이션 + 진갈색 외곽선 + 은은한 발광
    pickup_top = (255, 243, 248)
    pickup_bottom = mix_color(theme, (255, 205, 140), 0.55)
    pickup_glow = mix_color(theme, (255, 190, 170), 0.5)
    if layout in ("L", "C"):
        base.alpha_composite(lg, (44, 34))
        draw_styled_text(base, (52, 34 + lh + 2), "픽업 소환", pickup_font,
                         top=pickup_top, bottom=pickup_bottom, stroke_w=5,
                         glow=pickup_glow, glow_w=7)
    else:  # R: 로고 우상단, 픽업 우측정렬
        base.alpha_composite(lg, (W - 44 - lw, 34))
        draw_styled_text(base, (W - 52, 34 + lh + 2), "픽업 소환", pickup_font,
                         top=pickup_top, bottom=pickup_bottom, stroke_w=5, anchor="ra",
                         glow=pickup_glow, glow_w=7)
    if layout == "L":  # 이름판 우하단 (캐릭터 옆)
        draw_nameplate(base, (W - 44, H - 100), (W - 44, H - 76), subtitle, name,
                       sub_font, name_font, "ra", theme)
        draw_styled_text(base, (W - 44, H - 100), subtitle, sub_font, stroke_w=3, anchor="ra", **gold)
        draw_styled_text(base, (W - 44, H - 76), name, name_font,
                         top=(255, 255, 255), bottom=(232, 205, 150), stroke_w=5, anchor="ra",
                         glow=(255, 196, 110), glow_w=6)
    else:  # R/C: 이름판 좌하단
        draw_nameplate(base, (46, H - 100), (44, H - 76), subtitle, name,
                       sub_font, name_font, "la", theme)
        draw_styled_text(base, (46, H - 100), subtitle, sub_font, stroke_w=3, **gold)
        draw_styled_text(base, (44, H - 76), name, name_font,
                         top=(255, 255, 255), bottom=(232, 205, 150), stroke_w=5,
                         glow=(255, 196, 110), glow_w=6)
    base.alpha_composite(frame)
    # 최종: 텍스트 글로우/섀도우가 프레임 외곽 밖으로 샌 부분까지 투명하게 절단
    out = Image.new("RGBA", base.size, (0, 0, 0, 0))
    omask = Image.new("L", base.size, 0)
    ImageDraw.Draw(omask).rectangle([FRAME_OUTER[0], FRAME_OUTER[1], FRAME_OUTER[2] - 1, FRAME_OUTER[3] - 1], fill=255)
    out.paste(base, (0, 0), omask)
    return out


# ---------- 배너 스펙 (13장) ----------
# CG: 파일명, cg 파일, face, scale, target(캐릭터 우측 기준), 테마색, 부제, 이름, 레이아웃, 소스 반전 여부
CG_BANNERS = [
    ("99500902_ibara.png", "cg/99500902_401010107_Ibara_cg1.png", (340, 355), 1.05, (450, 125),
     (58, 10, 20), "할로윈 스페셜", "이바라", "L", False),
    ("99501103_wylk.png", "cg/99501107_401021107_Vilk_cg1.png", (365, 210), 2.0, (455, 112),
     (54, 20, 8), "GL 오리지널", "빌크", "R", False),
    # 실비 cg1(눈 감은 초근접) 대신 cg2(눈 뜬 전신 컷, 얼굴 전체) 사용. v3: 얼굴 위 여유 확보 위해 크롭을 위로(ty 120->172)
    ("99501104_sylvie.png", "cg/99501104_401013307_PSylvie_cg2.png", (320, 285), 1.6, (470, 172),
     (8, 46, 36), "GL 오리지널", "팔라딘 실비", "C", False),
    ("99501107_ssesther.png", "cg/99501107_401021007_SSEsther_cg1.png", (335, 460), 1.05, (450, 120),
     (10, 28, 54), "GL 오리지널", "폭풍 추적자 에스더", "L", False),
    # 엘레나: LB 무비 2.4s 컷(눈·코·입 전체) 우선, 없으면 ElenaRE_cg1 폴백 (둘 다 엘레나라 이름 일치)
    ("99501202_elena.png", "cg/99501202_401009907_ElenaRE_cg_t02.png", (320, 500), 1.25, (400, 125),
     (14, 32, 66), "GL 오리지널", "성광의 엘레나", "R", False),
    ("99501207_fforce.png", "cg/99501207_401016407_FundamentalForces_cg2.png", (390, 320), 1.0, (465, 95),
     (38, 12, 58), "GL 오리지널", "펀더멘털 포스", "L", True),
]
# 엘레나 전용: (파일, 얼굴 영역 크롭 박스 460x460, 배경용 얼굴 중심 y) - 눈·코·입·턱 전체 포함 영역
ELENA_T02 = ("cg/99501202_401009907_ElenaRE_cg_t02.png", (130, 270, 590, 730), 470)
ELENA_CG1 = ("cg/99501202_401009907_ElenaRE_cg1.png", (180, 430, 640, 890), 545)

# 페인팅 VC 풀블리드: 파일명, vc 파일, 테마색, 부제, 이름, 레이아웃
PAINTED_BANNERS = [
    ("99501106_bbesther.png", "vc/99501106_401016707_BBEsther_401020901_icon_s.png",
     (10, 38, 46), "GL 오리지널", "블레이드 브레이커 에스더", "R"),
]

# 픽셀 비네트 VC 풀블리드: 파일명, vc 파일, 테마색(None=장면 평균색), 부제, 이름, 레이아웃, focus_x, focus_y, 정수배 배율
PIXEL_BANNERS = [
    # v3: 카튼 VC는 크리스탈 장면뿐 캐릭터가 안 보여, 실루엣이 또렷한 릴리스 VC로 교체(2배 선명 크롭)
    # v4: 릴리스 VC 도트를 쓰므로 이름도 릴리스로 일치 (우아한 유혹자 릴리스)
    ("99500903_karten.png", "vc/99500903_401013707_Lilith_401004501_icon_s.png",
     None, "할로윈 스페셜", "우아한 유혹자 릴리스", "R", 0.5, 0.42, 2),
    ("99501002_chow.png", "vc/99501002_401012707_ChowDB_401002501_icon_s.png",
     (92, 16, 10), "설날·춘절 스페셜", "신수 챠우", "L", 0.42, 0.5, 2),
    ("99501101_noppy.png", "vc/99501101_401010407_Noppy_401000701_icon_s.png",
     None, "GL 오리지널", "노피", "C", 0.5, 0.5, 2),
    # 멜파지: 우하단 검은 머리 소녀+검은 날개 짐승 그룹 중심
    ("99501105_malphasie.png", "vc/99501105_401015007_Malphasie_401007301_icon_s.png",
     None, "GL 오리지널", "한밤의 날개 멜파지", "R", 0.58, 0.67, 2),
    ("99501204_maeve.png", "vc/99501204_401012307_Maeve_401002001_icon_s.png",
     None, "GL 오리지널", "마에브", "L", 0.72, 0.62, 2),
    ("99501208_abigail.png", "vc/99501208_401020407_Abigail_401005501_icon_s.png",
     None, "GL 오리지널", "천재 기공사 애비게일", "C", 0.4, 0.26, 2),
]

ORDER = ["99500902_ibara.png", "99501103_wylk.png", "99501104_sylvie.png",
         "99501106_bbesther.png", "99501107_ssesther.png", "99501202_elena.png",
         "99501207_fforce.png", "99500903_karten.png", "99501002_chow.png",
         "99501101_noppy.png", "99501105_malphasie.png", "99501204_maeve.png",
         "99501208_abigail.png"]


def save(img, fname):
    img.convert("RGBA").save(os.path.join(OUT, fname))
    print("saved", fname, img.size)


DETAIL_W, DETAIL_H = 626, 184
D_REF = os.path.join(ROOT, "build", "out", "jp_offline", "engine", "static",
                     "client", "files", "ko", "season_art", "99100017_detail.png")
JP_LIST = os.path.join(ROOT, "build", "out", "jp_offline", "engine", "static",
                       "client", "files", "ko", "season_art", "99500401_list.png")
D_OUTER = (0, 0, 626, 184)
D_INNER = (16, 14, 610, 170)
DETAIL_FRAME = None
DOT_CACHE = {}
DOT_EXT_CACHE = {}
UNIT_CPK = os.path.join(ROOT, "build", "out", "v020_gl_port", "flat", "unit32.cpk")
GL_ZIP = os.path.join(ROOT, "build", "out", "release", "v0.1.0", "jpkr-data-010.zip")
GL_ZIP_MEMBER = "res/flat/unit26.cpk"
MOTION_MOD = None


def _motion_mod():
    global MOTION_MOD
    if MOTION_MOD is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "_unit_motions", os.path.join(ROOT, "build", "export_missing_unit_motions.py"))
        MOTION_MOD = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(MOTION_MOD)
    return MOTION_MOD


def _extract_for_uids(uids, source_key):
    mod = _motion_mod()
    wanted = set()
    for uid in uids:
        wanted.add(f"unit_anime_{uid}.png")
        wanted.add(f"unit_cgg_{uid}.csv")
        wanted.add(f"unit_idle_cgs_{uid}.csv")
    if source_key in DOT_EXT_CACHE and wanted.issubset(DOT_EXT_CACHE[source_key].keys() | set(DOT_EXT_CACHE[source_key])):
        cached_keys = set(DOT_EXT_CACHE[source_key].keys())
        if all(any(k == w for k in cached_keys) for w in wanted):
            return DOT_EXT_CACHE[source_key]
    if source_key in DOT_EXT_CACHE:
        wanted = wanted | set(DOT_EXT_CACHE[source_key].keys())
    if source_key == "unit32":
        from pathlib import Path
        ext = mod.extract_cpk_files(Path(UNIT_CPK), wanted)
    else:
        import zipfile
        with zipfile.ZipFile(GL_ZIP) as zf:
            raw = zf.read(GL_ZIP_MEMBER)
        ext = mod.extract_cpk_files(raw, wanted)
    DOT_EXT_CACHE[source_key] = ext
    return ext


def get_dot(uid):
    if uid in DOT_CACHE:
        return DOT_CACHE[uid].copy()
    import io
    mod = _motion_mod()
    ext = _extract_for_uids([uid], "unit32")
    if f"unit_anime_{uid}.png" not in ext:
        ext = _extract_for_uids([uid], "glzip")
    sheet = Image.open(io.BytesIO(ext[f"unit_anime_{uid}.png"])).convert("RGBA")
    groups = mod.parse_cgg(ext[f"unit_cgg_{uid}.csv"])
    cgs = mod.parse_cgs(ext[f"unit_idle_cgs_{uid}.csv"])
    frames, _delays = mod.render_motion_frames(sheet, groups, cgs, {})
    best = None
    best_score = -1
    for fr in frames:
        alpha = fr.getchannel("A")
        score = sum(1 for v in alpha.getdata() if v > 20)
        if score > best_score:
            best_score, best = score, fr
    alpha = best.getchannel("A")
    bx = alpha.getbbox()
    x0, y0 = max(0, bx[0] - 2), max(0, bx[1] - 2)
    x1, y1 = min(best.width, bx[2] + 2), min(best.height, bx[3] + 2)
    dot = best.crop((x0, y0, x1, y1))
    DOT_CACHE[uid] = dot.copy()
    print("dot", uid, dot.size)
    return dot


def extract_detail_frame():
    ref = Image.open(D_REF).convert("RGBA")
    frame = Image.new("RGBA", (DETAIL_W, DETAIL_H), (0, 0, 0, 0))
    top_seg = ref.crop((308, 0, 332, 14))
    top = top_seg.resize((626, 14), Image.LANCZOS)
    frame.paste(top, (0, 0))
    frame.paste(top.transpose(Image.FLIP_TOP_BOTTOM), (0, 170))
    left_seg = ref.crop((0, 88, 16, 112))
    left = left_seg.resize((16, 156), Image.LANCZOS)
    frame.paste(left, (0, 14))
    frame.paste(left.transpose(Image.FLIP_LEFT_RIGHT), (610, 14))
    return frame


def get_detail_frame():
    global DETAIL_FRAME
    if DETAIL_FRAME is None:
        DETAIL_FRAME = extract_detail_frame()
    return DETAIL_FRAME


def feather_mask(w, h, left_fade, right_fade, top_fade=0, bottom_fade=0):
    mask = Image.new("L", (w, h), 255)
    mp = mask.load()
    for x in range(w):
        a = 255
        if left_fade and x < left_fade:
            a = min(a, int(255 * smoothstep(x / left_fade)))
        if right_fade and (w - 1 - x) < right_fade:
            a = min(a, int(255 * smoothstep((w - 1 - x) / right_fade)))
        for y in range(h):
            b = a
            if top_fade and y < top_fade:
                b = min(b, int(255 * smoothstep(y / top_fade)))
            if bottom_fade and (h - 1 - y) < bottom_fade:
                b = min(b, int(255 * smoothstep((h - 1 - y) / bottom_fade)))
            mp[x, y] = b
    return mask


def paste_feathered(canvas, panel, xy, left_fade, right_fade, top_fade=0, bottom_fade=0):
    mask = feather_mask(panel.width, panel.height, left_fade, right_fade, top_fade, bottom_fade)
    canvas.paste(panel.convert("RGBA"), xy, mask)


def cover_full(img, w=DETAIL_W, h=DETAIL_H, cx_frac=0.5, cy_frac=0.5):
    img = img.convert("RGB")
    s = max(w / img.width, h / img.height)
    r = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    x = int(max(0, min(r.width - w, r.width * cx_frac - w / 2)))
    y = int(max(0, min(r.height - h, r.height * cy_frac - h / 2)))
    return r.crop((x, y, x + w, y + h))


def _ellipse_layer(cx, cy, rx, ry, color, blur, alpha_scale=1.0):
    m = Image.new("L", (DETAIL_W, DETAIL_H), 0)
    ImageDraw.Draw(m).ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * alpha_scale))
    layer = Image.new("RGBA", (DETAIL_W, DETAIL_H), color + (255,))
    layer.putalpha(m)
    return layer


def detail_bg(theme, seed, art=None, blur=14, tint=0.22, dark=0.30):
    if art is not None:
        base = cover_full(art).filter(ImageFilter.GaussianBlur(blur))
        base = Image.blend(base, Image.new("RGB", (DETAIL_W, DETAIL_H), theme), tint)
        base = Image.blend(base, Image.new("RGB", (DETAIL_W, DETAIL_H), (12, 10, 16)), dark)
        canvas = base.convert("RGBA")
    else:
        canvas = Image.new("RGBA", (DETAIL_W, DETAIL_H), theme + (255,))
    glow_c = lighten(theme, 0.45)
    canvas.alpha_composite(_ellipse_layer(313, 92, 330, 145, glow_c, 55, 0.30))
    canvas.alpha_composite(_ellipse_layer(105, 92, 165, 100, mix_color(theme, (6, 5, 10), 0.55), 38, 0.42))
    rng = random.Random(seed)
    pl = Image.new("RGBA", (DETAIL_W, DETAIL_H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pl)
    for _ in range(rng.randint(16, 24)):
        x = rng.uniform(20, 606)
        y = rng.uniform(20, 164)
        r = rng.choice([1, 1, 2, 2, 3])
        a = rng.randint(45, 140)
        c = mix_color(glow_c, (255, 255, 255), rng.uniform(0.15, 0.75))
        pd.ellipse([x - r, y - r, x + r, y + r], fill=c + (a,))
    canvas.alpha_composite(pl.filter(ImageFilter.GaussianBlur(0.6)))
    vm = Image.new("L", (DETAIL_W, DETAIL_H), 0)
    ImageDraw.Draw(vm).ellipse([313 - 430, 92 - 230, 313 + 430, 92 + 230], fill=255)
    vm = vm.filter(ImageFilter.GaussianBlur(80))
    dark_layer = Image.new("RGBA", (DETAIL_W, DETAIL_H), (4, 3, 8, 255))
    dark_layer.putalpha(vm.point(lambda v: int((255 - v) * 0.40)))
    canvas.alpha_composite(dark_layer)
    return canvas


def styled_text_detail(base, xy, text, font, top=(255, 255, 255), bottom=(214, 196, 150),
                       stroke=(16, 12, 6), stroke_w=4, anchor="la", glow=None, glow_w=6):
    x, y = xy
    bw, bh = base.size
    tmp = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(tmp).text((x, y), text, font=font, fill=(255, 255, 255, 255),
                             stroke_width=stroke_w, stroke_fill=(255, 255, 255, 255), anchor=anchor)
    sil = tmp.getchannel("A")
    bx = sil.getbbox()
    if bx is None:
        return
    if glow is not None:
        gl = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        ImageDraw.Draw(gl).text((x, y), text, font=font, fill=glow + (255,),
                                stroke_width=stroke_w + glow_w, stroke_fill=glow + (255,), anchor=anchor)
        gl = gl.filter(ImageFilter.GaussianBlur(max(1.0, glow_w * 0.7)))
        gl.putalpha(gl.getchannel("A").point(lambda v: int(v * 0.5)))
        base.alpha_composite(gl)
    sh = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    sh.paste((0, 0, 0, 110), (0, 0), sil.filter(ImageFilter.GaussianBlur(2)))
    base.alpha_composite(sh, (2, 3))
    ol = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(ol).text((x, y), text, font=font, fill=(0, 0, 0, 0),
                            stroke_width=stroke_w, stroke_fill=stroke + (255,), anchor=anchor)
    base.alpha_composite(ol)
    inner = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(inner).text((x, y), text, font=font, fill=255, anchor=anchor)
    grad = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    gy0, gy1 = bx[1], bx[3]
    for yy in range(gy0, gy1):
        t = (yy - gy0) / max(1, (gy1 - gy0))
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,)
        gd.line([(0, yy), (bw, yy)], fill=c)
    filled = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    filled.paste(grad, (0, 0), inner)
    base.alpha_composite(filled)


def fit_font_size(text, max_w, start, min_size):
    d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    size = start
    while size > min_size and d.textlength(text, font=ImageFont.truetype(FONT, size)) > max_w:
        size -= 2
    return ImageFont.truetype(FONT, size)


def text_w(text, font):
    d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return d.textlength(text, font=font)


def draw_left_block(canvas, theme, sub=None):
    _frame, logo = get_frame_logo()
    lw = 150
    lh = int(logo.height * lw / logo.width)
    lg = logo.resize((lw, lh), Image.LANCZOS).filter(
        ImageFilter.UnsharpMask(radius=1.2, percent=50, threshold=2))
    canvas.alpha_composite(lg, (22, 16))
    pickup_font = ImageFont.truetype(FONT, 23)
    styled_text_detail(canvas, (28, 16 + lh + 4), "픽업 소환", pickup_font,
                       top=(255, 243, 248), bottom=mix_color(theme, (255, 205, 140), 0.55),
                       stroke_w=4, glow=mix_color(theme, (255, 190, 170), 0.5), glow_w=6)
    if sub:
        sub_font = ImageFont.truetype(FONT, 14)
        styled_text_detail(canvas, (28, 16 + lh + 31), sub, sub_font,
                           top=(255, 232, 180), bottom=(238, 196, 112), stroke_w=2)


def place_dot(canvas, uid, cx, floor_y, max_h, max_w, theme):
    dot = get_dot(uid)
    s = min(max_h / dot.height, max_w / dot.width)
    nw = max(1, round(dot.width * s))
    nh = max(1, round(dot.height * s))
    scaled = dot.resize((nw, nh), Image.NEAREST)
    halo_c = lighten(theme, 0.55)
    canvas.alpha_composite(_ellipse_layer(cx, floor_y - nh // 2, int(nw * 0.68), int(nh * 0.62), halo_c, 16, 0.38))
    sh = Image.new("RGBA", (DETAIL_W, DETAIL_H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - nw * 0.42, floor_y - 5, cx + nw * 0.42, floor_y + 5], fill=(0, 0, 0, 150))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)))
    canvas.alpha_composite(scaled, (cx - nw // 2, floor_y - nh))
    return nw, nh


def draw_neo_vision(canvas, xy, anchor, theme, size=14):
    font = ImageFont.truetype(FONT, size)
    styled_text_detail(canvas, xy, "Neo Vision", font,
                       top=(255, 255, 255), bottom=(232, 205, 150),
                       stroke_w=3, anchor=anchor, glow=mix_color(theme, (255, 196, 110), 0.5), glow_w=5)
    return font


def draw_wrapped_name(canvas, cx, top_y, name, max_w, theme):
    font = fit_font_size(name, max_w, 21, 13)
    words = name.split(" ")
    lines = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if cur and text_w(trial, font) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    y = top_y
    for line in lines:
        styled_text_detail(canvas, (cx, y), line, font,
                           top=(255, 255, 255), bottom=(232, 205, 150),
                           stroke_w=4, anchor="ma", glow=(255, 196, 110), glow_w=5)
        y += font.size + 5
    return y


def finish_detail(canvas):
    out = canvas.copy()
    out.alpha_composite(get_detail_frame())
    out.putalpha(255)
    return out


def cg_panel(rel, face, scale, flip, panel_w=260):
    img = load(rel)
    if flip:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    fx, fy = face
    win_w = panel_w / scale
    win_h = DETAIL_H / scale
    x0 = int(max(0, min(img.width - win_w, fx - win_w / 2)))
    y0 = int(max(0, min(img.height - win_h, fy - win_h / 2)))
    box = (x0, y0, int(round(x0 + win_w)), int(round(y0 + win_h)))
    panel = img.crop(box).resize((panel_w, DETAIL_H), Image.LANCZOS)
    return panel.filter(ImageFilter.UnsharpMask(radius=1.3, percent=55, threshold=2))


DETAIL_A = [
    ("99500902_ibara.png", "cg/99500902_401010107_Ibara_cg1.png", (345, 362), 0.95, False,
     (58, 10, 20), "할로윈 스페셜", "이바라", "401010107"),
    ("99501103_wylk.png", "cg/99501107_401021107_Vilk_cg1.png", (370, 228), 1.65, False,
     (54, 20, 8), "GL 오리지널", "빌크", "401021107"),
    ("99501104_sylvie.png", "cg/99501104_401013307_PSylvie_cg2.png", (322, 272), 1.35, False,
     (8, 46, 36), "GL 오리지널", "팔라딘 실비", "401013307"),
    ("99501107_ssesther.png", "cg/99501107_401021007_SSEsther_cg1.png", (308, 448), 0.95, False,
     (10, 28, 54), "GL 오리지널", "폭풍 추적자 에스더", "401021007"),
    ("99501202_elena.png", "cg/99501202_401009907_ElenaRE_cg_t02.png", (330, 455), 0.48, False,
     (14, 32, 66), "GL 오리지널", "성광의 엘레나", "401009907"),
    ("99501207_fforce.png", "cg/99501207_401016407_FundamentalForces_cg2.png", (430, 320), 0.75, True,
     (38, 12, 58), "GL 오리지널", "펀더멘털 포스", "401016407"),
]

DETAIL_B = [
    ("99500903_karten.png", "할로윈 스페셜", "우아한 유혹자 릴리스", None,
     "vc/99500903_401013707_Lilith_401004501_icon_s.png",
     [("401013707", "릴리스"), ("401012207", "카튼")]),
    ("99501002_chow.png", "설날·춘절 스페셜", "신수 챠우", (92, 16, 10),
     "vc/99501002_401012707_ChowDB_401002501_icon_s.png",
     [("401012707", "챠우"), ("401014107", "클레오메"), ("401016007", "앙")]),
    ("99501101_noppy.png", "GL 오리지널", "노피", None,
     "vc/99501101_401010407_Noppy_401000701_icon_s.png",
     [("401010407", "노피"), ("401010507", "이그니"), ("401010607", "크레스닉")]),
    ("99501105_malphasie.png", "GL 오리지널", "한밤의 날개 멜파지", None,
     "vc/99501105_401015007_Malphasie_401007301_icon_s.png",
     [("401015007", "멜파지"), ("401015207", "엘레스페리스"), ("401015807", "베릴")]),
    ("99501204_maeve.png", "GL 오리지널", "마에브", None,
     "vc/99501204_401012307_Maeve_401002001_icon_s.png",
     [("401012307", "마에브"), ("401011907", "스카이"), ("401013107", "카이토")]),
    ("99501208_abigail.png", "GL 오리지널", "천재 기공사 애비게일", None,
     "vc/99501208_401020407_Abigail_401005501_icon_s.png",
     [("401020407", "애비게일"), ("401020507", "멜리사"), ("401020707", "노라")]),
]
BBESTHER_SPEC = ("99501106_bbesther.png", "vc/99501106_401016707_BBEsther_401020901_icon_s.png",
                 (10, 38, 46), "GL 오리지널", "블레이드 브레이커 에스더", "401016707")


def compose_detail_a(fname):
    if fname == BBESTHER_SPEC[0]:
        _fn, rel, theme, sub, name, uid = BBESTHER_SPEC
        inner = load(rel).crop((14, 14, 178, 240))
        art = inner
        panel = inner.crop((0, 0, inner.width, 116)).resize((260, DETAIL_H), Image.LANCZOS)
        panel = panel.filter(ImageFilter.UnsharpMask(radius=1.3, percent=85, threshold=2))
        shifted = Image.new("RGBA", (260, DETAIL_H), (0, 0, 0, 0))
        shifted.paste(panel.convert("RGBA"), (0, 10))
        panel = shifted
    else:
        spec = next(s for s in DETAIL_A if s[0] == fname)
        _fn, rel, face, scale, flip, theme, sub, name, uid = spec
        panel = cg_panel(rel, face, scale, flip)
        art = load(rel)
    canvas = detail_bg(theme, sum(fname.encode()) % 10000, art=art)
    paste_feathered(canvas, panel, (183, 0), 80, 80)
    draw_left_block(canvas, theme)
    name_bottom = draw_wrapped_name(canvas, 522, 16, name, 168, theme)
    floor_y = 148
    dot_top = floor_y - 88
    if name_bottom > dot_top - 4:
        floor_y = int(name_bottom + 4 + 88)
        floor_y = min(floor_y, 150)
    place_dot(canvas, uid, 522, floor_y, 88, 150, theme)
    draw_neo_vision(canvas, (522, 152), "ma", theme, 14)
    return finish_detail(canvas)


def compose_detail_b(fname):
    spec = next(s for s in DETAIL_B if s[0] == fname)
    _fn, sub, lead_name, theme0, vc_rel, dots = spec
    inner = vc_inner(vc_rel)
    theme = theme0 if theme0 else tuple(min(110, int(v * 0.42)) for v in avg_color(inner))
    canvas = detail_bg(theme, sum(fname.encode()) % 10000, art=inner, blur=7, tint=0.16, dark=0.36)
    draw_left_block(canvas, theme, sub=sub)
    zone_x0, zone_x1 = 185, 612
    n = len(dots)
    slot_w = (zone_x1 - zone_x0) / n
    max_h = 100 if n == 2 else 92
    for i, (uid, _nm) in enumerate(dots):
        cx = int(zone_x0 + slot_w * (i + 0.5))
        place_dot(canvas, uid, cx, 142, max_h, int(slot_w - 18), theme)
    name_font = fit_font_size(lead_name, 280, 20, 13)
    nv_font = ImageFont.truetype(FONT, 13)
    total_w = text_w(lead_name, name_font) + 14 + text_w("Neo Vision", nv_font)
    cx_zone = (zone_x0 + zone_x1) // 2
    plate = _ellipse_layer(cx_zone, 156, int(total_w / 2 + 22), 17, (8, 6, 3), 8, 0.55)
    canvas.alpha_composite(plate)
    name_x = cx_zone - total_w / 2
    styled_text_detail(canvas, (name_x, 146), lead_name, name_font,
                       top=(255, 255, 255), bottom=(232, 205, 150),
                       stroke_w=3, anchor="la", glow=(255, 196, 110), glow_w=5)
    draw_neo_vision(canvas, (name_x + text_w(lead_name, name_font) + 14, 150), "la", theme, 13)
    return finish_detail(canvas)


def compose_jp_99500401():
    src = Image.open(JP_LIST).convert("RGB")
    scene = src.crop((32, 20, 608, 300))
    scaled_w = 626
    scaled_h = int(round(scene.height * scaled_w / scene.width))
    scaled = scene.resize((scaled_w, scaled_h), Image.LANCZOS)
    y0 = int(round(38 * scaled_w / scene.width))
    y0 = max(0, min(scaled_h - DETAIL_H, y0))
    scene_img = scaled.crop((0, y0, scaled_w, y0 + DETAIL_H)).convert("RGBA")
    canvas = Image.new("RGBA", (DETAIL_W, DETAIL_H), (0, 0, 0, 0))
    canvas.paste(scene_img.crop((18, 0, 36, DETAIL_H)).transpose(Image.FLIP_LEFT_RIGHT), (0, 0))
    canvas.paste(scene_img, (18, 0))
    canvas = canvas.filter(ImageFilter.UnsharpMask(radius=1.1, percent=40, threshold=2))
    return finish_detail(canvas)


def _visible_width(img):
    alpha = img.getchannel("A").point(lambda v: 255 if v > 10 else 0)
    bx = alpha.getbbox()
    return bx[2] - bx[0] if bx else 0


def compose_detail_banners():
    os.makedirs(OUT, exist_ok=True)
    get_detail_frame()
    type_a_names = {s[0] for s in DETAIL_A} | {BBESTHER_SPEC[0]}
    for fname in ORDER:
        img = compose_detail_a(fname) if fname in type_a_names else compose_detail_b(fname)
        assert img.size == (DETAIL_W, DETAIL_H), (fname, img.size)
        vw = _visible_width(img)
        assert 624 <= vw <= 626, (fname, vw)
        save(img, fname[:-4] + "_detail.png")
        print("visible_width", fname, vw)
    jp = compose_jp_99500401()
    assert jp.size == (DETAIL_W, DETAIL_H), jp.size
    assert 624 <= _visible_width(jp) <= 626, _visible_width(jp)
    save(jp, "_99500401_detail.png")
    print("visible_width 99500401", _visible_width(jp))
    rows = (len(ORDER) + 2) // 3
    sheet = Image.new("RGB", (DETAIL_W * 3, DETAIL_H * rows), (0, 0, 0))
    for i, fname in enumerate(ORDER):
        im = Image.open(os.path.join(OUT, fname[:-4] + "_detail.png")).convert("RGB")
        sheet.paste(im, ((i % 3) * DETAIL_W, (i // 3) * DETAIL_H))
    sheet.save(os.path.join(OUT, "preview_detail_gl13_v2.jpg"), quality=90)
    print("saved preview_detail_gl13_v2.jpg", sheet.size, "count:", len(ORDER))
    jp.convert("RGB").save(os.path.join(OUT, "preview_detail_99500401_v2.jpg"), quality=92)
    print("saved preview_detail_99500401_v2.jpg", jp.size)





def main():
    os.makedirs(OUT, exist_ok=True)
    frame, logo = get_frame_logo()
    print("frame/logo ready, logo size:", logo.size)
    for fname, rel, face, scale, target, theme, sub, name, layout, flip in CG_BANNERS:
        if fname == "99501202_elena.png":
            erel, ebox, efy = ELENA_T02
            if not os.path.exists(os.path.join(SRC, erel)):
                erel, ebox, efy = ELENA_CG1
                print("elena cg_t02 없음 -> ElenaRE_cg1 폴백 사용")
            base = compose_elena(erel, ebox, efy, theme)
            bottom_shade(base, "left")
            base = add_layout(base, layout, sub, name, theme=theme)
            save(base, fname)
            continue
        base = compose_cg(rel, face, scale, target, theme, flip=flip)
        if layout == "R":
            base = base.transpose(Image.FLIP_LEFT_RIGHT)
            bottom_shade(base, "left")
        elif layout == "L":
            bottom_shade(base, "right")
        else:
            bottom_shade(base, "left")
        base = add_layout(base, layout, sub, name, theme=theme)
        save(base, fname)
    for fname, rel, theme, sub, name, layout in PAINTED_BANNERS:
        inner = vc_inner(rel)
        side = "left" if layout == "R" else "right"
        # 블레이드 브레이커 에스더: 언샤프 강화(compose_side_art 85%) + 전격 금빛 입자
        base = compose_side_art(inner, theme, side, pixel=False, fg_w=410, focus_y=0.28, y_shift=40,
                                particle_color=(255, 214, 135), seed=1106)
        bottom_shade(base, "left" if layout == "R" else ("right" if layout == "L" else "left"))
        base = add_layout(base, layout, sub, name, max_name_w=300, theme=theme)
        save(base, fname)
    for idx, (fname, rel, theme, sub, name, layout, fx_, fy_, pk) in enumerate(PIXEL_BANNERS):
        inner = vc_inner(rel)
        use_theme = theme if theme else tuple(min(120, int(v * 0.45)) for v in avg_color(inner))
        side = "left" if layout == "R" else "right"
        y_shift = 25 if fname == "99501208_abigail.png" else 0  # 애비게일 머리(상단)가 프레임 선에 닿지 않게 하강
        base = compose_side_art(inner, use_theme, side, pixel=True, fg_w=410, focus_x=fx_, focus_y=fy_, pix_k=pk,
                                y_shift=y_shift, seed=900 + idx)
        bottom_shade(base, "left" if layout in ("R", "C") else "right")
        base = add_layout(base, layout, sub, name, theme=use_theme)
        save(base, fname)
    # 검수 시트 3열 x 5행 (셀 640x320 원본 해상도, 마지막 행 1칸 빈 셀)
    rows = (len(ORDER) + 2) // 3
    sheet = Image.new("RGB", (W * 3, H * rows), (0, 0, 0))
    for i, fname in enumerate(ORDER):
        im = Image.open(os.path.join(OUT, fname)).convert("RGB")
        assert im.size == (W, H), (fname, im.size)
        sheet.paste(im, ((i % 3) * W, (i // 3) * H))
    sheet.save(os.path.join(OUT, "preview_13.jpg"), quality=90)
    print("saved preview_13.jpg", sheet.size, "count:", len(ORDER))
    compose_detail_banners()


if __name__ == "__main__":
    main()
