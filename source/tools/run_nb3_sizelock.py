#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""확대 + JP 글자 크기 잠금 기반 NB3 버튼 재제작 파이프라인.

서브커맨드:
  prepare --phase 0   파일럿 입력 시트(modeA 틱 / modeB 2장 페어)+메타+프롬프트 생성
  slice   --phase 0 --input <raw_output.png> --meta <meta.json> --out-dir <dir>
  promote --staged-dir <dir> --only-pass   (백업 후 labels/ 승격, 기본 미실행)
  run-flow --meta <meta.json> --mode B [--dry-run]  (macmini gflow 생성+다운로드)
  run-pool --profiles p1,p2 [--phases 1,2 --max-in-flight 4 --stagger 12 --limit N]  (라운드로빈 병렬 풀)

계측은 build/out/button_font_audit/run_audit.py 의 measure_type3 를 재사용한다.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
AUDIT_DIR = ROOT / "build/out/button_font_audit"
AUDIT_JSON = AUDIT_DIR / "audit_all_buttons.json"
LABELS_DIR = ROOT / "translations/ui-ko/sprites/labels"
MANIFEST_PATH = ROOT / "translations/ui-ko/sprites/labels_manifest.json"
PROTECTED_PATH = ROOT / "translations/ui-ko/sprites/protected_labels.json"
OUT_BASE = ROOT / "build/out/nb3_sizelock"

CANVAS = 2048
BG_RGB = (30, 34, 42)          # #1E222A
GRID_RGB = (58, 65, 80)
MAGENTA = (255, 0, 255)        # #FF00FF 피두셜
CYAN = (0, 229, 255)           # #00E5FF 눈금
FID_ARM = 24                   # L자 틱 팔 길이(px)
FID_W = 5                      # L자 틱 두께(px)
FID_INSET = 6                  # 셀 코너로부터 안쪽 여백

NOTO_FONT = r"C:\Windows\Fonts\NotoSansKR-VF.ttf"
MALGUN = r"C:\Windows\Fonts\malgun.ttf"
MALGUNBD = r"C:\Windows\Fonts\malgunbd.ttf"

HARD_PROTECTED = {
    "gacha_tab_pay_1.png", "gacha_tab_pay_2.png",
    "gacha_tab_free_1.png", "gacha_tab_free_2.png",
    "gacha_tab_exchange_1.png", "gacha_tab_exchange_2.png",
}

D_ICON_9 = [
    "escape_icon2.png", "advent_icon1_2.png", "paste_party_icon2.png",
    "bt_exclusive_party_icon2.png", "quest_iconButton_gacha_box2.png",
    "batchselection_party_icon1.png", "batchselection_party_icon2.png",
    "mypage_icon_ultimania2.png", "bonus_icon2.png",
]
BC_WIDE_10 = [
    "battle_com_targetparty_btn1.png", "battle_com_targetparty_btn2.png",
    "battle_com_targetmonster_btn1.png", "battle_com_targetmonster_btn2.png",
    "battle_com_targetrival_btn1.png", "battle_com_targetrival_btn2.png",
    "quest_tab_wave_normal_off.png", "shop_tab_specialshop_off.png",
    "unit_tower_button_party1_off.png", "unit_tower_button_party2_off.png",
]

# 향후 phase 1/2 는 이 구조에 시트 스펙만 추가하면 된다.
PHASE_SHEETS: dict[int, list[dict]] = {
    0: [
        {"sheet_id": "p0_d_icon", "cols": 3, "rows": 3, "scale": 5.0,
         "kind": "icon_caption", "files": D_ICON_9},
        {"sheet_id": "p0_bc_wide", "cols": 2, "rows": 5, "scale": 3.0,
         "kind": "plate", "files": BC_WIDE_10},
    ],
}


def load_audit_module():
    spec = importlib.util.spec_from_file_location("nb3_run_audit", AUDIT_DIR / "run_audit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_audit():
    rows = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
    return {r["name"]: r for r in rows if isinstance(r, dict) and r.get("name")}


FULL_HEIGHT_JSON = AUDIT_DIR / "full_jp_text_height_audit.json"
_full_height_cache = None


def load_full_height_audit():
    """full_jp_text_height_audit.json records를 name->record로 반환 (캐시)."""
    global _full_height_cache
    if _full_height_cache is None:
        _full_height_cache = {}
        if FULL_HEIGHT_JSON.is_file():
            try:
                data = json.loads(FULL_HEIGHT_JSON.read_text(encoding="utf-8"))
                for r in data.get("records") or []:
                    if isinstance(r, dict) and r.get("name"):
                        _full_height_cache[r["name"]] = r
            except Exception:
                _full_height_cache = {}
    return _full_height_cache


def _fnum(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def _sanitize_jp_line_info(rec, canvas_h=None):
    """full 감사 record에서 (jp_line_h, jp_lines)를 신뢰 가능하게 정제.

    jp_line_hs가 [작은 장식 run, 본문 run]처럼 산포가 크면(최대치가 중앙값의
    1.4배 이상이고 최소치가 최대치의 45% 이하) 본문 1줄로 보고 lh_max를 쓴다.
    ko_text에 명시 줄바꿈(\\n)이 있는데 jp_lines=1로 병합 측정됐으면 줄 수로
    나눈 줄당 높이를 쓰고, '/' 구분자도 같은 조건 + lh가 캔버스 높이의
    35% 이상(병합 의심)일 때만 나눈다.
    반환: (line_h|None, lines|None)"""
    if not rec:
        return None, None
    lh = _fnum(rec.get("jp_line_h"))
    lh_max = _fnum(rec.get("jp_line_h_max"))
    lines = rec.get("jp_lines")
    lines = int(lines) if isinstance(lines, (int, float)) and lines and float(lines) >= 1 else None
    hs = [float(h) for h in (rec.get("jp_line_hs") or []) if _fnum(h)]
    if hs and lh and lh_max and lines and lines >= 2:
        # KO 명시 줄바꿈 수가 jp_lines와 일치하면 산포 변환을 하지 않는다
        # (엠블럼이 첫 줄에 병합된 경우를 본문 1줄로 오인 방지)
        ko_agrees = str(rec.get("ko_text") or "").count("\n") == lines - 1 and lines >= 2
        if not ko_agrees and lh_max >= 1.4 * lh and min(hs) <= 0.45 * lh_max:
            # 기존 KO가 1줄이면 중앙값을 1줄 높이로 본다 (프레임이 섞인 최대값 회피)
            ko_lines = rec.get("ko_lines")
            if ko_lines == 1:
                return lh, 1
            return lh_max, 1
    if lh is None:
        lh = lh_max
    band_h = _fnum(rec.get("jp_band_h"))
    ko_text = str(rec.get("ko_text") or "")
    if lh and lines == 1 and band_h and lh >= 0.8 * band_h and band_h >= 10:
        n_nl = ko_text.count("\n")
        if 1 <= n_nl <= 3:
            n_lines = n_nl + 1
            return band_h / float(n_lines), n_lines
        n_slash = ko_text.count("/")
        if n_slash >= 1 and canvas_h and lh >= 0.35 * canvas_h:
            n_lines = n_slash + 1
            if n_lines <= 3:
                return band_h / float(n_lines), n_lines
    return lh, lines


def _shrink_band_center(bb, target_h, w, h):
    bb = [int(v) for v in bb]
    target_h = max(3, int(round(target_h)))
    cur_h = bb[3] - bb[1] + 1
    if cur_h <= target_h:
        return bb
    cy = (bb[1] + bb[3]) / 2.0
    y0 = int(round(cy - target_h / 2.0))
    y0 = max(0, min(h - target_h, y0))
    return [bb[0], y0, bb[2], y0 + target_h - 1]


def _expand_band_center(bb, target_h, w, h):
    bb = [int(v) for v in bb]
    target_h = max(3, int(round(target_h)))
    cur_h = bb[3] - bb[1] + 1
    if cur_h >= target_h:
        return bb
    cy = (bb[1] + bb[3]) / 2.0
    y0 = int(round(cy - target_h / 2.0))
    y0 = max(0, min(h - target_h, y0))
    return [bb[0], y0, bb[2], y0 + target_h - 1]


def _clamp_band_to_line_info(bb, jp_im, line_h, lines, source_suffix=""):
    """띠 높이를 jp_line_h*jp_lines 기준으로 상한 클램핑(과대 시 중앙 축소),
    과소 시(0.85배 미만) jp_line_h*lines로 확장한다."""
    if not line_h or not lines or line_h <= 0:
        return bb, source_suffix
    total = float(line_h) * int(lines)
    cur_h = int(bb[3]) - int(bb[1]) + 1
    if cur_h > total * 1.30:
        return _shrink_band_center(bb, total * 1.10, jp_im.width, jp_im.height), \
            source_suffix + "|lh_clamp_shrink"
    if cur_h < total * 0.85:
        return _expand_band_center(bb, total, jp_im.width, jp_im.height), \
            source_suffix + "|lh_expand"
    return bb, source_suffix


def _diff_mask(jp_im, ko_im, thr=30):
    ja = np.asarray(jp_im).astype(np.int16)
    ka = np.asarray(ko_im.resize(jp_im.size, Image.Resampling.LANCZOS)).astype(np.int16)
    diff = np.abs(ja - ka).max(axis=2)
    either_alpha = (ja[:, :, 3] > 80) | (ka[:, :, 3] > 80)
    return (diff > thr) & either_alpha


def _proj_runs(proj, thr=3, merge_gap=6, min_h=3):
    """행/열 투영에서 thr 초과 구간을 찾고 merge_gap 이내 구간을 합친다."""
    out, s = [], None
    for i, v in enumerate(proj.tolist() + [0]):
        if v > thr and s is None:
            s = i
        if v <= thr and s is not None:
            out.append([s, i - 1])
            s = None
    merged = []
    for r in out:
        if merged and r[0] - merged[-1][1] - 1 <= merge_gap:
            merged[-1][1] = r[1]
        else:
            merged.append(list(r))
    return [(a, b) for a, b in merged if b - a + 1 >= min_h]


def _diff_band(jp_im, ko_im):
    """|JP-KO| 차분 마스크의 행/열 투영 합집합 띠 bbox와 커버리지 반환."""
    mask = _diff_mask(jp_im, ko_im)
    if not mask.any():
        return None, 0.0, mask
    rrows = _proj_runs(mask.sum(axis=1))
    ccols = _proj_runs(mask.sum(axis=0))
    if not rrows or not ccols:
        return None, float(mask.mean()), mask
    bb = [ccols[0][0], rrows[0][0], ccols[-1][1], rrows[-1][1]]
    return bb, float(mask.mean()), mask


def _sym_line_runs(jp_im, y0, y1, audit_mod):
    """띠 내부 JP _sym_text_core를 0간격 행투영으로 줄 분리.

    반환: [(y0,y1,x0,x1,h,ink)] ink>=max(10, 최대run의 8%)·h>=4만 유지."""
    if not hasattr(audit_mod, "_sym_text_core"):
        return []
    y0, y1 = max(0, int(y0)), min(jp_im.height - 1, int(y1))
    if y1 - y0 < 3:
        return []
    crop = np.asarray(jp_im.crop((0, y0, jp_im.width, y1 + 1))).astype(np.int16)
    core, _b, _i = audit_mod._sym_text_core(crop)
    proj = core.sum(axis=1)
    runs = []
    s = None
    for i, v in enumerate(proj.tolist() + [0]):
        if v > 2 and s is None:
            s = i
        if v <= 2 and s is not None:
            runs.append([s, i - 1])
            s = None
    cand = []
    for a, b in runs:
        if b - a + 1 < 4:
            continue
        sub = core[a:b + 1]
        ink = int(sub.sum())
        xs = np.nonzero(sub.any(axis=0))[0]
        if len(xs) == 0:
            continue
        cand.append([a + y0, b + y0, int(xs.min()), int(xs.max()), b - a + 1, ink])
    if not cand:
        return []
    max_ink = max(c[5] for c in cand)
    return [tuple(c) for c in cand if c[5] >= max(10, 0.08 * max_ink)]


def _a_text_band(filename, jp_im, ko_im, audit_mod, fallback_bb):
    """A 카테고리 실제 JP 텍스트 띠 해소. 반환: (bbox, source, line_h, lines).

    전체 비투명 bbox를 쓰지 않는다. full 감사 jp_bbox_roi가 신뢰 가능하면
    (밴드 <= 55%H 이고 A_alpha_full 과대 병합이 아닌 경우) 그 띠를, 아니면
    JP-KO 차분 띠 안에서 JP 코어 줄 분리를 사용한다. 최종 띠는
    jp_line_h*jp_lines 기준으로 상한 클램핑한다."""
    rec = load_full_height_audit().get(filename) or {}
    H, W = jp_im.height, jp_im.width
    lh, lines = _sanitize_jp_line_info(rec, canvas_h=H)
    lh_max = _fnum(rec.get("jp_line_h_max"))
    roi = rec.get("jp_bbox_roi")
    band_h = _fnum(rec.get("jp_band_h"))
    method = str(rec.get("method") or "")
    trusted = bool(valid_bbox(roi, W, H) and band_h and band_h <= 0.62 * H
                   and not (method == "A_alpha_full" and band_h > 0.45 * H))
    ko_text = str(rec.get("ko_text") or "")
    slash_lines = 1 + ko_text.count("/") if "/" in ko_text else 1

    def _slash_fix(bb, lh_, lines_):
        # '필드로 / 돌아가기'처럼 KO가 명시 줄바꿈인데 jp_lines=1로 병합 측정된 경우
        if slash_lines > 1 and lines_ == 1 and lh_:
            bh = bb[3] - bb[1] + 1
            if lh_ >= 0.8 * bh and bh >= 2 * slash_lines:
                return bh / float(slash_lines), slash_lines
        return lh_, lines_

    if trusted:
        bb = [int(v) for v in roi]
        lh2, lines2 = _slash_fix(bb, lh, lines)
        bb, note = _clamp_band_to_line_info(bb, jp_im, lh2, lines2, "")
        return bb, f"a_fullroi{note}", lh2, lines2
    def _fallback_band(dbbox):
        """조각 폴백: 감사 줄 수 우선, 병합 밴드면 텍스트부만 분리한다."""
        jp_flat = str(rec.get("jp_text") or "").replace(" ", "")
        if lines and lines >= 2 and lh:
            lh2 = (dbbox[3] - dbbox[1] + 1) / float(lines)
            return dbbox, lh2, lines, "|frag_fallback"
        if band_h and band_h > 0.55 * H and len(jp_flat) >= 5:
            full_h = roi[3] - roi[1] + 1 if valid_bbox(roi, W, H) else band_h
            src_bb = [int(v) for v in roi] if valid_bbox(roi, W, H) else dbbox
            if W / max(1, H) < 1.3:
                th2 = int(round(full_h * 0.45))
                bb = [src_bb[0], src_bb[3] - th2 + 1, src_bb[2], src_bb[3]]
                return bb, th2 / 2.0, 2, "|frag_split_sq"
            if W / max(1, H) >= 1.4:
                th2 = int(round(full_h * 0.32))
                bb = [src_bb[0], src_bb[3] - th2 + 1, src_bb[2], src_bb[3]]
                return bb, float(th2), 1, "|frag_split_wide"
        bb, note = _clamp_band_to_line_info(dbbox, jp_im, lh, lines, "|frag_fallback") \
            if (lh and lines) else (dbbox, "|frag_fallback")
        return bb, lh, lines, note

    if ko_im is not None:
        dbbox, cov, _mask = _diff_band(jp_im, ko_im)
        if dbbox is not None and cov <= 0.62:
            runs = _sym_line_runs(jp_im, dbbox[1], dbbox[3], audit_mod)
            if len(runs) >= 2:
                lh_est = float(np.median([r[4] for r in runs]))
                # 조각 판정: 줄 높이가 말도 안 되게 작거나 줄 수가 과다하면 폴백한다
                f_sane = bool(lh and lines and band_h and band_h <= 0.8 * H)
                if lh_est < 8 or len(runs) > 3:
                    bb, lh2, lines2, note = _fallback_band(dbbox)
                    if lh2 and lines2:
                        bb, note2 = _clamp_band_to_line_info(bb, jp_im, lh2, lines2, note)
                        return bb, f"a_diffband{note2}", lh2, lines2
                if f_sane and lines == 1 and lh_est < 0.55 * lh:
                    bb, note = _clamp_band_to_line_info(dbbox, jp_im, lh, lines, "|frag_fallback")
                    return bb, f"a_diffband{note}", lh, lines
                bb = [min(r[2] for r in runs), min(r[0] for r in runs),
                      max(r[3] for r in runs), max(r[1] for r in runs)]
                if (bb[3] - bb[1] + 1) < lh_est * len(runs) * 1.08:
                    # 코어 run이 차분 띠 양끝에서 절단됨: 차분 띠 전체를 띠로 본다
                    bb[1], bb[3] = dbbox[1], dbbox[3]
                else:
                    bb = _expand_band_center(bb, (bb[3] - bb[1] + 1) * 1.18, W, H)
                bb, note = _clamp_band_to_line_info(bb, jp_im, lh_est, len(runs), "")
                return bb, f"a_diffband_symlines{note}", lh_est, len(runs)
            if len(runs) == 1:
                _ry0, _ry1, rx0, rx1, rh, _ink = runs[0]
                lh_est = float(rh)
                lines_est = 1
                bb = [dbbox[0], _ry0, dbbox[2], _ry1]
                # 감사 줄 정보 우선: JP가 다줄인데 코어가 1줄로 병합된 경우
                if lines and lines >= 2 and lh and lh <= 0.55 * H and rh > 1.5 * lh:
                    bb, note = _clamp_band_to_line_info(bb, jp_im, lh, lines, "|f_lines")
                    return bb, f"a_diffband_sym1{note}", lh, lines
                # 병합 분리: run이 감사 밴드의 절반을 넘고 JP 텍스트가 길면
                # 엠블럼+텍스트가 합쳐진 것으로 보고 텍스트부만 띠로 잡는다.
                # 정사각 아이콘은 하단 45% 2줄, 와이드는 하단 32% 1줄.
                jp_text_flat = str(rec.get("jp_text") or "").replace(" ", "")
                if band_h and band_h >= 40 and rh >= 20 and rh > 0.55 * band_h and len(jp_text_flat) >= 5:
                    if W / max(1, H) < 1.3:
                        th2 = int(round((bb[3] - bb[1] + 1) * 0.45))
                        bb = [bb[0], bb[3] - th2 + 1, bb[2], bb[3]]
                        lh_est, lines_est = th2 / 2.0, 2
                    elif W / max(1, H) >= 1.4:
                        th2 = int(round((bb[3] - bb[1] + 1) * 0.32))
                        bb = [bb[0], bb[3] - th2 + 1, bb[2], bb[3]]
                        lh_est, lines_est = float(th2), 1
                if lines_est == 1 and slash_lines > 1 and rh >= 2 * slash_lines:
                    lh_est, lines_est = rh / float(slash_lines), slash_lines
                bb = _expand_band_center(bb, lh_est * lines_est * 1.12, W, H)
                bb, note = _clamp_band_to_line_info(bb, jp_im, lh_est, lines_est, "")
                return bb, f"a_diffband_sym1{note}", lh_est, lines_est
            # 코어 줄 분리 실패: 차분 띠 자체를 띠로, 높이는 감사 lh가 있으면 그쪽으로 클램핑
            lh2, lines2 = _slash_fix(dbbox, lh if (lh and lh <= 0.5 * H) else None,
                                     lines if lines else 1)
            bb, note = _clamp_band_to_line_info(dbbox, jp_im, lh2, lines2, "")
            if lh2 is None:
                lh2 = (bb[3] - bb[1] + 1) / float(lines2 or 1)
            return bb, f"a_diffband{note}", lh2, lines2 or 1
    # 폴백: 기존 bbox를 감사 lh 기준으로 클램핑
    lh2, lines2 = _slash_fix(fallback_bb, lh, lines)
    bb, note = _clamp_band_to_line_info(fallback_bb, jp_im, lh2, lines2, "")
    return bb, f"a_fallback{note}", lh2, lines2


def font_at(path_candidates, size):
    for p in path_candidates:
        if Path(p).is_file():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def guide_font():
    return font_at([NOTO_FONT, MALGUN], 40)


def valid_bbox(bb, w, h):
    if not bb or len(bb) != 4:
        return False
    x0, y0, x1, y1 = (int(v) for v in bb)
    return 0 <= x0 < x1 < w and 0 <= y0 < y1 < h and (y1 - y0 + 1) >= 3


def _components(mask):
    """8연결 컴포넌트 목록 [(크기, [x0,y0,x1,y1])] 크기 내림차순."""
    h, w = mask.shape
    seen = np.zeros_like(mask)
    out = []
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            minx = maxx = x
            miny = maxy = y
            n = 0
            while stack:
                cy, cx = stack.pop()
                n += 1
                minx, maxx = min(minx, cx), max(maxx, cx)
                miny, maxy = min(miny, cy), max(maxy, cy)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
            out.append((n, [int(minx), int(miny), int(maxx), int(maxy)]))
    return sorted(out, key=lambda c: -c[0])


def _cluster_bbox(mask, y_offset, min_size=6):
    """대역 상단에 닿는 컴포넌트(위 아이콘에서 흘러내린 부분)를 버리고,
    각 컴포넌트를 시드로 Y 구간 겹침 클러스터를 만든 뒤 총 잉크가 가장 큰
    클러스터의 합집합 bbox를 반환 (아이콘 잔해 클러스터보다 글자 클러스터가 큼)."""
    cs = [c for c in _components(mask) if c[0] >= min_size and c[1][1] > 1]
    if not cs:
        return None
    best, best_key, seen_keys = None, None, set()
    for seed in cs:
        chosen = [seed]
        clo, chi = seed[1][1], seed[1][3]
        changed = True
        while changed:
            changed = False
            for c in cs:
                if c in chosen:
                    continue
                if c[1][1] <= chi and c[1][3] >= clo:
                    chosen.append(c)
                    clo, chi = min(clo, c[1][1]), max(chi, c[1][3])
                    changed = True
        key = tuple(sorted((c[1][0], c[1][1]) for c in chosen))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        ink = sum(c[0] for c in chosen)
        score = (ink, len(chosen))
        if best_key is None or score > best_key:
            best, best_key = chosen, score
    return [min(c[1][0] for c in best), min(c[1][1] for c in best) + y_offset,
            max(c[1][2] for c in best), max(c[1][3] for c in best) + y_offset]


def _band_cluster(jp_im, ylo, yhi, audit_mod, thr_chain=(170, 140, 120, 100),
                  max_h_frac=0.26, min_h_frac=0.11):
    """_sym_text_core ∩ 근백색 마스크 클러스터로 대역 내 텍스트 bbox 측정.

    밝은 발광 아이콘에서는 흰 글씨가 흰 글로우에 묻혀 코어만으로는 아이콘 그림까지
    잡히지만, 근백색(minRGB) 조건을 교차하면 시안 계열 글로우가 걸러진다.
    임계값을 단계적으로 낮춰가며 그럴듯한 높이·폭을 만족하는 첫 결과를 채택한다.
    반환: (bbox, thr) 또는 (None, None)."""
    crop = jp_im.crop((0, ylo, jp_im.width, yhi))
    arr = np.asarray(crop).astype(np.int16)
    if arr.ndim != 3 or arr.shape[2] < 4 or not hasattr(audit_mod, "_sym_text_core"):
        return None, None
    core, _band, _ink = audit_mod._sym_text_core(arr)
    min_rgb = arr[:, :, :3].min(axis=2)
    alpha_ok = arr[:, :, 3] > 200
    full_h, full_w = jp_im.height, jp_im.width
    for thr in thr_chain:
        bb = _cluster_bbox(core & (min_rgb > thr) & alpha_ok, ylo)
        if bb is None:
            continue
        bh = bb[3] - bb[1] + 1
        bw = bb[2] - bb[0] + 1
        if min_h_frac * full_h <= bh <= max_h_frac * full_h and bw >= 0.30 * full_w:
            return bb, thr
    return None, None


def _pair_jp_path(jp_path: Path, filename: str):
    """2.png→1.png / _on.png→_off.png 짝꿍 JP 원본 경로 (존재하면)."""
    cand = None
    if filename.endswith("2.png"):
        cand = filename[:-5] + "1.png"
    elif filename.endswith("_on.png"):
        cand = filename[:-7] + "_off.png"
    if not cand:
        return None
    p = jp_path.parent / cand
    return p if p.is_file() else None


ASYMMETRIC_PREFIXES = ("unit_tower_button_", "cre_button_", "gacha_btn_",
                       "shop_bonus_", "battle_buff_")
FORCED_CENTER_PREFIXES = ("achieve_tab_", "spd_tab_", "unit_tab_", "sort_tab_",
                          "rb_tabbutton_", "quest_tab_", "shop_tab_",
                          "battle_com_target")


def _has_opposite_icon(jp_im, bbox, sx0, sx1):
    """텍스트 중심 이동 반대편에 고채도 불투명 그림 아이콘이 있는지 (밀도 기준)."""
    x0, _y0, x1, _y1 = (int(v) for v in bbox)
    w = jp_im.width
    cx_text = (x0 + x1) / 2.0
    if cx_text > w / 2.0:
        rx0, rx1 = sx0, x0 - 4
    else:
        rx0, rx1 = x1 + 4, sx1
    if rx1 - rx0 < 0.08 * w:
        return False
    arr = np.asarray(jp_im).astype(np.int16)
    rgb = arr[:, :, :3]
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0.0)
    mask = (arr[:, :, 3] > 200) & (sat > 0.30)
    region = mask[:, max(0, rx0):rx1 + 1]
    if region.size == 0:
        return False
    return float(region.mean()) >= 0.10


def _bc_resolve(row, jp_im, ko_im, audit_mod, filename, jp_path=None, audit_by_name=None):
    """B_baked/C_tab: Y는 measure_type3 정밀 계측, X는 스트립 코어/차분∩안전영역.

    기본은 버튼 가로 정중앙(orig_w/2) 정렬. 좌측 그림 아이콘이 있는 비대칭
    패밀리(ASYMMETRIC_PREFIXES) 또는 중심 이탈 >=0.12W + 반대편 아이콘인
    경우에만 측정 X 중심을 유지한다.
    반환: (bbox, source, guide_center_x_orig)"""
    ko_use = ko_im if ko_im is not None else jp_im
    m = audit_mod.measure_type3(jp_im, ko_use)
    mbb = m.get("jp_bbox") if valid_bbox(m.get("jp_bbox"), jp_im.width, jp_im.height) else None
    abb = row.get("jp_bbox") if row and valid_bbox(row.get("jp_bbox"), jp_im.width, jp_im.height) else None
    base = mbb or abb
    assert base, f"B/C jp_bbox 측정 실패: {filename}"
    y0, y1 = int(base[1]), int(base[3])
    arr = np.asarray(jp_im)
    opaque = arr[:, :, 3] > 200
    if opaque.any():
        ys, xs = np.nonzero(opaque)
        inset = max(4, int(0.04 * min(jp_im.width, jp_im.height)))
        sx0, sx1 = int(xs.min()) + inset, int(xs.max()) - inset
        sy0, sy1 = int(ys.min()) + inset, int(ys.max()) - inset
    else:
        sx0, sx1, sy0, sy1 = 0, jp_im.width - 1, 0, jp_im.height - 1
    if sx1 - sx0 < 8:
        sx0, sx1 = 0, jp_im.width - 1
    # Y 스트립 JP 전용 코어: measure ROI가 왼쪽 절반만 잡은 경우 오른쪽까지 복원
    sbb = None
    if hasattr(audit_mod, "_sym_text_core"):
        sty0, sty1 = max(0, y0 - 6), min(jp_im.height - 1, y1 + 6)
        strip = np.asarray(jp_im.crop((0, sty0, jp_im.width, sty1 + 1))).astype(np.int16)
        smask, _b, _i = audit_mod._sym_text_core(strip)
        sb = audit_mod.bbox_of(smask)
        if sb:
            sbb = [int(sb[0]), int(sb[1]) + sty0, int(sb[2]), int(sb[3]) + sty0]
    # battle_flick btn1/btn2 짝꿍 공유: 원본 JP 128x128에서 글자는 맨 위쪽
    # 상단 띠(실제 글자 높이 13-18px)에만 있고 그 아래는 크리스탈/물약 아이콘이다.
    # 따라서 큰 쪽(btn1, 아이콘 포함 h=33)을 공유하면 안 되고, 작고 상단
    # (y1<=36, h=13-18px)에 위치한 정상 쪽(btn2) bbox를 공유한다.
    # 둘 다 그 조건을 못 맞추면 y<=34 상단 대역에서 재측정해 13-18px로 보정한다.
    flick_src = ""
    if filename.startswith("battle_flick_") and audit_by_name:
        def _flick_ok(bb):
            return (valid_bbox(bb, jp_im.width, jp_im.height)
                    and int(bb[3]) <= 36 and 13 <= int(bb[3]) - int(bb[1]) + 1 <= 18)

        members = [(filename, [int(v) for v in base], jp_im)]
        for cand in partner_candidates(filename):
            crow = audit_by_name.get(cand)
            cbb = crow.get("jp_bbox") if crow else None
            members.append((cand,
                            [int(v) for v in cbb] if valid_bbox(cbb, jp_im.width, jp_im.height) else None,
                            None))
        # btn2(발광/정상 쪽, state_rank=1) 멤버를 우선한다.
        ordered = sorted(members, key=lambda m: -state_rank(m[0]))
        chosen = None
        for mname, mbb_, _mim in ordered:
            if mbb_ is not None and _flick_ok(mbb_):
                chosen = (mname, mbb_, "audit")
                break
        if chosen is None:
            for mname, _mbb, mim in ordered:
                im = mim
                if im is None:
                    crow = audit_by_name.get(mname) or {}
                    ppath = (Path(jp_path).parent / mname) if jp_path else None
                    if not (ppath and ppath.is_file()) and crow.get("jp_path"):
                        ppath = (AUDIT_DIR / crow["jp_path"]).resolve()
                    if ppath is None or not Path(ppath).is_file():
                        continue
                    try:
                        im = Image.open(ppath).convert("RGBA")
                    except Exception:
                        continue
                bb, thr = _band_cluster(im, 0, 35, audit_mod,
                                        max_h_frac=0.15, min_h_frac=0.09)
                if bb is not None and _flick_ok(bb):
                    chosen = (mname, [int(v) for v in bb], f"topband_thr{thr}")
                    break
        if chosen is not None and chosen[0] != filename:
            base = [int(v) for v in chosen[1]]
            x0, y0, x1, y1 = (int(v) for v in base)
            sbb = None
            flick_src = f"flick_partner_share_small_top:{chosen[0]}:{chosen[2]}"
        elif chosen is not None and chosen[2] != "audit":
            base = [int(v) for v in chosen[1]]
            x0, y0, x1, y1 = (int(v) for v in base)
            sbb = None
            flick_src = f"flick_topband_remeasure:{chosen[0]}:{chosen[2]}"
    safe_w = sx1 - sx0 + 1
    # 측정 X 범위 (커버/참조용): 스트립 코어가 안전영역 안에 있으면 우선
    if sbb and (sbb[2] - sbb[0] + 1) <= 0.85 * safe_w and sbb[0] >= sx0 - 8 and sbb[2] <= sx1 + 8:
        x0m, x1m = sbb[0], sbb[2]
        src = "bc_strip_core_x+measure_y"
    else:
        x0m, x1m = int(base[0]), int(base[2])
        src = "measure_x"
    if flick_src:
        src = flick_src
    measured_cx = (x0m + x1m) / 2.0
    center_x = jp_im.width / 2.0
    if filename.startswith(FORCED_CENTER_PREFIXES):
        return [x0m, y0, x1m, y1], src + "|center_default", center_x
    if filename.startswith(ASYMMETRIC_PREFIXES):
        return [x0m, y0, x1m, y1], src + "|asymmetric_prefix", measured_cx
    # 일반 패밀리: 중심 이탈이 크고 반대편에 아이콘이 있을 때만 측정 중심 유지
    if abs(measured_cx - center_x) >= 0.12 * jp_im.width and \
            _has_opposite_icon(jp_im, [x0m, y0, x1m, y1], sx0, sx1):
        return [x0m, y0, x1m, y1], src + "|asymmetric_icon", measured_cx
    return [x0m, y0, x1m, y1], src + "|center_default", center_x


def _resolve_jp_bbox_raw(row, jp_im, ko_im, audit_mod, jp_path=None, filename="", kind="", audit_by_name=None):
    """카테고리별 교정된 jp_bbox 해소(원본). 반환: (bbox, source, guide_center_x_orig|None).

    D_icon(정사각형): 짝꿍 1.png 우선 + 하단 대역(y>=52%) 제한, 차분 중심이
    0.30-0.65인 예외(mypage류)만 차분 Y대역 ±6px 탐색.
    B_baked/C_tab: Y는 measure_type3, X는 차분∩안전영역/스트립 코어, 대칭 버튼은 정중앙 정렬.
    """
    cat = str((row or {}).get("category") or "")
    is_d = cat.startswith("D_") or kind == "icon_caption"
    is_bc = cat.startswith(("B_", "C_")) or (kind == "plate" and not is_d)
    if is_d and jp_im.width / max(1, jp_im.height) < 1.5:
        band_lo = int(jp_im.height * 0.52)
        # a) 짝꿍 1.png(어두운 기본 상태) 우선 — 해상도 동일할 때만
        if jp_path is not None:
            pair_path = _pair_jp_path(Path(jp_path), filename)
            if pair_path is not None:
                pair_im = Image.open(pair_path).convert("RGBA")
                if pair_im.size == jp_im.size:
                    bb, thr = _band_cluster(pair_im, band_lo, jp_im.height, audit_mod)
                    if bb is not None:
                        return bb, f"pair1_band52_cluster_thr{thr}", None
        # b) 예외: JP vs KO 차분 ROI Y 중심이 0.30-0.65면 그 대역 ±6px
        if ko_im is not None and hasattr(audit_mod, "_sym_roi"):
            try:
                ja = np.asarray(jp_im).astype(np.int16)
                ka = np.asarray(ko_im.resize(jp_im.size, Image.Resampling.LANCZOS)).astype(np.int16)
                roi = audit_mod._sym_roi(ja, ka)
                centre = (roi[1] + roi[3]) / 2.0 / jp_im.height
                if 0.30 <= centre <= 0.65:
                    elo = max(0, int(roi[1]) - 6)
                    ehi = min(jp_im.height, int(roi[3]) + 7)
                    abb = (row or {}).get("jp_bbox")
                    if (valid_bbox(abb, jp_im.width, jp_im.height) and elo <= abb[1] and abb[3] < ehi
                            and (abb[3] - abb[1] + 1) <= 0.25 * jp_im.height):
                        return [int(v) for v in abb], "d_exception_audit", None
                    bb, thr = _band_cluster(jp_im, elo, ehi, audit_mod, max_h_frac=0.35)
                    if bb is not None:
                        return bb, f"d_exception_diffband_cluster_thr{thr}", None
            except Exception:
                pass
        # b) 본인 하단 대역 클러스터
        bb, thr = _band_cluster(jp_im, band_lo, jp_im.height, audit_mod)
        if bb is not None:
            return bb, f"own_band52_cluster_thr{thr}", None
        abb = (row or {}).get("jp_bbox") if row else None
        if valid_bbox(abb, jp_im.width, jp_im.height) and abb[1] >= band_lo:
            return [int(v) for v in abb], "audit_in_band52", None
        # 대역 제한 measure_type3 (짝꿍→본인 순)
        for src_im, tag in ((jp_im, "own"),):
            jc = src_im.crop((0, band_lo, src_im.width, src_im.height))
            kc = (ko_im if ko_im is not None else jc).resize(jc.size, Image.Resampling.LANCZOS) \
                if (ko_im is None or ko_im.size == jc.size) else jc
            if ko_im is not None and ko_im.size == jp_im.size:
                kc = ko_im.crop((0, band_lo, ko_im.width, ko_im.height))
            mm = audit_mod.measure_type3(jc, kc)
            mb = mm.get("jp_bbox")
            if valid_bbox(mb, jc.width, jc.height):
                return [mb[0], mb[1] + band_lo, mb[2], mb[3] + band_lo], f"{tag}_band52_measure", None
    if is_bc:
        return _bc_resolve(row, jp_im, ko_im, audit_mod, filename,
                           jp_path=jp_path, audit_by_name=audit_by_name)
    bb = row.get("jp_bbox") if row else None
    if valid_bbox(bb, jp_im.width, jp_im.height):
        # A_label_overlay 글로우 부풀림 보정: 알파>180 코어 높이가 감사 높이의
        # 75% 미만이면 글로우/그림자가 포함된 것으로 보고 코어 bbox로 교체.
        # (sort_label 실측: s1/s2 동일 패밀리는 알파>180 높이가 감사 높이와
        #  일치했고, attack(104x64,h23)과 attack2(98x52,h33)는 원본부터
        #  다른 크기라 보정 대상에서 제외된다.)
        if cat.startswith("A_"):
            a180 = np.asarray(jp_im)[:, :, 3] > 180
            if a180.any():
                ys, xs = np.nonzero(a180)
                core_bb = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
                core_h = core_bb[3] - core_bb[1] + 1
                audit_h = int(bb[3]) - int(bb[1]) + 1
                if valid_bbox(core_bb, jp_im.width, jp_im.height) and core_h < 0.75 * audit_h:
                    return core_bb, "a_alpha180_core", None
        return [int(v) for v in bb], "audit_json", None
    m = audit_mod.measure_type3(jp_im, ko_im if ko_im is not None else jp_im)
    bb = m.get("jp_bbox")
    if valid_bbox(bb, jp_im.width, jp_im.height):
        return [int(v) for v in bb], "measure_type3_recomputed", None
    ys, _ = np.where(np.asarray(jp_im)[:, :, 3] > 80)
    y1 = int(ys.max()) if len(ys) else jp_im.height - 1
    y0 = max(0, y1 - max(3, jp_im.height // 4))
    return [0, y0, jp_im.width - 1, y1], "alpha_fallback", None


def resolve_jp_bbox(row, jp_im, ko_im, audit_mod, jp_path=None, filename="", kind="", audit_by_name=None):
    """jp_bbox 최종 해소. 반환: (bbox, source, guide_center_x_orig|None, jp_line_h|None, jp_lines|None).

    A 카테고리는 전체 비투명 bbox가 아닌 실제 JP 텍스트 띠(_a_text_band)를 쓰고,
    B/C/D는 raw bbox를 full 감사 jp_line_h*jp_lines 기준으로 클램핑한다(D는
    신뢰 가능한 full roi가 있으면 그 띠를 우선해 클러스터의 상단 절단을 막는다)."""
    bb, src, guide_cx = _resolve_jp_bbox_raw(
        row, jp_im, ko_im, audit_mod, jp_path=jp_path, filename=filename,
        kind=kind, audit_by_name=audit_by_name)
    cat = str((row or {}).get("category") or "")
    if cat.startswith("A_"):
        bb2, src2, lh, lines = _a_text_band(filename, jp_im, ko_im, audit_mod, bb)
        return bb2, src2, guide_cx, lh, lines
    rec = load_full_height_audit().get(filename) or {}
    lh, lines = _sanitize_jp_line_info(rec, canvas_h=jp_im.height)
    if lh and lines and lh <= 0.55 * jp_im.height:
        roi = rec.get("jp_bbox_roi")
        band_h = _fnum(rec.get("jp_band_h"))
        method = str(rec.get("method") or "")
        trusted_roi = bool(valid_bbox(roi, jp_im.width, jp_im.height) and band_h
                           and band_h <= 0.55 * jp_im.height
                           and not (method == "A_alpha_full" and band_h > 0.45 * jp_im.height))
        if cat.startswith("D_") and trusted_roi:
            # 클러스터 띠가 full roi와 겹치거나, raw 띠가 하단인데 roi가 상단이면 roi 채택
            roi_cy = (roi[1] + roi[3]) / 2.0
            bb_cy = (bb[1] + bb[3]) / 2.0
            disagree = roi_cy < 0.4 * jp_im.height and bb_cy > 0.5 * jp_im.height
            if disagree or not (roi[3] < bb[1] or roi[1] > bb[3]):
                bb, src = [int(v) for v in roi], src + "|d_fullroi"
        bb, note = _clamp_band_to_line_info(bb, jp_im, lh, lines, src)
        src = note
    return bb, src, guide_cx, lh, lines


def kind_of(category: str, sheet_kind: str) -> str:
    cat = category or ""
    if cat.startswith("D_"):
        return "icon_caption"
    if cat.startswith(("B_", "C_")):
        return "plate"
    if cat.startswith("A_"):
        return "label_overlay"
    return sheet_kind


def cell_bounds(total: int, n: int) -> list[int]:
    return [round(i * total / n) for i in range(n + 1)]


def draw_fiducials(draw, cell_box):
    cx, cy, cw, ch = cell_box
    inset = FID_INSET
    corners = [(cx + inset, cy + inset), (cx + cw - 1 - inset, cy + inset),
               (cx + inset, cy + ch - 1 - inset), (cx + cw - 1 - inset, cy + ch - 1 - inset)]
    # 좌상, 우상, 좌하, 우하 순서로 L자 틱
    x0, y0 = corners[0]
    draw.line([(x0, y0), (x0 + FID_ARM, y0)], fill=MAGENTA, width=FID_W)
    draw.line([(x0, y0), (x0, y0 + FID_ARM)], fill=MAGENTA, width=FID_W)
    x1, y1 = corners[1]
    draw.line([(x1, y1), (x1 - FID_ARM, y1)], fill=MAGENTA, width=FID_W)
    draw.line([(x1, y1), (x1, y1 + FID_ARM)], fill=MAGENTA, width=FID_W)
    x2, y2 = corners[2]
    draw.line([(x2, y2), (x2 + FID_ARM, y2)], fill=MAGENTA, width=FID_W)
    draw.line([(x2, y2), (x2, y2 - FID_ARM)], fill=MAGENTA, width=FID_W)
    x3, y3 = corners[3]
    draw.line([(x3, y3), (x3 - FID_ARM, y3)], fill=MAGENTA, width=FID_W)
    draw.line([(x3, y3), (x3, y3 - FID_ARM)], fill=MAGENTA, width=FID_W)
    return [[int(x), int(y)] for x, y in corners]


def draw_height_ticks(draw, paste_box, cell_box, jp_bbox, scale):
    """버튼 좌/우 바깥 여백에만 JP 글자 상/하단 눈금(시안) 표시. 버튼 내부에는 선 없음."""
    px, py, nw, _nh = paste_box
    cx, _cy, cw, _ch = cell_box
    y0 = py + int(round(jp_bbox[1] * scale))
    y1 = py + int(round(jp_bbox[3] * scale))
    # 왼쪽: 셀 안쪽 끝 ~ 버튼좌-8px, 오른쪽 대칭
    lx1 = px - 8
    lx0 = max(cx + 4, lx1 - 30)
    rx0 = px + nw + 8
    rx1 = min(cx + cw - 5, rx0 + 30)
    for (x_line, x_tip, direction) in ((lx0, lx1, 1), (rx0, rx1, -1)):
        # 수평 눈금선 (버튼을 가리키는 방향)
        draw.line([(x_line, y0), (x_tip, y0)], fill=CYAN, width=3)
        draw.line([(x_line, y1), (x_tip, y1)], fill=CYAN, width=3)
        # 화살촉 꼭짓점 삼각형 (▶ / ◀)
        tip_x = x_tip if direction == 1 else x_tip
        base_x = tip_x - direction * 12
        for ty in (y0, y1):
            draw.polygon([(tip_x, ty), (base_x, ty - 7), (base_x, ty + 7)], fill=CYAN)
        # 수직 범위 바
        bar_x = lx1 - 10 if direction == 1 else rx0 + 10
        bar_x = max(cx + 3, min(cx + cw - 4, bar_x))
        draw.line([(bar_x, y0), (bar_x, y1)], fill=CYAN, width=3)


def _wrap_lines(text, n_lines):
    """공백/줄바꿈 토큰을 n줄로 균등 분할. 토큰 1개뿐이면 문자 단위로 분할."""
    # 단독 '/' 토큰은 기존 KO의 줄바꿈 표기(예: '필드로 / 돌아가기')이므로 버린다
    tokens = [t for t in text.replace("\n", " ").split(" ") if t and t != "/"]
    if not tokens:
        return [""]
    if len(tokens) == 1:
        tok = tokens[0]
        n = min(n_lines, len(tok))
        per = -(-len(tok) // n)
        return [tok[i:i + per] for i in range(0, len(tok), per)]
    n = min(n_lines, len(tokens))
    total_chars = sum(len(t) for t in tokens)
    per_line = -(-total_chars // n)
    lines, cur = [], ""
    for tok in tokens:
        if cur and len(cur) + 1 + len(tok) > per_line and len(lines) < n - 1:
            lines.append(cur)
            cur = tok
        else:
            cur = f"{cur} {tok}" if cur else tok
    if cur:
        lines.append(cur)
    return lines or [""]


def fit_guide_font(draw, text, target_h, max_w, force_single=False,
                   max_line_h=None, jp_lines=None, max_total_h=None,
                   force_single_line=False):
    """줄 수를 바꿔 가며 높이 잠금 + 폭 제한을 동시에 만족하는 핏 탐색.

    max_line_h(시트 px)가 주어지면 어느 줄도 그 높이를 넘지 않는다(빈 공간을
    채우려고 jp_line_h보다 키우는 것 차단). jp_lines==1이면 1줄을 기본으로
    하되, 1줄 폭이 max_line_h 기준 크기에서 max_w를 넘을 때만 2줄을 허용한다
    (2줄 허용 시에도 줄당 높이는 max_line_h 이하, 총 높이는 2*max_line_h까지).
    반환: (font, total_h, lines)
    """
    cap_h = max(6, int(round(target_h * 0.98)))
    cap_line = int(round(max_line_h)) if max_line_h else None

    def measure(size, lines):
        f = font_at([NOTO_FONT, MALGUN], size)
        hs, ws = [], []
        for ln in lines:
            b = draw.textbbox((0, 0), ln, font=f)
            hs.append(b[3] - b[1])
            ws.append(b[2] - b[0])
        total_h = sum(hs) + (len(lines) - 1) * max(2, size // 6)
        return f, total_h, (max(ws) if ws else 0), (max(hs) if hs else 0)

    def cap_for(n_lines):
        if jp_lines == 1 and n_lines == 2 and cap_line:
            return max(cap_h, int(cap_line * 2.04) + 8)
        if jp_lines and jp_lines > 1 and cap_line:
            return max(cap_h, int(cap_line * jp_lines * 1.04) + 8)
        return cap_h

    def feasible(size, lines, tw, maxlh):
        if tw > max_w:
            return False
        if cap_line and maxlh > cap_line * 1.02:
            return False
        _f, th, _tw, _ml = measure(size, lines)
        return th <= cap_for(len(lines))

    # 후보 줄 수 결정
    if force_single_line and jp_lines == 1:
        # D 아이콘 캡션 등: JP 1줄이면 무조건 1줄 (가로 압축으로 맞춤, 그림 침범 방지)
        cand_counts = (1,)
    elif force_single and jp_lines is None:
        cand_counts = (1,)
    elif jp_lines == 1:
        cand_counts = (1,)
        if cap_line:
            # 줄당 상한 크기에서 1줄 폭이 넘치면 2줄 허용
            one = _wrap_lines(text, 1)
            lo, hi, best1 = 6, 600, 6
            while lo <= hi:
                mid = (lo + hi) // 2
                _f, _th, tw_m, ml_m = measure(mid, one)
                if tw_m <= max_w and ml_m <= cap_line * 1.02:
                    best1 = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            _f, _th, tw1, _ml = measure(best1, one)
            # best1에서 폭이 여전히 넘치면 폭 제한 때문에 크기가 줄은 것이므로
            # 상한 높이에 닿은 크기의 폭으로 재측정해 판정한다
            lo, hi, cap_size = 6, 600, 6
            while lo <= hi:
                mid = (lo + hi) // 2
                _f, _th, _tw, ml_m = measure(mid, one)
                if ml_m <= cap_line * 1.02:
                    cap_size = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            _f, _th, tw_cap, _ml = measure(cap_size, one)
            # 가로 70% 압축으로도 안 들어가고 2줄 높이가 캔버스에 들어갈 때만 허용
            fits_2line = (max_total_h is None or int(cap_line * 2.04) + 8 <= max_total_h * 0.92)
            if tw_cap > max_w / 0.70 and fits_2line:
                cand_counts = (1, 2)
    elif jp_lines and jp_lines >= 2:
        # JP 다줄이면 가이드도 같은 줄 수로 잠근다 (작은 글자 다줄 회피 차단)
        cand_counts = (int(jp_lines),)
    else:
        cand_counts = (1, 2, 3, 4)

    def config_score(ratio, n_lines):
        in_band = 0 if 0.92 <= ratio <= 0.98 else 1
        # 줄이 늘수록 약한 페널티: 같은 구간이면 1줄·95% 근접을 우선
        return (in_band, abs(ratio - 0.95) + 0.015 * (n_lines - 1))

    best = None  # (score, font, total_h, lines)
    for n_lines in cand_counts:
        lines = _wrap_lines(text, n_lines)
        cap_n = cap_for(n_lines)
        lo, hi, best_size = 6, 400, 6
        while lo <= hi:
            mid = (lo + hi) // 2
            _f, th, tw, ml = measure(mid, lines)
            if th <= cap_n and tw <= max_w and (not cap_line or ml <= cap_line * 1.02):
                best_size = mid
                lo = mid + 1
            else:
                hi = mid - 1
        # 폰트 래스터화 높이 양자화로 이진탐색 최적값이 구간을 살짝 벗어날 수 있어
        # 최적 크기 ±18%를 전수 탐색해 구간 내 최적 크기를 다시 고른다.
        cfg_best = None
        scan_lo = max(6, int(best_size * 0.82))
        scan_hi = int(best_size * 1.18) + 1
        tgt_n = cap_n / 0.98 if cap_n else target_h
        for size in range(scan_lo, scan_hi + 1):
            f_c, th_c, tw_c, ml_c = measure(size, lines)
            if th_c > cap_n or tw_c > max_w or (cap_line and ml_c > cap_line * 1.02):
                continue
            ratio_c = th_c / tgt_n if tgt_n else 0
            sc = config_score(ratio_c, n_lines)
            if cfg_best is None or sc < cfg_best[0]:
                cfg_best = (sc, f_c, th_c)
        if cfg_best is None:
            f_c, th_c, _tw, _ml = measure(best_size, lines)
            ratio_c = th_c / tgt_n if tgt_n else 0
            cfg_best = (config_score(ratio_c, n_lines), f_c, th_c)
        if best is None or cfg_best[0] < best[0]:
            best = (cfg_best[0], cfg_best[1], cfg_best[2], lines)
    _score, f, th, lines = best
    return f, th, lines


def _draw_guide_brackets(draw, x0, y0, x1, y1):
    """가이드 텍스트 주변 시안 점선 사각형 + 모서리 브래킷 (크기 잠금 표시)."""
    inset = 6
    bx0, by0, bx1, by1 = x0 - inset, y0 - inset, x1 + inset, y1 + inset
    # 점선 사각형
    dash, gap = 10, 6
    x = bx0
    while x < bx1:
        xe = min(bx1, x + dash)
        draw.line([(x, by0), (xe, by0)], fill=CYAN + (255,), width=3)
        draw.line([(x, by1), (xe, by1)], fill=CYAN + (255,), width=3)
        x = xe + gap
    y = by0
    while y < by1:
        ye = min(by1, y + dash)
        draw.line([(bx0, y), (bx0, ye)], fill=CYAN + (255,), width=3)
        draw.line([(bx1, y), (bx1, ye)], fill=CYAN + (255,), width=3)
        y = ye + gap
    # 모서리 브래킷
    arm = 14
    for (cx_, cy_, sx, sy) in ((bx0, by0, 1, 1), (bx1, by0, -1, 1),
                               (bx0, by1, 1, -1), (bx1, by1, -1, -1)):
        draw.line([(cx_, cy_), (cx_ + sx * arm, cy_)], fill=CYAN + (255,), width=4)
        draw.line([(cx_, cy_), (cx_, cy_ + sy * arm)], fill=CYAN + (255,), width=4)


def draw_guide_text(canvas, draw, paste_box, jp_bbox, scale, ko_text,
                    single_line=False, guide_center_x_orig=None,
                    guide_fill=(255, 255, 255, 255), guide_stroke=(0, 0, 0, 255),
                    jp_line_h_orig=None, jp_lines=None, force_single_line=False,
                    guide_height_scale=1.0):
    """jp_bbox 높이의 95%(92-98% 구간)에 맞춰 한글 가이드를 그린다.

    jp_line_h_orig가 있으면 줄당 높이를 그 값(원본 px x scale)의 95%로 잠근다:
    JP 1줄인데 KO가 2줄이 되면 총 높이는 줄당 높이 x 줄 수가 되고, 밴드 높이
    95%로 줄여서 글자를 납작하게 만들지 않는다.
    guide_height_scale(<1.0)이면 목표 높이를 그 비율로 낮춰 여유를 확보한다
    (기본값 1.0 = 종전 동작, jp_line_h 자체는 변하지 않는다).
    반환: (실제 렌더 높이(px), 줄 목록)
    """
    try:
        ghs = float(guide_height_scale)
    except (TypeError, ValueError):
        ghs = 1.0
    if not (ghs > 0):
        ghs = 1.0
    px, py, nw_box, _nh = paste_box
    gx0 = px + int(round(jp_bbox[0] * scale))
    gy0 = py + int(round(jp_bbox[1] * scale))
    gx1 = px + int(round((jp_bbox[2] + 1) * scale)) - 1
    gy1 = py + int(round((jp_bbox[3] + 1) * scale)) - 1
    jp_h_sheet = max(6, gy1 - gy0 + 1)
    target_h = jp_h_sheet * ghs
    # 높이 잠금이 우선: 폭은 JP 글자폭이 아닌 버튼 폭(96%)까지 허용 (한글이 JP보다 긴 경우)
    max_w = max(10, int(nw_box * 0.96))
    max_line_h_sheet = (float(jp_line_h_orig) * scale * ghs) if jp_line_h_orig else None
    f, th, lines = fit_guide_font(draw, ko_text, target_h, max_w, force_single=single_line,
                                  max_line_h=max_line_h_sheet, jp_lines=jp_lines,
                                  max_total_h=int(paste_box[3]),
                                  force_single_line=force_single_line)
    line_hs = []
    max_line_w = 0
    for ln in lines:
        b = draw.textbbox((0, 0), ln, font=f)
        line_hs.append(b[3] - b[1])
        max_line_w = max(max_line_w, b[2] - b[0])
    gap = max(2, f.size // 6)
    total_h = sum(line_hs) + gap * (len(lines) - 1)
    pad = 12
    layer = Image.new("RGBA", (max_line_w + pad * 2, total_h + pad * 2), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    y = pad
    for ln, lh in zip(lines, line_hs):
        b = ld.textbbox((0, 0), ln, font=f)
        tw = b[2] - b[0]
        x = pad + (max_line_w - tw) // 2
        ld.text((x - b[0], y - b[1]), ln, font=f, fill=guide_fill,
                stroke_width=2, stroke_fill=guide_stroke)
        y += lh + gap
    bbox = layer.getbbox()
    if bbox:
        layer = layer.crop(bbox)
    if jp_line_h_orig and line_hs:
        # 줄당 높이를 jp_line_h*scale*0.95*ghs에 맞춘다 (총 높이는 줄 수에 비례)
        desired_line = max(6.0, float(jp_line_h_orig) * scale * 0.95 * ghs)
        avg_line = sum(line_hs) / float(len(line_hs))
        factor = desired_line / max(1.0, avg_line)
        desired_h = max(6, int(round(layer.height * factor)))
    else:
        desired_h = max(6, int(round(jp_h_sheet * 0.95 * ghs)))
        factor = desired_h / max(1, layer.height)
    dest_w = layer.width * factor
    if dest_w > max_w:
        squeeze = max_w / dest_w if dest_w else 1.0
        if ((single_line or jp_lines == 1) and len(lines) == 1 and squeeze >= 0.70) or \
                (jp_line_h_orig and len(lines) > 1 and squeeze >= 0.60):
            # 높이 잠금 우선: 가로만 압축 (다줄은 0.60배까지 허용)
            new_w, new_h = max_w, desired_h
        else:
            factor = max_w / max(1, layer.width)
            new_w = max(1, int(round(layer.width * factor)))
            new_h = max(1, int(round(layer.height * factor)))
    else:
        new_w = max(1, int(round(dest_w)))
        new_h = desired_h
    if (new_w, new_h) != layer.size:
        layer = layer.resize((new_w, new_h), Image.Resampling.LANCZOS)
    if guide_center_x_orig is not None:
        cx = px + int(round(float(guide_center_x_orig) * scale))
    else:
        cx = (gx0 + gx1) // 2
    cy = (gy0 + gy1) // 2
    dx = max(0, min(canvas.width - new_w, cx - new_w // 2))
    dy = max(0, min(canvas.height - new_h, cy - new_h // 2))
    canvas.alpha_composite(layer, (dx, dy))
    _draw_guide_brackets(draw, dx, dy, dx + new_w - 1, dy + new_h - 1)
    return new_h, lines


def darken_and_cover(jp_rgba, jp_bbox, scale):
    """modeB 가이드용: JP를 어둡게(밝기 22%) 깔고 JP 텍스트 영역(jp_bbox ±4px)을
    어두운 슬레이트 #141820로 가려 일본어 잔상을 완전히 지운다."""
    arr = np.asarray(jp_rgba).astype(np.float32)
    dark = arr.copy()
    dark[:, :, :3] = np.clip(arr[:, :, :3] * 0.22, 0, 255)
    x0, y0, x1, y1 = (int(v) for v in jp_bbox)
    pad = 4
    xa, ya = max(0, x0 - pad), max(0, y0 - pad)
    xb, yb = min(jp_rgba.width - 1, x1 + pad), min(jp_rgba.height - 1, y1 + pad)
    dark[ya:yb + 1, xa:xb + 1, :3] = np.array([20.0, 24.0, 32.0], dtype=np.float32)  # #141820
    dark[ya:yb + 1, xa:xb + 1, 3] = arr[ya:yb + 1, xa:xb + 1, 3]
    return Image.fromarray(np.clip(dark, 0, 255).astype(np.uint8), "RGBA")


def d_replacements(requested, audit_by_name, used):
    """D 아이콘 요청 중 감사/원본/ko_text 없는 항목을 D S/A 최상위에서 대체."""
    out, notes = [], []
    pool = sorted(
        (r for r in audit_by_name.values()
         if str(r.get("category") or "").startswith("D_") and r.get("ko_text")
         and str(r.get("grade") or "").startswith(("S_", "A_")) and r.get("jp_path")),
        key=lambda r: -(r.get("height_ratio") or 0))
    pool_names = [r["name"] for r in pool]
    for fn in requested:
        r = audit_by_name.get(fn)
        ok = bool(r and r.get("ko_text") and r.get("jp_path")
                  and (AUDIT_DIR / r["jp_path"]).is_file())
        if ok:
            out.append(fn)
            continue
        repl = next((n for n in pool_names if n not in used and n not in out), None)
        assert repl, f"D 아이콘 대체 후보 없음 (요청: {fn})"
        notes.append(f"{fn} -> {repl} (감사/원본/ko_text 없음, D S/A 대체)")
        out.append(repl)
    return out, notes


MODE_B_MANDATE = (
    "Image 1은 원본 스타일·배경·질감, Image 2는 한글의 정확한 글자 크기와 위치 가이드다. "
    "Image 2의 한글 크기·높이·여백을 1px도 키우지 말고 그대로 따르되, "
    "글자 재질·베벨·광택·외곽선·배경은 Image 1과 100% 동일하게 렌더링하라."
)

LIGHT_BG_RGB = (168, 172, 180)   # 어두운 글자 전용 밝은 중립 회색 버킷


def load_protected_names() -> set:
    names = set(HARD_PROTECTED)
    if PROTECTED_PATH.is_file():
        data = json.loads(PROTECTED_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            # {"labels": [...]} / {"protected": [...]} / {name: ...} 형태 모두 허용
            found = False
            for key in ("labels", "protected", "names", "items"):
                if isinstance(data.get(key), list):
                    names.update(str(x) for x in data[key])
                    found = True
            if not found:
                names.update(str(k) for k in data.keys())
        elif isinstance(data, list):
            names.update(str(x) for x in data)
    return names


def is_sa_grade(grade) -> bool:
    g = str(grade or "")
    return g.startswith("S_") or g.startswith("A_")


def is_excluded_row(row, protected: set) -> bool:
    """official / EXCLUDED_CUSTOM / protected_labels.json 제외 판정."""
    if not row or row.get("name") in protected:
        return True
    for key in ("source_bucket", "method", "patch_kind", "catalog_status",
                "source", "status_group"):
        v = str(row.get(key) or "")
        if v == "official" or v == "KO_OFFICIAL" or v == "EXCLUDED_CUSTOM":
            return True
    flags = row.get("flags") or []
    if isinstance(flags, (list, tuple, set)) and "EXCLUDED_CUSTOM" in flags:
        return True
    for v in row.values():
        if isinstance(v, str) and v == "EXCLUDED_CUSTOM":
            return True
    return False


def partner_candidates(name: str) -> list:
    """짝꿍 후보 파일명 목록 (우선순위 순, 자기 자신 제외)."""
    stem = name[:-4] if name.endswith(".png") else name
    out = []
    for a, b in (("_1", "_2"), ("_2", "_1"), ("_on", "_off"), ("_off", "_on"),
                 ("-on", "-off"), ("-off", "-on"),
                 ("_s1", "_s2"), ("_s2", "_s1"), ("_l1", "_l2"), ("_l2", "_l1")):
        if stem.endswith(a):
            out.append(stem[: -len(a)] + b + ".png")
    if stem.endswith("1") and not stem.endswith("_1"):
        out.append(stem[:-1] + "2.png")
    elif stem.endswith("2") and not stem.endswith("_2"):
        out.append(stem[:-1] + "1.png")
    seen, uniq = set(), []
    for c in out:
        if c != name and c not in seen:
            seen.add(c)
            uniq.append(c)
    return uniq


def state_rank(name: str) -> int:
    """0=기본(1/off/s1/l1), 1=발광(2/on/s2/l2), 2=기타."""
    stem = name[:-4] if name.endswith(".png") else name
    if stem.endswith(("_2", "_on", "-on", "_s2", "_l2")) or (
            stem.endswith("2") and not stem.endswith("_2")):
        return 1
    if stem.endswith(("_1", "_off", "-off", "_s1", "_l1")) or (
            stem.endswith("1") and not stem.endswith("_1")):
        return 0
    return 2


def family_key(name: str) -> str:
    stem = name[:-4] if name.endswith(".png") else name
    changed = True
    while changed:
        changed = False
        for suf in ("_off", "-off", "_on", "-on", "_s1", "_s2", "_l1", "_l2", "_1", "_2"):
            if stem.endswith(suf):
                stem = stem[: -len(suf)]
                changed = True
        if stem and stem[-1].isdigit():
            stem = stem[:-1]
            changed = True
        for suf in ("_btn", "_button"):
            if stem.endswith(suf):
                stem = stem[: -len(suf)]
                changed = True
    return stem or name


def jp_image_stats(jp_rgba):
    """JP 잉크 픽셀 채도/밝기 통계 (플랫·어두운 글자 판정용)."""
    arr = np.asarray(jp_rgba).astype(np.float32)
    ink = arr[:, :, 3] > 80
    if ink.sum() < 20:
        return {"ink_px": int(ink.sum()), "sat_mean": 0.0, "sat_colorful_frac": 0.0,
                "lum_mean": 0.0, "lum_p95": 0.0}
    rgb = arr[:, :, :3][ink]
    mx, mn = rgb.max(axis=1), rgb.min(axis=1)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1.0), 0.0)
    lum = 0.299 * rgb[:, 0] + 0.587 * rgb[:, 1] + 0.114 * rgb[:, 2]
    return {"ink_px": int(ink.sum()), "sat_mean": round(float(sat.mean()), 4),
            "sat_colorful_frac": round(float((sat > 0.25).mean()), 4),
            "lum_mean": round(float(lum.mean()), 2),
            "lum_p95": round(float(np.percentile(lum, 95)), 2)}


def is_flat_minibutton(name: str, jp_rgba, stats=None) -> bool:
    if not name.startswith("minibutton_label_"):
        return False
    if jp_rgba.height > 24:
        return False
    st = stats if stats is not None else jp_image_stats(jp_rgba)
    return st["sat_mean"] < 0.05 and st["sat_colorful_frac"] < 0.02 and st["ink_px"] >= 20


def pack_units(units, cols: int, rows: int, continuous: bool = False):
    """짝꿍 유닛을 쪼개지 않고 인접 배치.

    continuous=False(기본): 행 끝 걸침 시 빈 셀 패딩.
    continuous=True: 행 끝에서 다음 행 첫 셀로 이어 배치(빈 열 없음),
    시트 경계에서만 짝꿍이 잘리지 않게 다음 시트로 넘긴다.
    반환: 시트별 [(cell_pos0, filename), ...] 목록."""
    cap = cols * rows
    sheets, cur, idx = [], [], 0
    for unit in units:
        size = len(unit)
        assert continuous or size <= cols, f"유닛이 시트 폭보다 큼: {unit}"
        assert size <= cap, f"유닛이 시트 용량보다 큼: {unit}"
        if idx + size > cap:
            sheets.append(cur)
            cur, idx = [], 0
        elif not continuous and size == 2 and cols > 1 and (idx % cols) == cols - 1:
            idx += 1  # 행 끝 패딩 (짝꿍 분리 방지)
            if idx + size > cap:
                sheets.append(cur)
                cur, idx = [], 0
        for j, fn in enumerate(unit):
            cur.append((idx + j, fn))
        idx += size
    if cur:
        sheets.append(cur)
    return sheets


def _row_jp_size(row):
    jp_rel = row.get("jp_path") or ""
    jp_path = (AUDIT_DIR / jp_rel).resolve() if jp_rel else None
    if jp_path is not None and jp_path.is_file():
        with Image.open(jp_path) as im:
            return im.size, jp_path
    w, h = row.get("jp_w"), row.get("jp_h_canvas")
    return ((int(w), int(h)) if w and h else (0, 0)), jp_path


def build_phase1_specs(audit_by_name, protected, grid_mode="default"):
    """Phase 1: B/C/D S·A 전량 + 짝꿍 동반, 모양(정사각/와이드) 버킷 시트 편성."""
    four_k = grid_mode == "4k"
    canvas = 4096 if four_k else 2048
    sq_cols, sq_rows = (4, 4) if four_k else (3, 3)
    wd_cols, wd_rows = (3, 5) if four_k else (2, 5)
    primaries = [r for r in audit_by_name.values()
                 if str(r.get("category") or "") in (
                     "B_baked_button", "C_tab_button", "D_icon_menu_banner_btn")
                 and is_sa_grade(r.get("grade")) and str(r.get("ko_text") or "").strip()
                 and not is_excluded_row(r, protected)]
    primary_names = {r["name"] for r in primaries}
    assert len(primary_names) == len(primaries), "Phase 1 원본 대상 중복"

    def partner_ok(prow):
        return bool(prow and str(prow.get("ko_text") or "").strip()
                    and not is_excluded_row(prow, protected)
                    and str(prow.get("grade") or "") != "UNCHANGED"
                    and (prow.get("jp_path") and (AUDIT_DIR / prow["jp_path"]).is_file()))

    emitted, units = set(), []
    for r in primaries:  # 감사 JSON 순서 유지
        fn = r["name"]
        if fn in emitted:
            continue
        partners = [c for c in partner_candidates(fn)
                    if c not in primary_names and c not in emitted
                    and partner_ok(audit_by_name.get(c))][:1]
        unit = sorted([fn] + partners, key=lambda n: (state_rank(n), n))
        emitted.update(unit)
        units.append((unit, fn))
    partner_total = len(emitted) - len(primary_names)
    assert not (protected & emitted), f"Phase 1 protected 침범: {sorted(protected & emitted)}"

    square_units, wide_units = [], []
    for unit, primary_fn in units:
        (w, h), _p = _row_jp_size(audit_by_name[primary_fn])
        ratio = (w / h) if h else 0.0
        fam = family_key(primary_fn)
        if ratio < 1.5:
            square_units.append(unit)
        else:
            wide_units.append(unit)

    def sq_key(unit):
        # 짝꿍 유닛 먼저(패밀리순), 단독 셀은 기본 상태 → 발광 상태 순
        is_pair = 0 if len(unit) > 1 else 1
        return (is_pair, state_rank(unit[0]), family_key(unit[0]), unit[0])

    def wd_key(unit):
        return (family_key(unit[0]), state_rank(unit[0]), unit[0])

    square_units.sort(key=sq_key)
    wide_units.sort(key=wd_key)
    specs = []
    for i, placed in enumerate(pack_units(square_units, sq_cols, sq_rows, continuous=True), 1):
        specs.append({"sheet_id": f"p1_sq_{i:02d}", "cols": sq_cols, "rows": sq_rows,
                      "scale": 5.0, "kind": "mixed", "cell_positions": placed,
                      "canvas_size": canvas, "bg_rgb": list(BG_RGB),
                      "bucket": "square", "partner_count": sum(
                          1 for _pos, n in placed if n not in primary_names),
                      "partner_names": [n for _pos, n in placed if n not in primary_names]})
    for i, placed in enumerate(pack_units(wide_units, wd_cols, wd_rows), 1):
        specs.append({"sheet_id": f"p1_wide_{i:02d}", "cols": wd_cols, "rows": wd_rows,
                      "scale": 3.5, "kind": "plate", "cell_positions": placed,
                      "canvas_size": canvas, "bg_rgb": list(BG_RGB),
                      "bucket": "wide", "partner_count": sum(
                          1 for _pos, n in placed if n not in primary_names),
                      "partner_names": [n for _pos, n in placed if n not in primary_names]})
    extra = {"primary_count": len(primary_names), "partner_count": partner_total,
             "total_count": len(emitted)}
    return specs, extra


def build_phase2_specs(audit_by_name, protected, grid_mode="default"):
    """Phase 2: A_label_overlay S·A 전량. 플랫 minibutton 분리, 효과 라벨은 NB3 시트 편성."""
    four_k = grid_mode == "4k"
    canvas = 4096 if four_k else 2048
    primaries = [r for r in audit_by_name.values()
                 if str(r.get("category") or "") == "A_label_overlay"
                 and is_sa_grade(r.get("grade")) and str(r.get("ko_text") or "").strip()
                 and not is_excluded_row(r, protected)]
    primary_names = {r["name"] for r in primaries}

    # 플랫 후보 (S·A 원본 중 분리 대상 + 전체 minibutton 중 PIL 후보 전량 병기)
    flat_entries, flat_primary_names = [], set()
    seen_flat = set()
    for r in audit_by_name.values():
        name = r.get("name") or ""
        if not name.startswith("minibutton_label_"):
            continue
        if not str(r.get("ko_text") or "").strip() or is_excluded_row(r, protected):
            continue
        (w, h), jp_path = _row_jp_size(r)
        if jp_path is None or not jp_path.is_file():
            continue
        with Image.open(jp_path) as im:
            jp = im.convert("RGBA")
        stats = jp_image_stats(jp)
        if is_flat_minibutton(name, jp, stats):
            in_primary = name in primary_names
            if in_primary:
                flat_primary_names.add(name)
            if name not in seen_flat:
                seen_flat.add(name)
                flat_entries.append({
                    "name": name, "ko_text": r.get("ko_text") or "",
                    "jp_text": r.get("jp_text") or "", "grade": r.get("grade") or "",
                    "category": r.get("category") or "", "orig_w": jp.width,
                    "orig_h": jp.height, "in_phase2_primary": in_primary,
                    "jp_path": jp_path.relative_to(ROOT).as_posix(), **stats})

    sheet_rows = []
    for r in primaries:
        if r["name"] in flat_primary_names:
            continue
        (w, h), jp_path = _row_jp_size(r)
        assert jp_path is not None and jp_path.is_file(), f"Phase 2 JP 원본 없음: {r['name']}"
        with Image.open(jp_path) as im:
            stats = jp_image_stats(im.convert("RGBA"))
        is_dark = stats["lum_mean"] < 70 and stats["lum_p95"] < 130
        bucket = "dark" if is_dark else ("big" if w >= 200 else "normal")
        sheet_rows.append((r, bucket))

    keep_names = {r["name"] for r, _b in sheet_rows}
    emitted, units_by_bucket = set(), {"normal": [], "big": [], "dark": []}
    bucket_of = {r["name"]: b for r, b in sheet_rows}
    for r, bucket in sheet_rows:
        fn = r["name"]
        if fn in emitted:
            continue
        partners = [c for c in partner_candidates(fn)
                    if c in keep_names and c not in emitted
                    and bucket_of.get(c) == bucket][:1]
        unit = sorted([fn] + partners, key=lambda n: (state_rank(n), n))
        emitted.update(unit)
        units_by_bucket[bucket].append(unit)
    for bucket in units_by_bucket:
        units_by_bucket[bucket].sort(key=lambda u: (family_key(u[0]), state_rank(u[0]), u[0]))

    layout = {"normal": (2, 8, 6.0, list(BG_RGB), "normal"),
              "big": (2, 6, 3.5, list(BG_RGB), "big_w200"),
              "dark": (2, 6, 3.5, list(LIGHT_BG_RGB), "dark_text_light_bg")}
    prefix = {"normal": "p2", "big": "p2_big", "dark": "p2_dark"}
    specs = []
    for bucket in ("normal", "big", "dark"):
        cols, rows, scale, bg, bucket_name = layout[bucket]
        for i, placed in enumerate(pack_units(units_by_bucket[bucket], cols, rows), 1):
            specs.append({"sheet_id": f"{prefix[bucket]}_{i:02d}", "cols": cols, "rows": rows,
                          "scale": scale, "kind": "label_overlay", "cell_positions": placed,
                          "canvas_size": canvas, "bg_rgb": bg, "bucket": bucket_name,
                          "partner_count": 0})
    extra = {"primary_count": len(primary_names),
             "flat_primary_excluded": len(flat_primary_names),
             "flat_candidates": flat_entries,
             "total_count": sum(len(p) for s in specs for _pos, p in [x[1] for x in s["cell_positions"]]) if False else len(keep_names)}
    return specs, extra


def build_phase_specs(phase: int, audit_by_name, protected, grid_mode="default"):
    if phase == 1:
        return build_phase1_specs(audit_by_name, protected, grid_mode)
    if phase == 2:
        return build_phase2_specs(audit_by_name, protected, grid_mode)
    raise AssertionError(f"phase {phase} 동적 편성 없음")


def prepare_phase(phase: int, grid_mode: str = "default", specs_override=None,
                  out_dir_override=None, manifest_extra=None,
                  guide_height_scale: float = 1.0) -> Path:
    try:
        guide_height_scale = float(guide_height_scale)
    except (TypeError, ValueError):
        guide_height_scale = 1.0
    if not (guide_height_scale > 0):
        guide_height_scale = 1.0
    protected = load_protected_names()
    extra_info = {}
    if specs_override is not None:
        specs = specs_override
    elif phase == 0:
        specs = PHASE_SHEETS.get(phase)
        assert specs, f"phase {phase} 스펙 없음"
    else:
        specs, extra_info = build_phase_specs(phase, load_audit(), protected, grid_mode)
    audit_mod = load_audit_module()
    audit_by_name = load_audit()
    out_dir = Path(out_dir_override) if out_dir_override else OUT_BASE / f"phase{phase}"
    out_dir.mkdir(parents=True, exist_ok=True)
    num_font = font_at([MALGUNBD, MALGUN], 40)
    if phase == 0 and specs_override is None:
        assert len({f for s in specs for f in s["files"]}) == 19
    # phase 1/2 전수 자가 검증 (이름 중복/protected/대상 커버리지)
    _all_names = []
    for _s in specs:
        _all_names.extend(n for _pos, n in _s.get("cell_positions") or enumerate(_s["files"]))
    assert len(_all_names) == len(set(_all_names)), f"중복 파일명 {len(_all_names) - len(set(_all_names))}건"
    assert not (protected & set(_all_names)), f"protected 침범: {sorted(protected & set(_all_names))}"
    if phase == 2 and specs_override is None:
        flat_path = out_dir / "flat_pil_candidates.json"
        flat_path.write_text(json.dumps(extra_info.get("flat_candidates", []),
                                        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[prepare] flat PIL 후보 {len(extra_info.get('flat_candidates', []))}건 -> {flat_path} "
              f"(Phase 2 원본 중 분리 {extra_info.get('flat_primary_excluded', 0)}건)")
    sheet_summaries = []

    for spec in specs:
        sheet_id, cols, rows = spec["sheet_id"], spec["cols"], spec["rows"]
        canvas_size = int(spec.get("canvas_size") or CANVAS)
        bg_rgb = tuple(spec.get("bg_rgb") or BG_RGB)
        bg_hex = "#%02X%02X%02X" % bg_rgb
        is_light_bg = sum(bg_rgb) / 3 >= 120
        positions = spec.get("cell_positions") or [(i, f) for i, f in enumerate(spec["files"])]
        files = [fn for _pos, fn in positions]
        notes = []
        if sheet_id == "p0_d_icon":
            files, notes = d_replacements(files, audit_by_name, set(files))
            positions = [(i, f) for i, f in enumerate(files)]
        xb = cell_bounds(canvas_size, cols)
        yb = cell_bounds(canvas_size, rows)

        # 셀 메타 + 원본 이미지 로드
        cells, jp_images = [], {}
        for idx, fn in positions:
            row = audit_by_name.get(fn)
            assert row, f"감사 데이터 없음: {fn}"
            if str(row.get("ko_text") or "").strip():
                pass
            else:
                assert phase in (0,), f"ko_text 빈 셀 포함 불가: {fn}"
            jp_path = (AUDIT_DIR / row["jp_path"]).resolve()
            assert jp_path.is_file(), f"JP 원본 없음: {jp_path}"
            jp = Image.open(jp_path).convert("RGBA")
            jp_images[fn] = jp
            ko_rel = row.get("ko_path") or ""
            ko_abs = (AUDIT_DIR / ko_rel).resolve() if ko_rel else None
            ko_im = Image.open(ko_abs).convert("RGBA") if ko_abs and ko_abs.is_file() else None
            cell_kind = kind_of(row.get("category") or "", spec["kind"])
            jp_bbox, bbox_src, guide_cx, jp_line_h_v, jp_lines_v = resolve_jp_bbox(
                row, jp, ko_im, audit_mod, jp_path=jp_path, filename=fn, kind=cell_kind,
                audit_by_name=audit_by_name)
            if guide_cx is None:
                guide_cx = (jp_bbox[0] + jp_bbox[2]) / 2.0
            assert valid_bbox(jp_bbox, jp.width, jp.height), \
                f"유효하지 않은 jp_bbox: {fn} {jp_bbox} (원본 {jp.width}x{jp.height})"
            _jp_h = int(jp_bbox[3] - jp_bbox[1] + 1)
            assert _jp_h >= 6, f"jp_h < 6: {fn} jp_h={_jp_h} bbox={jp_bbox}"
            r, c = idx // cols, idx % cols
            cell_box = [xb[c], yb[r], xb[c + 1] - xb[c], yb[r + 1] - yb[r]]
            cell_w, cell_h = cell_box[2], cell_box[3]
            scale = float(spec["scale"])
            # 셀에 들어가도록 필요 시 축소 (폭 우선 마진 16px)
            fit = min((cell_w - 32) / jp.width, (cell_h - 32) / jp.height)
            if scale > fit:
                scale = fit
            nw = max(1, int(round(jp.width * scale)))
            nh = max(1, int(round(jp.height * scale)))
            paste_box = [cell_box[0] + (cell_w - nw) // 2, cell_box[1] + (cell_h - nh) // 2, nw, nh]
            cells.append({
                "index": idx + 1, "filename": fn, "row": r + 1, "col": c + 1,
                "category": row.get("category") or "",
                "kind": cell_kind,
                "single_line": bool(
                    (jp_lines_v == 1)
                    or (jp_lines_v is None and (
                        cell_kind == "icon_caption"
                        or (str(row.get("category") or "").startswith(("B_", "C_", "D_"))
                            and "\n" not in str(row.get("ko_text") or "")
                            and row.get("line_count_jp") == 1)))),
                "jp_line_h": (round(float(jp_line_h_v), 3) if jp_line_h_v else None),
                "jp_lines": (int(jp_lines_v) if jp_lines_v else None),
                "guide_center_x_orig": round(float(guide_cx), 3),
                "jp_path": jp_path.relative_to(ROOT).as_posix(),
                "current_ko_path": ko_abs.relative_to(ROOT).as_posix() if ko_abs else "",
                "orig_w": jp.width, "orig_h": jp.height,
                "scale": round(nw / jp.width, 6),
                "cell_box": cell_box, "paste_box": paste_box,
                "fiducial_pts": [],
                "jp_bbox_orig": jp_bbox, "jp_bbox_source": bbox_src,
                "jp_text_h": int(jp_bbox[3] - jp_bbox[1] + 1),
                "jp_text": row.get("jp_text") or "", "ko_text": row.get("ko_text") or "",
                "grade": row.get("grade") or "", "family": family_key(fn),
                "state_rank": state_rank(fn),
                "bg_rgb": list(bg_rgb),
                "is_partner": bool(spec.get("partner_names") and fn in spec["partner_names"]),
            })

        if sheet_id == "p0_d_icon":
            for cell in cells:
                jh = cell["jp_bbox_orig"][3] - cell["jp_bbox_orig"][1] + 1
                print(f"  [D_icon검증] {cell['index']}번 {cell['filename']}: "
                      f"jp_bbox_orig={cell['jp_bbox_orig']} jp_h={jh} source={cell['jp_bbox_source']}")

        def base_canvas():
            im = Image.new("RGBA", (canvas_size, canvas_size), bg_rgb + (255,))
            d = ImageDraw.Draw(im)
            for x in xb[1:-1]:
                d.line([(x, 0), (x, canvas_size)], fill=GRID_RGB + (255,), width=2)
            for y in yb[1:-1]:
                d.line([(0, y), (canvas_size, y)], fill=GRID_RGB + (255,), width=2)
            d.rectangle([0, 0, canvas_size - 1, canvas_size - 1], outline=GRID_RGB + (255,), width=2)
            return im, d

        # --- 방식 A: 눈금 가이드 ---
        canvas_a, draw_a = base_canvas()
        for cell in cells:
            jp = jp_images[cell["filename"]]
            cell["fiducial_pts"] = draw_fiducials(draw_a, cell["cell_box"])
            px, py, nw, nh = cell["paste_box"]
            scaled = jp.resize((nw, nh), Image.Resampling.LANCZOS)
            canvas_a.paste(scaled, (px, py), scaled)
            draw_height_ticks(draw_a, cell["paste_box"], cell["cell_box"],
                              cell["jp_bbox_orig"], cell["scale"])
            cx, cy = cell["cell_box"][0], cell["cell_box"][1]
            draw_a.text((cx + 12, cy + 10), str(cell["index"]), font=num_font, fill=(255, 255, 255, 255))
        path_a = out_dir / f"{sheet_id}_modeA_ticks.png"
        canvas_a.convert("RGB").save(path_a)

        # --- 방식 B: JP 페어 + 크기 잠금 가이드 ---
        canvas_b, draw_b = base_canvas()
        canvas_g, draw_g = base_canvas()
        for cell in cells:
            jp = jp_images[cell["filename"]]
            draw_fiducials(draw_b, cell["cell_box"])
            draw_fiducials(draw_g, cell["cell_box"])
            px, py, nw, nh = cell["paste_box"]
            scaled = jp.resize((nw, nh), Image.Resampling.LANCZOS)
            canvas_b.paste(scaled, (px, py), scaled)
            g_jp = darken_and_cover(jp, cell["jp_bbox_orig"], cell["scale"])
            g_scaled = g_jp.resize((nw, nh), Image.Resampling.LANCZOS)
            canvas_g.paste(g_scaled, (px, py), g_scaled)
            _gfill = (24, 26, 32, 255) if is_light_bg else (255, 255, 255, 255)
            _gstk = (255, 255, 255, 255) if is_light_bg else (0, 0, 0, 255)
            cell["guide_height_scale"] = guide_height_scale
            cell["guide_render_h_px"], cell["guide_lines"] = draw_guide_text(
                canvas_g, draw_g, cell["paste_box"], cell["jp_bbox_orig"], cell["scale"], cell["ko_text"],
                single_line=bool(cell.get("single_line")),
                guide_center_x_orig=cell.get("guide_center_x_orig"),
                guide_fill=_gfill, guide_stroke=_gstk,
                jp_line_h_orig=cell.get("jp_line_h"), jp_lines=cell.get("jp_lines"),
                force_single_line=(cell.get("kind") == "icon_caption"),
                guide_height_scale=guide_height_scale)
            assert cell.get("guide_render_h_px") and cell["guide_render_h_px"] > 0, \
                f"modeB guide 렌더 실패: {cell['filename']}"
            cx, cy = cell["cell_box"][0], cell["cell_box"][1]
            draw_b.text((cx + 12, cy + 10), str(cell["index"]), font=num_font, fill=(255, 255, 255, 255))
            draw_g.text((cx + 12, cy + 10), str(cell["index"]), font=num_font, fill=(255, 255, 255, 255))
        path_b = out_dir / f"{sheet_id}_modeB_jp.png"
        path_g = out_dir / f"{sheet_id}_modeB_guide.png"
        canvas_b.convert("RGB").save(path_b)
        canvas_g.convert("RGB").save(path_g)

        # --- 프롬프트 ---
        spec_lines = []
        for cell in cells:
            on_sheet_h = int(round((cell["jp_bbox_orig"][3] - cell["jp_bbox_orig"][1] + 1) * cell["scale"]))
            if guide_height_scale != 1.0:
                lock_desc = (f"JP 원본 글자 높이의 {int(round(guide_height_scale * 100))}%인 "
                             f"시트 기준 {int(round(on_sheet_h * guide_height_scale))}px, 키우지 말 것")
            else:
                lock_desc = f"시트 기준 {on_sheet_h}px (JP 원본 글자 높이와 동일, 키우지 말 것)"
            spec_lines.append(
                f"- 번호 {cell['index']}번 셀 Row {cell['row']} Col {cell['col']} "
                f"(`{cell['filename']}`, 원본 {cell['orig_w']}x{cell['orig_h']}): "
                f"`{cell['jp_text']}` → `{cell['ko_text']}` | "
                f"글자 높이 잠금: {lock_desc} | "
                f"유지: {'상단 아이콘 그림 100% 보존, 하단 캡션만 교체' if cell['kind'] == 'icon_caption' else ('투명 라벨의 그라데이션·글로우·외곽선 효과 100% 보존, 배경은 투명으로 처리' if cell['kind'] == 'label_overlay' else '버튼 플레이트·테두리·광택 100% 보존')}")
        joined = "\n".join(spec_lines)
        prompt_a = (
            f"이 이미지는 {cols}x{rows} 격자 스프라이트 시트다. 각 셀 중앙의 JP 버튼에서 일본어 글자만 "
            f"아래 지정 한글로 교체하고, 버튼의 위치·크기·배경({bg_hex})·격자·번호·마젠타 코너 틱·시안 높이 눈금은 절대 움직이지 마라.\n"
            f"시안 눈금은 JP 원본 글자의 정확한 상단/하단 Y를 가리킨다: 한글 글자 높이는 반드시 이 범위 안에 딱 맞게 "
            f"(±5% 이내) 렌더링하고 더 크게 키우지 마라. 긴 한글은 폭·자간만 줄이고 높이는 유지하라.\n\n"
            f"셀별 지정:\n{joined}\n")
        prompt_b = (
            f"Image 1 = {path_b.name} (JP 원본 시트), Image 2 = {path_g.name} (크기 잠금 한글 가이드 시트).\n"
            f"{MODE_B_MANDATE}\n"
            f"격자·마젠타 코너 틱·버튼 위치/크기는 두 이미지 모두 동일하므로 움직이지 마라. "
            f"Image 2의 흰색 한글은 가이드일 뿐 최종 결과에 그대로 복사하지 말고, Image 1의 JP 글자 자리 위에 "
            f"Image 1 스타일로 새로 그려라.\n\n셀별 지정:\n{joined}\n")
        (out_dir / f"{sheet_id}_modeA_prompt.txt").write_text(prompt_a, encoding="utf-8")
        (out_dir / f"{sheet_id}_modeB_prompt.txt").write_text(prompt_b, encoding="utf-8")

        meta = {"sheet_id": sheet_id, "phase": phase,
                "guide_height_scale": guide_height_scale,
                "grid": {"cols": cols, "rows": rows},
                "canvas_size": [canvas_size, canvas_size],
                "bg_rgb": list(bg_rgb), "bg_hex": bg_hex,
                "bucket": spec.get("bucket") or "",
                "kind": spec["kind"], "scale_target": spec["scale"],
                "replacements": notes, "cells": cells}
        (out_dir / f"{sheet_id}_meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _fams = []
        for _c in cells:
            if _c["family"] not in _fams:
                _fams.append(_c["family"])
        sheet_summaries.append({
            "sheet_id": sheet_id, "cols": cols, "rows": rows,
            "canvas_size": canvas_size, "bg_rgb": list(bg_rgb), "bg_hex": bg_hex,
            "bucket": spec.get("bucket") or "", "kind": spec["kind"],
            "cell_count": len(cells), "families": _fams,
            "files": [c["filename"] for c in cells],
            "partner_count": int(spec.get("partner_count") or 0),
            "status": "prepared",
            "modeA_ticks": path_a.name, "modeB_jp": path_b.name,
            "modeB_guide": path_g.name,
            "modeA_prompt": f"{sheet_id}_modeA_prompt.txt",
            "modeB_prompt": f"{sheet_id}_modeB_prompt.txt",
            "meta": f"{sheet_id}_meta.json"})
        print(f"[prepare] {sheet_id}: {path_a.name}, {path_b.name}, {path_g.name}, meta+prompt x2 -> {out_dir}")
        for n in notes:
            print(f"  [대체] {n}")
    # 배치 대장 (phase 0는 기존 파일 보존을 위해 대장 미생성)
    if phase in (1, 2) or manifest_extra:
        manifest = {"phase": phase, "grid_mode": grid_mode,
                    "generated_at": datetime.now().isoformat(timespec="seconds"),
                    "sheet_count": len(sheet_summaries),
                    "total_cells": sum(s["cell_count"] for s in sheet_summaries),
                    "total_partner_cells": sum(s["partner_count"] for s in sheet_summaries),
                    "primary_count": extra_info.get("primary_count"),
                    "partner_count": extra_info.get("partner_count"),
                    "flat_primary_excluded": extra_info.get("flat_primary_excluded"),
                    "flat_pil_candidates_count": (len(extra_info.get("flat_candidates", []))
                                                   if "flat_candidates" in extra_info else None),
                    "sheets": sheet_summaries}
        if manifest_extra:
            manifest.update(manifest_extra)
        (out_dir / "batches_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[prepare] 배치 대장 -> {out_dir / 'batches_manifest.json'} "
              f"({manifest['sheet_count']}시트, {manifest['total_cells']}셀)")
    return out_dir


def detect_offset(arr, cell, jp_rgba):
    """피두셜(마젠타) 검출 우선, 없으면 버튼 에지 SSD 탐색(±10px)으로 오프셋 추정."""
    px, py, nw, nh = cell["paste_box"]
    cx, cy, cw, ch = cell["cell_box"]
    # 1) 피두셜: 각 코너 ±14px 창에서 마젠타 픽셀 중앙값
    fid = cell.get("fiducial_pts") or []
    offs = []
    H, W = arr.shape[:2]
    for fx, fy in fid:
        x0, x1 = max(0, fx - 14), min(W, fx + 15)
        y0, y1 = max(0, fy - 14), min(H, fy + 15)
        win = arr[y0:y1, x0:x1].astype(np.int16)
        mask = (win[:, :, 0] > 200) & (win[:, :, 1] < 90) & (win[:, :, 2] > 200)
        if mask.sum() >= 8:
            ys, xs = np.nonzero(mask)
            # 코너 틱의 꼭짓점은 마젠타 극단점: 방향별 끝점 근사 (중앙값 오프셋에 충분)
            offs.append((int(np.median(xs)) + x0 - fx, int(np.median(ys)) + y0 - fy))
    fid_off = None
    if len(offs) >= 2:
        fid_off = (int(round(float(np.median([o[0] for o in offs])))),
                   int(round(float(np.median([o[1] for o in offs])))))

    # 2) 템플릿 SSD: JP 확대본을 배경색에 합성한 참조와 비교 (글자 영역 제외)
    scaled = jp_rgba.resize((nw, nh), Image.Resampling.LANCZOS)
    _bg = tuple(cell.get("bg_rgb") or BG_RGB)
    ref = Image.new("RGBA", (nw, nh), _bg + (255,))
    ref.paste(scaled, (0, 0), scaled)
    ref_arr = np.asarray(ref.convert("RGB")).astype(np.float32)
    mask = np.asarray(scaled)[:, :, 3] > 128
    bb = cell["jp_bbox_orig"]
    tx0 = max(0, int(bb[0] * cell["scale"]) - 8); ty0 = max(0, int(bb[1] * cell["scale"]) - 8)
    tx1 = min(nw, int(bb[2] * cell["scale"]) + 9); ty1 = min(nh, int(bb[3] * cell["scale"]) + 9)
    mask[ty0:ty1, tx0:tx1] = False
    if mask.sum() < 200:  # 마스크 붕괴 시 글자 제외 없이 재시도
        mask = np.asarray(scaled)[:, :, 3] > 128
    best = (None, float("inf"))
    for dy in range(-10, 11):
        for dx in range(-10, 11):
            x0, y0 = px + dx, py + dy
            if x0 < cx or y0 < cy or x0 + nw > cx + cw or y0 + nh > cy + ch:
                continue
            crop = arr[y0:y0 + nh, x0:x0 + nw].astype(np.float32)
            if crop.shape[:2] != (nh, nw):
                continue
            diff = (crop - ref_arr)[mask]
            ssd = float(np.mean(diff * diff)) if diff.size else float("inf")
            if ssd < best[1]:
                best = ((dx, dy), ssd)
    tpl_off, tpl_ssd = best
    # 템플릿 SSD가 양호하면 우선 채택 (피두셜 중앙값은 L자 두께 편향으로 ±1px 오차 가능).
    # NB3가 버튼을 크게 재생성해 SSD가 나쁠 때만 피두셜로 폴백한다.
    if tpl_off is not None and tpl_ssd <= 900.0:
        return tpl_off, "template_ssd", tpl_ssd
    if fid_off is not None:
        return fid_off, "fiducial", tpl_ssd
    if tpl_off is not None:
        return tpl_off, "template_ssd", tpl_ssd
    return (0, 0), "none", tpl_ssd


def _flood_bg_alpha(rgb_arr, bg_med):
    """run_priority1 effect 방식: 배경색 후보를 테두리에서 flood-fill해 외부 배경을
    확정하고, 경계 반투명 픽셀은 거리 보간 알파 + 전경색 언믹싱으로 복원한다."""
    sub = rgb_arr.astype(np.float32)
    h, w = sub.shape[:2]
    diff = np.linalg.norm(sub - np.asarray(bg_med, dtype=np.float32)[None, None, :], axis=2)
    lum = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]
    cand = (diff < 22.0)
    ext = np.zeros((h, w), dtype=bool)
    try:
        import cv2
        ff = cand.astype(np.uint8).copy()
        mask_ff = np.zeros((h + 2, w + 2), dtype=np.uint8)
        for sx in range(w):
            if ff[0, sx] == 1:
                cv2.floodFill(ff, mask_ff, (sx, 0), 2)
            if ff[h - 1, sx] == 1:
                cv2.floodFill(ff, mask_ff, (sx, h - 1), 2)
        for sy in range(h):
            if ff[sy, 0] == 1:
                cv2.floodFill(ff, mask_ff, (0, sy), 2)
            if ff[sy, w - 1] == 1:
                cv2.floodFill(ff, mask_ff, (w - 1, sy), 2)
        ext = (ff == 2) & (lum > 20.0)
    except Exception:
        # cv2 없을 때 폴백: 배경 후보만 통과하는 너비 우선 탐색
        from collections import deque
        q = deque()
        for sx in range(w):
            for sy in (0, h - 1):
                if cand[sy, sx] and not ext[sy, sx]:
                    ext[sy, sx] = True
                    q.append((sy, sx))
        for sy in range(h):
            for sx in (0, w - 1):
                if cand[sy, sx] and not ext[sy, sx]:
                    ext[sy, sx] = True
                    q.append((sy, sx))
        while q:
            y, x = q.popleft()
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and cand[ny, nx] and not ext[ny, nx]:
                    ext[ny, nx] = True
                    q.append((ny, nx))
        ext = ext & (lum > 20.0)
    alpha = np.where(ext, 0.0, 255.0).astype(np.float32)
    # 경계 반투명: 외부 배경 dilate ~ 5는(간이) diff 40 미만 구간
    near = np.zeros_like(ext)
    near[1:, :] |= ext[:-1, :]; near[:-1, :] |= ext[1:, :]
    near[:, 1:] |= ext[:, :-1]; near[:, :-1] |= ext[:, 1:]
    near2 = np.zeros_like(ext)
    near2[1:, :] |= near[:-1, :]; near2[:-1, :] |= near[1:, :]
    near2[:, 1:] |= near[:, :-1]; near2[:, :-1] |= near[:, 1:]
    edge = near | near2
    semi = edge & ~ext & (diff < 40.0) & (lum > 20.0)
    alpha[semi] = np.clip((diff[semi] - 16.0) / 24.0 * 255.0, 0.0, 255.0)
    holes = (diff < 12.0) & ~ext & (np.abs(sub[:, :, 0] - bg_med[0]) < 10) \
        & (np.abs(sub[:, :, 2] - bg_med[2]) < 10)
    alpha[holes] = 0.0
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(sub, 0, 255).astype(np.uint8)
    a_norm = alpha / 255.0
    nz = (alpha > 8) & (alpha < 245)
    for ch_i in range(3):
        fg = np.where(nz, (sub[:, :, ch_i] - (1.0 - a_norm) * float(bg_med[ch_i]))
                      / np.maximum(a_norm, 0.08), sub[:, :, ch_i])
        rgba[:, :, ch_i] = np.clip(np.round(fg), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
    return rgba


def _clean_label_artifacts(fg_im: Image.Image) -> Image.Image:
    """A_label_overlay 전경에서 고립 잡티·외곽 소형 잡티를 제거한다.

    메인 텍스트 클러스터와 가로 거리 <= 12px 인 자모 점/기호는 절대 보존하고,
    (1) 가로 거리 > 14px 이고 면적 < 전체의 4% 인 고립 잡티/회색 조각,
    (2) 셀 가장자리 4px 이내에 닿아 있고 면적 < 전체의 4% 인 외곽 소형 잡티
    만 알파 0으로 제거한다.
    """
    arr = np.asarray(fg_im).copy()
    h, w = arr.shape[:2]
    mask = arr[:, :, 3] > 20
    total_area = int(mask.sum())
    if total_area < 20:
        return fg_im
    try:
        import cv2
        n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
        comps = []
        for lbl in range(1, n_labels):
            area = int(stats[lbl, cv2.CC_STAT_AREA])
            x0 = int(stats[lbl, cv2.CC_STAT_LEFT])
            y0 = int(stats[lbl, cv2.CC_STAT_TOP])
            cw_ = int(stats[lbl, cv2.CC_STAT_WIDTH])
            ch_ = int(stats[lbl, cv2.CC_STAT_HEIGHT])
            comps.append((lbl, area, [x0, y0, x0 + cw_ - 1, y0 + ch_ - 1]))
    except Exception:
        labels = np.zeros((h, w), dtype=np.int32)
        comps = []
        lbl = 0
        for y in range(h):
            for x in range(w):
                if not mask[y, x] or labels[y, x]:
                    continue
                lbl += 1
                stack = [(y, x)]
                labels[y, x] = lbl
                minx = maxx = x
                miny = maxy = y
                area = 0
                while stack:
                    cy, cx = stack.pop()
                    area += 1
                    if cx < minx: minx = cx
                    if cx > maxx: maxx = cx
                    if cy < miny: miny = cy
                    if cy > maxy: maxy = cy
                    for dy_ in (-1, 0, 1):
                        for dx_ in (-1, 0, 1):
                            ny, nx = cy + dy_, cx + dx_
                            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not labels[ny, nx]:
                                labels[ny, nx] = lbl
                                stack.append((ny, nx))
                comps.append((lbl, area, [minx, miny, maxx, maxy]))
    if len(comps) <= 1:
        return fg_im
    comps.sort(key=lambda c: -c[1])
    min_main_area = max(1, total_area * 0.04)
    main_set = [c for c in comps if c[1] >= min_main_area]
    if not main_set:
        main_set = [comps[0]]
    # 메인 텍스트 덩어리 X 범위 확장 (가로 거리 <= 12px 연쇄 연결)
    mx0 = min(c[2][0] for c in main_set)
    mx1 = max(c[2][2] for c in main_set)
    changed = True
    while changed:
        changed = False
        for c in comps:
            if c in main_set:
                continue
            x0, _y0, x1, _y1 = c[2]
            hdist = max(0, max(x0, mx0) - min(x1, mx1))
            if hdist <= 12:
                main_set.append(c)
                mx0 = min(mx0, x0)
                mx1 = max(mx1, x1)
                changed = True
    remove_lbls = []
    for lbl, area, (x0, y0, x1, y1) in comps:
        hdist = max(0, max(x0, mx0) - min(x1, mx1))
        if hdist <= 12:
            continue  # 메인 텍스트와 가로 거리 12px 이내 자모 점/기호 절대 보존
        is_small = area < min_main_area
        touches_edge = (x0 < 4 or y0 < 4 or x1 >= w - 4 or y1 >= h - 4)
        if is_small and (hdist > 14 or touches_edge):
            remove_lbls.append(lbl)
    if not remove_lbls:
        return fg_im
    drop_mask = np.isin(labels, remove_lbls)
    arr[drop_mask, 3] = 0
    return Image.fromarray(arr, "RGBA")


def extract_label_overlay(arr, cell, jp_rgba, dx, dy):
    """A_label_overlay: effect flood-fill 알파 복원 + JP 잉크 높이에 1:1 정규화.

    시트 셀(+여백) RGB에서 배경 flood-fill로 알파를 복원하고(effect 방식과 동일),
    전경 크롭을 JP 잉크 bbox 높이와 같게 스케일(폭은 JP 잉크 폭 이내)해
    JP 잉크 중심에 배치한 투명 라벨을 반환한다."""
    px, py, nw, nh = cell["paste_box"]
    px, py = px + dx, py + dy
    cx, cy, cw, ch = cell["cell_box"]
    bg_med = np.asarray(cell.get("bg_rgb") or BG_RGB, dtype=np.float32)
    mx = min(28, px - cx - 2) if px - cx > 6 else 0
    my = min(24, py - cy - 2) if py - cy > 6 else 0
    rx0, rx1 = max(cx + 3, px - mx), min(cx + cw - 3, px + nw + mx)
    ry0, ry1 = max(cy + 3, py - my), min(cy + ch - 3, py + nh + my)
    sub = arr[ry0:ry1, rx0:rx1]
    border = np.concatenate([
        sub[:10, :40].reshape(-1, 3), sub[:10, -40:].reshape(-1, 3),
        sub[-10:, :40].reshape(-1, 3), sub[-10:, -40:].reshape(-1, 3)])
    if border.size:
        bg_med = np.median(border, axis=0).astype(np.float32)
    rgba = _flood_bg_alpha(sub, bg_med)
    sheet_im = Image.fromarray(rgba, "RGBA").crop(
        (px - rx0, py - ry0, px - rx0 + nw, py - ry0 + nh))
    fg = sheet_im.resize((cell["orig_w"], cell["orig_h"]), Image.Resampling.LANCZOS)
    fg = _clean_label_artifacts(fg)
    jp_arr = np.asarray(jp_rgba)
    ys, xs = np.where(jp_arr[:, :, 3] > 16)
    if len(xs) < 10:
        return fg
    j_ix0, j_iy0 = int(xs.min()), int(ys.min())
    j_ix1, j_iy1 = int(xs.max()) + 1, int(ys.max()) + 1
    # 텍스트 띠(jp_bbox_orig)가 전체 잉크보다 작으면 띠에 맞춘다: 배너·아이콘
    # 그림까지 포함한 전체 잉크로 정규화하면 글자가 다시 과대해진다.
    _bb = cell.get("jp_bbox_orig")
    if _bb and valid_bbox(_bb, cell["orig_w"], cell["orig_h"]):
        _bw = int(_bb[2]) - int(_bb[0]) + 1
        _bh = int(_bb[3]) - int(_bb[1]) + 1
        if _bh < (j_iy1 - j_iy0):
            j_ix0, j_iy0 = int(_bb[0]), int(_bb[1])
            j_ix1, j_iy1 = int(_bb[2]) + 1, int(_bb[3]) + 1
    jw, jh = j_ix1 - j_ix0, j_iy1 - j_iy0
    fa = np.asarray(fg)
    fys, fxs = np.where(fa[:, :, 3] > 20)
    if len(fxs) < 10:
        return fg
    fg_crop = fg.crop((int(fxs.min()), int(fys.min()), int(fxs.max()) + 1, int(fys.max()) + 1))
    scale_y = jh / max(1, fg_crop.height)
    scale_x = min(scale_y, jw / max(1, fg_crop.width))
    fw = max(1, int(round(fg_crop.width * scale_x)))
    fh = max(1, int(round(fg_crop.height * scale_y)))
    fg_rz = fg_crop.resize((fw, fh), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (cell["orig_w"], cell["orig_h"]), (0, 0, 0, 0))
    out.paste(fg_rz, (j_ix0 + (jw - fw) // 2, j_iy0 + (jh - fh) // 2), fg_rz)
    return out


def _nb3_rgba_small(arr, cell, dx, dy):
    """NB3 raw 셀에서 시트 배경(_flood_bg_alpha)으로 알파를 복원한 원본 해상도 RGBA.

    배경색은 셀 메타의 실제 bg_rgb를 쓴다(없으면 BG_RGB) — NB3 출력의 흰 글로우나
    검은 외곽선을 배경으로 오인해 파먹지 않도록 외곽 중앙값 재추정은 하지 않는다."""
    px, py, nw, nh = cell["paste_box"]
    raw = arr[py + dy:py + dy + nh, px + dx:px + dx + nw]
    bg_med = np.asarray(cell.get("bg_rgb") or BG_RGB, dtype=np.float32)
    rgba = _flood_bg_alpha(raw, bg_med)
    return np.asarray(
        Image.fromarray(rgba, "RGBA").resize(
            (cell["orig_w"], cell["orig_h"]), Image.Resampling.LANCZOS))


def _composite_text_alpha(jp_arr, nb3_arr, cut):
    """cut 위는 JP RGBA 그대로, cut 아래는 NB3 RGBA 그대로 이어 붙인다.

    경계 3px는 premultiplied-alpha 크로스페이드라 아이콘 몸체가 cut 아래로
    조금 내려와도 끊기지 않고, 글자 영역의 알파는 JP 글자 실루엣이 아니라
    NB3 자체 알파(글자·외곽선·글로우)가 된다."""
    out = np.array(nb3_arr, copy=True)
    h = jp_arr.shape[0]
    cut = max(0, min(int(cut), h - 1))
    out[:cut] = jp_arr[:cut]
    jp_f = jp_arr.astype(np.float32)
    nb_f = nb3_arr.astype(np.float32)
    for i in range(3):
        y = cut + i
        if y >= h:
            break
        t = (i + 1) / 4.0
        ja = jp_f[y, :, 3] / 255.0
        na = nb_f[y, :, 3] / 255.0
        oa = ja * (1.0 - t) + na * t
        premul = (jp_f[y, :, :3] * ja[:, None] * (1.0 - t)
                  + nb_f[y, :, :3] * na[:, None] * t)
        rgb = premul / np.maximum(oa[:, None], 1e-6)
        out[y, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
        out[y, :, 3] = np.clip(np.round(oa * 255.0), 0, 255).astype(np.uint8)
    return out


def extract_cell(arr, cell, jp_rgba, dx, dy):
    if (cell.get("kind") or "") == "label_overlay":
        return extract_label_overlay(arr, cell, jp_rgba, dx, dy)
    px, py, nw, nh = cell["paste_box"]
    crop = Image.fromarray(arr[py + dy:py + dy + nh, px + dx:px + dx + nw], "RGB")
    small = crop.resize((cell["orig_w"], cell["orig_h"]), Image.Resampling.LANCZOS).convert("RGBA")
    jp_arr = np.asarray(jp_rgba)
    new_arr = np.asarray(small).copy()
    kind = cell.get("kind") or "plate"
    bb = cell.get("jp_bbox_orig")
    has_bb = bool(bb) and len(bb) == 4
    if kind == "icon_caption" and has_bb:
        cut = max(0, int(bb[1]) - 4)
        nb3_arr = _nb3_rgba_small(arr, cell, dx, dy)
        new_arr = _composite_text_alpha(jp_arr, nb3_arr, cut)
    elif kind == "plate" and has_bb:
        # plate는 JP 알파 복원이 기본이나, 텍스트 띠에 투명이 섞이면 JP 알파
        # 스텐실이 한글을 잘라낸다 — 그 경우에만 캡션 영역 알파를 NB3로 복원한다.
        band = jp_arr[int(bb[1]):int(bb[3]) + 1, int(bb[0]):int(bb[2]) + 1, 3]
        if band.size and float((band < 250).mean()) > 0.005:
            cut = max(0, int(bb[1]) - 4)
            nb3_arr = _nb3_rgba_small(arr, cell, dx, dy)
            new_arr = _composite_text_alpha(jp_arr, nb3_arr, cut)
        else:
            new_arr[:, :, 3] = jp_arr[:, :, 3]
    else:  # plate: JP 알파 100% 복원
        new_arr[:, :, 3] = jp_arr[:, :, 3]
    return Image.fromarray(new_arr, "RGBA")


def roi_text_h(audit_mod, im_rgba, jp_bbox):
    """jp_bbox 확장 ROI에서 _sym_text_core로 텍스트 높이만 측정 (measure_type3 폴백)."""
    arr = np.asarray(im_rgba).astype(np.int16)
    x0, y0, x1, y1 = (int(v) for v in jp_bbox)
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    xa = max(0, x0 - int(bw * 0.4)); xb = min(arr.shape[1] - 1, x1 + int(bw * 0.4))
    ya = max(0, y0 - int(bh * 0.6)); yb = min(arr.shape[0] - 1, y1 + int(bh * 0.6))
    mask, _band, _ink = audit_mod._sym_text_core(arr[ya:yb + 1, xa:xb + 1])
    bb = audit_mod.bbox_of(mask)
    _w, h = audit_mod.bbox_hw(bb)
    return h


def grade_of_ratio(ratio, line_ratio=None, edge_touch=False):
    """엄격 판정: height_ratio > 1.08, 줄당 높이비 > 1.08, edge_touch 중
    하나라도 해당하면 무조건 FAIL (과소만 RESCUE 후보)."""
    if ratio is None or edge_touch:
        return "FAIL"
    if line_ratio is not None and line_ratio > 1.08:
        return "FAIL"
    if 0.88 <= ratio <= 1.08:
        return "PASS"
    if 0.82 <= ratio < 0.88:
        return "RESCUE_CANDIDATE"
    return "FAIL"


def _edge_touch(new_im, jp_im, border=2):
    """캔버스 외곽 border px에 고알파 픽셀이 닿아 JP 원본에는 없던 접촉이
    생긴 경우 True. JP도 같은 외곽에 닿으면(원본부터 닿은 버튼) False."""
    na = np.asarray(new_im)[:, :, 3] > 180
    if na.shape != np.asarray(jp_im).shape[:2]:
        return False
    ja = np.asarray(jp_im)[:, :, 3] > 180
    frame = np.zeros(na.shape, dtype=bool)
    frame[:border, :] = frame[-border:, :] = True
    frame[:, :border] = frame[:, -border:] = True
    return bool((na & frame).any() and not (ja & frame).any())


def _median_line_h(audit_mod, im_rgba, jp_bbox):
    """ROI 확장 영역에서 _sym_text_core 행투영 0간격 줄 분리 후 줄 높이 중앙값.
    반환: (median_line_h|None, line_heights list)"""
    try:
        arr = np.asarray(im_rgba).astype(np.int16)
        x0, y0, x1, y1 = (int(v) for v in jp_bbox)
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        xa = max(0, x0 - int(bw * 0.4)); xb = min(arr.shape[1] - 1, x1 + int(bw * 0.4))
        ya = max(0, y0 - int(bh * 0.6)); yb = min(arr.shape[0] - 1, y1 + int(bh * 0.6))
        core, _band, _ink = audit_mod._sym_text_core(arr[ya:yb + 1, xa:xb + 1])
        proj = core.sum(axis=1)
        runs, s = [], None
        for i, v in enumerate(proj.tolist() + [0]):
            if v > 2 and s is None:
                s = i
            if v <= 2 and s is not None:
                runs.append((s, i - 1))
                s = None
        cand = []
        for a, b in runs:
            if b - a + 1 >= 3:
                cand.append((b - a + 1, int(proj[a:b + 1].sum())))
        if not cand:
            return None, []
        max_ink = max(c[1] for c in cand)
        hs = [h for h, ink in cand if ink >= max(10, 0.08 * max_ink)]
        if not hs:
            return None, []
        return float(np.median(hs)), hs
    except Exception:
        return None, []


def make_compare_sheet(cells, sliced, out_path):
    label_font = font_at([MALGUNBD, MALGUN], 26)
    small_font = font_at([MALGUN, MALGUNBD], 24)
    col_w = 640
    row_h = 300
    headers = ["JP 원본", "기존 KO", "신규 NB3"]
    W = col_w * 3 + 40
    H = 60 + len(cells) * row_h + 20
    sheet = Image.new("RGB", (W, H), BG_RGB)
    d = ImageDraw.Draw(sheet)
    for i, hd in enumerate(headers):
        d.text((20 + i * col_w, 18), hd, font=label_font, fill=(255, 255, 255))
    for ri, cell in enumerate(cells):
        y0 = 60 + ri * row_h
        fn = cell["filename"]
        jp = Image.open(ROOT / cell["jp_path"]).convert("RGBA")
        ko_path = ROOT / cell["current_ko_path"] if cell.get("current_ko_path") else None
        ko = Image.open(ko_path).convert("RGBA") if ko_path and ko_path.is_file() else Image.new("RGBA", jp.size, (0, 0, 0, 0))
        new = sliced[fn]["image"]
        for ci, im in enumerate((jp, ko, new)):
            box = Image.new("RGBA", (col_w - 20, row_h - 70), (48, 52, 62, 255))
            s = min((col_w - 40) / im.width, (row_h - 90) / im.height, 4.0)
            nw, nh = max(1, int(im.width * s)), max(1, int(im.height * s))
            rz = im.resize((nw, nh), Image.Resampling.LANCZOS)
            box.paste(rz, ((box.width - nw) // 2, (box.height - nh) // 2), rz)
            sheet.paste(box.convert("RGB"), (10 + ci * col_w, y0))
        rec = sliced[fn]
        ratio_txt = f"{rec['height_ratio']:.3f}x" if rec.get("height_ratio") is not None else "?"
        d.text((10, y0 + row_h - 56),
               f"{fn}  JP {cell['jp_text_h']}px -> 신규 {rec['new_ko_h']}px (ratio {ratio_txt}, shift {rec['shift_px']}px, {rec['grade']})",
               font=small_font, fill=(200, 220, 255))
        d.text((10, y0 + row_h - 28), f"JP `{cell['jp_text']}` -> KO `{cell['ko_text']}`",
               font=small_font, fill=(180, 255, 200))
    sheet.save(out_path)


def slice_phase(args) -> Path:
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    canvas_w, canvas_h = meta["canvas_size"]
    gen = Image.open(args.input).convert("RGB")
    if gen.size != (canvas_w, canvas_h):
        print(f"[slice] 입력 크기 {gen.size} -> {canvas_w}x{canvas_h} LANCZOS 리사이즈")
        gen = gen.resize((canvas_w, canvas_h), Image.Resampling.LANCZOS)
    arr = np.asarray(gen)
    audit_mod = load_audit_module()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sliced, report_cells = {}, []
    for cell in meta["cells"]:
        fn = cell["filename"]
        jp = Image.open(ROOT / cell["jp_path"]).convert("RGBA")
        (dx, dy), how, _ssd = detect_offset(arr, cell, jp)
        shift = max(abs(dx), abs(dy))
        flags = []
        if shift > 6:
            flags.append(f"SHIFT_GT_6PX_{shift}px")
        new_im = extract_cell(arr, cell, jp, dx, dy)
        new_im.save(out_dir / fn)
        m = audit_mod.measure_type3(jp, new_im)
        jp_h = float(cell["jp_text_h"]) or float(m.get("jp_text_h") or 0)
        new_h = m.get("ko_text_h") or 0
        # measure_type3가 알려진 jp_h와 크게 어긋나면(동일 이미지 등 차분 밴드 부재 시) ROI 계측으로 폴백
        m_jp_h = float(m.get("jp_text_h") or 0)
        if not new_h or not m_jp_h or (jp_h and abs(m_jp_h - jp_h) / jp_h > 0.20):
            try:
                roi_h = roi_text_h(audit_mod, new_im, cell["jp_bbox_orig"])
            except Exception:
                roi_h = 0
            if roi_h:
                new_h = roi_h
                flags.append("MEASURE_ROI_FALLBACK")
        ratio = round(float(new_h) / jp_h, 4) if jp_h and new_h else None
        # 동일성 진단(판정과 무관): ROI MAD와 라벨 IoU는 참고 필드로만 남긴다.
        # 어떤 경우에도 height_ratio/new_h를 1.0으로 덮어쓰지 않는다(가짜 PASS 제거).
        identity_roi_mad = None
        identity_label_iou = None
        try:
            ja = np.asarray(jp).astype(np.int16)
            na = np.asarray(new_im).astype(np.int16)
            bb = cell["jp_bbox_orig"]
            roi = np.zeros(ja.shape[:2], dtype=bool)
            roi[bb[1]:bb[3] + 1, bb[0]:bb[2] + 1] = True
            m_roi = roi & (ja[:, :, 3] > 128)
            if m_roi.sum() >= 50:
                d_roi = np.abs(ja[:, :, :3] - na[:, :, :3]).max(axis=2)[m_roi]
                identity_roi_mad = round(float(d_roi.mean()), 3)
            if (cell.get("kind") or "") == "label_overlay":
                j_ink = ja[:, :, 3] > 80
                n_ink = na[:, :, 3] > 80
                if j_ink.sum() >= 50 and n_ink.sum() >= 50:
                    identity_label_iou = round(
                        float((j_ink & n_ink).sum()) / float((j_ink | n_ink).sum()), 4)
        except Exception:
            pass
        # 줄당 높이비: 신규 KO 줄 높이 중앙값 / JP 줄 높이(셀 메타 jp_line_h 우선)
        ko_line_h_meas, ko_line_hs = _median_line_h(audit_mod, new_im, cell["jp_bbox_orig"])
        jp_line_h_ref = cell.get("jp_line_h")
        if not jp_line_h_ref:
            jp_line_h_meas, _jhs = _median_line_h(audit_mod, jp, cell["jp_bbox_orig"])
            jp_line_h_ref = jp_line_h_meas
        line_ratio = (round(float(ko_line_h_meas) / float(jp_line_h_ref), 4)
                      if ko_line_h_meas and jp_line_h_ref else None)
        edge_touch = _edge_touch(new_im, jp)
        if edge_touch:
            flags.append("EDGE_TOUCH")
        grade = grade_of_ratio(ratio, line_ratio=line_ratio, edge_touch=edge_touch)
        if (dx, dy) != (0, 0):
            flags.append(f"OFFSET_{how}_{dx},{dy}")
        rec = {"filename": fn, "category": cell.get("category"), "kind": cell.get("kind"),
               "new_ko_h": new_h, "jp_h": jp_h, "height_ratio": ratio,
               "ko_line_h": ko_line_h_meas, "ko_line_hs": ko_line_hs,
               "jp_line_h_ref": jp_line_h_ref, "line_ratio": line_ratio,
               "edge_touch": edge_touch,
               "identity_roi_mad": identity_roi_mad,
               "identity_label_iou": identity_label_iou,
               "shift_px": shift, "offset": [dx, dy], "offset_source": how,
               "grade": grade, "flags": flags}
        report_cells.append(rec)
        sliced[fn] = {"image": new_im, **rec}
        print(f"[slice] {fn}: shift=({dx},{dy})[{how}] new_h={new_h} ratio={ratio} grade={grade} {flags}")
    compare_path = out_dir / "compare_3col.png"
    make_compare_sheet(meta["cells"], sliced, compare_path)
    report = {"sheet_id": meta.get("sheet_id"), "input": str(args.input),
              "canvas_size": [canvas_w, canvas_h], "cells": report_cells,
              "counts": {g: sum(1 for c in report_cells if c["grade"] == g)
                         for g in ("PASS", "RESCUE_CANDIDATE", "FAIL")}}
    (out_dir / "slice_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[slice] 완료: {report['counts']} -> {out_dir} (compare: {compare_path})")
    return out_dir


def promote(args) -> Path:
    staged = Path(args.staged_dir)
    report_path = staged / "slice_report.json"
    assert report_path.is_file(), f"slice_report.json 없음: {report_path} (먼저 slice 실행)"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    allowed = {"PASS", "RESCUE_CANDIDATE"} if not args.only_pass else {"PASS"}
    targets = [c["filename"] for c in report["cells"] if c["grade"] in allowed]
    assert targets, "승격 대상 없음"

    protected = set(HARD_PROTECTED)
    if PROTECTED_PATH.is_file():
        data = json.loads(PROTECTED_PATH.read_text(encoding="utf-8"))
        protected |= set(data.keys()) if isinstance(data, dict) else set(data)
    clash = protected & set(targets)
    assert not clash, f"protected_labels 침범 차단: {sorted(clash)}"

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = OUT_BASE / f"backup_{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for fn in targets:
        src = LABELS_DIR / fn
        if src.is_file():
            shutil.copyfile(src, backup_dir / fn)
    shutil.copyfile(MANIFEST_PATH, backup_dir / "labels_manifest.json")

    source_tag = f"nb3_sizelock_{report.get('sheet_id') or 'phase'}"
    for fn in targets:
        src = staged / fn
        assert src.is_file(), f"staged 파일 없음: {src}"
        dst = LABELS_DIR / fn
        shutil.copyfile(src, dst)
        w, h = Image.open(dst).size
        entry = dict(manifest.get(fn) or {})
        entry.update({"sha256": hashlib.sha256(dst.read_bytes()).hexdigest(),
                      "size": [w, h], "source": source_tag, "name": fn})
        manifest[fn] = entry
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[promote] {len(targets)}종 승격 완료 (백업: {backup_dir})")
    # 배치 대장 상태 갱신: 전 셀이 승격된 시트만 promoted로 표시
    for _ph in (1, 2):
        _mp = OUT_BASE / f"phase{_ph}" / "batches_manifest.json"
        if _mp.is_file():
            try:
                _bm = json.loads(_mp.read_text(encoding="utf-8"))
                for _sh in _bm.get("sheets", []):
                    if _sh.get("files") and set(_sh["files"]) <= set(targets):
                        _sh["status"] = "promoted"
                _mp.write_text(json.dumps(_bm, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            except Exception as _e:
                print(f"[promote] 배치 대장 갱신 생략(phase{_ph}): {_e}")
    return backup_dir


GFLOW_REMOTE_DIR = "/tmp/nb3_sizelock"
GFLOW_PATH_EXPORT = 'export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"'


def _recursive_find(obj, keys):
    """중첩 dict/list에서 keys 중 먼저 발견되는 값을 반환."""
    if isinstance(obj, dict):
        for k in keys:
            if obj.get(k):
                return obj[k]
        for v in obj.values():
            found = _recursive_find(v, keys)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _recursive_find(v, keys)
            if found:
                return found
    return None


def _recursive_find_path(obj):
    if isinstance(obj, dict):
        for k in ("local_path", "path", "filepath", "file_path", "output_path"):
            v = obj.get(k)
            if isinstance(v, str) and v:
                return v
        for v in obj.values():
            found = _recursive_find_path(v)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _recursive_find_path(v)
            if found:
                return found
    elif isinstance(obj, str) and obj.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        return obj
    return None


def _images_first_local_path(obj):
    """--json 응답의 images[0].local_path를 우선 파싱 (없으면 None)."""
    if isinstance(obj, dict):
        images = obj.get("images")
        if isinstance(images, list) and images and isinstance(images[0], dict):
            v = images[0].get("local_path")
            if isinstance(v, str) and v:
                return v
        for v in obj.values():
            found = _images_first_local_path(v)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _images_first_local_path(v)
            if found:
                return found
    return None


SSH_BATCH_OPTS = ["-o", "BatchMode=yes"]


def _ssh_zsh(script: str) -> str:
    proc = subprocess.run(["ssh", *SSH_BATCH_OPTS, "macmini", "zsh", "-s"], input=script.encode("utf-8"),
                          capture_output=True)
    out = proc.stdout.decode("utf-8", errors="replace").strip()
    err = proc.stderr.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        # 에러 원문 보존: 자르지 않고 stdout+stderr를 그대로 올린다 (호출부가 로그에 기록).
        combined = "\n".join(x for x in (err, out) if x)
        raise RuntimeError(f"ssh macmini 실패 (rc={proc.returncode}): {combined}")
    return out


def _parse_json_payload(stdout_txt: str):
    s_i, e_i = stdout_txt.find("{"), stdout_txt.rfind("}")
    if s_i < 0 or e_i <= s_i:
        raise RuntimeError(f"gflow JSON 응답 파싱 실패: {stdout_txt[:500]}")
    return json.loads(stdout_txt[s_i:e_i + 1])


def run_flow(args) -> Path:
    meta_path = Path(args.meta)
    assert meta_path.is_file(), f"meta 없음: {meta_path}"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    sheet_id = meta.get("sheet_id") or meta_path.stem.removesuffix("_meta")
    base_dir = meta_path.parent
    if args.mode == "B":
        ref_names = [f"{sheet_id}_modeB_jp.png", f"{sheet_id}_modeB_guide.png"]
    else:
        ref_names = [f"{sheet_id}_modeA_ticks.png"]
    ref_locals = [base_dir / n for n in ref_names]
    prompt_local = base_dir / f"{sheet_id}_mode{args.mode}_prompt.txt"
    for p in ref_locals + [prompt_local]:
        assert p.is_file(), f"run-flow 입력 없음: {p} (prepare 먼저 실행)"
    out_local = Path(args.out) if args.out else base_dir / f"{sheet_id}_mode{args.mode}_out.png"
    # 병렬 실행 시 덮어쓰기 방지를 위해 프로필·시트별 원격 디렉토리로 분리
    _safe_profile = "".join(c if (c.isalnum() or c in "._-") else "_" for c in (args.profile or "default"))
    _safe_sheet = "".join(c if (c.isalnum() or c in "._-") else "_" for c in sheet_id)
    remote_dir = f"{GFLOW_REMOTE_DIR}/{_safe_sheet}_{_safe_profile}"
    remote_prompt = f"{remote_dir}/{sheet_id}_prompt.txt"
    remote_out = f"{remote_dir}/{sheet_id}_mode{args.mode}_out.png"
    remote_refs = [f"{remote_dir}/{n}" for n in ref_names]
    profile_part = f" --profile {shlex.quote(args.profile)}" if args.profile else ""
    ref_part = "".join(f" --ref {shlex.quote(r)}" for r in remote_refs)
    gen_cmd = (
        f"gflow image generate \"$(cat {shlex.quote(remote_prompt)})\"{ref_part}"
        f" --model {shlex.quote(args.model)} --aspect {shlex.quote(args.aspect)}"
        f" --out-file {shlex.quote(remote_out)}{profile_part} --json"
    )
    upscale_cmd = None
    if args.upscale != "none":
        # mediaId는 generate --json 결과에서 추출 뒤 동적으로 조립 (dry-run에서는 플레이스홀더)
        upscale_cmd = (
            f"gflow image upscale <mediaId> --scale {args.upscale}"
            f" --out {remote_dir}{profile_part} --json"
        )
    env_lines = (GFLOW_PATH_EXPORT + "\nexport GFLOW_CLI_LEASE_WAIT_SECONDS=180\n"
                 "export GFLOW_CLI_UPDATE_CHECK=0\n")

    scp_cmds = [["ssh", *SSH_BATCH_OPTS, "macmini", f"mkdir -p {remote_dir}"]]
    for local, remote in zip(ref_locals, remote_refs):
        scp_cmds.append(["scp", *SSH_BATCH_OPTS, str(local), f"macmini:{remote}"])
    scp_cmds.append(["scp", *SSH_BATCH_OPTS, str(prompt_local), f"macmini:{remote_prompt}"])
    download_cmd = ["scp", *SSH_BATCH_OPTS, f"macmini:{remote_out}", str(out_local)]

    if args.dry_run:
        print("[run-flow dry-run] 실제 ssh/scp/gflow를 실행하지 않는다.")
        for c in scp_cmds:
            print("  $ " + " ".join(shlex.quote(x) for x in c))
        if upscale_cmd:
            print("  # generate --json에서 mediaId 추출 후:")
            print(f"  # {upscale_cmd}")
            print(f"  # upscale 결과 JSON의 local_path를 다운로드 (폴백: {remote_out})")
        print(f"  $ ssh macmini zsh -s <<EOF\n{env_lines}{gen_cmd}\nEOF")
        print("  $ " + " ".join(shlex.quote(x) for x in download_cmd))
        print(f"[run-flow dry-run] mode={args.mode} model={args.model} aspect={args.aspect} "
              f"upscale={args.upscale} profile={args.profile or '(gflow 기본값 gilsek.alt6)'} out={out_local}")
        return out_local

    for c in scp_cmds:
        subprocess.run(c, check=True)
    stdout_txt = _ssh_zsh(env_lines + gen_cmd + "\n")
    payload = _parse_json_payload(stdout_txt)
    # --out-file 경로만 믿지 않고 images[0].local_path를 우선 회수, 없으면 재귀 탐색/폴백
    remote_final = _images_first_local_path(payload) or _recursive_find_path(payload) or remote_out
    if args.upscale != "none":
        media_id = _recursive_find(payload, ("mediaId", "media_id", "mediaID"))
        assert media_id, f"generate 결과에서 mediaId를 찾지 못함: {str(payload)[:500]}"
        up_cmd = (
            f"gflow image upscale {shlex.quote(str(media_id))} --scale {args.upscale}"
            f" --out {remote_dir}{profile_part} --json"
        )
        up_out = _ssh_zsh(env_lines + up_cmd + "\n")
        up_payload = _parse_json_payload(up_out)
        remote_final = _images_first_local_path(up_payload) or _recursive_find_path(up_payload) or remote_out
    out_local.parent.mkdir(parents=True, exist_ok=True)
    tmp_dl = out_local.with_suffix(out_local.suffix + ".tmp")
    try:
        subprocess.run(["scp", *SSH_BATCH_OPTS, f"macmini:{remote_final}", str(tmp_dl)], check=True)
    except subprocess.CalledProcessError:
        if remote_final == remote_out:
            raise
        # images[0].local_path 회수 실패 시 --out-file 경로로 폴백 회수
        subprocess.run(["scp", *SSH_BATCH_OPTS, f"macmini:{remote_out}", str(tmp_dl)], check=True)
        remote_final = remote_out
    tmp_dl.replace(out_local)
    print(f"[run-flow] 완료: {remote_final} -> {out_local} (mode={args.mode}, model={args.model}, upscale={args.upscale})")
    return out_local


SHEET_SEP = "_"  # raw_outputs 파일명 규칙과 공용


def _manifest_path(phase_dir: Path) -> Path:
    return phase_dir / "batches_manifest.json"


def load_batch_manifest(phase: int, phase_dir: Path):
    """phase 폴더 batches_manifest 로드. phase0는 meta 파일에서 즉석 구성(파일 쓰기 없음)."""
    mp = _manifest_path(phase_dir)
    if mp.is_file():
        return json.loads(mp.read_text(encoding="utf-8")), mp
    if phase == 0:
        sheets = []
        for meta_path in sorted(phase_dir.glob("*_meta.json")):
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            sheets.append({"sheet_id": meta.get("sheet_id") or meta_path.stem.removesuffix("_meta"),
                           "files": [c["filename"] for c in meta.get("cells", [])],
                           "status": "prepared", "meta": meta_path.name})
        return {"phase": 0, "sheets": sheets}, None
    raise AssertionError(f"batches_manifest.json 없음: {mp} (prepare --phase {phase} 먼저 실행)")


def save_batch_manifest(mp, manifest):
    if mp is not None:
        mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare_retry_round(phase: int, phase_dir: Path, manifest, failed_by_sheet: dict):
    """불합격 셀을 모아 retry_round1/ 시트를 자동 편성한다. 실패 없으면 None."""
    if not failed_by_sheet:
        return None
    retry_dir = phase_dir / "retry_round1"
    by_id = {s["sheet_id"]: s for s in manifest.get("sheets", [])}
    specs = []
    for sheet_id, failed in sorted(failed_by_sheet.items()):
        if not failed:
            continue
        base = by_id.get(sheet_id) or {}
        meta_path = phase_dir / f"{sheet_id}_meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        cols = int(base.get("cols") or (meta.get("grid") or {}).get("cols") or 2)
        rows = int(base.get("rows") or (meta.get("grid") or {}).get("rows") or 5)
        canvas_w = int((meta.get("canvas_size") or [CANVAS, CANVAS])[0])
        bg = base.get("bg_rgb") or meta.get("bg_rgb") or list(BG_RGB)
        units = [[fn] for fn in failed]
        # 짝꿍이 둘 다 불합격이면 인접 유지
        failed_set = set(failed)
        merged, used = [], set()
        for fn in failed:
            if fn in used:
                continue
            partner = next((c for c in partner_candidates(fn) if c in failed_set and c not in used), None)
            unit = sorted([fn] + ([partner] if partner else []), key=lambda n: (state_rank(n), n))
            used.update(unit)
            merged.append(unit)
        for i, placed in enumerate(pack_units(merged, cols, rows), 1):
            specs.append({"sheet_id": f"retry1_{sheet_id}_{i:02d}", "cols": cols, "rows": rows,
                          "scale": float(meta.get("scale_target") or base.get("scale") or 3.5),
                          "kind": meta.get("kind") or base.get("kind") or "plate",
                          "cell_positions": placed, "canvas_size": canvas_w,
                          "bg_rgb": list(bg), "bucket": "retry_round1", "partner_count": 0})
    if not specs:
        return None
    prepare_phase(phase, specs_override=specs, out_dir_override=retry_dir,
                  manifest_extra={"retry_round": 1, "source_phase": phase})
    print(f"[run-batch] retry_round1 편성 완료: {retry_dir} ({len(specs)}시트)")
    return retry_dir


def run_batch(args) -> Path:
    os.environ.setdefault("GFLOW_CLI_LEASE_WAIT_SECONDS", "180")
    phase = int(args.phase)
    phase_dir = OUT_BASE / f"phase{phase}"
    assert phase_dir.is_dir(), f"phase 폴더 없음: {phase_dir} (prepare --phase {phase} 먼저 실행)"
    manifest, mp = load_batch_manifest(phase, phase_dir)
    sheets = list(manifest.get("sheets", []))
    if args.limit:
        sheets = sheets[: int(args.limit)]
    raw_dir = phase_dir / "raw_outputs"
    raw_dir.mkdir(parents=True, exist_ok=True)
    by_id = {s["sheet_id"]: s for s in manifest.get("sheets", [])}
    failed_by_sheet = {}
    for sheet in sheets:
        sheet_id = sheet["sheet_id"]
        entry = by_id.setdefault(sheet_id, sheet)
        meta_path = phase_dir / f"{sheet_id}_meta.json"
        assert meta_path.is_file(), f"meta 없음: {meta_path} (prepare 먼저 실행)"
        raw_out = raw_dir / f"{sheet_id}_mode{args.mode}_out.png"
        if args.resume and raw_out.is_file():
            print(f"[run-batch] resume 건너뜀(이미 생성됨): {raw_out} -> slice 진행")
            entry["status"] = "generated"
        elif args.dry_run:
            ns = argparse.Namespace(meta=str(meta_path), mode=args.mode, model=args.model,
                                    profile=args.profile, aspect="1:1", upscale=args.upscale,
                                    out=str(raw_out), dry_run=True)
            run_flow(ns)
            continue
        else:
            ns = argparse.Namespace(meta=str(meta_path), mode=args.mode, model=args.model,
                                    profile=args.profile, aspect="1:1", upscale=args.upscale,
                                    out=str(raw_out), dry_run=False)
            run_flow(ns)
            entry["status"] = "generated"
        # 생성 직후 자동 slice -> slice_report.json + compare_3col.png
        if raw_out.is_file():
            out_dir = phase_dir / "sliced" / f"{sheet_id}_mode{args.mode}"
            slice_phase(argparse.Namespace(meta=str(meta_path), input=str(raw_out),
                                           out_dir=str(out_dir)))
            entry["status"] = "sliced"
            entry["raw_output"] = raw_out.name
            entry["slice_dir"] = str(out_dir.relative_to(ROOT).as_posix())
            report_path = out_dir / "slice_report.json"
            if report_path.is_file():
                report = json.loads(report_path.read_text(encoding="utf-8"))
                failed = [c["filename"] for c in report.get("cells", [])
                          if c.get("grade") != "PASS"]
                if failed:
                    failed_by_sheet[sheet_id] = failed
        elif not args.dry_run:
            print(f"[run-batch] 경고: 생성 결과 없음 {raw_out} (slice 생략)")
        if not args.dry_run:
            save_batch_manifest(mp, manifest)
    if not args.dry_run:
        prepare_retry_round(phase, phase_dir, manifest, failed_by_sheet)
    print(f"[run-batch] 완료 phase={phase} mode={args.mode} model={args.model} "
          f"upscale={args.upscale} dry_run={bool(args.dry_run)} sheets={len(sheets)} "
          f"lease_wait={os.environ.get('GFLOW_CLI_LEASE_WAIT_SECONDS')}")
    return phase_dir


WAF_MARKERS = ("WafRejectionError", "PUBLIC_ERROR_UNUSUAL_ACTIVITY", "next_action: wait")


def _pool_worker(item, args):
    """run-flow 서브프로세스 실행 + 성공 시 slice 서브프로세스 실행. 결과 dict 반환."""
    t0 = time.monotonic()
    phase, sheet_id, profile = item["phase"], item["sheet_id"], item["profile"]
    phase_dir = OUT_BASE / f"phase{phase}"
    meta_path = phase_dir / f"{sheet_id}_meta.json"
    raw_out = phase_dir / "raw_outputs" / f"{sheet_id}_mode{args.mode}_out.png"
    out_dir = phase_dir / "sliced" / f"{sheet_id}_mode{args.mode}"
    script = str(Path(__file__).resolve())
    base_py = [sys.executable, "-I", "-X", "utf8", script]
    result = {**item, "ok": False, "waf": False, "grade": "FAIL", "error": ""}
    if args.dry_run:
        result.update(ok=True, grade="DRY_RUN", duration=0.0, ended=time.monotonic())
        return result
    cmd = base_py + ["run-flow", "--meta", str(meta_path), "--mode", args.mode,
                     "--model", args.model, "--profile", profile,
                     "--aspect", args.aspect, "--upscale", args.upscale,
                     "--out", str(raw_out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    combined = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode == 10 or any(m in combined for m in WAF_MARKERS):
        result.update(waf=True, error=f"WAF 감지(rc={proc.returncode})")
        result["duration"] = time.monotonic() - t0
        result["ended"] = time.monotonic()
        return result
    if proc.returncode != 0 or not raw_out.is_file():
        result["error"] = f"run-flow 실패 rc={proc.returncode}: {combined.strip()[-500:]}"
        result["duration"] = time.monotonic() - t0
        result["ended"] = time.monotonic()
        return result
    slice_cmd = base_py + ["slice", "--meta", str(meta_path), "--input", str(raw_out),
                           "--out-dir", str(out_dir)]
    sp = subprocess.run(slice_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if sp.returncode != 0:
        result["error"] = f"slice 실패 rc={sp.returncode}: {((sp.stdout or '') + (sp.stderr or '')).strip()[-500:]}"
        result["duration"] = time.monotonic() - t0
        result["ended"] = time.monotonic()
        return result
    result["ok"] = True
    report_path = out_dir / "slice_report.json"
    if report_path.is_file():
        cells = json.loads(report_path.read_text(encoding="utf-8")).get("cells", [])
        grades = [c.get("grade") for c in cells]
        if grades and all(g == "PASS" for g in grades):
            result["grade"] = "PASS"
        elif grades and "FAIL" not in grades and any(g == "RESCUE_CANDIDATE" for g in grades):
            result["grade"] = "RESCUE"
        else:
            result["grade"] = "FAIL"
            result["ok"] = False
    result["duration"] = time.monotonic() - t0
    result["ended"] = time.monotonic()
    return result


def run_pool(args):
    """미완료 시트 큐를 프로필 라운드로빈 풀 + 전역 stagger/max-in-flight/min-gap으로 병렬 실행."""
    phases = [int(x) for x in str(args.phases).split(",") if x.strip()]
    profiles = [x.strip() for x in str(args.profiles).split(",") if x.strip()]
    assert profiles, "--profiles가 비어 있다"
    queue, manifests = [], {}
    for phase in phases:
        phase_dir = OUT_BASE / f"phase{phase}"
        manifest, mp = load_batch_manifest(phase, phase_dir)
        manifests[phase] = (manifest, mp)
        raw_dir = phase_dir / "raw_outputs"
        for sheet in manifest.get("sheets", []):
            raw_out = raw_dir / f"{sheet['sheet_id']}_mode{args.mode}_out.png"
            if not raw_out.is_file():
                queue.append({"phase": phase, "sheet_id": sheet["sheet_id"]})
    if args.limit:
        queue = queue[: int(args.limit)]
    print(f"[run-pool] 큐 {len(queue)}장 phases={phases} profiles={profiles} "
          f"max_in_flight={args.max_in_flight} stagger={args.stagger}s min_gap={args.min_profile_gap}s dry_run={bool(args.dry_run)}")
    alive = list(profiles)
    removed, results = [], []
    last_completed: dict[str, float] = {}
    active: dict = {}
    in_use: set[str] = set()
    rr_idx = 0
    last_start = None
    pool_t0 = time.monotonic()
    executor = ThreadPoolExecutor(max_workers=max(1, int(args.max_in_flight)))

    def reap(done_futures=None):
        done = [f for f in list(active) if f.done()] if done_futures is None else list(done_futures)
        for fut in done:
            item = active.pop(fut)
            in_use.discard(item["profile"])
            try:
                res = fut.result()
            except Exception as e:  # 워커 예외는 실패로 기록 (형식: "예외: ...")
                res = {**item, "ok": False, "waf": False, "grade": "FAIL",
                       "error": f"예외: {e}", "duration": 0.0, "ended": time.monotonic()}
            last_completed[item["profile"]] = res.get("ended", time.monotonic())
            results.append(res)
            tag = "WAF" if res.get("waf") else ("OK" if res.get("ok") else "FAIL")
            print(f"[run-pool] {tag} phase{item['phase']} {item['sheet_id']} profile={item['profile']} "
                  f"start_offset={item['start_offset']:.1f}s duration={res.get('duration', 0):.1f}s grade={res.get('grade')}")
            if res.get("waf") and item["profile"] in alive:
                alive.remove(item["profile"])
                removed.append(item["profile"])
                print(f"[run-pool] WAF 쿨다운: 프로필 즉시 제거 {item['profile']} (남은 프로필 {len(alive)}개)")
            elif res.get("error"):
                print(f"[run-pool]   오류: {res['error']}")
            if res.get("ok") and not args.dry_run:
                manifest, mp = manifests[item["phase"]]
                for sh in manifest.get("sheets", []):
                    if sh.get("sheet_id") == item["sheet_id"]:
                        sh["status"] = "sliced"
                        sh["raw_output"] = f"{item['sheet_id']}_mode{args.mode}_out.png"
                        sh["slice_dir"] = f"build/out/nb3_sizelock/phase{item['phase']}/sliced/{item['sheet_id']}_mode{args.mode}"
                save_batch_manifest(mp, manifest)

    stopped = False
    try:
        for item0 in queue:
            if stopped or not alive:
                stopped = True
                break
            while True:
                reap()
                if not alive:
                    stopped = True
                    break
                if len(active) >= int(args.max_in_flight):
                    wait(list(active), timeout=30, return_when=FIRST_COMPLETED)
                    continue
                now = time.monotonic()
                chosen = None
                for k in range(len(profiles)):
                    idx = (rr_idx + k) % len(profiles)
                    prof = profiles[idx]
                    if prof not in alive or prof in in_use:
                        continue
                    last_done = last_completed.get(prof)
                    if last_done is not None and not args.dry_run and now < last_done + args.min_profile_gap:
                        continue
                    chosen = (idx, prof)
                    break
                if chosen is None:
                    if active:
                        wait(list(active), timeout=5, return_when=FIRST_COMPLETED)
                    else:
                        nxt = min((last_completed[p] + args.min_profile_gap for p in alive if p in last_completed),
                                  default=now)
                        time.sleep(max(0.1, min(nxt - now, 30)))
                    continue
                idx, prof = chosen
                if not args.dry_run and last_start is not None and args.stagger > 0:
                    wait_s = (last_start + args.stagger) - time.monotonic()
                    if wait_s > 0:
                        time.sleep(wait_s)
                reap()
                if prof not in alive:
                    continue
                last_start = time.monotonic()
                rr_idx = (idx + 1) % len(profiles)
                item = {**item0, "profile": prof, "start_offset": last_start - pool_t0}
                fut = executor.submit(_pool_worker, item, args)
                active[fut] = item
                in_use.add(prof)
                break
        while active:
            wait(list(active), timeout=30, return_when=FIRST_COMPLETED)
            reap()
    finally:
        executor.shutdown(wait=True)
        while active:
            reap()
    summary = {
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "phases": phases, "profiles": profiles, "removed_profiles": removed,
        "max_in_flight": args.max_in_flight, "stagger": args.stagger,
        "min_profile_gap": args.min_profile_gap, "mode": args.mode,
        "model": args.model, "aspect": args.aspect, "upscale": args.upscale,
        "dry_run": bool(args.dry_run), "queued": len(queue),
        "results": [{k: v for k, v in r.items() if k != "ended"} for r in results],
        "counts": {"ok": sum(1 for r in results if r.get("ok")),
                   "waf": sum(1 for r in results if r.get("waf")),
                   "fail": sum(1 for r in results if not r.get("ok") and not r.get("waf"))},
    }
    summary_path = OUT_BASE / "run_pool_last_summary.json"
    if args.dry_run:
        print(f"[run-pool] 종료 queued={len(queue)} ok={summary['counts']['ok']} waf={summary['counts']['waf']} "
              f"fail={summary['counts']['fail']} removed={removed} summary=(dry-run, not written)")
        return None
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[run-pool] 종료 queued={len(queue)} ok={summary['counts']['ok']} waf={summary['counts']['waf']} "
          f"fail={summary['counts']['fail']} removed={removed} summary={summary_path}")
    return summary_path


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="NB3 크기 잠금 버튼 재제작 파이프라인")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--phase", type=int, default=0, choices=[0, 1, 2])
    p.add_argument("--grid-mode", default="default", choices=["default", "4k"])
    p.add_argument("--guide-height-scale", type=float, default=1.0)
    s = sub.add_parser("slice")
    s.add_argument("--phase", type=int, default=0)
    s.add_argument("--input", required=True)
    s.add_argument("--meta", required=True)
    s.add_argument("--out-dir", required=True)
    pr = sub.add_parser("promote")
    pr.add_argument("--staged-dir", required=True)
    pr.add_argument("--only-pass", action="store_true")
    rf = sub.add_parser("run-flow")
    rf.add_argument("--meta", required=True)
    rf.add_argument("--mode", default="B", choices=["A", "B"])
    rf.add_argument("--model", default="nano3", choices=["nano3", "nano2.1", "nano-pro"])
    rf.add_argument("--profile", default=None)
    rf.add_argument("--aspect", default="1:1")
    rf.add_argument("--upscale", default="none", choices=["none", "2k", "4k"])
    rf.add_argument("--out", default=None)
    rf.add_argument("--dry-run", action="store_true")
    rb = sub.add_parser("run-batch")
    rb.add_argument("--phase", type=int, required=True, choices=[0, 1, 2])
    rb.add_argument("--mode", default="B", choices=["A", "B"])
    rb.add_argument("--model", default="nano3", choices=["nano3", "nano2.1", "nano-pro"])
    rb.add_argument("--profile", default=None)
    rb.add_argument("--upscale", default="none", choices=["none", "2k", "4k"])
    rb.add_argument("--limit", type=int, default=None)
    rb.add_argument("--resume", action="store_true")
    rb.add_argument("--dry-run", action="store_true")
    rp = sub.add_parser("run-pool")
    rp.add_argument("--phases", default="1,2")
    rp.add_argument("--profiles", required=True)
    rp.add_argument("--max-in-flight", type=int, default=4)
    rp.add_argument("--stagger", type=float, default=12)
    rp.add_argument("--min-profile-gap", type=float, default=90)
    rp.add_argument("--mode", default="B", choices=["A", "B"])
    rp.add_argument("--model", default="nano3", choices=["nano3", "nano2.1", "nano-pro"])
    rp.add_argument("--aspect", default="1:1")
    rp.add_argument("--upscale", default="none", choices=["none", "2k", "4k"])
    rp.add_argument("--limit", type=int, default=0)
    rp.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.cmd == "prepare":
        prepare_phase(args.phase, grid_mode=args.grid_mode,
                      guide_height_scale=args.guide_height_scale)
    elif args.cmd == "slice":
        slice_phase(args)
    elif args.cmd == "promote":
        promote(args)
    elif args.cmd == "run-flow":
        run_flow(args)
    elif args.cmd == "run-batch":
        run_batch(args)
    elif args.cmd == "run-pool":
        run_pool(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


