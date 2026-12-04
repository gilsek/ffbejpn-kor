"""FFBE GL 155유닛 이식 한국어 번역 파이프라인 소스·용어집·GalTransl 입력 생성기.

기존 작업 파일은 일절 수정하지 않고, 오직 ``translations/gl-units-ko/`` 내부에만
산출물을 생성한다:

1. ``manifest.json``          — 전수 매핑(18개 마스터 표·누락 3표·누락 필드 전부,
                                원 GL ID ↔ 리매핑 최종 ID, 출처별 자동 확보 상태)
2. ``pretranslated_ko.json``  — 즉시 적용 가능한 확정 번역본 (155유닛 427행 (GL) 태그 포함,
                                187장비, 99마테리아, 69직업, 3작품, 10서브카테고리,
                                95 VC 발동조건, 93 VC BGM/경험치, 파라미터 메시지,
                                JP mst_ko·skills-ko·items-ko 자동 재활용분 전부)
3. ``Dict/gpt_dict.txt``      — GalTransl 영→한 통합 용어집 (CoW + 155유닛 + 187장비 +
                                99마테리아 + 69직업 + 전투/상태이상/속성/종족 + 자동매칭 스킬)
4. ``gt_input/*.json``        — 순수 미번역 영문 고유 문자열만 카테고리별 분할
                                (batch1_mechanics, batch2_items_vc, batch3_lore_quotes)
5. ``config.yaml``            — GalTransl 8.5.0 en2ko / ds-flash 설정 (GATEWAY_KEY 자리표시자)
6. ``name替换表.csv``          — GalTransl 화자명 치환표
7. ``translation_guideline.md`` — FFBE GL 영→한 번역 지침

실행:
  python -I -X utf8 translations/gl-units-ko/build_source.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
MODFIX_ROOT = Path(r"C:\Users\USER\Documents\Projects\ffbe_offline_modfix")

DECODED_DIR = MAIN_ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
TEXT_DIR = MAIN_ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "text_decoded"
KO_MST_DIR = MAIN_ROOT / "build" / "out" / "ko_names" / "mst_ko"
AUDIT_PATH = MAIN_ROOT / "build" / "out" / "audit" / "gl_port_deps_audit.json"
if not AUDIT_PATH.exists():
    AUDIT_PATH = ROOT / "build" / "out" / "audit" / "gl_port_deps_audit.json"

FFBEEQUIP_UNITS_KO = MODFIX_ROOT / "artifacts" / "ffbeequip-units_ko.json"
FFBEEQUIP_DATA_KO = MODFIX_ROOT / "artifacts" / "ffbeequip-data_ko.json"

sys.path.insert(0, str(ROOT / "build"))
import port_gl_units as P  # noqa: E402

HANGUL_RE = re.compile(r"[가-힣]")
JP_RE = re.compile(r"[ぁ-ゟ゠-ヿ一-鿿ｦ-ﾟ]")
INTERNAL_SUFFIX_RE = re.compile(r"\s+(?:BS|NV|NVA|NVX)$")
PARAM_MSG_RE = re.compile(r"MST_ABILITY_PARAM_MSG_\d+")
PROTECT_TAG_RE = re.compile(r"<(?!br\s*/?>)[^>]+>|\{[^{}]+\}|%(?:\d+\$)?[-+0-9.]*[sdfiu]")
SHOP_UNIT_RE = re.compile(r"^(\[NV\]|\d+★|NV)\s+(.+)$")
EN_DASH_KATA_RE = re.compile(r"(?<=[A-Za-z0-9])ー(?=[A-Za-z0-9])")

UNIT_DISPLAY_SUFFIX = " (GL)"
BLANK_TOKENS = {"", "<blank>", "none", "None", "null", "NULL"}


def norm_en(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def clean_internal_suffix(name: str) -> str:
    return INTERNAL_SUFFIX_RE.sub("", (name or "").strip()).strip()


def clean_text_whitespace(text: str) -> str:
    if not isinstance(text, str):
        return ""
    s = text.replace("\xa0", " ").replace("\uf8f0", " ")
    s = EN_DASH_KATA_RE.sub("—", s)
    return s.strip()


def wire_text(text: str, is_param_msg: bool = False) -> str:
    """네이티브 JSON 리더 및 Ha9G5sCS 구분자 계약 준수."""
    out = text.replace('"', "”").replace("\\", "＼")
    out = out.replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")
    if is_param_msg:
        out = out.replace(",", "‚").replace(":", "：").replace("@", "＠").replace("&", "＆")
    return out


def make_rid(category: str, source: str) -> str:
    h = hashlib.sha256(f"{category}\0{source}".encode("utf-8")).hexdigest()[:20]
    return f"gl_{h}"


def protect_for_gt(source: str) -> tuple[str, list[str]]:
    """<br>은 개행(\n)으로 변환하고, 색상 태그·변수는 __FFBE_NNN__으로 보호한다."""
    msg = re.sub(r"<br\s*/?>", "\n", source, flags=re.IGNORECASE)
    tokens: list[str] = []

    def _repl(match: re.Match[str]) -> str:
        tokens.append(match.group(0))
        return f"__FFBE_{len(tokens) - 1:03d}__"

    msg = PROTECT_TAG_RE.sub(_repl, msg)
    return msg, tokens


def load_ftext(filename: str) -> dict[str, str]:
    path = TEXT_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"F_TEXT file not found: {path}")
    out: dict[str, str] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            vals = obj.get("v") or []
            out[obj["key"]] = clean_text_whitespace(vals[0] if vals else "")
    return out


def load_ko_mst_table(table: str, tokens: dict[str, tuple[str, str]]) -> list[dict]:
    if table not in tokens:
        return []
    tok, key = tokens[table]
    path = next(KO_MST_DIR.glob(f"Ver*_{tok}.dat"), None)
    if path is None:
        return []
    rows, _ = P.decode_dat(path.read_bytes(), key)
    return rows


def valid_ko(text: str) -> bool:
    if not isinstance(text, str):
        return False
    s = text.strip()
    if not s or JP_RE.search(s):
        return False
    return bool(HANGUL_RE.search(s))


def build_jp_en_to_ko_bridges(tokens: dict[str, tuple[str, str]], ftext_cache: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    """JP 마스터 ID를 연결고리로 F_TEXT 영문 ↔ ko_names/mst_ko 한글 정확한 1:1 대조표를 만든다."""
    specs = [
        ("ability_name", "F_ABILITY_MST", "Ga5V42LZ", "G4L0YIB2", "F_TEXT_ABILITY_NAME.ndjson", "MST_ABILITY_NAME_"),
        ("ability_desc", "F_ABILITY_EXPLAIN_MST", "Ga5V42LZ", "T7aEx3Mj", "F_TEXT_ABILITY_EXPLAIN_SHORT.ndjson", "MST_ABILITY_SHORTDESCRIPTION_"),
        ("magic_name", "F_MAGIC_MST", "QV1HE7Wq", "G4L0YIB2", "F_TEXT_MAGIC_NAME.ndjson", "MST_MAGIC_NAME_"),
        ("magic_desc", "F_MAGIC_EXPLAIN_MST", "QV1HE7Wq", "T7aEx3Mj", "F_TEXT_MAGIC_EXPLAIN_SHORT.ndjson", "MST_MAGIC_SHORTDESCRIPTION_"),
        ("lb_name", "F_LIMITBURST_MST", "PR2HIc71", "G4L0YIB2", "F_TEXT_LIMIT_BURST_NAME.ndjson", "MST_LIMITBURST_NAME_"),
        ("lb_desc", "F_LIMITBURST_MST", "PR2HIc71", "6uvHX2JG", "F_TEXT_LIMIT_BURST_DES.ndjson", "MST_LIMITBURST_DESCRIPTION_"),
        ("equip_short", "F_EQUIP_ITEM_EXPLAIN_MST", "J1YX9kmM", "T7aEx3Mj", "F_TEXT_ITEM_EQUIP_SHORT.ndjson", "MST_EQUIP_ITEM_SHORTDESCRIPTION_"),
        ("equip_long", "F_EQUIP_ITEM_EXPLAIN_MST", "J1YX9kmM", "VC9F3eJn", "F_TEXT_ITEM_EQUIP_LONG.ndjson", "MST_EQUIP_ITEM_LONGDESCRIPTION_"),
        ("vc_name", "F_VISION_CARD_MST", "5giCMUd2", "G4L0YIB2", "F_TEXT_VISION_CARD_NAME.ndjson", "MST_VISION_CARD_NAME_"),
        ("vc_mix", "F_VISION_CARD_EXPLAIN_MST", "5giCMUd2", "J5QKLzW7", "F_TEXT_VISION_CARD_MIX.ndjson", "MST_VISION_CARD_MIX_"),
        ("job_name", "F_JOB_MST", "IWv3u1xX", "G4L0YIB2", "F_TEXT_JOB_NAME.ndjson", "MST_JOB_NAME_"),
    ]

    _BRIDGE_PLACEHOLDER_RE = re.compile(
        r"특정\s*효과|무작위\s*효과|랜덤\s*효과|일정\s*효과|어떤\s*효과|임의의\s*효과"
    )
    _KILLER_KO_WORDS = ("킬러", "계 몬스터", "계 적")
    _KILLER_EN_WORDS = (
        "killer", "man-eater", "beast", "bird", "aquatic", "demon", "human",
        "machina", "machine", "dragon", "fairy", "fairies", "spirit", "insect",
        "bug", "stone", "plant", "reaper", "undead", "avian",
    )

    def _is_bridge_pair_safe(en: str, ko: str, is_desc: bool, is_sublimation: bool = False) -> bool:
        if _BRIDGE_PLACEHOLDER_RE.search(ko):
            return False
        en_clean = re.sub(r"<color=[^>]+>|</color>", "", en)
        ko_clean = re.sub(r"<color=[^>]+>|</color>", "", ko)
        en_low = en_clean.lower()

        en_pcts = set(re.findall(r"(\d+)\s*%", en_clean))
        ko_pcts = set(re.findall(r"(\d+)\s*%", ko_clean))
        ko_nums = set(re.findall(r"\d+", ko_clean))

        extra_ko_pcts = ko_pcts - en_pcts
        if "nullify" in en_low and extra_ko_pcts == {"100"}:
            extra_ko_pcts = set()
        if extra_ko_pcts:
            return False

        for p in en_pcts:
            if p not in ko_pcts and not (is_sublimation and p in ko_nums):
                return False

        if is_desc:
            if "magic damage" in en_low and "물리" in ko_clean and "마법" not in ko_clean and "물/마" not in ko_clean:
                return False
            if "physical damage" in en_low and "마법" in ko_clean and "물리" not in ko_clean and "물/마" not in ko_clean:
                return False
            if any(w in ko_clean for w in _KILLER_KO_WORDS) and not any(w in en_low for w in _KILLER_EN_WORDS):
                return False
        return True

    def _select_unambiguous(votes: dict[str, Counter[str]], is_desc: bool, is_sublimation: bool = False) -> dict[str, str]:
        out: dict[str, str] = {}
        for en, cnt in votes.items():
            best_ko, best_n = cnt.most_common(1)[0]
            if not _is_bridge_pair_safe(en, best_ko, is_desc=is_desc, is_sublimation=is_sublimation):
                continue
            if is_desc and len(cnt) > 1:
                # 영문이 physical/magic/hybrid를 명시하지 않는데 JP가 물리/마법으로 갈리면 자동 재활용 차단
                en_low = en.lower()
                has_phys = any("물리" in k for k in cnt)
                has_mag = any("마법" in k for k in cnt)
                if has_phys and has_mag and not any(w in en_low for w in ("physical", "magic", "hybrid")):
                    continue
            out[en] = best_ko
        return out

    bridges: dict[str, dict[str, str]] = {}
    desc_buckets = {"ability_desc", "magic_desc", "lb_desc", "equip_short", "equip_long"}
    for bucket, table, pk, col, ft_file, ft_pref in specs:
        ft = ftext_cache[ft_file]
        rows = load_ko_mst_table(table, tokens)
        votes: dict[str, Counter[str]] = defaultdict(Counter)
        for row in rows:
            rid = str(row.get(pk, ""))
            ko = clean_text_whitespace(row.get(col, ""))
            en = ft.get(ft_pref + rid, "")
            if not en or en in BLANK_TOKENS or not ko:
                continue
            # 순수 능력치 표기(HP+10% 등)는 한글이 없어도 재사용 허용
            is_stat_only = bool(re.fullmatch(r"(?:HP|MP|ATK|DEF|MAG|SPR|LB|EXP)(?:\s*[+\-]\d+(?:\.\d+)?%?)?", en))
            if not is_stat_only and not valid_ko(ko):
                continue
            if JP_RE.search(ko):
                continue
            # 색상 태그 개수가 일치하는 항목만 채택
            if len(re.findall(r"<color=", en)) != len(re.findall(r"<color=", ko)):
                continue
            votes[en][ko] += 1
        bridges[bucket] = _select_unambiguous(votes, is_desc=(bucket in desc_buckets))

    # F_SUBLIMATION_RECIPE_MST (oV3yjI6u & 47s39AqP)
    ft_sub = ftext_cache["F_TEXT_SUBLIMATION_EXPLAIN.ndjson"]
    sub_votes: dict[str, Counter[str]] = defaultdict(Counter)
    for row in load_ko_mst_table("F_SUBLIMATION_RECIPE_MST", tokens):
        sid = str(row.get("SJ56uhz2", ""))
        for col, pref in (("oV3yjI6u", "MST_SUBLIMATION_BEFORE_EXPLAIN_"),
                          ("47s39AqP", "MST_SUBLIMATION_AFTER_EXPLAIN_")):
            en = ft_sub.get(pref + sid, "")
            ko = clean_text_whitespace(row.get(col, ""))
            if not en or en in BLANK_TOKENS or not valid_ko(ko):
                continue
            if len(re.findall(r"<color=", en)) != len(re.findall(r"<color=", ko)):
                continue
            sub_votes[en][ko] += 1
    bridges["sublimation"] = _select_unambiguous(sub_votes, is_desc=True, is_sublimation=True)

    # 교차 재사용 풀 (동일 영문 설명/명칭을 가진 어빌리티·LB 간 — 마법 설명은 별도 magic_desc만 사용)
    desc_cross: dict[str, str] = {}
    for b in ("ability_desc", "lb_desc", "sublimation"):
        for en, ko in bridges[b].items():
            desc_cross.setdefault(en, ko)
    bridges["combat_desc_cross"] = desc_cross

    name_cross: dict[str, str] = {}
    for b in ("ability_name", "magic_name", "lb_name"):
        for en, ko in bridges[b].items():
            name_cross.setdefault(en, ko)
    bridges["combat_name_cross"] = name_cross

    # 기존 translations/skills-ko 및 items-ko의 일본어 원문→한국어 번역 풀 (GL 원시 필드가 일본어 원문인 경우 보조 대조용)
    jp_to_ko: dict[str, str] = {}
    for rel in ("translations/skills-ko", "translations/items-ko"):
        mdir = ROOT / rel
        if not (mdir / "manifest.json").exists() or not (mdir / "translated.json").exists():
            continue
        man = json.loads((mdir / "manifest.json").read_text(encoding="utf-8-sig"))
        tr = json.loads((mdir / "translated.json").read_text(encoding="utf-8-sig"))
        for rec in man.get("records", []):
            ko = tr.get(rec["ffbe_id"])
            if ko and valid_ko(ko):
                jp_to_ko.setdefault(rec["source"], ko)
    bridges["jp_skills_items_ko"] = jp_to_ko
    return bridges


def resolve_unit_ko(
    uid: str,
    en_name: str,
    ffbe_units: dict[str, dict],
    ffbe_by_p7: dict[str, list[tuple[str, dict]]],
    late_31: dict[str, dict],
) -> tuple[str, str]:
    """(순수 한국어명, 출처 태그) 반환."""
    p7 = uid[:7]
    if p7 in late_31:
        entry = late_31[p7]
        if entry.get("bs_uid") == uid and entry.get("bs_ko"):
            return entry["bs_ko"], "glossary_late_31"
        return entry["ko"], "glossary_late_31"

    # 1순위: ffbeequip-units_ko.json (정확한 uid + wikiEntry 검증으로 JP 충돌 오염 차단)
    if uid in ffbe_units:
        info = ffbe_units[uid]
        we = (info.get("wikiEntry") or "").replace("_", " ")
        if norm_en(we) == norm_en(en_name) or p7 not in P.PREFIX_REMAP:
            return clean_internal_suffix(info["name"]), "ffbeequip_units_ko"

    if p7 in ffbe_by_p7:
        for _, info in ffbe_by_p7[p7]:
            we = (info.get("wikiEntry") or "").replace("_", " ")
            if norm_en(we) == norm_en(en_name):
                return clean_internal_suffix(info["name"]), "ffbeequip_units_ko"
        for _, info in ffbe_by_p7[p7]:
            if HANGUL_RE.search(info.get("name", "")):
                return clean_internal_suffix(info["name"]), "ffbeequip_units_ko"
        return clean_internal_suffix(ffbe_by_p7[p7][0][1]["name"]), "ffbeequip_units_ko"

    raise ValueError(f"Unresolved GL unit: {uid} ({en_name})")


def main() -> None:
    glossary = json.loads((HERE / "glossary_ko.json").read_text(encoding="utf-8"))
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    selected_prefixes = set(audit["target_prefixes"])
    selected_unit_ids = set(audit["target_unit_ids"])

    # F_TEXT 파일 일괄 로드
    ftext_files = [
        "F_TEXT_UNITS_NAME.ndjson",
        "F_TEXT_JOB_NAME.ndjson",
        "F_TEXT_UNIT_DESCRIPTION.ndjson",
        "F_TEXT_UNIT_FUSION.ndjson",
        "F_TEXT_UNIT_EVO.ndjson",
        "F_TEXT_UNIT_SUMMON.ndjson",
        "F_TEXT_UNIT_AFFINITY.ndjson",
        "F_TEXT_UNIT_EXPLAIN_SHOP.ndjson",
        "F_TEXT_LIMIT_BURST_NAME.ndjson",
        "F_TEXT_LIMIT_BURST_DES.ndjson",
        "F_TEXT_ABILITY_NAME.ndjson",
        "F_TEXT_ABILITY_EXPLAIN_SHORT.ndjson",
        "F_TEXT_ABILITY_PARAM_MSG.ndjson",
        "F_TEXT_ITEM_EQUIP_NAME.ndjson",
        "F_TEXT_ITEM_EQUIP_SHORT.ndjson",
        "F_TEXT_ITEM_EQUIP_LONG.ndjson",
        "F_TEXT_MAGIC_NAME.ndjson",
        "F_TEXT_MAGIC_EXPLAIN_SHORT.ndjson",
        "F_TEXT_MATERIA_NAME.ndjson",
        "F_TEXT_NV_UNIT_CLASS_UP.ndjson",
        "F_TEXT_VISION_CARD_NAME.ndjson",
        "F_TEXT_VISION_CARD_EXPLAIN_SHORT.ndjson",
        "F_TEXT_VISION_CARD_EXPLAIN_LONG.ndjson",
        "F_TEXT_VISION_CARD_DICTIONARY.ndjson",
        "F_TEXT_VISION_CARD_MIX.ndjson",
        "F_TEXT_VISION_CARD_SUMMON.ndjson",
        "F_TEXT_VISION_CARD_SHOP.ndjson",
        "F_TEXT_VISION_CARD_BGM.ndjson",
        "F_TEXT_VISION_CARD_ABILITY_ACT_COND.ndjson",
        "F_TEXT_SUBLIMATION_EXPLAIN.ndjson",
        "F_TEXT_GAME_TITLE_NAME.ndjson",
        "F_TEXT_UNIT_SUB_CATEGORY_NAME.ndjson",
    ]
    ft = {fn: load_ftext(fn) for fn in ftext_files}

    # 공식 FFBE Equip KO 로드
    ffbe_units: dict[str, dict] = json.loads(FFBEEQUIP_UNITS_KO.read_text(encoding="utf-8"))
    ffbe_by_p7: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for uid, info in ffbe_units.items():
        ffbe_by_p7[str(uid)[:7]].append((str(uid), info))

    ffbe_data: list[dict] = json.loads(FFBEEQUIP_DATA_KO.read_text(encoding="utf-8"))
    ffbe_data_by_id = {str(x["id"]): x for x in ffbe_data}

    # GL / JP 마스터 로드 및 port_gl_units와 동일한 의존성 폐포 계산
    masters = P.Masters(DECODED_DIR)
    gl = {t: masters.rows(t, gl=True) for t in P.PORT_TABLES}
    jp = {t: masters.rows(t, gl=False) for t in P.PORT_TABLES}
    for extra in ("F_JOB_MST", "F_EQUIP_ITEM_EXPLAIN_MST", "F_MAGIC_EXPLAIN_MST"):
        gl[extra] = masters.rows(extra, gl=True)
        jp[extra] = masters.rows(extra, gl=False)

    vc_gl = {str(r.get("5giCMUd2")) for r in gl["F_VISION_CARD_MST"]}
    vc_jp = {str(r.get("5giCMUd2")) for r in jp["F_VISION_CARD_MST"]}
    gl_only_vcs = {v for v in vc_gl - vc_jp if v[:7] in selected_prefixes}
    reached = P.compute_closure(gl, selected_prefixes, selected_unit_ids, set(P.PREFIX_REMAP), gl_only_vcs)

    # 어빌리티 리매핑(281건) 계산
    jp_ability_cols = list(jp["F_ABILITY_MST"][0].keys())
    reached_ab_ids = {
        str(r["Ga5V42LZ"]) for r in gl["F_ABILITY_MST"]
        if P.row_key("F_ABILITY_MST", r) in reached["F_ABILITY_MST"]
    }
    _, ability_old_to_new, _, _, _ = P.merge_abilities(
        gl["F_ABILITY_MST"], jp["F_ABILITY_MST"], reached_ab_ids, jp_ability_cols
    )

    # JP mst_ko ↔ F_TEXT 영한 브리지 구축
    tokens = P.token_manifest()
    bridges = build_jp_en_to_ko_bridges(tokens, ft)

    # 수집 컨테이너
    locations: list[dict] = []
    records: dict[str, dict] = {}
    resolved_by_rid: dict[str, dict] = {}
    pretranslated: dict[str, dict[str, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))
    placeholder_clears: dict[str, dict[str, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))
    table_stats: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    # 유닛 영문명 -> 순수 한글명 맵 (상점 설명 '5★ White Knight Noel' 등 자동 매칭 & 용어집용)
    unit_en_to_ko: dict[str, str] = {}
    equip_en_to_ko: dict[str, str] = {}
    materia_en_to_ko: dict[str, str] = {}
    job_en_to_ko: dict[str, str] = {}

    def register(
        table: str,
        orig_id: str,
        final_id: str,
        field: str,
        en_source: str,
        gt_group: str,
        ko_value: str | None = None,
        ko_source: str | None = None,
        extra: dict | None = None,
    ) -> None:
        src = clean_text_whitespace(en_source)
        if not src or src in BLANK_TOKENS:
            return
        # batch 그룹 구분용 키 (동일 영문이라도 combat vs lore 분리 유지)
        rid = make_rid(gt_group, src)
        loc = {
            "table": table,
            "orig_id": orig_id,
            "final_id": final_id,
            "field": field,
            "source_en": src,
            "translation_id": rid,
            "group": gt_group,
        }
        if extra:
            loc.update(extra)
        locations.append(loc)
        table_stats[table]["items"] += 1

        if rid not in records:
            msg, prot_tokens = protect_for_gt(src)
            records[rid] = {
                "ffbe_id": rid,
                "source_en": src,
                "message": msg,
                "tokens": prot_tokens,
                "group": gt_group,
                "tables": [table],
            }
        elif table not in records[rid]["tables"]:
            records[rid]["tables"].append(table)

        if ko_value is not None:
            is_pm = (field == "Ha9G5sCS")
            wired = wire_text(ko_value, is_param_msg=is_pm)
            if rid not in resolved_by_rid:
                resolved_by_rid[rid] = {"ko": wired, "source": ko_source or "auto"}
            table_stats[table]["auto_resolved"] += 1
            table_stats[table][f"src:{ko_source}"] += 1
            if field == "Ha9G5sCS" and extra and "param_key" in extra:
                pretranslated[table][final_id][extra["param_key"]] = wired
            else:
                pretranslated[table][final_id][field] = wired
        else:
            table_stats[table]["needs_ai"] += 1

    # -----------------------------------------------------------------------
    # 1. F_UNIT_MST (427행, 155캐릭터)
    # -----------------------------------------------------------------------
    late_31 = glossary["late_31_units"]
    ported_units = sorted(
        [r for r in gl["F_UNIT_MST"] if str(r["3HriTp6B"]) in selected_unit_ids],
        key=lambda r: str(r["3HriTp6B"]),
    )
    unit_summary_rows: list[dict] = []
    for row in ported_units:
        orig_uid = str(row["3HriTp6B"])
        final_uid = P.remap_prefix_value(orig_uid)
        en = ft["F_TEXT_UNITS_NAME.ndjson"].get("MST_UNIT_NAME_" + orig_uid) or clean_internal_suffix(row.get("G4L0YIB2", ""))
        ko_pure, ko_src = resolve_unit_ko(orig_uid, en, ffbe_units, ffbe_by_p7, late_31)
        ko_display = ko_pure if ko_pure.endswith(UNIT_DISPLAY_SUFFIX) else (ko_pure + UNIT_DISPLAY_SUFFIX)
        unit_en_to_ko[en] = ko_pure
        register("F_UNIT_MST", orig_uid, final_uid, "G4L0YIB2", en, "units", ko_value=ko_display, ko_source=ko_src,
                 extra={"ko_pure": ko_pure})
        unit_summary_rows.append({
            "prefix": orig_uid[:7], "orig_uid": orig_uid, "final_uid": final_uid,
            "en": en, "ko_pure": ko_pure, "ko_display": ko_display, "source": ko_src,
        })

    # -----------------------------------------------------------------------
    # 2. F_UNIT_EXPLAIN_MST (427행 × 6컬럼)
    # -----------------------------------------------------------------------
    ue_col_specs = [
        ("fYhnz5N9", "F_TEXT_UNIT_DESCRIPTION.ndjson", "MST_UNIT_EXPLAIN_DESCRIPTION_"),
        ("J5QKLzW7", "F_TEXT_UNIT_FUSION.ndjson", "MST_UNIT_EXPLAIN_FUSION_"),
        ("SAh4cnW2", "F_TEXT_UNIT_EVO.ndjson", "MST_UNIT_EXPLAIN_EVOLUTION_"),
        ("BGWpF0i2", "F_TEXT_UNIT_SUMMON.ndjson", "MST_UNIT_EXPLAIN_SUMMON_"),
        ("Q1d8m7yt", "F_TEXT_UNIT_AFFINITY.ndjson", "MST_UNIT_EXPLAIN_AFFINITY_"),
        ("ShTbN3q9", "F_TEXT_UNIT_EXPLAIN_SHOP.ndjson", "MST_UNIT_EXPLAIN_SHOP_"),
    ]
    ported_ue = sorted(
        [r for r in gl["F_UNIT_EXPLAIN_MST"] if str(r["3HriTp6B"]) in selected_unit_ids],
        key=lambda r: str(r["3HriTp6B"]),
    )
    for row in ported_ue:
        orig_uid = str(row["3HriTp6B"])
        final_uid = P.remap_prefix_value(orig_uid)
        for col, ft_file, pref in ue_col_specs:
            en = ft[ft_file].get(pref + orig_uid, "")
            if not en or en in BLANK_TOKENS:
                continue
            ko_val, ko_src = None, None
            if col == "ShTbN3q9":
                m = SHOP_UNIT_RE.match(en)
                if m and m.group(2) in unit_en_to_ko:
                    ko_val = f"{m.group(1)} {unit_en_to_ko[m.group(2)]}"
                    ko_src = "unit_shop_rule"
                elif en in unit_en_to_ko:
                    ko_val = unit_en_to_ko[en]
                    ko_src = "unit_shop_rule"
            register("F_UNIT_EXPLAIN_MST", orig_uid, final_uid, col, en, "lore_quotes", ko_value=ko_val, ko_source=ko_src)

    # -----------------------------------------------------------------------
    # 3. F_JOB_MST (누락 표 1 — GL 전용 69직업)
    # -----------------------------------------------------------------------
    jp_job_ids = {str(r["IWv3u1xX"]) for r in jp["F_JOB_MST"]}
    gl_job_by_id = {str(r["IWv3u1xX"]): r for r in gl["F_JOB_MST"]}
    ref_job_ids = sorted({
        str(r.get("IWv3u1xX", "")) for r in ported_units
        if str(r.get("IWv3u1xX", "")) and str(r.get("IWv3u1xX", "")) not in jp_job_ids
    })
    gl_69_jobs = glossary["gl_69_jobs"]
    missing_jobs_in_gl_table: list[str] = []
    for jid in ref_job_ids:
        if jid not in gl_job_by_id:
            missing_jobs_in_gl_table.append(jid)
            continue
        raw_en = clean_text_whitespace(gl_job_by_id[jid].get("G4L0YIB2", ""))
        en = ft["F_TEXT_JOB_NAME.ndjson"].get("MST_JOB_NAME_" + jid) or raw_en
        ko_val = gl_69_jobs[jid]["ko"]
        ko_src = "jp_mst_ko_bridge" if en in bridges["job_name"] and bridges["job_name"][en] == ko_val else "glossary_jobs"
        job_en_to_ko[en] = ko_val
        register("F_JOB_MST", jid, jid, "G4L0YIB2", en, "jobs", ko_value=ko_val, ko_source=ko_src)

    # -----------------------------------------------------------------------
    # 4. F_EQUIP_ITEM_MST (187행) & F_EQUIP_ITEM_EXPLAIN_MST (누락 표 2 — 187행)
    # -----------------------------------------------------------------------
    jp_eq_ids = {str(r["J1YX9kmM"]) for r in jp["F_EQUIP_ITEM_MST"]}
    ported_eqs = sorted(
        [r for r in gl["F_EQUIP_ITEM_MST"]
         if P.row_key("F_EQUIP_ITEM_MST", r) in reached["F_EQUIP_ITEM_MST"]
         and str(r["J1YX9kmM"]) not in jp_eq_ids],
        key=lambda r: str(r["J1YX9kmM"]),
    )
    rem_45_eq = glossary["remaining_45_equips"]
    for row in ported_eqs:
        eid = str(row["J1YX9kmM"])
        en = ft["F_TEXT_ITEM_EQUIP_NAME.ndjson"].get("MST_EQUIP_ITEM_NAME_" + eid) or clean_text_whitespace(row.get("G4L0YIB2", ""))
        ffbe_entry = ffbe_data_by_id.get(eid)
        if ffbe_entry and HANGUL_RE.search(ffbe_entry.get("name", "")):
            ko_val, ko_src = clean_text_whitespace(ffbe_entry["name"]), "ffbeequip_data_ko"
        elif eid in rem_45_eq:
            ko_val, ko_src = rem_45_eq[eid]["ko"], "glossary_equips"
        else:
            raise ValueError(f"Unresolved equip: {eid} ({en})")
        equip_en_to_ko[en] = ko_val
        register("F_EQUIP_ITEM_MST", eid, eid, "G4L0YIB2", en, "items_names", ko_value=ko_val, ko_source=ko_src)

        # F_EQUIP_ITEM_EXPLAIN_MST (T7aEx3Mj short, VC9F3eJn long)
        for col, ft_file, pref, br_key in (
            ("T7aEx3Mj", "F_TEXT_ITEM_EQUIP_SHORT.ndjson", "MST_EQUIP_ITEM_SHORTDESCRIPTION_", "equip_short"),
            ("VC9F3eJn", "F_TEXT_ITEM_EQUIP_LONG.ndjson", "MST_EQUIP_ITEM_LONGDESCRIPTION_", "equip_long"),
        ):
            ex_en = ft[ft_file].get(pref + eid, "")
            if not ex_en or ex_en in BLANK_TOKENS:
                continue
            ko_ex = bridges[br_key].get(ex_en)
            register("F_EQUIP_ITEM_EXPLAIN_MST", eid, eid, col, ex_en, "items_vc",
                     ko_value=ko_ex, ko_source="jp_mst_ko_bridge" if ko_ex else None)

    # -----------------------------------------------------------------------
    # 5. F_MATERIA_MST (99행)
    # -----------------------------------------------------------------------
    jp_mat_ids = {str(r["H5jBL0Vf"]) for r in jp["F_MATERIA_MST"]}
    ported_mats = sorted(
        [r for r in gl["F_MATERIA_MST"]
         if P.row_key("F_MATERIA_MST", r) in reached["F_MATERIA_MST"]
         and str(r["H5jBL0Vf"]) not in jp_mat_ids],
        key=lambda r: str(r["H5jBL0Vf"]),
    )
    rem_24_mat = glossary["remaining_24_materias"]
    for row in ported_mats:
        mid = str(row["H5jBL0Vf"])
        en = ft["F_TEXT_MATERIA_NAME.ndjson"].get("MST_MATERIA_NAME_" + mid) or clean_text_whitespace(row.get("G4L0YIB2", ""))
        ffbe_entry = ffbe_data_by_id.get(mid)
        if ffbe_entry and HANGUL_RE.search(ffbe_entry.get("name", "")):
            ko_val, ko_src = clean_text_whitespace(ffbe_entry["name"]), "ffbeequip_data_ko"
        elif mid in rem_24_mat:
            ko_val, ko_src = rem_24_mat[mid]["ko"], "glossary_materias"
        else:
            raise ValueError(f"Unresolved materia: {mid} ({en})")
        materia_en_to_ko[en] = ko_val
        register("F_MATERIA_MST", mid, mid, "G4L0YIB2", en, "items_names", ko_value=ko_val, ko_source=ko_src)

    # -----------------------------------------------------------------------
    # 6. F_MAGIC_MST (27행) & F_MAGIC_EXPLAIN_MST (누락 표 3 — 27행)
    # -----------------------------------------------------------------------
    jp_mg_ids = {str(r["QV1HE7Wq"]) for r in jp["F_MAGIC_MST"]}
    ported_mgs = sorted(
        [r for r in gl["F_MAGIC_MST"]
         if P.row_key("F_MAGIC_MST", r) in reached["F_MAGIC_MST"]
         and str(r["QV1HE7Wq"]) not in jp_mg_ids],
        key=lambda r: str(r["QV1HE7Wq"]),
    )
    for row in ported_mgs:
        mid = str(row["QV1HE7Wq"])
        en_name = ft["F_TEXT_MAGIC_NAME.ndjson"].get("MST_MAGIC_NAME_" + mid) or clean_text_whitespace(row.get("G4L0YIB2", ""))
        ko_n = bridges["magic_name"].get(en_name) or bridges["combat_name_cross"].get(en_name)
        register("F_MAGIC_MST", mid, mid, "G4L0YIB2", en_name, "mechanics",
                 ko_value=ko_n, ko_source="jp_mst_ko_bridge" if ko_n else None)

        en_desc = ft["F_TEXT_MAGIC_EXPLAIN_SHORT.ndjson"].get("MST_MAGIC_SHORTDESCRIPTION_" + mid, "")
        if en_desc and en_desc not in BLANK_TOKENS:
            # 마법 설명은 물리 어빌리티와 오매칭을 막기 위해 magic_desc만 직접 참조
            ko_d = bridges["magic_desc"].get(en_desc)
            register("F_MAGIC_EXPLAIN_MST", mid, mid, "T7aEx3Mj", en_desc, "mechanics",
                     ko_value=ko_d, ko_source="jp_mst_ko_bridge" if ko_d else None)

    # -----------------------------------------------------------------------
    # 7. F_ABILITY_MST (7,068행) & F_ABILITY_EXPLAIN_MST (7,066행)
    # -----------------------------------------------------------------------
    jp_ab_ids = {str(r["Ga5V42LZ"]) for r in jp["F_ABILITY_MST"]}
    gl_ab_by_id = {str(r["Ga5V42LZ"]): r for r in gl["F_ABILITY_MST"]}
    gl_ab_ex_by_id = {str(r["Ga5V42LZ"]): r for r in gl["F_ABILITY_EXPLAIN_MST"]}
    jp_ab_ex_ids = {str(r["Ga5V42LZ"]) for r in jp["F_ABILITY_EXPLAIN_MST"]}
    param_msgs_gloss = glossary["ability_param_msgs"]

    ported_ab_orig_ids = sorted(
        [aid for aid in reached_ab_ids if aid in gl_ab_by_id and (aid not in jp_ab_ids or aid in ability_old_to_new)],
        key=lambda x: (len(x), x),
    )
    for orig_aid in ported_ab_orig_ids:
        final_aid = ability_old_to_new.get(orig_aid, orig_aid)
        row = gl_ab_by_id[orig_aid]
        en_name = ft["F_TEXT_ABILITY_NAME.ndjson"].get("MST_ABILITY_NAME_" + orig_aid) or clean_text_whitespace(row.get("G4L0YIB2", ""))
        ko_n = None
        ko_src = None
        if en_name:
            if en_name in bridges["ability_name"]:
                ko_n, ko_src = bridges["ability_name"][en_name], "jp_mst_ko_bridge"
            elif en_name in bridges["combat_name_cross"]:
                ko_n, ko_src = bridges["combat_name_cross"][en_name], "jp_mst_ko_bridge"
            elif en_name in materia_en_to_ko:
                ko_n, ko_src = materia_en_to_ko[en_name], "materia_name_reuse"
            elif re.fullmatch(r"(?:HP|MP|ATK|DEF|MAG|SPR|LB|EXP)(?:\s*[+\-]\d+(?:\.\d+)?%?)?", en_name):
                ko_n, ko_src = re.sub(r"\s+", "", en_name), "stat_passthrough"
            elif JP_RE.search(row.get("G4L0YIB2", "")) and row["G4L0YIB2"] in bridges["jp_skills_items_ko"]:
                ko_n, ko_src = bridges["jp_skills_items_ko"][row["G4L0YIB2"]], "skills_items_ko_reuse"
        register("F_ABILITY_MST", orig_aid, final_aid, "G4L0YIB2", en_name, "mechanics",
                 ko_value=ko_n, ko_source=ko_src)

        # Ha9G5sCS 내 MST_ABILITY_PARAM_MSG_*
        ha = str(row.get("Ha9G5sCS", ""))
        for pm_key in sorted(set(PARAM_MSG_RE.findall(ha))):
            pm_en = ft["F_TEXT_ABILITY_PARAM_MSG.ndjson"].get(pm_key) or param_msgs_gloss.get(pm_key, {}).get("en", pm_key)
            pm_ko = param_msgs_gloss.get(pm_key, {}).get("ko")
            register("F_ABILITY_MST", orig_aid, final_aid, "Ha9G5sCS", pm_en, "mechanics",
                     ko_value=pm_ko, ko_source="glossary_param_msg" if pm_ko else None,
                     extra={"param_key": pm_key})

        # F_ABILITY_EXPLAIN_MST
        jp_res_ab = glossary.get("jp_residual_ability_explains", {})
        if orig_aid in gl_ab_ex_by_id and not (final_aid in jp_ab_ex_ids and orig_aid == final_aid):
            ex_row = gl_ab_ex_by_id[orig_aid]
            en_desc = ft["F_TEXT_ABILITY_EXPLAIN_SHORT.ndjson"].get("MST_ABILITY_SHORTDESCRIPTION_" + orig_aid) or clean_text_whitespace(ex_row.get("T7aEx3Mj", ""))
            if en_desc and en_desc not in BLANK_TOKENS and en_desc != "something":
                ko_d, ko_dsrc = None, None
                if orig_aid in jp_res_ab:
                    ko_d, ko_dsrc = jp_res_ab[orig_aid]["ko"], "glossary_jp_residual"
                elif en_desc in bridges["ability_desc"]:
                    ko_d, ko_dsrc = bridges["ability_desc"][en_desc], "jp_mst_ko_bridge"
                elif en_desc in bridges["combat_desc_cross"]:
                    ko_d, ko_dsrc = bridges["combat_desc_cross"][en_desc], "jp_mst_ko_bridge"
                elif JP_RE.search(ex_row.get("T7aEx3Mj", "")) and ex_row["T7aEx3Mj"] in bridges["jp_skills_items_ko"]:
                    ko_d, ko_dsrc = bridges["jp_skills_items_ko"][ex_row["T7aEx3Mj"]], "skills_items_ko_reuse"
                register("F_ABILITY_EXPLAIN_MST", orig_aid, final_aid, "T7aEx3Mj", en_desc, "mechanics",
                         ko_value=ko_d, ko_source=ko_dsrc)

    # -----------------------------------------------------------------------
    # 8. F_LIMITBURST_MST (406행) & F_LIMITBURST_LV_MST (Ha9G5sCS 75행)
    # -----------------------------------------------------------------------
    jp_lb_keys = {P.row_key("F_LIMITBURST_MST", r) for r in jp["F_LIMITBURST_MST"]}
    ported_lbs = sorted(
        [r for r in gl["F_LIMITBURST_MST"]
         if P.row_key("F_LIMITBURST_MST", r) in reached["F_LIMITBURST_MST"]
         and P.row_key("F_LIMITBURST_MST", P.remap_row_prefixes(dict(r))) not in jp_lb_keys],
        key=lambda r: str(r["PR2HIc71"]),
    )
    for row in ported_lbs:
        orig_lbid = str(row["PR2HIc71"])
        final_lbid = P.remap_prefix_value(orig_lbid)
        en_name = ft["F_TEXT_LIMIT_BURST_NAME.ndjson"].get("MST_LIMITBURST_NAME_" + orig_lbid) or clean_text_whitespace(row.get("G4L0YIB2", ""))
        ko_n = bridges["lb_name"].get(en_name) or bridges["combat_name_cross"].get(en_name)
        register("F_LIMITBURST_MST", orig_lbid, final_lbid, "G4L0YIB2", en_name, "mechanics",
                 ko_value=ko_n, ko_source="jp_mst_ko_bridge" if ko_n else None)

        en_desc = ft["F_TEXT_LIMIT_BURST_DES.ndjson"].get("MST_LIMITBURST_DESCRIPTION_" + orig_lbid) or clean_text_whitespace(row.get("6uvHX2JG", ""))
        if en_desc and en_desc not in BLANK_TOKENS:
            ko_d = bridges["lb_desc"].get(en_desc) or bridges["combat_desc_cross"].get(en_desc)
            register("F_LIMITBURST_MST", orig_lbid, final_lbid, "6uvHX2JG", en_desc, "mechanics",
                     ko_value=ko_d, ko_source="jp_mst_ko_bridge" if ko_d else None)

        for pm_key in sorted(set(PARAM_MSG_RE.findall(str(row.get("Ha9G5sCS", ""))))):
            pm_en = ft["F_TEXT_ABILITY_PARAM_MSG.ndjson"].get(pm_key) or param_msgs_gloss.get(pm_key, {}).get("en", pm_key)
            pm_ko = param_msgs_gloss.get(pm_key, {}).get("ko")
            register("F_LIMITBURST_MST", orig_lbid, final_lbid, "Ha9G5sCS", pm_en, "mechanics",
                     ko_value=pm_ko, ko_source="glossary_param_msg" if pm_ko else None,
                     extra={"param_key": pm_key})

    # F_LIMITBURST_LV_MST Ha9G5sCS
    for row in gl["F_LIMITBURST_LV_MST"]:
        if P.row_key("F_LIMITBURST_LV_MST", row) not in reached["F_LIMITBURST_LV_MST"]:
            continue
        pms = sorted(set(PARAM_MSG_RE.findall(str(row.get("Ha9G5sCS", "")))))
        if not pms:
            continue
        orig_k = f"{row['PR2HIc71']}:{row['7wV3QZ80']}:{row['7LIoPpG9']}"
        final_k = f"{P.remap_prefix_value(str(row['PR2HIc71']))}:{row['7wV3QZ80']}:{row['7LIoPpG9']}"
        for pm_key in pms:
            pm_en = ft["F_TEXT_ABILITY_PARAM_MSG.ndjson"].get(pm_key) or param_msgs_gloss.get(pm_key, {}).get("en", pm_key)
            pm_ko = param_msgs_gloss.get(pm_key, {}).get("ko")
            register("F_LIMITBURST_LV_MST", orig_k, final_k, "Ha9G5sCS", pm_en, "mechanics",
                     ko_value=pm_ko, ko_source="glossary_param_msg" if pm_ko else None,
                     extra={"param_key": pm_key})

    # -----------------------------------------------------------------------
    # 9. F_NV_EX_CLASS_UP_MST (210행 — 70 NV 유닛 × EX+1~3 전부)
    # -----------------------------------------------------------------------
    jp_nv_composite = {(str(r["JPW8Vs40"]), str(r["f8vk4JrD"])) for r in jp["F_NV_EX_CLASS_UP_MST"]}
    ported_nv_rows = sorted(
        [r for r in gl["F_NV_EX_CLASS_UP_MST"]
         if str(r["JPW8Vs40"])[:7] in selected_prefixes
         and (P.remap_prefix_value(str(r["JPW8Vs40"])), str(r["f8vk4JrD"])) not in jp_nv_composite],
        key=lambda r: (str(r["JPW8Vs40"]), str(r["f8vk4JrD"])),
    )
    for row in ported_nv_rows:
        orig_id = str(row["JPW8Vs40"])
        lv = str(row["f8vk4JrD"])
        final_id = P.remap_prefix_value(orig_id)
        en = ft["F_TEXT_NV_UNIT_CLASS_UP.ndjson"].get(f"MST_NV_CLASS_UP_{orig_id}_{lv}", "")
        if en and en not in BLANK_TOKENS:
            register("F_NV_EX_CLASS_UP_MST", f"{orig_id}:{lv}", f"{final_id}:{lv}", "q4mpoKz2", en, "lore_quotes")

    # -----------------------------------------------------------------------
    # 10. F_VISION_CARD_MST (93행), F_VISION_CARD_EXPLAIN_MST (93행 × 7컬럼),
    #     F_VISION_CARD_ABILITY_ACT_COND_MST (95행)
    # -----------------------------------------------------------------------
    jp_vc_keys = {P.row_key("F_VISION_CARD_MST", r) for r in jp["F_VISION_CARD_MST"]}
    ported_vcs = sorted(
        [r for r in gl["F_VISION_CARD_MST"]
         if P.row_key("F_VISION_CARD_MST", r) in reached["F_VISION_CARD_MST"]
         and P.row_key("F_VISION_CARD_MST", P.remap_row_prefixes(dict(r))) not in jp_vc_keys],
        key=lambda r: str(r["5giCMUd2"]),
    )
    for row in ported_vcs:
        orig_vid = str(row["5giCMUd2"])
        final_vid = P.remap_prefix_value(orig_vid)
        en_name = ft["F_TEXT_VISION_CARD_NAME.ndjson"].get("MST_VISION_CARD_NAME_" + orig_vid) or clean_text_whitespace(row.get("G4L0YIB2", ""))
        ko_vc = bridges["vc_name"].get(en_name)
        register("F_VISION_CARD_MST", orig_vid, final_vid, "G4L0YIB2", en_name, "items_vc",
                 ko_value=ko_vc, ko_source="jp_mst_ko_bridge" if ko_vc else None)

    vce_col_specs = [
        ("T7aEx3Mj", "F_TEXT_VISION_CARD_EXPLAIN_SHORT.ndjson", "MST_VISION_CARD_EXPLAIN_SHORT_"),
        ("VC9F3eJn", "F_TEXT_VISION_CARD_EXPLAIN_LONG.ndjson", "MST_VISION_CARD_EXPLAIN_LONG_"),
        ("fYhnz5N9", "F_TEXT_VISION_CARD_DICTIONARY.ndjson", "MST_VISION_CARD_DICTIONARY_"),
        ("J5QKLzW7", "F_TEXT_VISION_CARD_MIX.ndjson", "MST_VISION_CARD_MIX_"),
        ("BGWpF0i2", "F_TEXT_VISION_CARD_SUMMON.ndjson", "MST_VISION_CARD_SUMMON_"),
        ("ShTbN3q9", "F_TEXT_VISION_CARD_SHOP.ndjson", "MST_VISION_CARD_SHOP_"),
        ("1ux5sP4L", "F_TEXT_VISION_CARD_BGM.ndjson", "MST_VISION_CARD_BGM_NAME_"),
    ]
    jp_vce_keys = {P.row_key("F_VISION_CARD_EXPLAIN_MST", r) for r in jp["F_VISION_CARD_EXPLAIN_MST"]}
    ported_vces = sorted(
        [r for r in gl["F_VISION_CARD_EXPLAIN_MST"]
         if P.row_key("F_VISION_CARD_EXPLAIN_MST", r) in reached["F_VISION_CARD_EXPLAIN_MST"]
         and P.row_key("F_VISION_CARD_EXPLAIN_MST", P.remap_row_prefixes(dict(r))) not in jp_vce_keys],
        key=lambda r: str(r["5giCMUd2"]),
    )
    for row in ported_vces:
        orig_vid = str(row["5giCMUd2"])
        final_vid = P.remap_prefix_value(orig_vid)
        for col, ft_file, pref in vce_col_specs:
            en = ft[ft_file].get(pref + orig_vid, "")
            if not en or en in BLANK_TOKENS:
                continue
            ko_val, ko_src = None, None
            if col == "1ux5sP4L":
                # JP ko_names 관례: 영문 OST 제목은 ♪ 접두만 붙여 원제 유지
                ko_val = en if en.startswith("♪") else f"♪{en}"
                ko_src = "vc_bgm_passthrough"
            elif col == "J5QKLzW7":
                ko_val = bridges["vc_mix"].get(en)
                ko_src = "jp_mst_ko_bridge" if ko_val else None
            elif col in ("BGWpF0i2", "ShTbN3q9"):
                ko_val = bridges["vc_name"].get(en)
                ko_src = "jp_mst_ko_bridge" if ko_val else None
            register("F_VISION_CARD_EXPLAIN_MST", orig_vid, final_vid, col, en, "items_vc",
                     ko_value=ko_val, ko_source=ko_src)

    jp_vcac_keys = {P.row_key("F_VISION_CARD_ABILITY_ACT_COND_MST", r) for r in jp["F_VISION_CARD_ABILITY_ACT_COND_MST"]}
    ported_vcacs = sorted(
        [r for r in gl["F_VISION_CARD_ABILITY_ACT_COND_MST"]
         if P.row_key("F_VISION_CARD_ABILITY_ACT_COND_MST", r) in reached["F_VISION_CARD_ABILITY_ACT_COND_MST"]
         and P.row_key("F_VISION_CARD_ABILITY_ACT_COND_MST", P.remap_row_prefixes(dict(r))) not in jp_vcac_keys],
        key=lambda r: (str(r["5giCMUd2"]), str(r["9qQg2zjH"])),
    )
    vc_cond_gloss = glossary["vc_act_conds"]
    for row in ported_vcacs:
        orig_k = f"{row['5giCMUd2']}:{row['9qQg2zjH']}"
        final_k = f"{P.remap_prefix_value(str(row['5giCMUd2']))}:{row['9qQg2zjH']}"
        cond_key = clean_text_whitespace(row.get("6uvHX2JG", ""))
        en = ft["F_TEXT_VISION_CARD_ABILITY_ACT_COND.ndjson"].get(cond_key) or vc_cond_gloss.get(cond_key, {}).get("en", cond_key)
        ko_val = vc_cond_gloss.get(cond_key, {}).get("ko")
        register("F_VISION_CARD_ABILITY_ACT_COND_MST", orig_k, final_k, "6uvHX2JG", en, "items_vc",
                 ko_value=ko_val, ko_source="glossary_vc_cond" if ko_val else None,
                 extra={"cond_key": cond_key})

    # -----------------------------------------------------------------------
    # 11. F_SUBLIMATION_RECIPE_MST (1,146행 — 'something' 더미 140행 정화 포함)
    # -----------------------------------------------------------------------
    jp_sub_keys = {P.row_key("F_SUBLIMATION_RECIPE_MST", r) for r in jp["F_SUBLIMATION_RECIPE_MST"]}
    ported_subs = sorted(
        [r for r in gl["F_SUBLIMATION_RECIPE_MST"]
         if P.row_key("F_SUBLIMATION_RECIPE_MST", r) in reached["F_SUBLIMATION_RECIPE_MST"]
         and P.row_key("F_SUBLIMATION_RECIPE_MST", P.remap_row_prefixes(dict(r))) not in jp_sub_keys],
        key=lambda r: (str(r["SJ56uhz2"]), str(r["j1z0Nxo9"]), str(r["59kRbpKz"])),
    )
    sub_placeholder_count = 0
    for row in ported_subs:
        orig_sid = str(row["SJ56uhz2"])
        orig_k = f"{orig_sid}:{row['j1z0Nxo9']}:{row['59kRbpKz']}"
        final_k = f"{P.remap_prefix_value(orig_sid)}:{row['j1z0Nxo9']}:{row['59kRbpKz']}"
        for col, pref in (("oV3yjI6u", "MST_SUBLIMATION_BEFORE_EXPLAIN_"),
                          ("47s39AqP", "MST_SUBLIMATION_AFTER_EXPLAIN_")):
            en = ft["F_TEXT_SUBLIMATION_EXPLAIN.ndjson"].get(pref + orig_sid, "")
            raw = clean_text_whitespace(row.get(col, ""))
            if not en or en in BLANK_TOKENS:
                if raw == "something":
                    # GL NV 브레이브 어빌리티 승화 더미 문자열 제거 대상으로 명시 기록
                    placeholder_clears["F_SUBLIMATION_RECIPE_MST"][final_k][col] = ""
                    sub_placeholder_count += 1
                continue
            ko_val = bridges["sublimation"].get(en) or bridges["combat_desc_cross"].get(en)
            register("F_SUBLIMATION_RECIPE_MST", orig_k, final_k, col, en, "mechanics",
                     ko_value=ko_val, ko_source="jp_mst_ko_bridge" if ko_val else None)

    # -----------------------------------------------------------------------
    # 12. F_GAME_TITLE_MST (3행) & F_UNIT_SUB_CATEGORY_MST (10행)
    # -----------------------------------------------------------------------
    for tid, info in sorted(glossary["game_titles"].items()):
        register("F_GAME_TITLE_MST", tid, tid, "G4L0YIB2", info["en"], "system",
                 ko_value=info["ko"], ko_source="glossary_game_title")

    for cid, info in sorted(glossary["unit_sub_categories"].items()):
        register("F_UNIT_SUB_CATEGORY_MST", cid, cid, "G4L0YIB2", info["en"], "system",
                 ko_value=info["ko"], ko_source="glossary_sub_category")

    # -----------------------------------------------------------------------
    # GalTransl 입력 배치 생성 (순수 미번역 고유 문자열만 카테고리별 분할)
    # -----------------------------------------------------------------------
    gt_input_dir = HERE / "gt_input"
    gt_input_dir.mkdir(parents=True, exist_ok=True)
    for old_file in gt_input_dir.glob("*.json"):
        old_file.unlink()

    group_to_batch_prefix = {
        "mechanics": "batch1_mechanics",
        "items_vc": "batch2_items_vc",
        "lore_quotes": "batch3_lore_quotes",
    }
    untranslated_by_batch: dict[str, list[dict]] = defaultdict(list)
    for rid, rec in records.items():
        if rid in resolved_by_rid:
            continue
        bprefix = group_to_batch_prefix.get(rec["group"], "batch4_misc")
        untranslated_by_batch[bprefix].append(rec)

    batch_manifest: dict[str, dict] = {}
    total_gt_files = 0
    total_gt_entries = 0
    total_gt_chars = 0

    for bprefix in sorted(untranslated_by_batch):
        recs = sorted(untranslated_by_batch[bprefix], key=lambda r: (r["tables"][0], r["source_en"]))
        # 파일당 최대 64~80문구, 최대 8,000자 (lore/quotes는 긴 문장이 많아 6,500자 컷)
        max_items = 64 if bprefix == "batch3_lore_quotes" else 80
        max_chars = 6500 if bprefix == "batch3_lore_quotes" else 8000
        chunks: list[list[dict]] = []
        cur: list[dict] = []
        cur_chars = 0
        for rec in recs:
            msg = rec["message"]
            if cur and (len(cur) >= max_items or cur_chars + len(msg) > max_chars):
                chunks.append(cur)
                cur = []
                cur_chars = 0
            cur.append({
                "ffbe_id": rec["ffbe_id"],
                "name": "",
                "message": msg,
            })
            cur_chars += len(msg)
        if cur:
            chunks.append(cur)

        files_written = []
        for idx, chunk in enumerate(chunks):
            fname = f"{bprefix}_{idx:03d}.json"
            (gt_input_dir / fname).write_text(
                json.dumps(chunk, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8",
            )
            files_written.append(fname)

        b_chars = sum(len(r["source_en"]) for r in recs)
        batch_manifest[bprefix] = {
            "unique_strings": len(recs),
            "chars": b_chars,
            "files": len(files_written),
            "file_list": files_written,
        }
        total_gt_files += len(files_written)
        total_gt_entries += len(recs)
        total_gt_chars += b_chars

    # -----------------------------------------------------------------------
    # Dict/gpt_dict.txt 통합 생성 (영→한)
    # -----------------------------------------------------------------------
    dict_dir = HERE / "Dict"
    dict_dir.mkdir(parents=True, exist_ok=True)
    dict_entries: list[tuple[str, str, str]] = []
    seen_dict_keys: set[str] = set()

    def add_dict(en: str, ko: str, note: str = "") -> None:
        e = clean_text_whitespace(en)
        k = clean_text_whitespace(ko)
        if not e or not k or len(e) > 60:
            return
        if any(ch in e + k for ch in ("\n", "\r", "\t", "<", ">")):
            return
        if e in seen_dict_keys:
            return
        seen_dict_keys.add(e)
        dict_entries.append((e, k, note))

    # 1) CoW & FFBE 전투/시스템 핵심 용어
    for en, ko, note in glossary["cow_and_system_terms"]:
        add_dict(en, ko, note)

    # 2) GL 155캐릭터 공식/확정 한국어명 (순수명 — 본문/설명 내 캐릭터명 일관 유지)
    for en, ko in sorted(unit_en_to_ko.items(), key=lambda kv: (-len(kv[0]), kv[0])):
        add_dict(en, ko, "GL 이식 유닛 명칭")

    # 3) GL 187장비 & 99마테리아 & 69직업 확정 한국어명
    for en, ko in sorted(equip_en_to_ko.items()):
        add_dict(en, ko, "장비 명칭")
    for en, ko in sorted(materia_en_to_ko.items()):
        add_dict(en, ko, "마테리아 명칭")
    for en, ko in sorted(job_en_to_ko.items()):
        add_dict(en, ko, "직업 명칭")

    # 4) 서브카테고리 & 게임 타이틀
    for info in glossary["unit_sub_categories"].values():
        add_dict(info["en"], info["ko"], "유닛 카테고리")
    for info in glossary["game_titles"].values():
        add_dict(info["en"], info["ko"], "출전 작품명")

    # 5) FF 공식 마법명 (단일 일반 영단어 오탐 방지: 4자 이상·일반어 제외)
    generic_en_words = {
        "fire", "ice", "water", "wind", "earth", "light", "dark", "holy", "drain",
        "blind", "sleep", "silence", "poison", "slow", "stop", "haste", "protect",
        "shell", "faith", "brave", "raise", "comet", "flare", "meteor", "tornado",
        "quake", "flood", "freeze", "break", "death", "doom", "reflect", "dispel",
        "float", "confuse", "berserk", "charm", "stone", "scan", "libra", "cure",
        "hero", "god", "witch", "idol", "agent", "singer", "wizard", "maiden",
        "surfer", "oracle", "caster", "cowboy", "artisan", "vampire", "explorer",
        "shinobi", "renegade", "binary star", "conductor",
    }
    for en, ko in sorted(bridges["magic_name"].items()):
        if len(en) >= 4 and en.lower() not in generic_en_words and HANGUL_RE.search(ko):
            add_dict(en, ko, "FF 공식 마법명")

    # 6) 실제 gt_input 문장에 등장하는 다단어 JP 공용 어빌리티명만 선별 수록 (사전 노이즈 차단)
    gt_corpus = "\n".join(
        rec["source_en"] for rid, rec in records.items() if rid not in resolved_by_rid
    )
    for en, ko in sorted(bridges["ability_name"].items()):
        if (
            " " in en
            and 8 <= len(en) <= 36
            and en.lower() not in generic_en_words
            and HANGUL_RE.search(ko)
            and en in gt_corpus
        ):
            add_dict(en, ko, "기존 JP 어빌리티명")

    dict_lines = [
        f"{en}\t{ko}\t{note}" if note else f"{en}\t{ko}"
        for en, ko, note in dict_entries
    ]
    (dict_dir / "gpt_dict.txt").write_text("\n".join(dict_lines) + "\n", encoding="utf-8")

    # -----------------------------------------------------------------------
    # pretranslated_ko.json 저장 (즉시 적용 가능 포맷)
    # -----------------------------------------------------------------------
    pretranslated_payload = {
        "_meta": {
            "description": "즉시 적용 가능한 GL 155유닛 한국어 확정 패치본 (공식 ffbeequip + 확정 glossary + JP mst_ko 자동 매칭분)",
            "unit_display_suffix": UNIT_DISPLAY_SUFFIX,
            "total_pretranslated_items": sum(
                len(fields) for rows in pretranslated.values() for fields in rows.values()
            ),
            "placeholder_clears_count": sub_placeholder_count,
            "note_sublimation_placeholders": "placeholder_clears 항목은 GL 원시 'something' 더미 문자열을 빈 문자열('')로 정화하는 패치 대상",
            "note_missing_gl_jobs": {
                "ids": missing_jobs_in_gl_table,
                "detail": glossary["gl_jobs_missing_in_table"],
            },
        },
        "tables": {t: dict(rows) for t, rows in sorted(pretranslated.items())},
        "placeholder_clears": {t: dict(rows) for t, rows in sorted(placeholder_clears.items())},
        "by_translation_id": resolved_by_rid,
    }
    (HERE / "pretranslated_ko.json").write_text(
        json.dumps(pretranslated_payload, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )

    # -----------------------------------------------------------------------
    # manifest.json 저장
    # -----------------------------------------------------------------------
    total_items = len(locations)
    total_auto_items = sum(s["auto_resolved"] for s in table_stats.values())
    total_ai_items = sum(s["needs_ai"] for s in table_stats.values())
    unique_total = len(records)
    unique_auto = len(resolved_by_rid)
    unique_ai = total_gt_entries

    manifest = {
        "_meta": {
            "description": "FFBE GL 155유닛 이식 전수 번역 매니페스트 (18개 마스터 표·누락 3표·누락 필드 전부 포함)",
            "unit_prefixes": len(selected_prefixes),
            "unit_rows": len(ported_units),
            "ability_remaps": len(ability_old_to_new),
            "missing_gl_jobs_in_table": missing_jobs_in_gl_table,
            "sublimation_something_cleared": sub_placeholder_count,
        },
        "summary": {
            "total_items": total_items,
            "auto_resolved_items": total_auto_items,
            "needs_ai_items": total_ai_items,
            "auto_item_rate_pct": round(total_auto_items / total_items * 100, 2) if total_items else 0.0,
            "unique_total": unique_total,
            "unique_auto_resolved": unique_auto,
            "unique_needs_ai": unique_ai,
            "unique_auto_rate_pct": round(unique_auto / unique_total * 100, 2) if unique_total else 0.0,
            "gt_input_files": total_gt_files,
            "gt_input_chars": total_gt_chars,
            "gpt_dict_entries": len(dict_entries),
            "jp_bridge_sizes": {k: len(v) for k, v in bridges.items()},
        },
        "batches": batch_manifest,
        "table_stats": {t: dict(s) for t, s in sorted(table_stats.items())},
        "units": unit_summary_rows,
        "records": list(records.values()),
        "locations": locations,
    }
    (HERE / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )

    # -----------------------------------------------------------------------
    # GalTransl config.yaml / name替换表.csv / translation_guideline.md / run_galtransl.py
    # -----------------------------------------------------------------------
    config_yaml = """backendSpecific:
  OpenAI-Compatible:
    tokens:
    - token: GATEWAY_KEY
      endpoint: http://127.0.0.1:4000/v1
      modelName: ds-flash
      stream: false
    tokenStrategy: random
    checkAvailable: false
    stream: false
    apiTimeout: 180
    apiErrorWait: auto
    maxApiRetries: 3
    genDicMaxApiRetries: 2
plugin:
  filePlugin: file_galtransl_json
  textPlugins: []
  problemPlugins: []
  file_galtransl_json:
    output_with_src: false
common:
  gpt.numPerRequestTranslate: 32
  workersPerProject: 5
  autoAdjustWorkers: false
  sortBy: name
  language: en2ko
  splitFile: no
  splitFileNum: 2048
  splitFileCrossNum: 0
  save_steps: 1
  start_time: ''
  linebreakSymbol: "\\n"
  skipH: false
  smartRetry: true
  retranslFail: true
  retranslKey:
  - 翻译失败
  gpt.contextNum: 4
  gpt.multiTurn: false
  gpt.multiTurn.maxTurns: 8
  gpt.multiTurn.maxChars: 24000
  gpt.translation_guideline: Basic.md
  gpt.enhance_jailbreak: false
  gpt.token_limit: 0
  loggingLevel: info
  saveLog: true
proxy:
  enableProxy: false
  proxies:
  - address: http://127.0.0.1:7890
problemAnalyze:
  problemList:
  - 词频过高
  - 标点错漏
  - 丢失换行
  - 多加换行
  - 字典使用
dictionary:
  defaultDictFolder: Dict
  usePreDictInName: false
  usePostDictInName: false
  useGPTDictInName: true
  sortDict: true
  preDict: []
  gpt.dict:
  - (project_dir)Dict/gpt_dict.txt
  postDict: []
"""
    (HERE / "config.yaml").write_text(config_yaml, encoding="utf-8", newline="\n")
    (HERE / "name替换表.csv").write_text("JP_Name,CN_Name,Count\n", encoding="utf-8", newline="\n")

    guideline_md = """# FFBE GL 155유닛 영→한 번역 지침

1. 원문은 FINAL FANTASY BRAVE EXVIUS 글로벌(GL) 판의 유닛 도감·대사·어빌리티·마법·리미트 버스트·장비 설명·비전 카드 설명이다.
2. `Dict/gpt_dict.txt`에 등록된 캐릭터·장비·마테리아·직업·CoW(`Clash of Wills`→`의지의 격돌`, `Morale`→`사기`)·상태이상·속성·종족 표기를 반드시 따른다.
3. **태그·치환 토큰 보존**: `__FFBE_000__` 형태의 자리표시자(색상 태그 `<color=...>`, `</color>`, 포맷 변수 등)는 개수와 순서를 절대 변경·삭제하지 않는다.
4. **줄바꿈 보존**: 원문의 개행(`\n`) 개수를 그대로 유지한다.
5. **문체 분리**:
   - `batch1_mechanics` (어빌리티/마법/LB/승화): FFBE 공식 한글판 간결한 전투 설명체 사용 (`적 전체에 화속성 물리 피해`, `아군 전체의 공격·마력 300% 상승`, `3턴 동안 ~`, `사기 게이지에 비례해 위력 증가`).
   - `batch2_items_vc` (장비 설명/비전 카드): 간결하고 자연스러운 한국어 도감체 (`~한 검.`, `~를 묘사한 장면.`).
   - `batch3_lore_quotes` (유닛 도감/소환·강화·각성·신뢰도 대사): 도감 설명은 담백한 서술체(`~한다/~이다`), 캐릭터 대사는 캐릭터 성격에 맞는 자연스러운 한국어 구어체.
6. **금지 기호**: 네이티브 JSON 리더 호환을 위해 번역문에 직선 큰따옴표(`"`)와 역슬래시(`\\`)를 쓰지 말고, 인용은 둥근 따옴표(`“ ”`)나 낫표(`「 」`)를 사용한다.
7. 능력치 약어(`HP`, `MP`, `ATK`, `DEF`, `MAG`, `SPR`, `LB`, `SLB`, `EX`, `NV`)와 수치/퍼센트는 누락·변형하지 않는다.
"""
    (HERE / "translation_guideline.md").write_text(guideline_md, encoding="utf-8", newline="\n")

    runner_py = """\"\"\"Run GalTransl on translations/gl-units-ko with the shared galtransl skill runner.

usage:
  python -I translations/gl-units-ko/run_galtransl.py [--translator ForGal-markdown]
\"\"\"
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = Path.home() / ".claude" / "skills" / "galtransl" / "scripts" / "run_galtransl.py"

if __name__ == "__main__":
    args = sys.argv[1:]
    if "--project" not in args:
        args = ["--project", str(HERE)] + args
    if not SHARED.exists():
        sys.exit("shared runner not found: " + str(SHARED))
    sys.exit(subprocess.call([sys.executable, "-I", str(SHARED)] + args))
"""
    (HERE / "run_galtransl.py").write_text(runner_py, encoding="utf-8", newline="\n")

    # -----------------------------------------------------------------------
    # 콘솔 리포트 출력
    # -----------------------------------------------------------------------
    print("=== GL 155-UNIT TRANSLATION SOURCE BUILD COMPLETE ===")
    print(json.dumps(manifest["summary"], ensure_ascii=False, indent=2))
    print("\n=== BY TABLE ===")
    for t, st in sorted(table_stats.items()):
        tot = st["items"]
        auto = st["auto_resolved"]
        ai = st["needs_ai"]
        pct = (auto / tot * 100) if tot else 0.0
        print(f"  {t:38s} total={tot:5d} | auto={auto:5d} ({pct:5.1f}%) | ai={ai:5d}")
    print("\n=== GT_INPUT BATCHES ===")
    for bp, info in batch_manifest.items():
        print(f"  {bp:22s}: {info['unique_strings']:5d} unique strings | {info['chars']:7d} chars | {info['files']:3d} files")


if __name__ == "__main__":
    main()
