#!/usr/bin/env python3
"""Render Step 4 pure-text official (SD) & custom button labels with Noto Sans KR ExtraBold.

Unifies the remaining 96 pure-text button label sprites (ZERO icon/symbol sprites):
  * Group M (56): middlebutton_* / middleButton_* white labels (same renderer as Step 1)
  * Group S (29): minibutton_label_* white labels (same renderer as Step 2)
  * Group L (11): exlargebutton_label_* / largebutton_label_* blue-outlined labels (same renderer as Step 3)
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(r"c:\Users\GiLsEk_\Documents\Projects\exvius-offline-ko")
sys.path.insert(0, str(ROOT / "tools"))

import build_font_showcase as F  # noqa: E402
import build_style_benchmark as B  # noqa: E402
import render_step1_middlebuttons as S1  # noqa: E402
import render_step2_3_button_labels as S23  # noqa: E402

CATALOG_PATH = ROOT / "build/out/button_sprites/catalog.json"
LABELS_DIR = ROOT / "translations/ui-ko/sprites/labels"
MANIFEST_PATH = ROOT / "translations/ui-ko/sprites/labels_manifest.json"
SHEET_PATH = ROOT / "build/out/button_sprites/sheets/12_step4_official_button_all.png"

FONT_SPEC = S1.FONT_SPEC

GROUP_M: dict[str, str] = {
    "middleButton_label_delete.png": "삭제",
    "middleButton_label_rematch.png": "다시 하기",
    "middlebutton_label_big.png": "크게",
    "middlebutton_label_buy.png": "구매",
    "middlebutton_label_cancellation.png": "취소",
    "middlebutton_label_check.png": "확인하기",
    "middlebutton_label_close.png": "닫기",
    "middlebutton_label_currentpt.png": "현재 파티",
    "middlebutton_label_decide.png": "확인",
    "middlebutton_label_delete.png": "삭제",
    "middlebutton_label_excess_possession.png": "유닛 보유 한도 초과 시",
    "middlebutton_label_exchange.png": "교환",
    "middlebutton_label_get_other.png": "기타 방법으로 획득 시",
    "middlebutton_label_get_summon.png": "소환으로 획득 시",
    "middlebutton_label_getpoint.png": "획득 장소",
    "middlebutton_label_increase.png": "확장",
    "middlebutton_label_issue.png": "코드 설정",
    "middlebutton_label_item.png": "아이템",
    "middlebutton_label_itemedit.png": "아이템 편성",
    "middlebutton_label_next.png": "다음",
    "middlebutton_label_no.png": "아니오",
    "middlebutton_label_notprotection.png": "보호 설정 없음",
    "middlebutton_label_off.png": "OFF",
    "middlebutton_label_ok.png": "확인",
    "middlebutton_label_on.png": "ON",
    "middlebutton_label_option.png": "설정",
    "middlebutton_label_playername.png": "동행자명",
    "middlebutton_label_preview.png": "미리 보기",
    "middlebutton_label_protection.png": "보호 설정하기",
    "middlebutton_label_purchase.png": "구입 시작",
    "middlebutton_label_rarity3orless.png": "★3 이하",
    "middlebutton_label_raritynv.png": "네오 비전",
    "middlebutton_label_raritynv_small.png": "네오 비전",
    "middlebutton_label_receive.png": "받기",
    "middlebutton_label_recend.png": "녹화 정지",
    "middlebutton_label_recovery.png": "회복",
    "middlebutton_label_recstart.png": "녹화 시작",
    "middlebutton_label_reset.png": "초기화",
    "middlebutton_label_selectpt.png": "파티칸 설정",
    "middlebutton_label_sell.png": "판매",
    "middlebutton_label_send.png": "보내기",
    "middlebutton_label_slider.png": "슬라이더",
    "middlebutton_label_small.png": "작게",
    "middlebutton_label_start.png": "시작",
    "middlebutton_label_takeover.png": "이어받기",
    "middlebutton_label_tap.png": "터치",
    "middlebutton_label_toconfig.png": "설정화면으로",
    "middlebutton_label_unit.png": "유닛",
    "middlebutton_label_unitname.png": "유닛명",
    "middlebutton_label_useitem.png": "아이템 사용",
    "middlebutton_label_uselapis.png": "라피스 사용",
    "middlebutton_label_virtualpad.png": "가상 패드",
    "middlebutton_label_yes.png": "예",
    "middlebutton_verylong_label_ultmania2.png": "울티마니아 기동",
    "middlebutton_verylong_label_writelater.png": "나중에 작성하기",
    "middlebutton_verylong_label_writereview.png": "리뷰 작성하기",
}

GROUP_S: dict[str, str] = {
    "minibutton_label_allbattle.png": "모든 전투",
    "minibutton_label_allquest.png": "모든 퀘스트",
    "minibutton_label_backtolist.png": "목록으로",
    "minibutton_label_backtotitle.png": "초기 화면",
    "minibutton_label_center.png": "중앙",
    "minibutton_label_close.png": "닫기",
    "minibutton_label_detail.png": "상세",
    "minibutton_label_display_switch.png": "표시 전환 ⇔",
    "minibutton_label_filtering.png": "필터\n사용중",
    "minibutton_label_left.png": "좌",
    "minibutton_label_lgb_cont.png": "연속 출석 보너스",
    "minibutton_label_lgb_total.png": "누적 출석 보너스",
    "minibutton_label_list.png": "목록",
    "minibutton_label_mail_deleteread.png": "받은 내용 삭제",
    "minibutton_label_mail_getall.png": "모두 받기",
    "minibutton_label_off.png": "OFF",
    "minibutton_label_otherparts.png": "다른 슬롯에도 적용",
    "minibutton_label_recoption.png": "녹화 개별 설정",
    "minibutton_label_reproduct.png": "지난 순서 반복",
    "minibutton_label_right.png": "우",
    "minibutton_label_selectall.png": "모두 선택",
    "minibutton_label_selectclear.png": "선택 초기화",
    "minibutton_label_selectmulti_s.png": "복수 판매",
    "minibutton_label_selectsingle.png": "개별 판매",
    "minibutton_label_selectsingle_s.png": "개별 판매",
    "minibutton_label_sell.png": "판매",
    "minibutton_label_skip.png": "건너뛰기",
    "minibutton_label_sortfilter.png": "필터 정렬",
    "minibutton_label_warehouse.png": "보관함",
}

GROUP_L: dict[str, str] = {
    "exlargebutton_label_achieve.png": "훈장",
    "exlargebutton_label_dictionary.png": "도감",
    "exlargebutton_label_playerinfo.png": "플레이어\n정보",
    "largebutton_label_changename.png": "닉네임 변경",
    "largebutton_label_commentedit.png": "인사말 변경",
    "largebutton_label_departure.png": "출발하기",
    "largebutton_label_help.png": "도움말",
    "largebutton_label_loginbonus.png": "출석 보너스",
    "largebutton_label_receive.png": "받기",
    "largebutton_label_setemblem.png": "문장 설정",
    "largebutton_label_tutorial.png": "튜토리얼",
}


def render_outlined_two_line(
    ko_text: str,
    jp_im: Image.Image,
) -> tuple[Image.Image, float, float, float, tuple[int, int, int]]:
    """Render two-line blue-outlined label (e.g. exlargebutton_label_playerinfo 168x96)."""
    w, h = jp_im.size
    jp_ink_h, cy = S23.measure_jp_metrics(jp_im, cy_min_ratio=0.43)
    dark_rgb = S23.sample_dark_outline_rgb(jp_im)
    shadow_rgb = tuple(max(0, int(c * 0.65)) for c in dark_rgb)

    lines = ko_text.split("\n")
    line_h = 28.0
    stroke_px = 2.2
    line_gap = 7
    temp_w, temp_h = max(w * 2, 360), 72

    def render_line_pair(ink_h: float) -> tuple[Image.Image, Image.Image, Image.Image, Image.Image]:
        out = []
        for ln in lines:
            fm, sm = F.render_mask_by_ink_h(
                FONT_SPEC,
                ln,
                temp_w,
                temp_h,
                target_ink_h=ink_h,
                tracking_px=-0.65,
                max_width_ratio=10.0,
                y_center_ratio=0.5,
                stroke_px=stroke_px,
            )
            bb = sm.getbbox()
            out.append((fm.crop(bb), sm.crop(bb)))
        return out[0][0], out[0][1], out[1][0], out[1][1]

    f1, s1, f2, s2 = render_line_pair(line_h)
    max_bw = max(s1.width, s2.width)
    if max_bw > w * 0.90:
        line_h *= (w * 0.90) / float(max_bw)
        f1, s1, f2, s2 = render_line_pair(line_h)
    total_h = s1.height + line_gap + s2.height
    if total_h > h - 6:
        line_h *= (h - 8) / float(total_h)
        f1, s1, f2, s2 = render_line_pair(line_h)
        total_h = s1.height + line_gap + s2.height

    fill_mask = Image.new("L", (w, h), 0)
    stroke_mask = Image.new("L", (w, h), 0)
    top_y = max(2, min(h - total_h - 2, int(round(cy - total_h / 2.0))))
    for fm, sm, y_off in ((f1, s1, top_y), (f2, s2, top_y + s1.height + line_gap)):
        x_off = int(round((w - sm.width) / 2.0))
        fill_mask.paste(fm, (x_off, y_off))
        stroke_mask.paste(sm, (x_off, y_off))

    sh_alpha = stroke_mask.transform((w, h), Image.Transform.AFFINE, (1, 0, 0, 0, 1, -1.0))
    sh_alpha = Image.eval(sh_alpha, lambda p: int(p * 0.50))
    out_im = B.alpha_composite_all(
        B.make_solid_layer(shadow_rgb, sh_alpha),
        B.make_solid_layer(dark_rgb, stroke_mask),
        B.make_vertical_gradient(w, h, (255, 255, 255), (230, 234, 242), fill_mask),
    )
    return out_im, jp_ink_h, line_h, cy, dark_rgb


def render_sprite(group: str, name: str, ko_text: str, jp_im: Image.Image) -> tuple[Image.Image, float, float, float, str]:
    w, h = jp_im.size
    if group == "M":
        jp_ink_h, cy = S1.measure_jp_metrics(jp_im)
        target_ink_h = float(np.clip(jp_ink_h * 0.86, 17.5, 24.5))
        new_im, new_h = S1.render_single_line(ko_text, w, h, target_ink_h, cy)
        return new_im, jp_ink_h, float(new_h), cy, "M-white"
    if group == "S":
        jp_ink_h, cy = S23.measure_jp_metrics(jp_im, cy_min_ratio=0.42)
        if "\n" in ko_text:
            new_im, new_h = S23.render_two_line_a(ko_text, w, h, cy)
            return new_im, jp_ink_h, float(new_h), cy, "S-2line"
        new_im, jp_ink_h, new_h, cy = S23.render_group_a_sprite(name, ko_text, jp_im)
        return new_im, jp_ink_h, float(new_h), cy, "S-white"
    if "\n" in ko_text:
        new_im, jp_ink_h, new_h, cy, dark_rgb = render_outlined_two_line(ko_text, jp_im)
        return new_im, jp_ink_h, float(new_h), cy, f"L-2line rgb{dark_rgb}"
    new_im, jp_ink_h, new_h, cy, dark_rgb = S23.render_group_b_sprite(name, ko_text, jp_im)
    return new_im, jp_ink_h, float(new_h), cy, f"L-rgb{dark_rgb}"


def pick_base(group: str, w: int, h: int) -> str:
    if group == "M":
        return S1.pick_base_name(w)
    if group == "S":
        if w > 180:
            return "button_middle_verylong1.png"
        if w <= 96:
            return "button_mini1.png"
        return "button_mini_long1.png"
    return "button_exlarge1.png" if w <= 176 else "button_large1.png"


def main() -> int:
    catalog_by_name = {r["name"]: r for r in S1.load_catalog_entries(CATALOG_PATH)}
    manifest_raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest_map = manifest_raw["entries"] if isinstance(manifest_raw.get("entries"), dict) else manifest_raw
    template_entry: dict = next((dict(v) for v in manifest_map.values() if isinstance(v, dict)), {})

    jp_idx = S1.build_image_index([ROOT / "build/out/button_sprites/jp_orig", ROOT / "build/out/sprite_work/jp"])
    cur_idx = S1.build_image_index([ROOT / "build/out/button_sprites/current", ROOT / "build/out/button_sprites/cur"])

    base_paths: dict[str, Path] = {}
    for bname in ("button_middle1.png", "button_middle_long1.png", "button_middle_verylong1.png",
                  "button_mini1.png", "button_mini_long1.png", "button_large1.png", "button_exlarge1.png"):
        bp = B.find_first(ROOT / "build/out", bname) or B.find_first(ROOT / "translations", bname)
        if bp is None or not bp.exists():
            raise FileNotFoundError(f"Could not locate button base sprite: {bname}")
        base_paths[bname] = bp

    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    items = (
        [("M", n, t) for n, t in sorted(GROUP_M.items())]
        + [("S", n, t) for n, t in sorted(GROUP_S.items())]
        + [("L", n, t) for n, t in sorted(GROUP_L.items())]
    )
    print(f"Rendering Step 4: {len(items)} pure-text button labels (M={len(GROUP_M)}, S={len(GROUP_S)}, L={len(GROUP_L)})")

    records: list[dict] = []
    for group, name, ko_text in items:
        entry = catalog_by_name[name]
        jp_path, cur_path = S23.resolve_jp_and_prepatch_cur(entry, name, jp_idx, cur_idx)
        jp_im = Image.open(jp_path).convert("RGBA")
        cur_im = Image.open(cur_path).convert("RGBA") if (cur_path and cur_path.exists()) else None
        w, h = jp_im.size

        new_im, jp_ink_h, new_ink_h, cy, extra = render_sprite(group, name, ko_text, jp_im)
        out_path = LABELS_DIR / name
        new_im.save(out_path, format="PNG")
        new_sha = hashlib.sha256(out_path.read_bytes()).hexdigest()

        manifest_trans = ko_text.replace("\n", " / ")
        if name in manifest_map and isinstance(manifest_map[name], dict):
            manifest_map[name]["translation"] = manifest_trans
            manifest_map[name]["sha256"] = new_sha
        else:
            new_m = dict(template_entry)
            new_m["name"] = name
            new_m["source"] = entry.get("source", "common.cpk")
            new_m["size"] = [w, h]
            new_m["translation"] = manifest_trans
            new_m["sha256"] = new_sha
            manifest_map[name] = new_m

        comp_im = B.composite_on_base(base_paths[pick_base(group, w, h)], new_im)
        records.append({
            "name": name,
            "w": w,
            "h": h,
            "jp_ink_h": jp_ink_h,
            "new_ink_h": new_ink_h,
            "cy": cy,
            "ko_text": ko_text,
            "extra": extra,
            "jp_im": jp_im,
            "cur_im": cur_im,
            "new_im": new_im,
            "comp_im": comp_im,
        })
        print(f"  [{group}] {name:<44} {w:3d}x{h:<2d} jpH={jp_ink_h:4.1f} newH={new_ink_h:4.1f} | {manifest_trans}")

    MANIFEST_PATH.write_text(json.dumps(manifest_raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated manifest: {MANIFEST_PATH} ({len(records)} entries updated)")

    S23.build_contact_sheet(
        records,
        SHEET_PATH,
        f"Step 4 Verification: Official SD & Custom Pure-Text Button Labels ({len(records)} sprites) - Noto Sans KR ExtraBold",
        "Columns: Metadata | JP 원본 | 기존 CUR | 신규 (2번폰트) | 버튼 베이스 합성",
        wide_mode=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
