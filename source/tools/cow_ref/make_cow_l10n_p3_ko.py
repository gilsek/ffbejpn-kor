#!/usr/bin/env python3
"""CoW 3순위 이미지·아틀라스·How-to-Play 한글화 시안 생성기 및 적용기.

기본 모드(검토용):
- build/engine_overlay/morale_ko/ 와 build/out/cow_ref/tfa_cow.cpk 는 건드리지 않는다.
- 모든 시안 PNG와 Before→After 비교 시트는 --out(기본: SCRATCH) 아래에만 출력한다.
- 실행: python -I -X utf8 tools/cow_ref/make_cow_l10n_p3_ko.py [--out <dir>]

적용 모드(--apply):
- 원본 CPK(--bak, 기본: build/out/cow_ref/tfa_cow.cpk.orig)를 기반으로
  build/engine_overlay/morale_ko/ 4종(+ build/out/v020_gl_port/ui_ko/morale/ 동기화)과
  build/out/cow_ref/tfa_cow.cpk(4개 아틀라스 53종 + How-to-Play 18장)를 적용·검증한다.
- 실행: python -I -X utf8 tools/cow_ref/make_cow_l10n_p3_ko.py --apply [--out <dir>] [--bak <cpk>]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import plistlib
import re
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
CPK_PATH = ROOT / "build" / "out" / "cow_ref" / "tfa_cow.cpk"
ORIG_CPK_PATH = ROOT / "build" / "out" / "cow_ref" / "tfa_cow.cpk.orig"
ORIG_CPK_SHA256 = "8ba3e42c56f2a18144028be189bc537ee293a4fe92cab30d129833c3677813b1"
MORALE_KO_DIR = ROOT / "build" / "engine_overlay" / "morale_ko"
V020_MORALE_KO_DIR = ROOT / "build" / "out" / "v020_gl_port" / "ui_ko" / "morale"
UI_KO = ROOT / "translations" / "ui-ko"
def _find_font() -> str:
    for p in (
        r"C:\Windows\Fonts\NotoSansKR-VF.ttf",
        r"C:\Windows\Fonts\NanumGothic-Bold.ttf",
        r"C:\Windows\Fonts\malgunbd.ttf",
    ):
        if Path(p).is_file():
            return p
    raise FileNotFoundError("No Korean font found in C:\\Windows\\Fonts")


FONT_PATH = _find_font()
SS = 4
ITALIC_SLANT = 0.18

DEFAULT_OUT = ROOT / "build" / "out" / "cow_ref" / "p3_l10n"

# 재사용 한글 스프라이트 (경로·해상도 검증 완료)
REUSE_MORALE_RETURN = UI_KO / "sprites" / "custom" / "battle_list_return_btn1.png"
REUSE_TFA = {
    "middlebutton_label_return.png": UI_KO / "sprites" / "official" / "image" / "ui" / "common" / "common_ext2" / "middlebutton_label_return.png",
    "middlebutton_label_reset.png": UI_KO / "sprites" / "official" / "image" / "ui" / "common" / "common_ext2" / "middlebutton_label_reset.png",
    "tfa_label_reset.png": UI_KO / "sprites" / "official" / "image" / "ui" / "common" / "common_ext2" / "middlebutton_label_reset.png",
    "home_icon1.png": UI_KO / "sprites" / "labels" / "home_icon1.png",
    "home_icon2.png": UI_KO / "sprites" / "labels" / "home_icon2.png",
    "progress_icon1.png": UI_KO / "sprites" / "labels" / "progress_icon1.png",
    "progress_icon2.png": UI_KO / "sprites" / "labels" / "progress_icon2.png",
}

# 탭 문구: build/static_patch/src/jp_morale.c:1963 / jp_morale_logic.h:1215-1216 기준 통일
TAB_TEXT_ABILITIES = "사기 어빌리티"
TAB_TEXT_TRIGGERS = "사기 변동 조건"


def _nums(s: str) -> list[int]:
    return [int(v) for v in re.findall(r"-?\d+", s)]


def load_font(size: float, weight: int = 800) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(FONT_PATH, max(4, int(round(size * SS))))
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def fit_font(lines: list[str], max_w: float, start: float, min_size: float = 6.0,
             outline_w: float = 0.0, weight: int = 800) -> tuple[ImageFont.FreeTypeFont, float]:
    dummy = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    size = start
    while size > min_size:
        f = load_font(size, weight=weight)
        w = max(
            (dummy.textbbox((0, 0), t, font=f, stroke_width=int(round(outline_w * SS)))[2]
             - dummy.textbbox((0, 0), t, font=f, stroke_width=int(round(outline_w * SS)))[0])
            for t in lines
        ) / SS
        if w <= max_w:
            return f, size
        size -= 0.5
    return load_font(min_size, weight=weight), min_size


def _make_vertical_gradient(h: int, w: int, stops: list[tuple[float, tuple[int, int, int]]]) -> np.ndarray:
    """stops: [(pos 0..1, (r,g,b)), ...] -> (h, w, 3) uint8"""
    ys = np.linspace(0.0, 1.0, max(h, 1))
    xs = [s[0] for s in stops]
    out = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        vals = [s[1][c] for s in stops]
        col = np.interp(ys, xs, vals)[:, None]
        out[:, :, c] = col
    return np.clip(out, 0, 255).astype(np.uint8)


def render_text_layer(
    size_wh: tuple[int, int],
    lines: str | list[str],
    cx: float,
    cy: float,
    max_w: float,
    start_size: float,
    fill: tuple[int, int, int, int] = (255, 255, 255, 255),
    gradient_stops: list[tuple[float, tuple[int, int, int]]] | None = None,
    outline: tuple[int, int, int, int] | None = (0, 0, 0, 255),
    outline_w: float = 2.0,
    italic: float = 0.0,
    line_gap: float = 1.15,
    shadow: tuple[float, float, int] | bool = False,
    fit_y_range: tuple[int, int] | None = None,
    weight: int = 800,
    tracking_px: float = 0.0,
) -> Image.Image:
    """SS=4 슈퍼샘플링 + LANCZOS 축소로 선명한 텍스트 RGBA 레이어를 만든다."""
    if isinstance(lines, str):
        lines = [lines]
    sw, sh = size_wh[0] * SS, size_wh[1] * SS
    f, size = fit_font(lines, max_w, start_size, outline_w=outline_w, weight=weight)
    sw_px = int(round(outline_w * SS))

    def _draw_one(cur_font: ImageFont.FreeTypeFont, cur_size: float) -> Image.Image:
        layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        # 각 줄의 실제 글리프 높이 측정 (외곽선 제외 채움 높이로 균일 정렬)
        bboxes = []
        for t in lines:
            bb = d.textbbox((0, 0), t, font=cur_font, stroke_width=sw_px)
            bboxes.append(bb)
        # 행 높이 결정
        if len(lines) == 1:
            lh_ss = bboxes[0][3] - bboxes[0][1]
        else:
            lh_ss = max(b[3] - b[1] for b in bboxes) * line_gap
        total_h_ss = lh_ss * len(lines) if len(lines) > 1 else lh_ss

        # 외곽선/그림자 마스크 & 채움 마스크 분리 (그라데이션 정확 적용용)
        fill_mask = Image.new("L", (sw, sh), 0)
        stroke_mask = Image.new("L", (sw, sh), 0)
        df = ImageDraw.Draw(fill_mask)
        ds = ImageDraw.Draw(stroke_mask)

        def _text_pos(t: str, bb: tuple[int, int, int, int], i: int) -> tuple[float, float]:
            bw = bb[2] - bb[0]
            bh = bb[3] - bb[1]
            if tracking_px != 0.0 and len(t) > 1:
                bw += tracking_px * SS * (len(t) - 1)
            x = cx * SS - bw / 2.0 - bb[0]
            if len(lines) == 1:
                y = cy * SS - bh / 2.0 - bb[1]
            else:
                row_cy = cy * SS - total_h_ss / 2.0 + (i + 0.5) * lh_ss
                y = row_cy - bh / 2.0 - bb[1]
            return x, y

        def _draw_chars(draw_obj, x, y, t, cur_f, col, swidth, sfill):
            if tracking_px == 0.0 or len(t) <= 1:
                draw_obj.text((x, y), t, font=cur_f, fill=col, stroke_width=swidth, stroke_fill=sfill)
            else:
                px = x
                for ch in t:
                    draw_obj.text((px, y), ch, font=cur_f, fill=col, stroke_width=swidth, stroke_fill=sfill)
                    adv = draw_obj.textlength(ch, font=cur_f)
                    px += adv + tracking_px * SS

        for i, (t, bb) in enumerate(zip(lines, bboxes)):
            x, y = _text_pos(t, bb, i)
            if outline and sw_px > 0:
                _draw_chars(ds, x, y, t, cur_font, 255, sw_px, 255)
            _draw_chars(df, x, y, t, cur_font, 255, 0, 0)

        if shadow:
            if isinstance(shadow, tuple):
                dx, dy, sa = shadow
            else:
                dx, dy, sa = (1.5, 1.5, 165)
            sh_mask = stroke_mask if (outline and sw_px > 0) else fill_mask
            sh_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
            sh_col = Image.new("RGBA", (sw, sh), (0, 0, 0, sa))
            sh_layer.paste(sh_col, (int(round(dx * SS)), int(round(dy * SS))), sh_mask)
            layer.alpha_composite(sh_layer)

        if outline and sw_px > 0:
            ol_layer = Image.new("RGBA", (sw, sh), outline)
            ol_layer.putalpha(stroke_mask.point(lambda p: int(p * (outline[3] / 255.0))))
            layer.alpha_composite(ol_layer)

        if gradient_stops:
            fm_arr = np.asarray(fill_mask)
            ys, _ = np.where(fm_arr > 16)
            if len(ys):
                y0, y1 = int(ys.min()), int(ys.max())
                grad_rgb = _make_vertical_gradient(max(1, y1 - y0 + 1), sw, gradient_stops)
                full_rgb = np.zeros((sh, sw, 4), dtype=np.uint8)
                full_rgb[y0:y1 + 1, :, :3] = grad_rgb
                full_rgb[:, :, 3] = fm_arr
                fill_img = Image.fromarray(full_rgb, "RGBA")
            else:
                fill_img = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        else:
            fill_img = Image.new("RGBA", (sw, sh), fill)
            fill_img.putalpha(fill_mask.point(lambda p: int(p * (fill[3] / 255.0))))
        layer.alpha_composite(fill_img)

        if italic:
            layer = layer.transform(
                layer.size,
                Image.AFFINE,
                (1.0, italic, -italic * cy * SS, 0.0, 1.0, 0.0),
                resample=Image.Resampling.BILINEAR,
            )
        return layer.resize(size_wh, Image.Resampling.LANCZOS)

    img = _draw_one(f, size)
    if fit_y_range is not None:
        ty0, ty1 = fit_y_range
        want_h = ty1 - ty0 + 1
        # 실제 불투명 픽셀(alpha > 16)이 정확히 [ty0, ty1] 안에 들어가고 수직 중앙 정렬되도록 조정
        arr = np.asarray(img)
        ys, xs = np.where(arr[..., 3] > 16)
        if len(ys):
            cur_y0, cur_y1 = int(ys.min()), int(ys.max())
            cur_h = cur_y1 - cur_y0 + 1
            cur_x0, cur_x1 = int(xs.min()), int(xs.max())
            crop = img.crop((cur_x0, cur_y0, cur_x1 + 1, cur_y1 + 1))
            if cur_h > want_h:
                scale = want_h / cur_h
                nw = max(1, int(round(crop.width * scale)))
                crop = crop.resize((nw, want_h), Image.Resampling.LANCZOS)
            # 폭 초과 방어
            if crop.width > size_wh[0] - 8:
                scale = (size_wh[0] - 8) / crop.width
                nh = max(1, int(round(crop.height * scale)))
                crop = crop.resize((size_wh[0] - 8, nh), Image.Resampling.LANCZOS)
            placed = Image.new("RGBA", size_wh, (0, 0, 0, 0))
            px = int(round(cx - crop.width / 2.0))
            px = max(2, min(size_wh[0] - crop.width - 2, px))
            py = ty0 + (want_h - crop.height) // 2
            placed.alpha_composite(crop, (px, py))
            img = placed
    return img


def composite_text(base: Image.Image, *args, **kwargs) -> Image.Image:
    out = base.copy().convert("RGBA")
    layer = render_text_layer(out.size, *args, **kwargs)
    out.alpha_composite(layer)
    return out


def inpaint_mask(img_rgba: Image.Image, mask_bool: np.ndarray, radius: int = 5, dilate: int = 2) -> Image.Image:
    arr = np.array(img_rgba.convert("RGB"))
    m = (mask_bool.astype(np.uint8)) * 255
    if dilate > 0:
        m = cv2.dilate(m, np.ones((3, 3), np.uint8), iterations=dilate)
    fixed = cv2.inpaint(arr, m, radius, cv2.INPAINT_TELEA)
    out = Image.fromarray(fixed).convert("RGBA")
    out.putalpha(img_rgba.split()[3])
    return out


def harmonic_rect(img_rgba: Image.Image, box: tuple[int, int, int, int], iters: int = 1200) -> Image.Image:
    x0, y0, x1, y1 = box
    arr = np.asarray(img_rgba.convert("RGBA")).astype(np.float32)
    pad = 2
    by0, bx0 = max(0, y0 - pad), max(0, x0 - pad)
    by1, bx1 = min(arr.shape[0], y1 + pad), min(arr.shape[1], x1 + pad)
    work = arr[by0:by1, bx0:bx1].copy()
    iy0, ix0 = y0 - by0, x0 - bx0
    iy1, ix1 = iy0 + (y1 - y0), ix0 + (x1 - x0)
    fixed = np.ones(work.shape[:2], dtype=bool)
    fixed[iy0:iy1, ix0:ix1] = False
    border_vals = work[fixed, :3]
    work[iy0:iy1, ix0:ix1, :3] = border_vals.mean(axis=0)
    m = ~fixed[1:-1, 1:-1]
    for _ in range(iters):
        avg = (work[:-2, 1:-1] + work[2:, 1:-1] + work[1:-1, :-2] + work[1:-1, 2:]) * 0.25
        sub = work[1:-1, 1:-1]
        sub[m, :3] = avg[m, :3]
    out = arr.copy()
    out[y0:y1, x0:x1, :3] = work[iy0:iy1, ix0:ix1, :3]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def restore_tab_profile(src: Image.Image, x0: int, x1: int, y0: int, y1: int,
                        sample_l: tuple[int, int], sample_r: tuple[int, int]) -> Image.Image:
    """가로 균일/선형 그라데이션 탭 바의 텍스트 구간을 인접 열 수직 프로파일 보간으로 복원한다."""
    arr = np.asarray(src.convert("RGBA")).copy().astype(np.float32)
    prof_l = np.median(arr[y0:y1, sample_l[0]:sample_l[1], :3], axis=1)
    prof_r = np.median(arr[y0:y1, sample_r[0]:sample_r[1], :3], axis=1)
    w = max(1, x1 - x0)
    for i in range(w):
        t = i / max(1, w - 1)
        arr[y0:y1, x0 + i, :3] = prof_l * (1.0 - t) + prof_r * t
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def make_pressed_glow(img_normal: Image.Image, orig_norm: Image.Image, orig_press: Image.Image,
                      text_box: tuple[int, int, int, int] | None = None,
                      strength: float = 0.88) -> Image.Image:
    """icon1/btn1 기반 한글 시안에 원본 icon2/btn2와 동일한 눌림 밝기+화이트 글로우를 입힌다."""
    base = np.asarray(img_normal.convert("RGBA")).astype(np.float32)
    on = np.asarray(orig_norm.convert("RGBA")).astype(np.float32)
    op = np.asarray(orig_press.convert("RGBA")).astype(np.float32)

    # 원본 알파 외곽 글로우 확장분은 보존
    extra_a = np.clip(op[..., 3] - on[..., 3], 0, 255)
    # 내부 화이트닝 비율 추정: op = on * (1 - k) + 255 * k
    # 글자 영역 밖에서 안정적인 채널 평균으로 k 계산
    denom = np.maximum(255.0 - on[..., :3].mean(axis=2), 25.0)
    num = np.maximum(0.0, op[..., :3].mean(axis=2) - on[..., :3].mean(axis=2))
    k_map = np.clip(num / denom, 0.0, 0.92)
    if text_box is not None:
        # 텍스트 영역은 주변 k의 부드러운 평균(하이라이트 과다 방지)으로 균일화
        tx0, ty0, tx1, ty1 = text_box
        k_blur = cv2.GaussianBlur(k_map, (15, 15), 0)
        k_fill = float(np.median(k_blur[ty0:ty1, tx0:tx1]))
        # 글자가 너무 하얗게 날아가지 않게 살짝 낮춤
        k_map[ty0:ty1, tx0:tx1] = np.clip(k_fill * 0.68, 0.25, 0.62)
    else:
        k_map = cv2.GaussianBlur(k_map, (7, 7), 0)

    k = k_map[..., None] * strength
    rgb = base[..., :3] * (1.0 - k) + 255.0 * k
    out_a = np.maximum(base[..., 3], op[..., 3])
    # 원본 확장 글로우 픽셀은 밝은 흰색으로 채움
    glow_mask = extra_a > 10
    rgb[glow_mask] = op[glow_mask, :3]
    out = np.dstack([np.clip(rgb, 0, 255), np.clip(out_a, 0, 255)]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def extract_cpk_assets(cpk_path: Path) -> tuple[dict[str, Image.Image], dict[str, bytes], dict[str, bytes]]:
    sys.path.insert(0, str(ROOT / "build"))
    import port_gl_units as pgu

    _, members, _ = pgu.read_cpk(cpk_path.read_bytes())
    by_name = {m["name"]: m["body"] for m in members}
    frames_out: dict[str, Image.Image] = {}
    tuto_bytes: dict[str, bytes] = {}
    for k, v in by_name.items():
        if k.startswith("global_tfa_tuto") and k.endswith(".png"):
            tuto_bytes[k] = v
    for pl_name in sorted(k for k in by_name if k.endswith(".plist")):
        stem = pl_name[:-6]
        png_name = stem + ".png"
        if png_name not in by_name:
            continue
        pl = plistlib.loads(by_name[pl_name])
        sheet = Image.open(io.BytesIO(by_name[png_name])).convert("RGBA")
        for fn, fd in pl.get("frames", {}).items():
            sw, sh = _nums(fd["sourceSize"])
            ox, oy, cw, ch = _nums(fd["sourceColorRect"])
            fx, fy, fw, fh = _nums(fd["frame"])
            rot = fd.get("rotated", False)
            rw, rh = (fh, fw) if rot else (fw, fh)
            piece = sheet.crop((fx, fy, fx + rw, fy + rh))
            if rot:
                piece = piece.rotate(90, expand=True)
            canvas = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
            canvas.paste(piece, (ox, oy))
            key = f"{stem}:{fn}"
            frames_out[key] = canvas
            # 중복 없는 짧은 키도 조회 편의용 등록 (tfa 우선)
            if fn not in frames_out or stem == "tfa":
                frames_out[fn] = canvas
    return frames_out, tuto_bytes, by_name


def make_checker(w: int, h: int, cell: int = 8) -> Image.Image:
    im = Image.new("RGBA", (w, h), (34, 37, 45, 255))
    d = ImageDraw.Draw(im)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            if ((x // cell) + (y // cell)) % 2:
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=(50, 54, 64, 255))
    return im


def build_compare_sheet(
    pairs: list[tuple[str, Image.Image, Image.Image]],
    out_path: Path,
    scale: int = 2,
    cols: int = 2,
    title: str = "",
) -> None:
    lf = ImageFont.truetype(FONT_PATH, 14)
    try:
        lf.set_variation_by_axes([700])
    except Exception:
        pass
    tiles = []
    for name, before, after in pairs:
        bw, bh = before.width * scale, before.height * scale
        aw, ah = after.width * scale, after.height * scale
        gap = 12
        bg_b = make_checker(bw, bh)
        bg_b.alpha_composite(before.resize((bw, bh), Image.Resampling.NEAREST))
        bg_a = make_checker(aw, ah)
        bg_a.alpha_composite(after.resize((aw, ah), Image.Resampling.NEAREST))
        tile_w = max(bw + aw + gap + 20, 320)
        tile_h = max(bh, ah) + 46
        tile = Image.new("RGB", (tile_w, tile_h), (24, 27, 34))
        d = ImageDraw.Draw(tile)
        d.text((10, 6), f"{name}  ({before.width}x{before.height})", fill=(230, 236, 255), font=lf)
        d.text((10, 24), "BEFORE", fill=(255, 190, 120), font=lf)
        d.text((10 + bw + gap, 24), "AFTER", fill=(130, 245, 165), font=lf)
        tile.paste(bg_b.convert("RGB"), (10, 42))
        tile.paste(bg_a.convert("RGB"), (10 + bw + gap, 42))
        # 테두리 구분
        d.rectangle([0, 0, tile_w - 1, tile_h - 1], outline=(58, 64, 78))
        tiles.append(tile)

    rows = (len(tiles) + cols - 1) // cols
    col_w = [max(tiles[r * cols + c].width for r in range(rows) if r * cols + c < len(tiles)) for c in range(cols)]
    row_h = [max(tiles[r * cols + c].height for c in range(cols) if r * cols + c < len(tiles)) for r in range(rows)]
    top_pad = 38 if title else 14
    sheet_w = sum(col_w) + 14 * (cols + 1)
    sheet_h = top_pad + sum(row_h) + 14 * (rows + 1)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (14, 16, 22))
    if title:
        tf = ImageFont.truetype(FONT_PATH, 20)
        try:
            tf.set_variation_by_axes([800])
        except Exception:
            pass
        ImageDraw.Draw(sheet).text((16, 10), title, fill=(255, 240, 180), font=tf)
    y = top_pad + 14
    for r in range(rows):
        x = 14
        for c in range(cols):
            idx = r * cols + c
            if idx < len(tiles):
                sheet.paste(tiles[idx], (x, y))
            x += col_w[c] + 14
        y += row_h[r] + 14
    sheet.save(out_path)
    print(f"compare saved: {out_path.name} {sheet.size}")


# --- 개별 프레임 제작 함수 ---

WARN_GRAD = [
    (0.00, (245, 92, 16)),
    (0.32, (242, 130, 10)),
    (0.54, (250, 232, 82)),
    (0.76, (242, 152, 8)),
    (1.00, (226, 114, 0)),
]


def make_warning_text() -> Image.Image:
    # 108x31, jp_morale_logic.h:507-510: 불투명 픽셀 y=6..24 수직 중앙 정렬
    return render_text_layer(
        (108, 31),
        "경고!",
        cx=54,
        cy=15,
        max_w=86,
        start_size=19,
        gradient_stops=WARN_GRAD,
        outline=(42, 16, 6, 255),
        outline_w=2.0,
        italic=ITALIC_SLANT,
        shadow=(0.8, 0.8, 170),
        fit_y_range=(6, 24),
    )


def make_ready_text() -> Image.Image:
    # 108x30, jp_morale_logic.h:507-510: 불투명 픽셀 y=6..23 수직 중앙 정렬
    return render_text_layer(
        (108, 30),
        "준비 완료!",
        cx=54,
        cy=14.5,
        max_w=92,
        start_size=17,
        gradient_stops=WARN_GRAD,
        outline=(42, 16, 6, 255),
        outline_w=2.0,
        italic=ITALIC_SLANT,
        shadow=(0.8, 0.8, 170),
        fit_y_range=(6, 23),
    )


def make_moogle_icon_text(orig: Image.Image, lines: str | list[str], box: tuple[int, int, int, int],
                          cy: float, start_size: float, max_w: float,
                          line_gap: float = 1.08) -> Image.Image:
    """모그리 아이콘(tuto_help_icon1, tfa_rule_icon1) 하단 영문 텍스트 영역만 정밀 소거 후 한글 합성."""
    x0, y0, x1, y1 = box
    arr = np.asarray(orig.convert("RGBA"))
    rgb = arr[..., :3].astype(np.int32)
    a = arr[..., 3]
    lum = rgb.mean(axis=2)
    # 1단계: 영문 밝은 글자 채움(고휘도·저채도/크림색) 검출
    sub_rgb = rgb[y0:y1, x0:x1]
    sub_a = a[y0:y1, x0:x1]
    sub_lum = lum[y0:y1, x0:x1]
    sat = sub_rgb.max(axis=2) - sub_rgb.min(axis=2)
    bright_text = (sub_lum > 168) & (sub_rgb[..., 0] > 180) & (sub_rgb[..., 1] > 170) & (sat < 115) & (sub_a > 120)
    # 2단계: 글자 바로 주변(팽창 3px) 안의 검은 외곽선만 선택 (모그리 깃털/배경 그림자 침범 방지)
    near_text = cv2.dilate(bright_text.astype(np.uint8), np.ones((7, 7), np.uint8), iterations=1) > 0
    dark_ol = near_text & (sub_lum < 72) & (sub_a > 100)
    mask = np.zeros(a.shape, dtype=bool)
    mask[y0:y1, x0:x1] = bright_text | dark_ol
    cleaned = inpaint_mask(orig, mask, radius=4, dilate=1)
    shadow_pad = Image.new("RGBA", orig.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_pad)
    sy0 = max(y0, int(cy) - 16)
    sy1 = min(y1 - 2, int(cy) + 15)
    sd.ellipse([x0 + 6, sy0, x1 - 6, sy1], fill=(10, 8, 6, 120))
    shadow_pad = shadow_pad.filter(ImageFilter.GaussianBlur(3.5))
    # 원본 알파 안쪽에만 적용
    sp_arr = np.asarray(shadow_pad).copy()
    sp_arr[..., 3] = (sp_arr[..., 3].astype(np.float32) * (a.astype(np.float32) / 255.0)).astype(np.uint8)
    cleaned.alpha_composite(Image.fromarray(sp_arr, "RGBA"))
    return composite_text(
        cleaned,
        lines,
        cx=orig.width / 2.0,
        cy=cy,
        max_w=max_w,
        start_size=start_size,
        fill=(255, 244, 178, 255),
        gradient_stops=[(0.0, (255, 250, 205)), (0.55, (255, 232, 132)), (1.0, (238, 198, 72))],
        outline=(18, 14, 10, 255),
        outline_w=2.4,
        italic=0.0,
        line_gap=line_gap,
        shadow=(1.2, 1.5, 200),
    )


def make_tfa_bonus_btn(orig: Image.Image, btn: str) -> Image.Image:
    """tfa_bonus_btn1/2/3 (105x104): 하단 Available Rewards 소거 후 획득 가능 / 보상."""
    fills = {
        "btn1": (255, 233, 168, 255),
        "btn2": (255, 255, 255, 255),
        "btn3": (225, 225, 225, 255),
    }
    arr = np.asarray(orig.convert("RGB")).astype(int)
    lum = arr.mean(axis=2)
    m = np.zeros(lum.shape, dtype=bool)
    rgb = arr[62:102, 6:99]
    lsub = lum[62:102, 6:99]
    if btn == "btn2":
        # btn2는 밝게 날아간 상태라 중앙 텍스트+주변만 넓게 복원
        l2 = lum[62:100, 10:95]
        m[62:100, 10:95] = (l2 > 125) | (l2 < 70)
    else:
        m[62:102, 6:99] = ((lsub > 105) & (rgb.min(axis=2) > 65)) | (lsub < 48)
    im = inpaint_mask(orig, m, radius=6, dilate=3)
    im = inpaint_mask(im, m, radius=6, dilate=2)
    return composite_text(
        im,
        ["획득 가능", "보상"],
        cx=52.0,
        cy=79.0,
        max_w=86.0,
        start_size=15.5,
        fill=fills[btn],
        outline=(0, 0, 0, 255),
        outline_w=2.0,
        italic=ITALIC_SLANT,
        line_gap=1.06,
        shadow=(1.0, 1.0, 175),
    )


def make_gambit_bonus_badge(orig: Image.Image) -> Image.Image:
    """tfa_gambit_bonus_badge (137x38): 우측 깔끔한 알약 테두리·그라데이션 좌우 반전 복원, x>=64 100% 보존."""
    assert orig.size == (137, 38)
    orig_arr = np.asarray(orig.convert("RGBA"))
    # 깨끗한 청록 수직 슬라이스 (x=82..102, '+' 와 '%' 사이 빈 구간; 모든 배경 픽셀 R==0)
    col_clean = np.median(orig_arr[:, 82:102, :], axis=1).astype(np.uint8)  # (38, 4)
    out = orig_arr.copy()
    # x=0..19: 우측 둥근 캡(x=117..136) 좌우 반전 복원 (원본 좌상단 'C' 흰 호 잔재 0px 보장)
    # x=20..63: 직선 청록 그라데이션 슬라이스 복원
    for x in range(0, 64):
        xs = 136 - x
        if x < 20:
            col = orig_arr[:, xs, :].copy()
            # xs<=120 구간에 '%' 끝 안티앨리어싱/그림자(R>2 또는 alpha 상승)가 닿는 행만 깨끗한 청록 슬라이스로 치환
            pct_hit = (xs <= 120) & ((col[:, 0] > 2) | (col[:, 3].astype(np.int32) > col_clean[:, 3].astype(np.int32) + 2))
            col[pct_hit] = col_clean[pct_hit]
            out[:, x, :] = col
        else:
            out[:, x, :] = col_clean
    # '+' 좌측 팔 (y=17..21, x=60..63) 원본 보존
    out[17:22, 60:64, :] = orig_arr[17:22, 60:64, :]
    im = Image.fromarray(out, "RGBA")
    # 텍스트는 x<60 내부 알약 영역에만 깔끔하게 중앙 정렬
    txt = render_text_layer(
        orig.size,
        ["챌린지", "보너스:"],
        cx=38.5,
        cy=18.5,
        max_w=42.0,
        start_size=11.0,
        fill=(255, 255, 255, 255),
        outline=(8, 42, 42, 255),
        outline_w=1.0,
        italic=0.0,
        line_gap=1.06,
        shadow=(0.6, 0.6, 140),
    )
    im.alpha_composite(txt)
    # x>=64 강제 원본 복원 (바이트 단위 100% 불변식 보장)
    final = np.asarray(im).copy()
    final[:, 64:, :] = orig_arr[:, 64:, :]
    return Image.fromarray(final, "RGBA")


def make_total_damage_text() -> Image.Image:
    """result_txt_totaldamage.png (188x32, quest_ext3.plist): 원본 'Total Damage' 스타일 일치 '총 대미지'."""
    size_wh = (188, 32)
    sw, sh = size_wh[0] * SS, size_wh[1] * SS
    f, _ = fit_font(["총 대미지"], max_w=146.0, start=20.0, outline_w=1.2, weight=800)
    cx, cy = 94.0, 16.5
    fill_mask = Image.new("L", (sw, sh), 0)
    rim_mask = Image.new("L", (sw, sh), 0)
    ol_mask = Image.new("L", (sw, sh), 0)
    df = ImageDraw.Draw(fill_mask)
    dr = ImageDraw.Draw(rim_mask)
    do = ImageDraw.Draw(ol_mask)
    bb = df.textbbox((0, 0), "총 대미지", font=f)
    tx = cx * SS - (bb[2] - bb[0]) / 2.0 - bb[0]
    ty = cy * SS - (bb[3] - bb[1]) / 2.0 - bb[1]
    do.text((tx, ty), "총 대미지", font=f, fill=255, stroke_width=int(round(1.2 * SS)), stroke_fill=255)
    dr.text((tx, ty), "총 대미지", font=f, fill=255, stroke_width=int(round(0.65 * SS)), stroke_fill=255)
    df.text((tx, ty), "총 대미지", font=f, fill=255)

    layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sh_mask = ol_mask.filter(ImageFilter.GaussianBlur(radius=1.5 * SS))
    sh_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 210))
    sh_layer.putalpha(sh_mask.point(lambda p: int(min(255, p * 1.05))))
    layer.alpha_composite(sh_layer, (int(0.5 * SS), int(0.6 * SS)))
    ol_layer = Image.new("RGBA", (sw, sh), (0, 23, 46, 255))
    ol_layer.putalpha(ol_mask)
    layer.alpha_composite(ol_layer)
    rim_arr = np.asarray(rim_mask)
    ys_r, _ = np.where(rim_arr > 16)
    if len(ys_r):
        ry0, ry1 = int(ys_r.min()), int(ys_r.max())
        grad_r = _make_vertical_gradient(
            max(1, ry1 - ry0 + 1), sw,
            [(0.0, (52, 138, 224)), (0.35, (28, 92, 168)), (0.8, (18, 68, 128)), (1.0, (46, 128, 206))],
        )
        rim_rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
        rim_rgba[ry0:ry1 + 1, :, :3] = grad_r
        rim_rgba[:, :, 3] = rim_arr
        layer.alpha_composite(Image.fromarray(rim_rgba, "RGBA"))
    fill_layer = Image.new("RGBA", (sw, sh), (194, 209, 235, 255))
    fill_layer.putalpha(fill_mask)
    layer.alpha_composite(fill_layer)
    layer = layer.transform(
        layer.size,
        Image.AFFINE,
        (1.0, ITALIC_SLANT, -ITALIC_SLANT * cy * SS, 0.0, 1.0, 0.0),
        resample=Image.Resampling.BILINEAR,
    )
    return layer.resize(size_wh, Image.Resampling.LANCZOS)


def make_ranking_details_btn(orig1: Image.Image, orig2: Image.Image) -> tuple[Image.Image, Image.Image]:
    """tfa_ranking_details_btn1/2 (126x102): 금빛 외곽 프레임 보존, 중앙 붉은 패널 텍스트 교체."""
    arr = np.asarray(orig1.convert("RGB")).astype(int)
    lum = arr.mean(axis=2)
    sat = arr.max(axis=2) - arr.min(axis=2)
    m = np.zeros(lum.shape, dtype=bool)
    # 중앙 붉은 패널 안의 흰색 글자 + 검은 외곽선만 마스킹
    m[22:78, 18:108] = ((lum[22:78, 18:108] > 125) & (sat[22:78, 18:108] < 130)) | (lum[22:78, 18:108] < 48)
    clean1 = inpaint_mask(orig1, m, radius=6, dilate=3)
    clean1 = inpaint_mask(clean1, m, radius=6, dilate=2)
    out1 = composite_text(
        clean1,
        ["랭킹", "상세"],
        cx=63.0,
        cy=50.5,
        max_w=82.0,
        start_size=24.0,
        fill=(255, 255, 255, 255),
        outline=(55, 14, 14, 255),
        outline_w=2.0,
        italic=0.0,
        line_gap=1.08,
        shadow=(1.0, 1.5, 185),
    )
    out2 = make_pressed_glow(out1, orig1, orig2, text_box=(22, 22, 104, 78), strength=0.92)
    return out1, out2


def make_tier_nummax(orig: Image.Image, is_lock: bool = False, is_hl: bool = False) -> Image.Image:
    """tfa_tier_nummax*.png (42x42): 원형 배지 내부 'Max' 소거 후 '최대' 합성."""
    # 중앙 원 내부의 밝은 글자 + 어두운 외곽선만 복원
    im = harmonic_rect(orig, (4, 12, 38, 30), iters=900)
    outline = (22, 22, 22, 255)
    fill = (255, 255, 255, 255)
    if is_lock:
        fill = (232, 232, 232, 255)
    elif is_hl:
        fill = (255, 255, 255, 255)
        outline = (16, 48, 24, 255)
    return composite_text(
        im,
        "최대",
        cx=20.5,
        cy=21.0,
        max_w=32.0,
        start_size=14.0,
        fill=fill,
        outline=outline,
        outline_w=1.8,
        italic=0.08,
        shadow=(0.6, 0.8, 170),
    )


def make_raid_orb_prple(orig: Image.Image) -> Image.Image:
    """tfa_raid_orb_prple.png (80x32): make_cow_image_ko.py 로직 그대로."""
    keep_x = 32
    im = Image.new("RGBA", orig.size, (0, 0, 0, 0))
    im.paste(orig.crop((0, 0, keep_x, orig.height)), (0, 0))
    return composite_text(
        im,
        "소비",
        cx=keep_x + (orig.width - keep_x) / 2.0,
        cy=orig.height / 2.0 + 0.5,
        max_w=orig.width - keep_x - 4,
        start_size=17.0,
        fill=(200, 235, 235, 255),
        outline=(10, 20, 25, 255),
        outline_w=2.0,
        italic=0.0,
        shadow=False,
    )


def run_howtoplay_draft(tuto_bytes: dict[str, bytes], out_root: Path) -> list[tuple[str, Image.Image, Image.Image]]:
    htp_orig = out_root / "p3_draft" / "howtoplay_orig"
    htp_ko = out_root / "p3_draft" / "howtoplay_ko"
    htp_orig.mkdir(parents=True, exist_ok=True)
    htp_ko.mkdir(parents=True, exist_ok=True)
    for fn, data in sorted(tuto_bytes.items()):
        (htp_orig / fn).write_bytes(data)

    # 원본 build/make_cow_howtoplay_ko.py를 수정하지 않고 동적 로드하여 입출력 경로만 스크래치로 유도
    spec = importlib.util.spec_from_file_location("cow_htp", ROOT / "build" / "make_cow_howtoplay_ko.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.SRC = htp_orig
    mod.OUT = htp_ko

    generated = 0
    for name, page_spec in sorted(mod.PAGES.items()):
        mock = mod.make_page(name, page_spec)
        mock.save(htp_ko / name)
        generated += 1
    print(f"howtoplay generated: {generated} pages -> {htp_ko}")

    reps = [
        "global_tfa_tuto1000_1.png", "global_tfa_tuto2000_1.png",
        "global_tfa_tuto3000_1.png", "global_tfa_tuto4000_1.png",
        "global_tfa_tuto4000_2.png", "global_tfa_tuto5000_1.png",
    ]
    pairs = []
    for name in reps:
        if (htp_orig / name).exists() and (htp_ko / name).exists():
            pairs.append((
                name,
                Image.open(htp_orig / name).convert("RGBA"),
                Image.open(htp_ko / name).convert("RGBA"),
            ))
    return pairs


def _paste_frame_into_sheet(sheet: Image.Image, draft: Image.Image, fd: dict) -> None:
    """plist frame 메타데이터(sourceSize/sourceColorRect/frame/rotated)에 맞춰 조각을 정확히 합성."""
    sw, sh = _nums(fd["sourceSize"])
    if draft.size != (sw, sh):
        raise ValueError(f"draft size {draft.size} != sourceSize {(sw, sh)}")
    ox, oy, cw, ch = _nums(fd["sourceColorRect"])
    piece = draft.crop((ox, oy, ox + cw, oy + ch))
    rot = bool(fd.get("rotated", False))
    if rot:
        piece = piece.rotate(-90, expand=True)
    fx, fy, fw, fh = _nums(fd["frame"])
    want_w, want_h = (fh, fw) if rot else (fw, fh)
    if piece.size != (want_w, want_h):
        raise ValueError(f"piece size {piece.size} != frame rect {(want_w, want_h)}")
    sheet.paste(piece, (fx, fy))


def _crop_frame_from_sheet(sheet: Image.Image, fd: dict) -> Image.Image:
    """plist frame 메타데이터(rotated 포함)에 맞춰 시트에서 프레임을 재추출."""
    sw, sh = _nums(fd["sourceSize"])
    ox, oy, cw, ch = _nums(fd["sourceColorRect"])
    fx, fy, fw, fh = _nums(fd["frame"])
    rot = bool(fd.get("rotated", False))
    rw, rh = (fh, fw) if rot else (fw, fh)
    piece = sheet.crop((fx, fy, fx + rw, fy + rh))
    if rot:
        piece = piece.rotate(90, expand=True)
    canvas = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    canvas.paste(piece, (ox, oy))
    return canvas


def apply_p3_assets(
    src_cpk: Path,
    morale_drafts: dict[str, Image.Image],
    tfa_drafts: dict[str, Image.Image],
    htp_ko_dir: Path,
    out_root: Path,
) -> None:
    """완성된 CoW P3 에셋(morale_ko 4종 + 아틀라스 53종 + How-to-Play 18장)을 프로젝트에 적용·검증."""
    sys.path.insert(0, str(ROOT / "build"))
    import port_gl_units as pgu

    # 1. morale_ko/ 4종 덮어쓰기 (+ v020_gl_port/ui_ko/morale/ 동기화)
    MORALE_KO_DIR.mkdir(parents=True, exist_ok=True)
    for fn, im in sorted(morale_drafts.items()):
        im.save(MORALE_KO_DIR / fn)
    print(f"[APPLY] morale_ko/ updated: {len(morale_drafts)} files -> {MORALE_KO_DIR}")
    if V020_MORALE_KO_DIR.is_dir():
        for fn, im in sorted(morale_drafts.items()):
            im.save(V020_MORALE_KO_DIR / fn)
        print(f"[APPLY] v020_gl_port/ui_ko/morale/ synced: {len(morale_drafts)} files -> {V020_MORALE_KO_DIR}")
    else:
        print(f"[APPLY] v020_gl_port/ui_ko/morale/ not present, skipped")

    # 2. src_cpk(백업본) 기반 tfa_cow.cpk 외과 패치
    orig_raw = src_cpk.read_bytes()
    orig_sha = hashlib.sha256(orig_raw).hexdigest()
    _, orig_members, _ = pgu.read_cpk(orig_raw)
    orig_names = [(m["dir"], m["name"]) for m in orig_members]
    by_name = {m["name"]: m["body"] for m in orig_members}
    orig_plists = {m["name"]: m["body"] for m in orig_members if m["name"].endswith(".plist")}

    target_stems = ("tfa", "tfa_ext2", "quest_ext3", "common_ext2")
    patched_sheets: dict[str, bytes] = {}
    sheet_applied: dict[str, list[str]] = {s: [] for s in target_stems}
    rot_count = 0

    for stem in target_stems:
        pl_name = f"{stem}.plist"
        png_name = f"{stem}.png"
        pl = plistlib.loads(by_name[pl_name])["frames"]
        orig_sheet = Image.open(io.BytesIO(by_name[png_name])).convert("RGBA")
        sheet = orig_sheet.copy()
        for fn, draft in sorted(tfa_drafts.items()):
            if fn in pl:
                fd = pl[fn]
                if fd.get("rotated", False):
                    rot_count += 1
                _paste_frame_into_sheet(sheet, draft, fd)
                sheet_applied[stem].append(fn)
        assert sheet.size == orig_sheet.size and sheet.mode == "RGBA"
        buf = io.BytesIO()
        sheet.save(buf, format="PNG")
        patched_sheets[png_name] = buf.getvalue()
        print(f"[APPLY] atlas {png_name}: {len(sheet_applied[stem])} frames patched ({sheet.size}, {len(patched_sheets[png_name])} bytes)")

    # 누락 프레임 확인 (53종 전부 최소 1개 아틀라스에 반영되었는지)
    all_applied = set().union(*sheet_applied.values())
    missing_frames = sorted(set(tfa_drafts.keys()) - all_applied)
    if missing_frames:
        raise SystemExit(f"패치 대상 아틀라스에 없는 프레임: {missing_frames}")
    print(f"[APPLY] unique frames patched: {len(all_applied)} (rotated slots: {rot_count})")
    for dup in ("middlebutton_label_reset.png", "tuto_help_icon1.png", "tuto_help_icon2.png"):
        owners = [s for s in target_stems if dup in sheet_applied[s]]
        print(f"  duplicate frame {dup}: updated in {owners}")

    # How-to-Play 18장 교체
    htp_map: dict[str, bytes] = {}
    for p in sorted(htp_ko_dir.glob("global_tfa_tuto*.png")):
        htp_map[p.name] = p.read_bytes()
    orig_tuto_names = sorted(m["name"] for m in orig_members if m["name"].startswith("global_tfa_tuto") and m["name"].endswith(".png"))
    if sorted(htp_map.keys()) != orig_tuto_names:
        raise SystemExit(f"How-to-Play 파일 집합 불일치: got={len(htp_map)} vs orig={len(orig_tuto_names)}")

    files = []
    replaced_pngs = 0
    for m in orig_members:
        d, n, body, ex = m["dir"], m["name"], m["body"], m["extract_size"]
        if n in patched_sheets:
            body = patched_sheets[n]
            ex = len(body)
            replaced_pngs += 1
        elif n in htp_map:
            body = htp_map[n]
            ex = len(body)
            replaced_pngs += 1
        files.append((d, n, body, ex))

    cpk_bytes = pgu.build_cpk(files)
    CPK_PATH.write_bytes(cpk_bytes)
    new_sha = hashlib.sha256(cpk_bytes).hexdigest()
    print(f"[APPLY] wrote {CPK_PATH}")
    print(f"  before: {len(orig_raw)} bytes  sha256={orig_sha}")
    print(f"  after : {len(cpk_bytes)} bytes  sha256={new_sha}")
    print(f"  replaced entries: {replaced_pngs} (4 atlases + {len(htp_map)} tuto)")

    # 3. 재독립 검증
    ver_raw = CPK_PATH.read_bytes()
    _, ver_members, _ = pgu.read_cpk(ver_raw)
    ver_names = [(m["dir"], m["name"]) for m in ver_members]
    if len(ver_members) != len(orig_members) or set(ver_names) != set(orig_names):
        raise SystemExit(f"엔트리 개수/파일명 불일치: {len(ver_members)} vs {len(orig_members)}")
    ver_by_name = {m["name"]: m["body"] for m in ver_members}

    # 모든 plist 바이트 무변경 확인
    for pln, orig_body in orig_plists.items():
        if ver_by_name[pln] != orig_body:
            raise SystemExit(f"plist 바이트 변경 감지: {pln}")
    print(f"[VERIFY] entries={len(ver_members)} exact match, {len(orig_plists)} plists byte-identical")

    # 패치된 4개 아틀라스 + 18개 tuto PNG 무결성·크기·RGBA 확인
    for png_name in [f"{s}.png" for s in target_stems] + orig_tuto_names:
        im_v = Image.open(io.BytesIO(ver_by_name[png_name]))
        im_v.verify()
        im_v2 = Image.open(io.BytesIO(ver_by_name[png_name]))
        im_o = Image.open(io.BytesIO(by_name[png_name]))
        if im_v2.size != im_o.size or im_v2.mode != "RGBA":
            raise SystemExit(f"PNG 규격 불일치 {png_name}: {im_v2.size} {im_v2.mode} vs {im_o.size} {im_o.mode}")
    print(f"[VERIFY] {len(target_stems)} atlases + {len(orig_tuto_names)} tuto PNGs verified (PIL verify + WxH + RGBA)")

    # 10개 주요 프레임 재추출 및 0px 어긋남 검증 + 비교 시트 저장
    check_specs = [
        ("tfa", "tfa_gambit_bonus_badge.png"),
        ("quest_ext3", "result_txt_totaldamage.png"),
        ("common_ext2", "middlebutton_label_reset.png"),
        ("tfa_ext2", "middlebutton_label_reset.png"),
        ("tfa", "tuto_help_icon1.png"),
        ("quest_ext3", "tuto_help_icon2.png"),
        ("tfa", "mba_tab_abilities_on.png"),
        ("tfa", "tfa_bonus_btn1.png"),
        ("tfa", "tfa_ranking_details_btn1.png"),
        ("tfa", "tfa_rule_icon1.png"),
    ]
    re_pairs = []
    for stem, fn in check_specs:
        pl = plistlib.loads(ver_by_name[f"{stem}.plist"])["frames"]
        fd = pl[fn]
        orig_sheet = Image.open(io.BytesIO(by_name[f"{stem}.png"])).convert("RGBA")
        new_sheet = Image.open(io.BytesIO(ver_by_name[f"{stem}.png"])).convert("RGBA")
        orig_crop = _crop_frame_from_sheet(orig_sheet, fd)
        new_crop = _crop_frame_from_sheet(new_sheet, fd)
        want = tfa_drafts[fn]
        # 패치된 조각 영역(sourceColorRect) 바이트 100% 일치 확인 (0px 어긋남)
        ox, oy, cw, ch = _nums(fd["sourceColorRect"])
        got_bytes = new_crop.crop((ox, oy, ox + cw, oy + ch)).tobytes()
        want_bytes = want.crop((ox, oy, ox + cw, oy + ch)).tobytes()
        if got_bytes != want_bytes:
            raise SystemExit(f"재추출 픽셀 불일치: {stem}:{fn}")
        re_pairs.append((f"{stem}:{fn}", orig_crop, new_crop))
    print(f"[VERIFY] re-extracted {len(check_specs)} key frames from patched tfa_cow.cpk: 0px offset, byte-exact match!")
    build_compare_sheet(
        re_pairs,
        out_root / "p3_verify_reextracted.png",
        scale=2,
        cols=2,
        title="tfa_cow.cpk 패치 후 재추출 검증 10종 (Orig | Re-extracted, 2x)",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--bak", type=Path, default=None,
                        help="원본 기준 CPK 경로 (기본: build/out/cow_ref/tfa_cow.cpk.orig)")
    parser.add_argument("--apply", action="store_true",
                        help="검증 통과 시 morale_ko/ 4종과 tfa_cow.cpk에 실제 적용")
    args = parser.parse_args()
    out_root = args.out.resolve()

    # 안전 가드: 정식 폴더를 드래프트 출력 경로로 지정하지 않음
    forbidden = (MORALE_KO_DIR.resolve(), CPK_PATH.resolve())
    for fb in forbidden:
        if out_root == fb or fb in out_root.parents:
            raise SystemExit(f"금지된 출력 경로: {out_root}")

    src_cpk = args.bak.resolve() if args.bak is not None else ORIG_CPK_PATH
    if not src_cpk.is_file():
        raise FileNotFoundError(f"원본 CPK가 없습니다: {src_cpk}")
    src_sha = hashlib.sha256(src_cpk.read_bytes()).hexdigest()
    if src_sha != ORIG_CPK_SHA256:
        raise RuntimeError(
            f"원본 CPK SHA-256 불일치 ({src_cpk}): got {src_sha}, expected {ORIG_CPK_SHA256}"
        )

    morale_out = out_root / "p3_draft" / "morale_ko"
    tfa_out = out_root / "p3_draft" / "tfa_sprites"
    morale_out.mkdir(parents=True, exist_ok=True)
    tfa_out.mkdir(parents=True, exist_ok=True)

    print("loading CPK:", src_cpk)
    frames, tuto_bytes, _ = extract_cpk_assets(src_cpk)
    print(f"  tuto pages in CPK: {len(tuto_bytes)}")

    # === 1. morale_ko/ 4종 === (항상 --bak CPK 원본에서 직접 추출해 멱등성 보장)
    morale_drafts: dict[str, Image.Image] = {}
    morale_pairs: list[tuple[str, Image.Image, Image.Image]] = []

    p_ret_orig = out_root / "p3_orig" / "morale_ko" / "battle_list_return_btn1.png"
    m_ret_orig = Image.open(p_ret_orig if p_ret_orig.is_file() else REUSE_MORALE_RETURN).convert("RGBA")
    m_ret_new = Image.open(REUSE_MORALE_RETURN).convert("RGBA")
    morale_drafts["battle_list_return_btn1.png"] = m_ret_new
    morale_pairs.append(("battle_list_return_btn1.png", m_ret_orig, m_ret_new))

    warn_orig = frames["tfa:monster_ability_warning_text.png"]
    warn_new = make_warning_text()
    morale_drafts["monster_ability_warning_text.png"] = warn_new
    morale_pairs.append(("monster_ability_warning_text.png", warn_orig, warn_new))

    ready_orig = frames["tfa:player_ability_ready_text.png"]
    ready_new = make_ready_text()
    morale_drafts["player_ability_ready_text.png"] = ready_new
    morale_pairs.append(("player_ability_ready_text.png", ready_orig, ready_new))

    help1_orig = frames["tfa:tuto_help_icon1.png"]
    help1_new = make_moogle_icon_text(help1_orig, "도움말", (16, 65, 92, 97), cy=80.5, start_size=21.0, max_w=74.0)
    morale_drafts["tuto_help_icon1.png"] = help1_new
    morale_pairs.append(("tuto_help_icon1.png", help1_orig, help1_new))

    for fn, im in morale_drafts.items():
        im.save(morale_out / fn)
    print(f"morale_ko drafts saved: {len(morale_drafts)} -> {morale_out}")

    # === 2. tfa_cow.cpk 영문 프레임 전수 ===
    tfa_drafts: dict[str, Image.Image] = {}
    tfa_pairs: list[tuple[str, Image.Image, Image.Image]] = []

    def add_tfa(name: str, orig_key: str, new_img: Image.Image) -> None:
        orig_img = frames[orig_key]
        tfa_drafts[name] = new_img
        tfa_pairs.append((name, orig_img, new_img))

    # 2-A) 기존 한글 재사용 6종 + tfa_label_reset.png (총 7종)
    for fn, src_path in REUSE_TFA.items():
        if fn in frames:
            im = Image.open(src_path).convert("RGBA")
            add_tfa(fn, fn, im)

    # 2-B) morale_ko/ 공유 3종 + tuto_help_icon2.png
    add_tfa("monster_ability_warning_text.png", "tfa:monster_ability_warning_text.png", warn_new.copy())
    add_tfa("player_ability_ready_text.png", "tfa:player_ability_ready_text.png", ready_new.copy())
    add_tfa("tuto_help_icon1.png", "tfa:tuto_help_icon1.png", help1_new.copy())
    help2_new = make_pressed_glow(
        help1_new,
        frames["tfa:tuto_help_icon1.png"],
        frames["tfa:tuto_help_icon2.png"],
        text_box=(14, 64, 90, 98),
        strength=0.90,
    )
    add_tfa("tuto_help_icon2.png", "tfa:tuto_help_icon2.png", help2_new)

    # 2-C) 투명 배경 텍스트 25종 (+ result_txt_totaldamage.png, result_expertgambit.png)
    add_tfa(
        "result_txt_total.png",
        "quest_ext3:result_txt_total.png",
        render_text_layer(
            (104, 40),
            "합계",
            cx=52, cy=19, max_w=86, start_size=26,
            gradient_stops=[(0.0, (245, 252, 255)), (0.5, (165, 222, 255)), (1.0, (92, 178, 245))],
            outline=(10, 26, 52, 255), outline_w=2.4, italic=ITALIC_SLANT, shadow=(1.0, 1.4, 170),
        ),
    )
    add_tfa(
        "result_txt_totaldamage.png",
        "quest_ext3:result_txt_totaldamage.png",
        make_total_damage_text(),
    )
    add_tfa(
        "manage_party_text.png",
        "tfa:manage_party_text.png",
        render_text_layer(
            (296, 104),
            "파티 편성",
            cx=148, cy=51, max_w=230, start_size=44,
            fill=(255, 255, 255, 255), outline=(28, 30, 38, 255), outline_w=1.5,
            italic=0.0, shadow=(1.5, 2.0, 150),
        ),
    )
    add_tfa(
        "tfa_available_bonus_text.png",
        "tfa:tfa_available_bonus_text.png",
        render_text_layer(
            (386, 31),
            "획득 가능 보상",
            cx=193, cy=15, max_w=230, start_size=22,
            gradient_stops=[(0.0, (255, 246, 182)), (0.55, (255, 233, 130)), (1.0, (232, 198, 66))],
            outline=(18, 12, 6, 255), outline_w=1.8, italic=0.0, shadow=(0.8, 1.0, 165),
        ),
    )
    add_tfa(
        "tfa_gb_drop_text.png",
        "tfa:tfa_gb_drop_text.png",
        render_text_layer(
            (252, 45),
            "드롭률 보너스",
            cx=125, cy=21, max_w=205, start_size=24,
            fill=(240, 225, 70, 255), outline=(20, 18, 8, 255), outline_w=1.8,
            italic=ITALIC_SLANT, shadow=(0.8, 1.0, 145),
        ),
    )
    add_tfa(
        "tfa_gb_total_text.png",
        "tfa:tfa_gb_total_text.png",
        render_text_layer(
            (252, 44),
            "스코어 보너스",
            cx=125, cy=20.5, max_w=205, start_size=24,
            fill=(105, 215, 75, 255), outline=(10, 26, 10, 255), outline_w=1.8,
            italic=ITALIC_SLANT, shadow=(0.8, 1.0, 145),
        ),
    )
    add_tfa(
        "tfa_tier_text.png",
        "tfa:tfa_tier_text.png",
        render_text_layer(
            (58, 45),
            "단계",
            cx=28.5, cy=23.5, max_w=48, start_size=20,
            fill=(242, 245, 250, 255), outline=(22, 24, 30, 255), outline_w=1.3,
            italic=ITALIC_SLANT, shadow=(0.6, 0.8, 140),
        ),
    )
    add_tfa(
        "tfa_gb_points_text.png",
        "tfa_ext2:tfa_gb_points_text.png",
        render_text_layer(
            (190, 39),
            "포인트 부족",
            cx=94, cy=18.5, max_w=156, start_size=22,
            fill=(245, 45, 35, 255), outline=(16, 4, 4, 255), outline_w=2.4,
            italic=ITALIC_SLANT, shadow=(0.8, 1.0, 180),
        ),
    )
    for i in range(1, 10):
        fn = f"tfa_gb_req_tier{i}.png"
        add_tfa(
            fn,
            f"tfa_ext2:{fn}",
            render_text_layer(
                (190, 39),
                f"{i}단계 전용",
                cx=94, cy=19.5, max_w=156, start_size=22,
                fill=(245, 45, 35, 255), outline=(16, 4, 4, 255), outline_w=2.4,
                italic=ITALIC_SLANT, shadow=(0.8, 1.0, 180),
            ),
        )
    for i in range(2, 10):
        fn = f"tfa_gb_tier{i}_text.png"
        add_tfa(
            fn,
            f"tfa_ext2:{fn}",
            render_text_layer(
                (190, 39),
                f"{i}단계 필요",
                cx=94, cy=19.5, max_w=156, start_size=22,
                fill=(245, 45, 35, 255), outline=(16, 4, 4, 255), outline_w=2.4,
                italic=ITALIC_SLANT, shadow=(0.8, 1.0, 180),
            ),
        )

    # 추가 발견 영문 프레임: result_expertgambit.png (Challenge Bonus)
    if "tfa:result_expertgambit.png" in frames:
        add_tfa(
            "result_expertgambit.png",
            "tfa:result_expertgambit.png",
            render_text_layer(
                (154, 32),
                "챌린지 보너스",
                cx=74, cy=16, max_w=138, start_size=19,
                gradient_stops=[(0.0, (240, 246, 255)), (0.55, (192, 207, 233)), (1.0, (152, 174, 208))],
                outline=(18, 22, 34, 255), outline_w=2.0, italic=ITALIC_SLANT, shadow=(0.8, 1.0, 165),
            ),
        )

    # 2-D) 버튼·탭·배지·아이콘 합성 17종
    # 탭 4종 (mba_tab_*) — 인접 열 수직 프로파일 복원 후 한글 합성
    tab_specs = [
        ("mba_tab_abilities_off.png", TAB_TEXT_ABILITIES, (32, 284, 24, 56), (18, 30), (286, 298), 38.5, 23.0, (238, 242, 248, 255), (12, 18, 22, 255)),
        ("mba_tab_abilities_on.png", TAB_TEXT_ABILITIES, (38, 276, 16, 50), (22, 35), (280, 294), 32.5, 24.5, (255, 255, 255, 255), (10, 48, 42, 255)),
        ("mba_tab_triggers_off.png", TAB_TEXT_TRIGGERS, (32, 284, 24, 56), (18, 30), (286, 298), 38.5, 23.0, (238, 242, 248, 255), (12, 18, 22, 255)),
        ("mba_tab_triggers_on.png", TAB_TEXT_TRIGGERS, (38, 276, 16, 50), (22, 35), (280, 294), 32.5, 24.5, (255, 255, 255, 255), (10, 48, 42, 255)),
    ]
    for fn, text, box, sl, sr, cy, fsize, fill, ol in tab_specs:
        base = restore_tab_profile(frames[f"tfa:{fn}"], *box, sl, sr)
        im = composite_text(
            base, text, cx=158.0, cy=cy, max_w=228.0, start_size=fsize,
            fill=fill, outline=ol, outline_w=2.0, italic=0.0, shadow=(1.0, 1.5, 175),
        )
        add_tfa(fn, f"tfa:{fn}", im)

    # tfa_bonus_btn1/2/3 (105x104)
    for btn in ("btn1", "btn2", "btn3"):
        fn = f"tfa_bonus_{btn}.png"
        add_tfa(fn, f"tfa:{fn}", make_tfa_bonus_btn(frames[f"tfa:{fn}"], btn))

    # tfa_gambit_bonus_badge.png (137x38)
    add_tfa("tfa_gambit_bonus_badge.png", "tfa:tfa_gambit_bonus_badge.png",
            make_gambit_bonus_badge(frames["tfa:tfa_gambit_bonus_badge.png"]))

    # tfa_raid_orb_prple.png (80x32)
    add_tfa("tfa_raid_orb_prple.png", "tfa:tfa_raid_orb_prple.png",
            make_raid_orb_prple(frames["tfa:tfa_raid_orb_prple.png"]))

    # tfa_ranking_details_btn1/2 (126x102)
    rk1, rk2 = make_ranking_details_btn(
        frames["tfa:tfa_ranking_details_btn1.png"],
        frames["tfa:tfa_ranking_details_btn2.png"],
    )
    add_tfa("tfa_ranking_details_btn1.png", "tfa:tfa_ranking_details_btn1.png", rk1)
    add_tfa("tfa_ranking_details_btn2.png", "tfa:tfa_ranking_details_btn2.png", rk2)

    rule1 = make_moogle_icon_text(
        frames["tfa:tfa_rule_icon1.png"],
        ["플레이", "방법"],
        (15, 57, 91, 97),
        cy=75.0,
        start_size=18.0,
        max_w=72.0,
        line_gap=1.05,
    )
    rule2 = make_pressed_glow(
        rule1,
        frames["tfa:tfa_rule_icon1.png"],
        frames["tfa:tfa_rule_icon2.png"],
        text_box=(15, 52, 89, 96),
        strength=0.90,
    )
    add_tfa("tfa_rule_icon1.png", "tfa:tfa_rule_icon1.png", rule1)
    add_tfa("tfa_rule_icon2.png", "tfa:tfa_rule_icon2.png", rule2)

    # tfa_tier_nummax*.png (42x42)
    add_tfa("tfa_tier_nummax.png", "tfa:tfa_tier_nummax.png",
            make_tier_nummax(frames["tfa:tfa_tier_nummax.png"]))
    add_tfa("tfa_tier_nummax_lock.png", "tfa:tfa_tier_nummax_lock.png",
            make_tier_nummax(frames["tfa:tfa_tier_nummax_lock.png"], is_lock=True))
    add_tfa("tfa_tierhl_nummax.png", "tfa:tfa_tierhl_nummax.png",
            make_tier_nummax(frames["tfa:tfa_tierhl_nummax.png"], is_hl=True))

    # 저장
    for fn, im in tfa_drafts.items():
        im.save(tfa_out / fn)
    print(f"tfa_sprites drafts saved: {len(tfa_drafts)} -> {tfa_out}")

    # === 3. How-to-Play 18장 ===
    htp_pairs = run_howtoplay_draft(tuto_bytes, out_root)

    # === 4. 자동 검증 ===
    errors = []
    for fn, before, after in morale_pairs:
        if after.size != before.size or after.mode != "RGBA":
            errors.append(f"morale_ko/{fn}: size/mode mismatch {after.size} {after.mode} vs {before.size}")
    for fn, before, after in tfa_pairs:
        if after.size != before.size or after.mode != "RGBA":
            errors.append(f"tfa_sprites/{fn}: size/mode mismatch {after.size} {after.mode} vs {before.size}")

    # 수직 정렬 검증: jp_morale_logic.h:507-510
    for fn, want_y0, want_y1 in (("monster_ability_warning_text.png", 6, 24), ("player_ability_ready_text.png", 6, 23)):
        arr = np.asarray(morale_drafts[fn])
        ys = np.where(arr[..., 3] > 16)[0]
        got_y0, got_y1 = int(ys.min()), int(ys.max())
        print(f"check {fn}: opaque y={got_y0}..{got_y1} (spec y={want_y0}..{want_y1})")
        if got_y0 < want_y0 or got_y1 > want_y1:
            errors.append(f"{fn}: opaque y={got_y0}..{got_y1} out of {want_y0}..{want_y1}")

    # tfa_gambit_bonus_badge 우측 x>=64 100% 무손상 + 좌상단 흰 호 잔재 0픽셀 검증
    # (좌측 'C' 호 위치인 y<8, x<20 및 텍스트 상단 여백 y<5, x<64 검사)
    b_orig = np.asarray(frames["tfa:tfa_gambit_bonus_badge.png"])
    b_new = np.asarray(tfa_drafts["tfa_gambit_bonus_badge.png"])
    right_ok = bool(np.array_equal(b_orig[:, 64:, :], b_new[:, 64:, :]))
    tl_arc = (b_new[:8, :20, 3] > 50) & (b_new[:8, :20, :3].mean(axis=2) > 150)
    tl_top = (b_new[:5, :64, 3] > 50) & (b_new[:5, :64, :3].mean(axis=2) > 150)
    top_left_white = int(tl_arc.sum() + tl_top.sum())
    print(f"check tfa_gambit_bonus_badge x>=64 identical: {right_ok}, top-left white remnant px: {top_left_white}")
    if not right_ok:
        errors.append("tfa_gambit_bonus_badge: x>=64 modified!")
    if top_left_white != 0:
        errors.append(f"tfa_gambit_bonus_badge: top-left white remnant px={top_left_white}")

    # How-to-Play 18장 크기 검증
    htp_orig_dir = out_root / "p3_draft" / "howtoplay_orig"
    htp_ko_dir = out_root / "p3_draft" / "howtoplay_ko"
    htp_count = 0
    for p in sorted(htp_ko_dir.glob("*.png")):
        im_k = Image.open(p)
        im_o = Image.open(htp_orig_dir / p.name)
        if im_k.size != im_o.size or im_k.mode != "RGBA":
            errors.append(f"howtoplay/{p.name}: {im_k.size} {im_k.mode} vs {im_o.size}")
        htp_count += 1
    print(f"check howtoplay: {htp_count} pages verified")

    if errors:
        print("VALIDATION FAILED:", errors)
        sys.exit(1)
    print("VALIDATION PASSED: all sizes, RGBA, vertical bounds, and badge right-half preserved.")

    # === 5. 비교 시트 생성 ===
    build_compare_sheet(morale_pairs, out_root / "p3_compare_morale4.png", scale=3, cols=2,
                        title="CoW P3 morale_ko 4종 (Before | After, 3x)")

    # 3장으로 균등 분할
    n = len(tfa_pairs)
    c1 = (n + 2) // 3
    c2 = c1 + (n - c1 + 1) // 2
    build_compare_sheet(tfa_pairs[:c1], out_root / "p3_compare_tfa_1.png", scale=2, cols=2,
                        title=f"CoW P3 tfa_cow 1/3 (1–{c1}/{n}, 2x)")
    build_compare_sheet(tfa_pairs[c1:c2], out_root / "p3_compare_tfa_2.png", scale=2, cols=2,
                        title=f"CoW P3 tfa_cow 2/3 ({c1+1}–{c2}/{n}, 2x)")
    build_compare_sheet(tfa_pairs[c2:], out_root / "p3_compare_tfa_3.png", scale=2, cols=2,
                        title=f"CoW P3 tfa_cow 3/3 ({c2+1}–{n}/{n}, 2x)")

    # 보정 항목 집중 비교 시트 (3x 확대)
    badge_td_pairs = [
        ("tfa_gambit_bonus_badge.png", frames["tfa:tfa_gambit_bonus_badge.png"], tfa_drafts["tfa_gambit_bonus_badge.png"]),
        ("result_txt_totaldamage.png", frames["quest_ext3:result_txt_totaldamage.png"], tfa_drafts["result_txt_totaldamage.png"]),
    ]
    build_compare_sheet(badge_td_pairs, out_root / "p3_compare_badge_and_totaldmg.png", scale=3, cols=1,
                        title="CoW P3 보정: tfa_gambit_bonus_badge + result_txt_totaldamage (3x)")

    if htp_pairs:
        build_compare_sheet(htp_pairs, out_root / "p3_compare_howtoplay_v2.png", scale=1, cols=2,
                            title="CoW P3 How-to-Play v2 대표 6장 (Before | After, 1x)")

    if args.apply:
        apply_p3_assets(src_cpk, morale_drafts, tfa_drafts, htp_ko_dir, out_root)


if __name__ == "__main__":
    main()
