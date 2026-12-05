#!/usr/bin/env python3
"""Build canonical unified glossary, extract 289 unique source banners, write Group A/B manifests + alias map,
and enforce 100% terminology lock across all 289 Stage-1 specs."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import sys
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

from PIL import Image

for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
MAIN_REPO = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
GL_RELEASE = Path(r"C:\Users\USER\Documents\Projects\ffbe_offline_modfix\downloads\release-2026.11.04.9")
JP_DATA_DIR = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")

sys.path.insert(0, str(ROOT / "build"))
sys.path.insert(0, str(ROOT / "build/engine_overlay"))

import jp_seal_room as jsr  # noqa: E402
from port_gl_units import crilayla_decompress, read_cpk  # noqa: E402

BANNERS_KO_DIR = ROOT / "translations/banners-ko"
WORK_ROOT = ROOT / "build/out/v021_gl_events/banners_work"
SRC_SEAL_DIR = WORK_ROOT / "src_seal_183"
SRC_GL_DIR = WORK_ROOT / "src_gl_106"

UNIFIED_GLOSSARY_PATH = BANNERS_KO_DIR / "v021_unified_banner_glossary.json"
MANIFEST_A_PATH = BANNERS_KO_DIR / "manifest_group_a_seal_183.json"
MANIFEST_B_PATH = BANNERS_KO_DIR / "manifest_group_b_gl_106.json"
ALIAS_MAP_PATH = BANNERS_KO_DIR / "alias_map_gl_156.json"

SPECS_A_PATH = WORK_ROOT / "seal_183_stage1_specs.json"
SPECS_B_PATH = WORK_ROOT / "gl_106_stage1_specs.json"
AUDIT_REPORT_PATH = WORK_ROOT / "terminology_audit_289.json"

JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")

# 3 shared Area 1199 Rengoku JP banners (exact CPK filenames verified in F_ICON_MST / spdungeon5-6.cpk)
RENGOKU_3 = [
    {
        "name": "spd_20221021_bn_list_rengoku01.png",
        "area_id": "1199",
        "dungeon_id": "110201",
        "area_ja": "煉獄降臨 〜常闇の加護〜",
        "area_ko": "연옥 강림 ~영원한 어둠의 가호~",
    },
    {
        "name": "spd_20221130_bn_list_rengoku03.png",
        "area_id": "1199",
        "dungeon_id": "110101",
        "area_ja": "煉獄降臨 〜迅雷の加護〜",
        "area_ko": "연옥 강림 ~신뢰의 가호~",
    },
    {
        "name": "spd_20230228_bn_list_rengoku04.png",
        "area_id": "1199",
        "dungeon_id": "110301",
        "area_ja": "煉獄降臨 〜天風の加護〜",
        "area_ko": "연옥 강림 ~천풍의 가호~",
    },
]

# Verified 36 pixel/visual-identical GL banner aliases (alias -> canonical unique banner)
ALIAS_36_IDENTICAL: dict[str, str] = {
    "global_spd_bn_list_00107.png": "event_1004.png",
    "global_spd_bn_list_00131.png": "event_1018.png",
    "global_spd_bn_list_00132.png": "event_1019.png",
    "global_spd_bn_list_00161.png": "event_1039.png",
    "global_spd_bn_list_00162.png": "event_1040.png",
    "global_spd_bn_list_00167.png": "event_1046.png",
    "global_spd_bn_list_00179.png": "event_1056.png",
    "global_spd_bn_list_00180.png": "event_1057.png",
    "event_1068.png": "event_1067.png",
    "global_spd_bn_list_00228.png": "event_1081.png",
    "global_spd_bn_list_00229.png": "event_1082.png",
    "global_spd_bn_list_00219.png": "event_1083.png",
    "global_spd_bn_list_00221.png": "event_1085.png",
    "global_spd_bn_list_00249.png": "event_1092.png",
    "global_spd_bn_list_00255.png": "event_1096.png",
    "global_spd_bn_list_00289.png": "event_9910.png",
    "global_spd_bn_list_00290.png": "event_9911.png",
    "global_spd_bn_list_00309.png": "event_9927.png",
    "global_spd_bn_list_00314.png": "event_9933.png",
    "global_spd_bn_list_00059.png": "event_967.png",
    "global_spd_bn_list_00053.png": "event_9909.png",
    "global_spd_bn_list_00017.png": "event_917.png",
    "global_spd_bn_list_00254.png": "event_1095.png",
    "global_spd_bn_list_00071.png": "event_979.png",
    "global_spd_bn_list_00170.png": "event_1048.png",
    "global_spd_bn_list_00313.png": "event_9929.png",
    "global_spd_bn_list_00244.png": "event_1098.png",
    "global_spd_bn_list_00268.png": "event_1115.png",
    "global_spd_bn_list_00276.png": "event_9902.png",
    "global_spd_bn_list_00140.png": "event_1030.png",
    "global_spd_bn_list_00245.png": "event_1088.png",
    "global_spd_bn_list_00310.png": "event_9928.png",
    "global_spd_bn_list_00092.png": "event_996.png",
    "global_spd_bn_list_00250.png": "event_1093.png",
    "global_spd_bn_list_00168.png": "event_1047.png",
    "global_spd_bn_list_00085.png": "event_991.png",
}

# Verified 14 IT'S BACK!-free canonical pairs (rerun IT'S BACK! version -> clean canonical banner)
ALIAS_14_ITS_BACK: dict[str, str] = {
    "global_spd_bn_list_00137.png": "event_1007.png",
    "global_spd_bn_list_00049.png": "event_1108.png",
    "global_spd_bn_list_00197.png": "event_1066.png",
    "global_spd_bn_list_00098.png": "event_992.png",
    "global_spd_bn_list_00062.png": "Banner-Fundamental_Forces.png",
    "global_spd_bn_list_00122.png": "event_1015.png",
    "global_spd_bn_list_00119.png": "event_1012.png",
    "global_spd_bn_list_00124.png": "event_1017.png",
    "global_spd_bn_list_00079.png": "event_983.png",
    "global_spd_bn_list_00014.png": "event_912.png",
    "global_spd_bn_list_00121.png": "event_1014.png",
    "global_spd_bn_list_00118.png": "event_1011.png",
    "global_spd_bn_list_00123.png": "event_1016.png",
    "global_spd_bn_list_00120.png": "event_1013.png",
}

EN_BANNER_FIXED: dict[str, str] = {
    "Event": "이벤트",
    "EVENT": "이벤트",
    "Elemental Battle": "속성 배틀",
    "Story Event": "스토리 이벤트",
    "Story Battle Event": "스토리 이벤트",
    "Raid Event": "레이드 이벤트",
    "Wave Battle Event": "웨이브 배틀",
    "Trial Marathon": "강적 연전",
    "Equipment Enhancement Event": "장비 강화 이벤트",
    "Unit Intro Quest": "유닛 체험 퀘스트",
    "Chronicle Battle": "크로니클 배틀",
    "Clash of Wills": "이계의 결전",
    "Chamber of the Vengeful": "복수의 방",
    "Chamber of the Fallen": "강림의 방",
    "Chamber of Crystals": "크리스탈의 방",
    "Chamber of Supercite": "초마석의 방",
    "Chamber of Trials": "시련의 방",
    "Fundamental Forces": "펀더멘털 포스",
    "Fundamental Forces: Shinobi Arc": "펀더멘털 포스: 시노비 편",
    "Fundamental Forces: Researcher Arc": "펀더멘털 포스: 연구자 편",
    "Fundamental Forces: Dragon Arc": "펀더멘털 포스: 드래곤 편",
    "Bonus Stage: Companion Battle": "보너스 스테이지: 동행 배틀",
    "Turn Challenge": "턴 챌린지",
    "Get awesome rewards!": "호화 보상 획득!",
    "Play the event and get event-limited equipment!": "이벤트를 플레이하고 한정 장비를 획득하자!",
    "Challenge familiar foes once again!": "익숙한 강적들에게 다시 한번 도전하라!",
    "Clear missions and obtain fabulous rewards!": "미션을 클리어하고 호화 보상을 획득하자!",
    "Clear daily for event equipment crafting materials and more!": "매일 클리어하여 이벤트 장비 제작 소재를 획득하자!",
    "Clear once a day to obtain materials!": "하루 1회 클리어하여 소재 획득!",
    "Defeat the boss for awesome rewards!": "보스를 쓰러뜨리고 호화 보상을 획득하자!",
    "Take on the ultimate challenge!": "최강의 시련에 도전하라!",
    "Challenge powerful bosses in battles of will!": "의지의 싸움에서 강력한 보스에 도전하라!",
    "Event-limited equipment & ability awakening materials!": "이벤트 한정 장비 & 어빌리티 각성 소재!",
    "IT'S BACK!": "복각!",
    "Crown Prince Noctis": "창궁의 검 녹티스",
    "Try his new limit burst with CG movie!": "CG 무비와 함께 새로운 리미트 버스트를 체험하자!",
    "The Empress's Resolution": "여제의 결의",
    "The Empress's Vengeance": "여제의 복수",
    "The Empress Supreme": "최고의 여제",
    "Charlotte": "샤를로트",
    "Kyros": "카이로스",
}

PRESERVED_LOGOS_LOWER = {
    "final fantasy",
    "final fantasy i",
    "final fantasy ii",
    "final fantasy iii",
    "final fantasy iv",
    "final fantasy v",
    "final fantasy vi",
    "final fantasy vii",
    "final fantasy viii",
    "final fantasy ix",
    "final fantasy x",
    "final fantasy xi",
    "final fantasy xii",
    "final fantasy xiii",
    "final fantasy xiv",
    "final fantasy xv",
    "final fantasy xvi",
    "final fantasy tactics",
    "final fantasy type-0",
    "final fantasy brave exvius",
    "final fantasy brave exvius universe",
    "ffbe",
    "ffbe universe",
    "nier:automata",
    "nier: automata",
    "xenogears",
    "tomb raider",
    "deus ex",
    "deus ex: mankind divided",
    "deus ex mankind divided",
    "just cause 3",
    "kingdom hearts",
    "dragon quest",
    "valkyrie profile",
    "star ocean: anamnesis",
    "brave frontier",
    "ex",
    "nv",
    "nv+",
    "© square enix",
    "© sqex",
    "sqex",
    "square enix",
}

# Explicit visual override hints where banner text differs from parent area title
GL_BANNER_OVERRIDES: dict[str, str] = {
    "global_spd_bn_list_00091.png": (
        "Visual text is 'Event | Unit Intro Quest | Crown Prince Noctis | Try his new limit burst with CG movie!'. "
        "Translate EXACTLY as: Event -> '이벤트', Unit Intro Quest -> '유닛 체험 퀘스트', "
        "Crown Prince Noctis -> '창궁의 검 녹티스', Try his new limit burst with CG movie! -> 'CG 무비와 함께 새로운 리미트 버스트를 체험하자!'."
    ),
    "global_spd_bn_list_00194.png": (
        "Single title banner 'Clash of Wills'. Translate EXACTLY as '이계의 결전'. Keep all crystal frame artwork untouched."
    ),
    "Banner-Fundamental_Forces.png": (
        "Event -> '이벤트', Story Battle Event -> '스토리 이벤트', Fundamental Forces -> '펀더멘털 포스', Get awesome rewards! -> '호화 보상 획득!'."
    ),
    "event_1007.png": (
        "Event -> '이벤트', Story Event -> '스토리 이벤트', Fundamental Forces: Shinobi Arc -> '펀더멘털 포스: 시노비 편', "
        "Event-limited equipment & ability awakening materials! -> '이벤트 한정 장비 & 어빌리티 각성 소재!'."
    ),
    "event_1066.png": (
        "Event -> '이벤트', Story Event -> '스토리 이벤트', Fundamental Forces: Researcher Arc -> '펀더멘털 포스: 연구자 편', "
        "Play the event and get event-limited equipment! -> '이벤트를 플레이하고 한정 장비를 획득하자!'."
    ),
    "event_1104.png": (
        "Event -> '이벤트', Story Event -> '스토리 이벤트', Fundamental Forces: Dragon Arc -> '펀더멘털 포스: 드래곤 편', "
        "Play the event and get event-limited equipment! -> '이벤트를 플레이하고 한정 장비를 획득하자!'."
    ),
    "global_spd_bn_list_00280.png": (
        "Challenge powerful bosses in battles of will! -> '의지의 싸움에서 강력한 보스에 도전하라!', "
        "The Empress's Resolution -> '여제의 결의', Get awesome rewards! -> '호화 보상 획득!'."
    ),
    "global_spd_bn_list_00335.png": (
        "Challenge powerful bosses in battles of will! -> '의지의 싸움에서 강력한 보스에 도전하라!', "
        "The Empress's Vengeance -> '여제의 복수', Get awesome rewards! -> '호화 보상 획득!'."
    ),
    "global_spd_bn_list_00069.png": (
        "Challenge the almighty Empress Supreme Morgana! -> '강적 최고의 여제 모르가나에 도전하라!', "
        "The Empress Supreme -> '최고의 여제', Get awesome rewards! -> '호화 보상 획득!'."
    ),
    "event_1046.png": (
        "Event -> '이벤트', Story Event -> '스토리 이벤트', Cattle-clysmic Beginnings -> '소 대격변의 시작'."
    ),
}


def _atomic_write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _load_ndjson(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _clean_banner_title_ko(title: str) -> str:
    """Strip UI-only list tags like '(GL)', '[FF IV]', '니어 오토마타: ', '(부활절)' for clean banner title anchoring."""
    s = str(title or "").strip()
    s = re.sub(r"\s*\(GL\)\s*$", "", s)
    s = re.sub(r"^\[[^\]]+\]\s*", "", s)
    s = re.sub(r"\s*\[[^\]]+\]\s*$", "", s)
    s = re.sub(
        r"^(?:제노기아스|니어 오토마타|발키리 프로파일|저스트 코즈 3|스타 오션 아남네시스|데이어스 엑스|FFBE 환영전쟁|패러사이트 이브|케이티 페리|트라이얼 마라톤)\s*:\s*",
        "",
        s,
    )
    s = re.sub(
        r"\s*\((?:춘절[^)]*|크리스마스[^)]*|여름[^)]*|할로윈[^)]*|발렌타인[^)]*|부활절[^)]*|초마석[^)]*|강적|스토리|챌린지|FF [IVX0-9]+ 챌린지|Fundamental Forces|Chamber of the Vengeful)\)\s*$",
        "",
        s,
    )
    return s.strip()


def _norm_key(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s or "")).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def build_all() -> None:
    mst_dir = MAIN_REPO / "build/out/jp_offline/engine/static/mst_decoded"
    v21_mst = ROOT / "build/out/v021_gl_events/static/mst_decoded"

    jp_area_raw = {str(r["uv60hgDW"]): str(r.get("G4L0YIB2", "")).strip() for r in _load_ndjson(mst_dir / "F_AREA_MST.ndjson")}
    v21_area_ko = {str(r["uv60hgDW"]): str(r.get("G4L0YIB2", "")).strip() for r in _load_ndjson(v21_mst / "F_AREA_MST.ndjson")}
    jp_dun_raw = {str(r["U9iHsau3"]): r for r in _load_ndjson(mst_dir / "F_DUNGEON_MST.ndjson")}
    v21_dun_ko = {str(r["U9iHsau3"]): r for r in _load_ndjson(v21_mst / "F_DUNGEON_MST.ndjson")}
    gl_area = {str(r["uv60hgDW"]): r for r in _load_ndjson(mst_dir / "F_AREA_MST.ndjson.global")}
    gl_dun = {str(r["U9iHsau3"]): r for r in _load_ndjson(mst_dir / "F_DUNGEON_MST.ndjson.global")}
    gl_icon = {str(r["0HUPxDf1"]): r for r in _load_ndjson(mst_dir / "F_ICON_MST.ndjson.global")}
    v21_icon = {str(r["0HUPxDf1"]): r for r in _load_ndjson(v21_mst / "F_ICON_MST.ndjson")}
    v21_area = {str(r["uv60hgDW"]): r for r in _load_ndjson(v21_mst / "F_AREA_MST.ndjson")}

    v5 = json.loads((ROOT / "build/out/v021_gl_events/vortex_5x5_manifest.json").read_text(encoding="utf-8"))
    re_ent = json.loads((ROOT / "build/out/v021_gl_events/assets_pack/resource_entries.json").read_text(encoding="utf-8"))
    adm = json.loads((ROOT / "translations/gl-events-ko/areas_dungeons_missions_ko.json").read_text(encoding="utf-8"))
    gl_ug = json.loads((ROOT / "translations/gl-events-ko/unified_glossary.json").read_text(encoding="utf-8"))
    jp_fixed = json.loads((BANNERS_KO_DIR / "banner_glossary.json").read_text(encoding="utf-8"))
    jp_units = json.loads((ROOT / "build/engine_overlay/jp_unit_names_ko.json").read_text(encoding="utf-8"))
    jp_monsters = json.loads((ROOT / "build/engine_overlay/jp_monster_names_ko.json").read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ #
    # 1. Build v021_unified_banner_glossary.json
    # ------------------------------------------------------------------ #
    en_terms: dict[str, str] = {}
    for entry in gl_ug.get("entries", []):
        en_s = str(entry.get("en", "")).strip()
        ko_s = str(entry.get("ko", "")).strip()
        if en_s and ko_s:
            en_terms[en_s] = ko_s

    # Mandatory canonical overrides (supersede any older draft wording)
    canonical_overrides = {
        "Fundamental Forces": "펀더멘털 포스",
        "Clash of Wills": "이계의 결전",
        "Chamber of the Vengeful": "복수의 방",
        "Charlotte": "샤를로트",
        "Kyros": "카이로스",
        "Kylros": "카이로스",
        "Crown Prince Noctis": "창궁의 검 녹티스",
        **EN_BANNER_FIXED,
    }
    en_terms.update(canonical_overrides)

    # Exact Korean Area & Dungeon titles (JP->KO and EN->KO)
    jp_area_titles_ko: dict[str, str] = {}
    for aid, ja in jp_area_raw.items():
        ko = v21_area_ko.get(aid, "")
        if ja and ko and ja != ko:
            jp_area_titles_ko[ja] = ko
    # Special Seal Room area 3063: FUNDAMENTAL FORCES -> 펀더멘털 포스
    jp_area_titles_ko["FUNDAMENTAL FORCES"] = "펀더멘털 포스"

    jp_dungeon_titles_ko: dict[str, str] = {}
    for did, dr in jp_dun_raw.items():
        ja = str(dr.get("G4L0YIB2", "")).strip()
        ko = str(v21_dun_ko.get(did, {}).get("G4L0YIB2", "")).strip()
        if ja and ko and ja != ko:
            jp_dungeon_titles_ko[ja] = ko

    gl_area_titles_ko: dict[str, str] = {}
    for aid, row in adm.get("areas", {}).items():
        en_t = str(row.get("en", "")).strip()
        ko_t = _clean_banner_title_ko(row.get("pure_ko") or row.get("display_ko") or "")
        if en_t and ko_t:
            gl_area_titles_ko[en_t] = ko_t
    # Apply vortex_5x5_manifest fallback (honoring canonical overrides)
    for st in v5.get("subtabs", []):
        for it in st.get("items", []):
            if it.get("source") == "GL":
                en_t = str(it.get("title_raw", "")).strip()
                ko_t = _clean_banner_title_ko(it.get("title_ko", ""))
                ko_t = ko_t.replace("근원의 힘", "펀더멘털 포스").replace("키로스", "카이로스")
                if en_t and ko_t and en_t not in gl_area_titles_ko:
                    gl_area_titles_ko[en_t] = ko_t

    gl_dungeon_titles_ko: dict[str, str] = {}
    for did, row in adm.get("dungeons", {}).items():
        en_t = str(row.get("en", "")).strip()
        ko_t = _clean_banner_title_ko(row.get("pure_ko") or row.get("ko") or "")
        if en_t and ko_t:
            gl_dungeon_titles_ko[en_t] = ko_t

    unified_glossary = {
        "schema_version": 1,
        "description": "Canonical unified JP->KO and EN->KO banner translation glossary for Exvius KR v0.2.1 (289 unique banners).",
        "canonical_locks": {
            "Fundamental Forces": "펀더멘털 포스",
            "Clash of Wills": "이계의 결전",
            "Chamber of the Vengeful": "복수의 방",
            "Charlotte": "샤를로트",
            "Kyros": "카이로스",
            "Crown Prince Noctis": "창궁의 검 녹티스",
            "ff8_kiros_unit_note": "jp_unit_names_ko.json 208002307='키로스&워드' (FF8 Kiros); GL CoW boss Kyros='카이로스' (40 refs in monsters_and_skills_ko.json + areas_dungeons_missions_ko.json).",
        },
        "preserved_ip_logos": sorted(PRESERVED_LOGOS_LOWER),
        "jp_banner_fixed": jp_fixed,
        "en_banner_fixed": EN_BANNER_FIXED,
        "en_unified_terms": en_terms,
        "jp_area_titles_ko": jp_area_titles_ko,
        "jp_dungeon_titles_ko": jp_dungeon_titles_ko,
        "gl_area_titles_ko": gl_area_titles_ko,
        "gl_dungeon_titles_ko": gl_dungeon_titles_ko,
        "reference_counts": {
            "jp_banner_fixed": len(jp_fixed),
            "en_banner_fixed": len(EN_BANNER_FIXED),
            "en_unified_terms": len(en_terms),
            "jp_unit_names_ko": len(jp_units),
            "jp_monster_names_ko": len(jp_monsters),
            "jp_area_titles_ko": len(jp_area_titles_ko),
            "gl_area_titles_ko": len(gl_area_titles_ko),
            "gl_dungeon_titles_ko": len(gl_dungeon_titles_ko),
        },
    }
    _atomic_write_json(UNIFIED_GLOSSARY_PATH, unified_glossary)
    print(f"[GLOSSARY] Wrote {UNIFIED_GLOSSARY_PATH} ({unified_glossary['reference_counts']})")

    # ------------------------------------------------------------------ #
    # 2. Group A: 180 untranslated Seal Room JP + 3 shared 1199 Rengoku = 183
    # ------------------------------------------------------------------ #
    native_ko_set = {p.name for p in (MAIN_REPO / "translations/banners-ko/native_cpk_ko").glob("*.png")}
    vortex_ko_set = {p.name for p in (MAIN_REPO / "translations/banners-ko/vortex_banner_ko").glob("*.png")}
    already_ko = native_ko_set | vortex_ko_set
    assert len(native_ko_set) == 575 and len(vortex_ko_set) == 284

    jp_raw_dir = MAIN_REPO / "build/out/vortex_season/cpk_dump/raw"
    SRC_SEAL_DIR.mkdir(parents=True, exist_ok=True)

    seal_by_file: dict[str, list[str]] = defaultdict(list)
    for aid, fn in jsr.SEAL_ART.items():
        seal_by_file[fn].append(aid)

    reused_overlap = sorted(fn for fn in seal_by_file if fn in already_ko)
    untrans_seal = sorted(fn for fn in seal_by_file if fn not in already_ko)
    assert len(reused_overlap) == 3, f"Expected 3 already-translated overlap seal banners, got {len(reused_overlap)}"
    assert len(untrans_seal) == 180, f"Expected 180 untranslated seal banners, got {len(untrans_seal)}"

    # Copy the 3 already-translated overlap banners into translations/banners-ko/seal_room_ko/ so seal_room_ko is complete
    seal_out_dir = BANNERS_KO_DIR / "seal_room_ko"
    seal_out_dir.mkdir(parents=True, exist_ok=True)
    for fn in reused_overlap:
        src_existing = MAIN_REPO / "translations/banners-ko/native_cpk_ko" / fn
        if not src_existing.is_file():
            src_existing = MAIN_REPO / "translations/banners-ko/vortex_banner_ko" / fn
        shutil.copy2(src_existing, seal_out_dir / fn)

    group_a_items: dict[str, dict] = {}
    group_a_files: list[str] = []

    for fn in untrans_seal:
        src_p = jp_raw_dir / fn
        assert src_p.is_file(), f"Missing JP seal banner source: {src_p}"
        dst_p = SRC_SEAL_DIR / fn
        shutil.copy2(src_p, dst_p)
        with Image.open(dst_p) as im:
            sz = [im.width, im.height]
        aids = sorted(seal_by_file[fn], key=int)
        # Prefer an area_id whose JP name is non-empty and localized
        chosen_aid = aids[0]
        area_ja = jp_area_raw.get(chosen_aid, "")
        area_ko = v21_area_ko.get(chosen_aid, "")
        if area_ja == "FUNDAMENTAL FORCES":
            area_ko = "펀더멘털 포스"
        for a in aids:
            if jp_area_raw.get(a) and v21_area_ko.get(a) and jp_area_raw.get(a) != v21_area_ko.get(a):
                chosen_aid = a
                area_ja = jp_area_raw[a]
                area_ko = v21_area_ko[a]
                break
        group_a_files.append(fn)
        group_a_items[fn] = {
            "name": fn,
            "kind": "seal_room",
            "area_ids": aids,
            "primary_area_id": chosen_aid,
            "src_path": str(dst_p.relative_to(ROOT)).replace("\\", "/"),
            "size": sz,
            "area_ja": area_ja,
            "area_ko": area_ko,
        }

    for rinfo in RENGOKU_3:
        fn = rinfo["name"]
        assert fn not in already_ko, f"Rengoku banner unexpectedly in already_ko: {fn}"
        assert fn not in group_a_items, f"Rengoku banner unexpectedly in seal list: {fn}"
        src_p = jp_raw_dir / fn
        assert src_p.is_file(), f"Missing Rengoku source: {src_p}"
        dst_p = SRC_SEAL_DIR / fn
        shutil.copy2(src_p, dst_p)
        with Image.open(dst_p) as im:
            sz = [im.width, im.height]
        group_a_files.append(fn)
        group_a_items[fn] = {
            "name": fn,
            "kind": "shared_1199_rengoku",
            "area_ids": [rinfo["area_id"]],
            "dungeon_id": rinfo["dungeon_id"],
            "src_path": str(dst_p.relative_to(ROOT)).replace("\\", "/"),
            "size": sz,
            "area_ja": rinfo["area_ja"],
            "area_ko": rinfo["area_ko"],
        }

    assert len(group_a_files) == 183, f"Expected 183 Group A files, got {len(group_a_files)}"
    assert not (set(group_a_files) & already_ko), "Group A overlaps already-translated banners!"

    manifest_a = {
        "group": "group_a_seal_183",
        "src_lang": "ja",
        "count": len(group_a_files),
        "seal_untranslated_count": 180,
        "shared_1199_rengoku_count": 3,
        "reused_overlap_copied_to_out_dir": reused_overlap,
        "out_dir": "translations/banners-ko/seal_room_ko",
        "work_dir": "build/out/v021_gl_events/banners_work/group_a_seal_183",
        "specs_path": "build/out/v021_gl_events/banners_work/seal_183_stage1_specs.json",
        "files": group_a_files,
        "items": group_a_items,
    }
    _atomic_write_json(MANIFEST_A_PATH, manifest_a)
    print(f"[GROUP A] Wrote {MANIFEST_A_PATH}: {len(group_a_files)} unique JP banners (0 overlap; {len(reused_overlap)} reused copied)")

    # ------------------------------------------------------------------ #
    # 3. Group B: 106 unique GL EN banners covering all 156 active non-CoW GL files
    # ------------------------------------------------------------------ #
    cpk_path = ROOT / "build/out/v021_gl_events/assets_pack/flat/spdungeon_gl.cpk"
    _, members, _ = read_cpk(cpk_path.read_bytes())
    cpk_data = {m["name"]: crilayla_decompress(m["body"]) for m in members}

    # Prefer unquantized RGBA event_art PNGs from exvius-data-010.zip so nano2.1 gets crisp inputs
    raw_event_data: dict[str, bytes] = {}
    with zipfile.ZipFile(GL_RELEASE / "exvius-data-010.zip") as z10:
        for inner in z10.namelist():
            if inner.startswith("native/en/sd/area/") and inner.endswith(".png"):
                raw_event_data[inner.rsplit("/", 1)[-1]] = z10.read(inner)

    active_served_gl: dict[str, dict] = {}
    active_cow_served: set[str] = set()
    for st in v5["subtabs"]:
        for it in st["items"]:
            if it["source"] == "GL":
                sid = str(it["served_area_id"])
                active_served_gl[sid] = it
                if st["coord"] == "4-3":
                    active_cow_served.add(sid)

    ev_by_area = re_ent["event_art_by_area"]
    synth_icon = {str(r["0HUPxDf1"]): str(r["qtkvrS60"]).strip() for r in re_ent.get("synthetic_F_ICON_MST", [])}

    def _icon_fn(ic: str) -> str | None:
        if not ic or ic == "0":
            return None
        if ic in synth_icon:
            return synth_icon[ic]
        r = v21_icon.get(ic) or gl_icon.get(ic)
        return str(r.get("qtkvrS60", "")).strip() if r else None

    used_gl_156: dict[str, list[dict]] = defaultdict(list)

    for sid, it in active_served_gl.items():
        if sid in active_cow_served:
            continue
        rid = str(it["raw_area_id"])
        adm_a = adm["areas"].get(rid, {})
        en_title = str(adm_a.get("en") or it["title_raw"]).strip()
        ko_title = _clean_banner_title_ko(adm_a.get("pure_ko") or it["title_ko"])
        ko_title = ko_title.replace("근원의 힘", "펀더멘털 포스").replace("키로스", "카이로스")

        efn = ev_by_area.get(rid)
        if efn and efn in cpk_data:
            used_gl_156[efn].append({"role": "ev_area", "raw_area_id": rid, "served_area_id": sid, "en": en_title, "ko": ko_title})
        for ar_src in (v21_area.get(sid, {}),):
            fn = _icon_fn(str(ar_src.get("0HUPxDf1", "")).strip())
            if fn and fn in cpk_data:
                used_gl_156[fn].append({"role": "area_icon", "raw_area_id": rid, "served_area_id": sid, "en": en_title, "ko": ko_title})
        for did, dr in v21_dun_ko.items():
            if str(dr.get("uv60hgDW", "")) == sid:
                adm_d = adm["dungeons"].get(did, {})
                d_en = str(adm_d.get("en") or gl_dun.get(did, {}).get("G4L0YIB2") or en_title).strip()
                d_ko = _clean_banner_title_ko(adm_d.get("pure_ko") or adm_d.get("ko") or dr.get("G4L0YIB2") or ko_title)
                for col in ("0HUPxDf1", "amG29ZFs"):
                    fn = _icon_fn(str(dr.get(col, "")).strip())
                    if fn and fn in cpk_data:
                        used_gl_156[fn].append({"role": "dun_icon", "raw_area_id": rid, "dungeon_id": did, "en": d_en, "ko": d_ko})

    # Shared JP areas containing 11 GL-only dungeons
    for aid in ("899", "902", "903", "904", "905", "909", "1199"):
        for did, dr in v21_dun_ko.items():
            if str(dr.get("uv60hgDW", "")) == aid and did not in jp_dun_raw:
                adm_d = adm["dungeons"].get(did, {})
                d_en = str(adm_d.get("en") or gl_dun.get(did, {}).get("G4L0YIB2") or "").strip()
                d_ko = _clean_banner_title_ko(adm_d.get("pure_ko") or adm_d.get("ko") or dr.get("G4L0YIB2") or "")
                for col in ("0HUPxDf1", "amG29ZFs"):
                    fn = _icon_fn(str(dr.get(col, "")).strip())
                    if fn and fn in cpk_data:
                        used_gl_156[fn].append({"role": "shared_dun_icon", "raw_area_id": aid, "dungeon_id": did, "en": d_en, "ko": d_ko})

    # Explicitly preserve Unit Intro Quest: Crown Prince Noctis banner (in spdungeon_gl.cpk)
    if "global_spd_bn_list_00091.png" not in used_gl_156 and "global_spd_bn_list_00091.png" in cpk_data:
        used_gl_156["global_spd_bn_list_00091.png"].append(
            {
                "role": "dun_icon",
                "raw_area_id": "992",
                "dungeon_id": "99201",
                "en": "Unit Intro Quest: Crown Prince Noctis",
                "ko": "창궁의 검 녹티스",
            }
        )

    assert len(used_gl_156) == 156, f"Expected 156 active non-CoW GL banners, got {len(used_gl_156)}"
    assert "global_spd_bn_list_00194.png" in used_gl_156
    assert "global_spd_bn_list_00091.png" in used_gl_156

    all_aliases = {**ALIAS_36_IDENTICAL, **ALIAS_14_ITS_BACK}
    assert len(ALIAS_36_IDENTICAL) == 36
    assert len(ALIAS_14_ITS_BACK) == 14
    assert len(all_aliases) == 50
    assert set(all_aliases.keys()).issubset(set(used_gl_156.keys()))
    assert set(all_aliases.values()).issubset(set(used_gl_156.keys()) - set(all_aliases.keys()))

    unique_gl_106 = sorted(set(used_gl_156.keys()) - set(all_aliases.keys()))
    assert len(unique_gl_106) == 106, f"Expected 106 unique GL banners, got {len(unique_gl_106)}"

    SRC_GL_DIR.mkdir(parents=True, exist_ok=True)
    group_b_items: dict[str, dict] = {}
    for fn in unique_gl_106:
        raw_bytes = raw_event_data.get(fn) or cpk_data[fn]
        dst_p = SRC_GL_DIR / fn
        im = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        im.save(dst_p, format="PNG")
        sz = [im.width, im.height]

        refs = used_gl_156[fn]
        # Prefer ev_area / area_icon for event_* banners, dun_icon for global_spd_bn_list_* dungeon sub-banners
        if fn.startswith("event_") or fn.startswith("Banner-"):
            primary = next((r for r in refs if r["role"] in ("ev_area", "area_icon")), refs[0])
        else:
            primary = next((r for r in refs if r["role"] in ("dun_icon", "shared_dun_icon")), refs[0])

        area_en = primary.get("en", "")
        area_ko = primary.get("ko", "")
        if fn == "global_spd_bn_list_00091.png":
            area_en = "Unit Intro Quest: Crown Prince Noctis"
            area_ko = "창궁의 검 녹티스"
        elif fn == "global_spd_bn_list_00194.png":
            area_en = "Clash of Wills"
            area_ko = "이계의 결전"

        item_entry = {
            "name": fn,
            "src_path": str(dst_p.relative_to(ROOT)).replace("\\", "/"),
            "size": sz,
            "area_en": area_en,
            "area_ko": area_ko,
            "source_quality": "raw_rgba_z10" if fn in raw_event_data else "spdungeon_gl_cpk",
            "refs": refs[:4],
        }
        if fn in GL_BANNER_OVERRIDES:
            item_entry["override_hint"] = GL_BANNER_OVERRIDES[fn]
        group_b_items[fn] = item_entry

    manifest_b = {
        "group": "group_b_gl_106",
        "src_lang": "en",
        "count": len(unique_gl_106),
        "total_active_non_cow_files_covered": 156,
        "aliases_pixel_identical_count": 36,
        "aliases_its_back_canonical_count": 14,
        "cow_base_banner": "global_spd_bn_list_00194.png",
        "cow_seasons_fed": 35,
        "out_dir": "translations/banners-ko/gl_events_ko",
        "work_dir": "build/out/v021_gl_events/banners_work/group_b_gl_106",
        "specs_path": "build/out/v021_gl_events/banners_work/gl_106_stage1_specs.json",
        "files": unique_gl_106,
        "items": group_b_items,
    }
    _atomic_write_json(MANIFEST_B_PATH, manifest_b)

    alias_doc = {
        "schema_version": 1,
        "total_active_non_cow_files": 156,
        "unique_canonical_files": 106,
        "alias_count": 50,
        "pixel_identical_count": 36,
        "its_back_canonical_count": 14,
        "cow_base_banner": {
            "canonical_file": "global_spd_bn_list_00194.png",
            "en": "Clash of Wills",
            "ko": "이계의 결전",
            "feeds_cow_season_banners": [f"cow_s{i:02d}_bn_list.png" for i in range(1, 36)],
        },
        "alias_to_canonical": dict(sorted(all_aliases.items())),
        "pixel_identical_36": dict(sorted(ALIAS_36_IDENTICAL.items())),
        "its_back_canonical_14": dict(sorted(ALIAS_14_ITS_BACK.items())),
        "all_156_active_files": sorted(used_gl_156.keys()),
    }
    _atomic_write_json(ALIAS_MAP_PATH, alias_doc)
    print(f"[GROUP B] Wrote {MANIFEST_B_PATH}: {len(unique_gl_106)} unique GL EN banners + {ALIAS_MAP_PATH} (156 total covered)")


def enforce_specs() -> None:
    """Post-enforce 100% terminology lock across all 289 Stage-1 specs (Group A 183 + Group B 106)."""
    ug = json.loads(UNIFIED_GLOSSARY_PATH.read_text(encoding="utf-8"))
    ma = json.loads(MANIFEST_A_PATH.read_text(encoding="utf-8"))
    mb = json.loads(MANIFEST_B_PATH.read_text(encoding="utf-8"))

    jp_fixed = {_norm_key(k): v for k, v in ug["jp_banner_fixed"].items()}
    jp_area_map = {_norm_key(k): v for k, v in ug["jp_area_titles_ko"].items()}
    jp_dun_map = {_norm_key(k): v for k, v in ug["jp_dungeon_titles_ko"].items()}

    en_fixed = {_norm_key(k).lower(): v for k, v in ug["en_banner_fixed"].items()}
    gl_area_map = {_norm_key(k).lower(): v for k, v in ug["gl_area_titles_ko"].items()}
    gl_dun_map = {_norm_key(k).lower(): v for k, v in ug["gl_dungeon_titles_ko"].items()}

    report = {
        "group_a": {"total": 0, "changes": [], "jp_leaks": []},
        "group_b": {"total": 0, "changes": [], "stripped_logos": [], "jp_leaks": []},
    }

    def _clamp_bbox(bb: dict) -> dict:
        x = round(max(0.0, min(98.0, float(bb.get("x", 0.0)))), 2)
        y = round(max(0.0, min(98.0, float(bb.get("y", 0.0)))), 2)
        w = round(max(1.0, min(100.0 - x, float(bb.get("w", 10.0)))), 2)
        h = round(max(1.0, min(100.0 - y, float(bb.get("h", 10.0)))), 2)
        return {"x": x, "y": y, "w": w, "h": h}

    # --- Group A (183 JP->KO) ---
    if SPECS_A_PATH.is_file():
        specs_a = json.loads(SPECS_A_PATH.read_text(encoding="utf-8"))
        report["group_a"]["total"] = len(specs_a)
        for fn in ma["files"]:
            assert fn in specs_a, f"Missing Group A Stage-1 spec: {fn}"
            info = ma["items"][fn]
            area_ja_n = _norm_key(info.get("area_ja", ""))
            area_ko = str(info.get("area_ko", "")).strip()
            lm = specs_a[fn].get("layout_map", {})
            for t in lm.get("texts", []):
                if isinstance(t.get("bbox"), dict):
                    t["bbox"] = _clamp_bbox(t["bbox"])
                ja_raw = str(t.get("ja", "")).strip()
                ja_n = _norm_key(ja_raw)
                old_ko = str(t.get("ko", "")).replace("・", "·").strip()
                new_ko = old_ko

                # 1. Exact fixed JP glossary
                if ja_n in jp_fixed:
                    new_ko = jp_fixed[ja_n]
                # 2. Exact match with manifest area_ja -> verbatim area_ko
                elif area_ja_n and ja_n == area_ja_n and area_ko:
                    new_ko = area_ko
                # 3. Exact match with JP F_AREA_MST / F_DUNGEON_MST
                elif ja_n in jp_area_map:
                    new_ko = jp_area_map[ja_n]
                elif ja_n in jp_dun_map:
                    new_ko = jp_dun_map[ja_n]

                # 4. Canonical term normalization inside Korean text
                new_ko = new_ko.replace("근원의 힘", "펀더멘털 포스")
                new_ko = re.sub(r"샬롯|샤를롯(?!트)", "샤를로트", new_ko)
                new_ko = new_ko.replace("・", "·").strip()

                if new_ko != old_ko:
                    t["ko"] = new_ko
                    report["group_a"]["changes"].append({"file": fn, "ja": ja_raw, "old": old_ko, "new": new_ko})
                else:
                    t["ko"] = old_ko

                if JP_RE.search(t["ko"]):
                    report["group_a"]["jp_leaks"].append({"file": fn, "ja": ja_raw, "ko": t["ko"]})

        _atomic_write_json(SPECS_A_PATH, specs_a)

    # --- Group B (106 EN->KO) ---
    if SPECS_B_PATH.is_file():
        specs_b = json.loads(SPECS_B_PATH.read_text(encoding="utf-8"))
        report["group_b"]["total"] = len(specs_b)
        for fn in mb["files"]:
            assert fn in specs_b, f"Missing Group B Stage-1 spec: {fn}"
            info = mb["items"][fn]
            area_en_n = _norm_key(info.get("area_en", "")).lower()
            area_ko = str(info.get("area_ko", "")).strip()
            lm = specs_b[fn].get("layout_map", {})
            keep_logos = list(lm.get("keep_logos") or [])
            kept_texts = []

            for t in lm.get("texts", []):
                if isinstance(t.get("bbox"), dict):
                    t["bbox"] = _clamp_bbox(t["bbox"])
                en_raw = str(t.get("en") or t.get("ja") or "").strip()
                t["en"] = en_raw
                en_n = _norm_key(en_raw).lower()

                # Strip preserved IP/franchise logos if Stage 1 accidentally included them
                if en_n in PRESERVED_LOGOS_LOWER or re.fullmatch(r"©\s*(?:square enix|sqex)\.?", en_n):
                    if en_raw not in keep_logos:
                        keep_logos.append(en_raw)
                    report["group_b"]["stripped_logos"].append({"file": fn, "en": en_raw})
                    continue

                old_ko = str(t.get("ko", "")).replace("・", "·").strip()
                new_ko = old_ko

                # 1. Hard-locked special banners
                if fn == "global_spd_bn_list_00194.png" and "clash of wills" in en_n:
                    new_ko = "이계의 결전"
                elif fn == "global_spd_bn_list_00091.png":
                    if "unit intro quest" in en_n:
                        new_ko = "유닛 체험 퀘스트"
                    elif "crown prince noctis" in en_n:
                        new_ko = "창궁의 검 녹티스"
                    elif en_n == "event":
                        new_ko = "이벤트"
                    elif "limit burst" in en_n:
                        new_ko = "CG 무비와 함께 새로운 리미트 버스트를 체험하자!"
                # 2. Fixed EN->KO banner badge/phrase dictionary (preserve multiline breaks if en had \n)
                elif en_n in en_fixed:
                    cand = en_fixed[en_n]
                    if "\n" not in en_raw or "\n" not in old_ko:
                        new_ko = cand
                # 3. Exact match with clean GL dungeon/area titles (only if no extra UI annotation/colon added)
                elif "\n" not in en_raw:
                    cand = gl_dun_map.get(en_n) or (area_ko if area_en_n and en_n == area_en_n else gl_area_map.get(en_n))
                    if cand:
                        extra_colon = (":" in cand and ":" not in en_raw)
                        extra_paren = ("(" in cand and "(" not in en_raw)
                        extra_bracket = ("[" in cand and "[" not in en_raw)
                        if not (extra_colon or extra_paren or extra_bracket):
                            # Keep Stage-1 if candidate is a completely different UI alias (e.g. '턴 챌린지 2021' vs '속성 턴 챌린지')
                            if not (en_n == "elemental turn challenge" and "속성" not in cand):
                                new_ko = cand

                # 4. Canonical term lock substitutions
                new_ko = new_ko.replace("의지의 격돌", "이계의 결전")
                new_ko = new_ko.replace("근원의 힘", "펀더멘털 포스")
                new_ko = re.sub(r"샬롯|샤를롯(?!트)", "샤를로트", new_ko)
                if "kyros" in en_n or "kylros" in en_n:
                    new_ko = new_ko.replace("키로스", "카이로스")
                new_ko = new_ko.replace("・", "·").strip()

                if new_ko != old_ko:
                    t["ko"] = new_ko
                    report["group_b"]["changes"].append({"file": fn, "en": en_raw, "old": old_ko, "new": new_ko})
                else:
                    t["ko"] = old_ko

                if JP_RE.search(t["ko"]):
                    report["group_b"]["jp_leaks"].append({"file": fn, "en": en_raw, "ko": t["ko"]})
                kept_texts.append(t)

            lm["texts"] = kept_texts
            lm["keep_logos"] = keep_logos
            specs_b[fn]["layout_map"] = lm

        _atomic_write_json(SPECS_B_PATH, specs_b)

    _atomic_write_json(AUDIT_REPORT_PATH, report)
    print(
        f"[ENFORCE] Group A: total={report['group_a']['total']}, fixed={len(report['group_a']['changes'])}, jp_leaks={len(report['group_a']['jp_leaks'])}"
    )
    print(
        f"[ENFORCE] Group B: total={report['group_b']['total']}, fixed={len(report['group_b']['changes'])}, stripped_logos={len(report['group_b']['stripped_logos'])}, jp_leaks={len(report['group_b']['jp_leaks'])}"
    )
    assert not report["group_a"]["jp_leaks"], f"JP leaks in Group A: {report['group_a']['jp_leaks'][:5]}"
    assert not report["group_b"]["jp_leaks"], f"JP leaks in Group B: {report['group_b']['jp_leaks'][:5]}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="Build glossary, extract 289 PNGs, write manifests & alias map")
    ap.add_argument("--enforce-specs", action="store_true", help="Run terminology post-enforcer on all 289 Stage-1 specs")
    args = ap.parse_args()
    if args.build:
        build_all()
    if args.enforce_specs:
        enforce_specs()
    if not args.build and not args.enforce_specs:
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
