#!/usr/bin/env python3
"""Generate a button-label font showcase sheet comparing KO_OFFICIAL and 9 Korean font candidates.

Every candidate is ink-height normalized at 4x supersampling so stroke weights,
character proportions, and readability can be compared 1:1 on real FFBE button plates.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_style_benchmark as B  # noqa: E402

JP_ORIG_DIR = ROOT / "build" / "out" / "button_sprites" / "jp_orig"
CUR_DIR = ROOT / "build" / "out" / "button_sprites" / "current"
OUT_SHEET = ROOT / "build" / "out" / "button_sprites" / "sheets" / "08_font_candidates_showcase.png"

SUPERSAMPLE = 4


def load_font_spec(spec: dict, size_px: int) -> ImageFont.FreeTypeFont:
    path = Path(spec["path"])
    if not path.exists():
        raise FileNotFoundError(f"Font not found: {path}")
    font = ImageFont.truetype(str(path), size=max(8, int(size_px)))
    if spec.get("weight_axis") is not None:
        try:
            font.set_variation_by_axes([int(spec["weight_axis"])])
        except Exception:
            pass
    return font


def measure_tracked_text(
    text: str,
    font: ImageFont.FreeTypeFont,
    tracking_hr: float,
    fake_bold_hr: int = 0,
) -> tuple[list[tuple[str, float]], tuple[int, int, int, int], int, int]:
    """Measure exact pixel ink bounding box of tracked single-line text."""
    advs: list[tuple[str, float]] = []
    cur_x = 0.0
    for idx, ch in enumerate(text):
        adv = font.getlength(ch)
        advs.append((ch, cur_x))
        gap = tracking_hr * (0.35 if ch == " " else 1.0)
        cur_x += adv + (gap if idx < len(text) - 1 else 0.0)

    cw = max(200, int(cur_x + 120))
    ch_h = max(200, int(font.size * 2.4 + 80))
    tmp = Image.new("L", (cw, ch_h), 0)
    td = ImageDraw.Draw(tmp)
    ox, oy = 40, 40
    for c, cx in advs:
        if fake_bold_hr > 0:
            td.text((ox + cx, oy), c, font=font, fill=255, stroke_width=fake_bold_hr, stroke_fill=255)
        else:
            td.text((ox + cx, oy), c, font=font, fill=255)
    bb = tmp.getbbox() or (ox, oy, ox + 10, oy + 10)
    rel_bb = (bb[0] - ox, bb[1] - oy, bb[2] - ox, bb[3] - oy)
    return advs, rel_bb, max(1, rel_bb[2] - rel_bb[0]), max(1, rel_bb[3] - rel_bb[1])


def render_mask_by_ink_h(
    spec: dict,
    text: str,
    target_w: int,
    target_h: int,
    *,
    target_ink_h: float,
    tracking_px: float = -0.6,
    max_width_ratio: float = 0.88,
    y_center_ratio: float = 0.471,
    stroke_px: float = 0.0,
) -> tuple[Image.Image, Image.Image | None]:
    """Iteratively fit font size to match exact target pixel ink height at 4x supersampling."""
    S = SUPERSAMPLE
    w_hr, h_hr = target_w * S, target_h * S
    target_h_hr = target_ink_h * S
    tracking_hr = tracking_px * S
    fake_bold_px = float(spec.get("fake_bold_px", 0.0))

    px_try = max(16.0, target_ink_h * 1.25 * S)
    font = load_font_spec(spec, int(round(px_try)))
    fb_hr = max(0, int(round(fake_bold_px * S))) if fake_bold_px > 0 else 0

    for _ in range(4):
        font = load_font_spec(spec, int(round(px_try)))
        advs, rel_bb, bw, bh = measure_tracked_text(text, font, tracking_hr, fake_bold_hr=fb_hr)
        if bh > 0:
            px_try *= target_h_hr / bh

    font = load_font_spec(spec, int(round(px_try)))
    advs, rel_bb, bw, bh = measure_tracked_text(text, font, tracking_hr, fake_bold_hr=fb_hr)
    max_w_hr = w_hr * max_width_ratio - stroke_px * 2 * S
    if bw > max_w_hr:
        px_try *= max_w_hr / bw
        font = load_font_spec(spec, int(round(px_try)))
        advs, rel_bb, bw, bh = measure_tracked_text(text, font, tracking_hr, fake_bold_hr=fb_hr)

    fill_hr = Image.new("L", (w_hr, h_hr), 0)
    fd = ImageDraw.Draw(fill_hr)
    stroke_hr = Image.new("L", (w_hr, h_hr), 0) if stroke_px > 0 else None
    sd = ImageDraw.Draw(stroke_hr) if stroke_hr is not None else None

    x0 = (w_hr - bw) / 2.0 - rel_bb[0]
    y0 = (h_hr * y_center_ratio - bh / 2.0) - rel_bb[1]
    sw = max(1, int(round((stroke_px + fake_bold_px) * S)))

    for c, cx in advs:
        if fb_hr > 0:
            fd.text((x0 + cx, y0), c, font=font, fill=255, stroke_width=fb_hr, stroke_fill=255)
        else:
            fd.text((x0 + cx, y0), c, font=font, fill=255)
        if sd is not None:
            sd.text((x0 + cx, y0), c, font=font, fill=255, stroke_width=sw, stroke_fill=255)

    fill_mask = fill_hr.resize((target_w, target_h), Image.Resampling.LANCZOS)
    stroke_mask = stroke_hr.resize((target_w, target_h), Image.Resampling.LANCZOS) if stroke_hr else None
    return fill_mask, stroke_mask


def make_white_label(spec: dict, text: str, w: int, h: int, target_ink_h: float) -> Image.Image:
    fill_mask, _ = render_mask_by_ink_h(
        spec, text, w, h, target_ink_h=target_ink_h, tracking_px=-0.65, max_width_ratio=0.88, y_center_ratio=0.471
    )
    return B.make_solid_layer((255, 255, 255), fill_mask)


def make_navy_stroke_label(spec: dict, text: str, w: int, h: int, target_ink_h: float) -> Image.Image:
    fill_mask, stroke_mask = render_mask_by_ink_h(
        spec, text, w, h, target_ink_h=target_ink_h, tracking_px=-0.75, max_width_ratio=0.88, y_center_ratio=0.476, stroke_px=2.4
    )
    sh_alpha = stroke_mask.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.2))
    sh_alpha = Image.eval(sh_alpha, lambda p: int(p * 0.55))
    return B.alpha_composite_all(
        B.make_solid_layer((2, 24, 72), sh_alpha),
        B.make_solid_layer((2, 36, 104), stroke_mask),
        B.make_vertical_gradient(w, h, (255, 255, 255), (218, 222, 232), fill_mask),
    )


def make_sort_pair(spec: dict, text: str, w: int, h: int, target_ink_h: float) -> tuple[Image.Image, Image.Image]:
    fill_off, stroke_off = render_mask_by_ink_h(
        spec, text, w, h, target_ink_h=target_ink_h, tracking_px=-0.55, max_width_ratio=0.88, y_center_ratio=0.476, stroke_px=1.9
    )
    img_off = B.alpha_composite_all(
        B.make_solid_layer((10, 10, 12), stroke_off),
        B.make_vertical_gradient(w, h, (186, 178, 178), (144, 138, 138), fill_off),
    )
    fill_on, stroke_on = render_mask_by_ink_h(
        spec, text, w, h, target_ink_h=target_ink_h, tracking_px=-0.55, max_width_ratio=0.88, y_center_ratio=0.476, stroke_px=2.0
    )
    glow_mask = Image.eval(stroke_on.filter(ImageFilter.GaussianBlur(radius=3.2)), lambda p: min(255, int(p * 1.85)))
    img_on = B.alpha_composite_all(
        B.make_solid_layer((0, 66, 255), glow_mask),
        B.make_solid_layer((10, 74, 255), stroke_on),
        B.make_vertical_gradient(w, h, (255, 255, 255), (235, 240, 255), fill_on),
    )
    return img_off, img_on


def paste_side_by_side(box: tuple[int, int, int, int], canvas: Image.Image, im1: Image.Image, im2: Image.Image) -> None:
    B.draw_checker(canvas, box)
    x0, y0, x1, y1 = box
    mid = (x0 + x1) // 2
    for sub_box, im in (((x0, y0, mid, y1), im1), ((mid, y0, x1, y1), im2)):
        sx0, sy0, sx1, sy1 = sub_box
        mw, mh = max(4, sx1 - sx0 - 6), max(4, sy1 - sy0 - 6)
        sc = min(mw / max(1, im.width), mh / max(1, im.height), 1.4)
        nw, nh = max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))
        rim = im.resize((nw, nh), Image.Resampling.LANCZOS) if (nw, nh) != im.size else im
        canvas.paste(rim, (sx0 + (sx1 - sx0 - nw) // 2, sy0 + (sy1 - sy0 - nh) // 2), rim)


def main() -> int:
    local_fonts = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"

    mid_base = B.find_first(JP_ORIG_DIR, "button_middle1.png")
    mid_long_base = B.find_first(JP_ORIG_DIR, "button_middle_long1.png")
    mini_long_base = B.find_first(JP_ORIG_DIR, "button_mini_long1.png")
    large_base = B.find_first(JP_ORIG_DIR, "button_large1.png") or mid_long_base
    exlarge_base = B.find_first(JP_ORIG_DIR, "button_exlarge1.png") or large_base

    candidates = [
        {"title": "1. Noto Sans KR Bold (굵기 750) — 본고딕 Bold", "note": "정식 한글판과 거의 같은 모던 고딕 비율 · 깔끔한 가독성", "path": "C:/Windows/Fonts/NotoSansKR-VF.ttf", "weight_axis": 750},
        {"title": "2. Noto Sans KR ExtraBold (굵기 850) — 본고딕 굵게", "note": "더 힘 있고 두꺼운 고딕 · 작은 버튼에서도 존재감 강함", "path": "C:/Windows/Fonts/NotoSansKR-VF.ttf", "weight_axis": 850},
        {"title": "3. 나눔고딕 Bold (NanumGothic-Bold)", "note": "부드러운 곡선 · 구버전 모바일 RPG/정통 한일 게임 느낌", "path": "C:/Windows/Fonts/NanumGothic-Bold.ttf"},
        {"title": "4. 맑은 고딕 Bold (Malgun Gothic Bold)", "note": "네모꼴 자소가 크고 균일해 소형 버튼('발동 조건') 시인성 우수", "path": "C:/Windows/Fonts/malgunbd.ttf"},
        {"title": "5. 지마켓 산스 Bold (GmarketSansBold)", "note": "현재 하단 메뉴(홈/유닛/소환)와 동일 · 각진 하이테크 게임 UI 느낌", "path": str(local_fonts / "GmarketSansBold.otf")},
        {"title": "6. 빙그레체 Bold보정 (ko_game_font + 0.35px)", "note": "현재 인게임 대사/텍스트 폰트와 100% 동일 서체로 전체 통일", "path": str(ROOT / "build/out/ko_font/ko_game_font.ttf"), "fake_bold_px": 0.35},
        {"title": "7. 잘난체 2 (Jalnan2TTF)", "note": "두껍고 둥글둥글한 캐주얼 모바일 게임/이벤트 배너풍", "path": str(local_fonts / "Jalnan2TTF.ttf")},
        {"title": "8. 투콘체 (TwoCon)", "note": "도트/레트로 콘솔 느낌의 개성 있는 각진 게임 서체", "path": str(local_fonts / "TwoCon.ttf")},
        {"title": "9. 본명조 ExtraBold (Noto Serif KR 820)", "note": "FF 시리즈 정통 판타지/JRPG 감성의 세리프(명조) 스타일", "path": "C:/Windows/Fonts/NotoSerifKR-VF.ttf", "weight_axis": 820},
    ]

    cols_meta = [
        "중형 '뒤로' (86x52)",
        "중형 '각성' (86x52)",
        "장형 '일괄 다운로드' (166x52)",
        "소형 '발동 조건' (132x24)",
        "대형 테두리 '참전하기' (248x40)",
        "정렬 비활성↔활성 '공격' (104x64)",
    ]

    rows: list[dict] = []

    # Row 0: KO_OFFICIAL baseline
    off_buy = Image.open(B.find_first(CUR_DIR, "middlebutton_label_buy.png")).convert("RGBA")
    off_can = Image.open(B.find_first(CUR_DIR, "middlebutton_label_cancellation.png")).convert("RGBA")
    off_ret = Image.open(B.find_first(CUR_DIR, "middlebutton_label_return.png")).convert("RGBA")
    off_mini = Image.open(B.find_first(CUR_DIR, "minibutton_label_backtolist.png")).convert("RGBA")
    off_ach = Image.open(B.find_first(CUR_DIR, "exlargebutton_label_achieve.png")).convert("RGBA")
    rows.append({
        "title": "0. [참고 기준] 정식 한글판 원본 (KO_OFFICIAL)",
        "note": "비교용 공식 원본 샘플 (구매 / 취소 / 뒤로 / 목록으로 / 훈장) — 모든 후보가 이 크기·기준선에 맞춰 정규화됨",
        "is_ref": True,
        "imgs": [
            B.composite_on_base(mid_base, off_ret),
            B.composite_on_base(mid_base, off_buy),
            B.composite_on_base(mid_long_base, off_can),
            B.composite_on_base(mini_long_base, off_mini) if mini_long_base else off_mini,
            B.composite_on_base(exlarge_base, off_ach),
            None,
        ],
    })

    for spec in candidates:
        im_back = B.composite_on_base(mid_base, make_white_label(spec, "뒤로", 86, 52, 24.5))
        im_wake = B.composite_on_base(mid_base, make_white_label(spec, "각성", 86, 52, 24.5))
        im_dl = B.composite_on_base(mid_long_base, make_white_label(spec, "일괄 다운로드", 166, 52, 24.5))
        lbl_mini = make_white_label(spec, "발동 조건", 132, 24, 16.5)
        im_mini = B.composite_on_base(mini_long_base, lbl_mini) if mini_long_base else lbl_mini
        lbl_battle = make_navy_stroke_label(spec, "참전하기", 248, 40, 26.0)
        im_battle = B.composite_on_base(large_base, lbl_battle)
        sort_off, sort_on = make_sort_pair(spec, "공격", 104, 64, 21.0)
        rows.append({
            "title": spec["title"],
            "note": spec["note"],
            "is_ref": False,
            "imgs": [im_back, im_wake, im_dl, im_mini, im_battle, (sort_off, sort_on)],
        })

    col_w = 276
    col_gap = 10
    pad = 18
    width = pad * 2 + len(cols_meta) * col_w + (len(cols_meta) - 1) * col_gap
    header_h = 84
    row_h = 128
    total_h = pad + header_h + len(rows) * (row_h + 8) + pad

    canvas = Image.new("RGBA", (width, total_h), (16, 18, 24, 255))
    draw = ImageDraw.Draw(canvas)
    f_h1 = B.load_ui_font(22, bold=True)
    f_sub = B.load_ui_font(13, bold=False)
    f_col = B.load_ui_font(12, bold=True)
    f_row = B.load_ui_font(14, bold=True)
    f_meta = B.load_ui_font(12, bold=False)

    draw.text((pad, pad), "08. 버튼 라벨 한글 폰트 9종 비교 시트 (실제 픽셀 획 높이 1:1 통일 · 버튼 베이스 합성)", font=f_h1, fill=(244, 247, 252))
    draw.text((pad, pad + 30), "마음에 드는 폰트 번호(1~9번)를 고르시면 해당 서체·굵기 기준으로 순수 투명 라벨 규격별 시트부터 차례대로 적용합니다.", font=f_sub, fill=(172, 182, 200))

    y_cols = pad + 56
    for c_idx, cname in enumerate(cols_meta):
        cx = pad + c_idx * (col_w + col_gap)
        draw.text((cx + 4, y_cols), cname, font=f_col, fill=(138, 196, 255))

    y = pad + header_h
    for r in rows:
        border_col = (196, 160, 72) if r["is_ref"] else (54, 60, 76)
        fill_col = (30, 32, 38, 255) if r["is_ref"] else (24, 27, 35, 255)
        draw.rounded_rectangle((pad, y, width - pad, y + row_h), radius=6, fill=fill_col, outline=border_col, width=1)
        draw.text((pad + 12, y + 6), r["title"], font=f_row, fill=(255, 224, 130) if r["is_ref"] else (238, 242, 248))
        draw.text((pad + 470, y + 8), r["note"], font=f_meta, fill=(176, 188, 208))

        for c_idx, cell in enumerate(r["imgs"]):
            cx = pad + c_idx * (col_w + col_gap)
            box = (cx + 4, y + 30, cx + col_w - 4, y + row_h - 8)
            if isinstance(cell, tuple):
                paste_side_by_side(box, canvas, cell[0], cell[1])
            elif cell is not None:
                B.paste_fit(canvas, cell, box, max_scale=1.6)
            else:
                B.draw_checker(canvas, box)
                draw.text((box[0] + 54, box[1] + 34), "(상단 1~9번 후보 참고)", font=f_meta, fill=(130, 138, 154))
        y += row_h + 8

    OUT_SHEET.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(OUT_SHEET, optimize=True)
    print(f"Wrote {OUT_SHEET.as_posix()} ({canvas.width}x{canvas.height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
