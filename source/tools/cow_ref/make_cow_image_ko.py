"""CoW 화면4 그림 내장 영문 텍스트 한국어 시안 생성 (정식 빌드 입력 생성기).

원본 크롭(orig/)에서 영문 글자만 지우고(inpaint 또는 투명 소거) 같은 크기·유사 스타일로
한국어 글자를 다시 그린다. 재사용 항목(컨티뉴 불가)은 JP 크롭 그대로 복사한다.
용어: 상세 / 획득 가능 보상 / 소비 / 출발하기 / 없음 / 리더 (기존 라벨 표기 기준)
산출물은 커밋되는 입력 경로 translations/ui-ko/sprites/cow_screen4/ 에 쓰며,
tools/cow_ref/apply_cow_image_ko.py 가 tfa_cow.cpk 빌드 시 합성한다.
(build/out/ 드래프트에는 의존하지 않음. orig/ 크롭과 compare/는 build/out/ 유지.)
없음/리더 시안도 여기서 만들지만 적용은 하지 않는다(JP resources.cpk 소속).
실행: python -I -X utf8 tools/cow_ref/make_cow_image_ko.py
"""
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build/out/cow_ref/image_ko"
ORIG, CMP = OUT / "orig", OUT / "compare"
DRAFT = ROOT / "translations" / "ui-ko" / "sprites" / "cow_screen4"
SS = 4
FONT_PATH = "C:/Windows/Fonts/NotoSansKR-VF.ttf"
# 기울기 통일값(2026-12-12 측정): 원본 이탤릭 서체군(DETAILS/LEADER/Obtainable Rewards)은
# 줄기 dx/dy가 각각 -0.179/-0.167/-0.155 (약 10도)로 같은 기울기다. italic 인자는
# 정상 이탤릭 방향의 shear 크기(=|dx/dy|)로 쓴다. 원본이 수직인 서체는 0.
ITALIC_SLANT = 0.18


def font(size):
    f = ImageFont.truetype(FONT_PATH, int(size * SS))
    try:
        f.set_variation_by_axes([800])
    except Exception:
        pass
    return f


def fit_font(lines, max_w, start, min_size=6):
    size = start
    while size > min_size:
        f = font(size)
        w = max(ImageDraw.Draw(Image.new("RGBA", (8, 8))).textlength(t, font=f) for t in lines) / SS
        if w <= max_w:
            return f, size
        size -= 1
    return font(min_size), min_size


def draw_centered(base, lines, cx, cy, max_w, start_size, fill, outline=None, outline_w=2,
                  italic=0.0, line_gap=1.18, shadow=True):
    """lines를 (cx,cy) 중심에 4x로 그리고 기울임(italic shear) 적용.

    italic>0 = 이탤릭 정상 방향(위쪽 줄기가 오른쪽으로 기욺, dx/dy=-italic).
    PIL AFFINE은 역방향 매핑 계수라 (1, italic, -italic*pivot_y)가 된다.
    피벗은 캔버스 중간이 아니라 실제 글자 중심 cy*SS다(2026-12-12 기울기 교정).
    """
    if isinstance(lines, str):
        lines = [lines]
    f, size = fit_font(lines, max_w, start_size)
    lh = size * line_gap
    total_h = lh * len(lines)
    layer = Image.new("RGBA", (base.width * SS, base.height * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i, t in enumerate(lines):
        # 실제 글리프 bbox 기준으로 줄 중심을 맞춘다(폰트 ascent 편차 흡수)
        bb = d.textbbox((0, 0), t, font=f, stroke_width=int(outline_w * SS))
        bw, bh = bb[2] - bb[0], bb[3] - bb[1]
        x = cx * SS - bw / 2 - bb[0]
        y = cy * SS - total_h * SS / 2 + i * lh * SS + (lh * SS - bh) / 2 - bb[1]
        if shadow:
            d.text((x + 2, y + 2), t, font=f, fill=(0, 0, 0, 160),
                   stroke_width=int(outline_w * SS), stroke_fill=(0, 0, 0, 160))
        d.text((x, y), t, font=f, fill=fill, stroke_width=int(outline_w * SS),
               stroke_fill=outline if outline else fill)
    if italic:
        layer = layer.transform(layer.size, Image.AFFINE, (1, italic, -italic * cy * SS, 0, 1, 0),
                                resample=Image.BILINEAR)
    small = layer.resize(base.size, Image.LANCZOS)
    base.alpha_composite(small)
    return base


def inpaint_mask(img_rgba, mask_bool, radius=3, dilate=1):
    arr = np.array(img_rgba.convert("RGB"))
    mask = (mask_bool.astype(np.uint8)) * 255
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=dilate)
    fixed = cv2.inpaint(arr, mask, radius, cv2.INPAINT_TELEA)
    out = Image.fromarray(fixed).convert("RGBA")
    out.putalpha(img_rgba.split()[3])
    return out


def harmonic_rect(img_rgba, box, iters=1600):
    """box 안을 직사각형 경계에서 라플라스 보간해 메운다(글자+외곽선+글로우 통째 제거).
    배경이 매끄러운 그라데이션인 패널/상자 내부용. 경계 픽셀은 원본 그대로 고정."""
    x0, y0, x1, y1 = box
    arr = np.asarray(img_rgba.convert("RGBA")).astype(np.float32)
    pad = 2
    work = arr[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad].copy()
    inner = work[pad:work.shape[0] - pad, pad:work.shape[1] - pad]
    border = np.concatenate([work[pad, :, :3].ravel(), work[work.shape[0] - pad - 1, :, :3].ravel(),
                             work[:, pad, :3].ravel(), work[:, work.shape[1] - pad - 1, :3].ravel()])
    inner[..., :3] = border.reshape(-1, 3).mean(axis=0)
    fixed = np.ones(work.shape[:2], bool)
    fixed[pad:work.shape[0] - pad, pad:work.shape[1] - pad] = False
    for _ in range(iters):
        avg = (work[:-2, 1:-1] + work[2:, 1:-1] + work[1:-1, :-2] + work[1:-1, 2:]) * 0.25
        m = ~fixed[1:-1, 1:-1]
        work[1:-1, 1:-1][m] = avg[m]
    out = arr.copy()
    out[y0:y1, x0:x1] = work[pad:work.shape[0] - pad, pad:work.shape[1] - pad].astype(np.float32)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def bright_mask(img, box, thresh=150):
    x0, y0, x1, y1 = box
    a = np.array(img.convert("RGB")).astype(int)
    lum = a.sum(axis=2) / 3
    m = np.zeros(lum.shape, bool)
    m[y0:y1, x0:x1] = lum[y0:y1, x0:x1] > thresh
    return m


def load(name):
    return Image.open(ORIG / name).convert("RGBA")


def save(img, name):
    img.save(DRAFT / name)
    print("draft", name, img.size)


def main():
    for d in (DRAFT, CMP):
        d.mkdir(parents=True, exist_ok=True)
    # 이전 시안 스냅샷(원본|이전|새 비교용). 최초 1회만 기존 draft를 prev_draft로 복사한다.
    prev = OUT / "prev_draft"
    if not prev.exists() and DRAFT.exists():
        prev.mkdir(parents=True, exist_ok=True)
        for p in DRAFT.glob("*.png"):
            shutil.copyfile(p, prev / p.name)
        print("prev_draft snapshot:", len(list(prev.glob('*.png'))))

    # 1) DETAILS 180x39 - 투명 바탕 흰 기울임꼴. 상세
    im = Image.new("RGBA", (180, 39), (0, 0, 0, 0))
    draw_centered(im, "상세", 90, 20, 130, 24, (255, 255, 255, 255), outline=(30, 30, 40, 255),
                  outline_w=1, italic=ITALIC_SLANT, shadow=False)
    save(im, "morale_bar_info_text.png")

    # 2) Obtainable Rewards btn1/2/3 105x105 - 하단 2줄만 소거 후 획득 가능/보상
    fills = {"btn1": (255, 233, 168, 255), "btn2": (255, 255, 255, 255), "btn3": (225, 225, 225, 255)}
    for btn, fill in fills.items():
        src = load(f"en_tfa_best_reward_{btn}.png")
        # 하단 띠의 밝은 글자 + 검은 외곽선까지 소거
        a = np.array(src.convert("RGB")).astype(int)
        lum = a.sum(axis=2) / 3
        m = np.zeros(lum.shape, bool)
        band = m[62:103, 6:99]
        rgb = a[62:103, 6:99]
        m[62:103, 6:99] = ((lum[62:103, 6:99] > 110) & (rgb.min(axis=2) > 70)) | (lum[62:103, 6:99] < 45)
        # 소거 흔적 제거: 마스크를 넓게(dilate 3) 잡고 반경 크게 2회 inpaint (외곽선·안티앨리어싱 자국 제거)
        im = inpaint_mask(src, m, radius=6, dilate=3)
        im = inpaint_mask(im, m, radius=6, dilate=3)
        draw_centered(im, ["획득 가능", "보상"], 52, 84, 88, 17, fill, outline=(0, 0, 0, 255),
                      outline_w=2, italic=ITALIC_SLANT, line_gap=1.12)
        save(im, f"tfa_best_reward_{btn}.png")

    # 3) Cannot Continue 144x24 - JP 재사용 (같은 크기 한글 그림 그대로)
    shutil.copyfile(ORIG / "jp_quest_nocontinue.png", DRAFT / "tfa_nocontinue.png")
    print("reuse jp_quest_nocontinue.png -> tfa_nocontinue.png", Image.open(DRAFT / "tfa_nocontinue.png").size)

    # 4) Use small 72x28 (+참고 대형 80x32) - 보라 오브 유지, 글자만 소비
    for name, w, keep_x in (("tfa_raid_orb_prple_small.png", 72, 29), ("tfa_raid_orb_prple.png", 80, 32)):
        src = load(f"en_{name}")
        im = Image.new("RGBA", src.size, (0, 0, 0, 0))
        im.paste(src.crop((0, 0, keep_x, src.height)), (0, 0))
        draw_centered(im, "소비", keep_x + (w - keep_x) // 2, src.height // 2 + 1, w - keep_x - 4, 17,
                      (200, 235, 235, 255), outline=(10, 20, 25, 255), outline_w=2, shadow=False)
        save(im, name)

    # 5) Depart btn1/2/3 262x108 - 중앙 Depart만 소거, 하단 /10 바 유지, 출발하기
    # 원본 Depart 서체는 수직(dx/dy -0.045, 약 2.6도)이라 기울기 없음.
    # 소거: 밝은 채움만 마스킹하면 검은 외곽선 자국이 남으므로 글자 상자 전체를 라플라스 보간으로 메운다.
    for btn in ("btn1", "btn2", "btn3"):
        src = load(f"en_tfa_to_battle_{btn}.png")
        im = harmonic_rect(src, (86, 38, 178, 75))
        draw_centered(im, "출발하기", 131, 52, 150, 26, (255, 255, 255, 255), outline=(15, 35, 60, 255),
                      outline_w=2, italic=0.0, shadow=True)
        save(im, f"tfa_to_battle_{btn}.png")

    # 6) Nothing 192x192 - 중앙 글자 소거 후 없음. 원본 서체 수직.
    # 소거: 마스크 inpaint는 어두운 패치 자국이 남으므로 글자 상자 전체를 라플라스 보간으로 메운다.
    src = load("jp_summon_nothing.png")
    im = harmonic_rect(src, (42, 70, 152, 110))
    draw_centered(im, "없음", 96, 99, 105, 30, (205, 212, 218, 255), outline=(20, 20, 25, 255),
                  outline_w=2, shadow=False)
    save(im, "summon_nothing.png")

    # 8) LEADER 68x24 - 노란 기울임꼴 리더
    im = Image.new("RGBA", (68, 24), (0, 0, 0, 0))
    draw_centered(im, "리더", 34, 13, 60, 17, (245, 166, 35, 255), outline=(0, 0, 0, 255),
                  outline_w=2, italic=ITALIC_SLANT, shadow=False)
    save(im, "unit_chara_label_leader.png")

    make_compares()


PAIRS = [
    ("en_morale_bar_info_text.png", "morale_bar_info_text.png", "cmp_details.png"),
    ("en_tfa_best_reward_btn1.png", "tfa_best_reward_btn1.png", "cmp_best_reward_btn1.png"),
    ("en_tfa_best_reward_btn2.png", "tfa_best_reward_btn2.png", "cmp_best_reward_btn2.png"),
    ("en_tfa_best_reward_btn3.png", "tfa_best_reward_btn3.png", "cmp_best_reward_btn3.png"),
    ("en_questext3_quest_nocontinue.png", "tfa_nocontinue.png", "cmp_nocontinue.png"),
    ("en_tfa_raid_orb_prple_small.png", "tfa_raid_orb_prple_small.png", "cmp_use_small.png"),
    ("en_tfa_raid_orb_prple.png", "tfa_raid_orb_prple.png", "cmp_use_large_ref.png"),
    ("en_tfa_to_battle_btn1.png", "tfa_to_battle_btn1.png", "cmp_depart_btn1.png"),
    ("en_tfa_to_battle_btn2.png", "tfa_to_battle_btn2.png", "cmp_depart_btn2.png"),
    ("en_tfa_to_battle_btn3.png", "tfa_to_battle_btn3.png", "cmp_depart_btn3.png"),
    ("jp_summon_nothing.png", "summon_nothing.png", "cmp_nothing.png"),
    ("jp_unit_chara_label_leader.png", "unit_chara_label_leader.png", "cmp_leader.png"),
]


def enlarged(im, target_h=240):
    s = max(1, round(target_h / im.height))
    return im.resize((im.width * s, im.height * s), Image.NEAREST)


def make_compares():
    """원본 | 이전 시안(prev_draft 스냅샷) | 새 시안 3단 비교. prev 없으면 원본|시안 2단."""
    prev_dir = OUT / "prev_draft"
    thumbs = []
    for orig_name, draft_name, out_name in PAIRS:
        a = enlarged(load(orig_name))
        b_new = enlarged(Image.open(DRAFT / draft_name).convert("RGBA"))
        prev_path = prev_dir / draft_name
        panels = [("ORIG", a)]
        if prev_path.exists():
            panels.append(("KO PREV", enlarged(Image.open(prev_path).convert("RGBA"))))
        panels.append(("KO DRAFT", b_new))
        h = max(p.height for _, p in panels) + 28
        w = sum(p.width for _, p in panels) + 16 * (len(panels) - 1)
        canvas = Image.new("RGBA", (w, h), (38, 38, 48, 255))
        d = ImageDraw.Draw(canvas)
        x = 0
        for label, p in panels:
            canvas.alpha_composite(p, (x, 28))
            d.text((x + 6, 8), label, fill=(255, 255, 120, 255) if label == "ORIG" else (120, 255, 160, 255))
            x += p.width + 16
        canvas.convert("RGB").save(CMP / out_name)
        thumbs.append((out_name, canvas.convert("RGB")))
        print("compare", out_name, canvas.size)
    # 전체 연락시트 (항목별 비교를 폭 1100 기준으로 축소해 2열 배치)
    thumbs = [(n, t.resize((1100, int(t.height * 1100 / t.width)), Image.LANCZOS) if t.width > 1100 else t)
              for n, t in thumbs]
    cols = 2
    cw = max(t.width for _, t in thumbs)
    ch = sum(max(thumbs[i][1].height, thumbs[i + 1][1].height if i + 1 < len(thumbs) else 0) + 10
             for i in range(0, len(thumbs), 2))
    sheet = Image.new("RGB", (cols * cw + 10, ch), (38, 38, 48))
    y = 5
    for i in range(0, len(thumbs), 2):
        row = thumbs[i:i + 2]
        rh = max(t.height for _, t in row)
        for j, (_, t) in enumerate(row):
            sheet.paste(t, (5 + j * cw, y))
        y += rh + 10
    sheet.save(CMP / "compare_all.png")
    print("compare_all", sheet.size)


if __name__ == "__main__":
    main()
