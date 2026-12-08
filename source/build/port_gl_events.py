"""Exvius KR v0.2.1 -- Track 3: GL Events & Clash of Wills Master Data & Incremental Pack Builder.

Cumulatively merges v0.2.1 GL Events + Clash of Wills (182 playable standalone GL
candidate areas + 7 shared JP areas / 11 GL dungeons = 335 dungeons, 1,359 playable
missions) on top of JP 11.0.0 Korean masters + v0.2.0 GL 155-unit/108-VC port masters
(never erasing v0.2.0 units, VCs, equips, materias, abilities, or icons).

Design contract (docs/plans/v021-gl-events-port-spec.md):
  1. Base master inheritance:
       v020_gl_port/static/mst_decoded/*.ndjson (41 tables, cumulative JP+v0.2.0)
       -> ko_names/mst_ko/Ver*_<tok>.dat + jp_mst_ko_patch.json (JP Korean text)
       -> jp_offline/engine/static/mst_decoded/*.ndjson (non-text fallback)
  2. v0.2.0 reuse & continuation:
       Loads v0.2.0 ability_remap (9900001..9900281) from v020_gl_port/summary.json;
       reuses equips/materias/items/abilities/icons already present in v0.2.0;
       assigns any new colliding v0.2.1 abilities starting at 9901001+.
  3. Deterministic collision remapping & normalization:
       - Areas: 14 active remaps from vortex_5x5_manifest.json (7100->9530,
         7101->9531, 9800..9811) + 13 non-exposed colliding areas at 9820+.
       - Dungeons: 25 colliding dungeons at 980000+ (active 14 first, then 11).
       - Missions: 22 active colliding missions matching sp_challenge_v021.json
         (98000001..98000022) + 18 non-exposed colliding missions at 98000023+.
       - Challenges: filters out 20 stale JP Behemoth rows (710001010..710001053)
         on CoW S1 (7100->9530); remaps colliding PKs to 1200000001+.
       - Switches: severs unreachable prereqs from filtered-out story missions,
         synthesizes JP type='101' rows (8vAYn3IX=980000001+, QLfe23bu=15000+),
         and asserts 100% BFS reachability + 0 bit collisions + no type>=9000.
       - Captures: filters unported monster refs, remaps colliding PKs to 2010000001+.
       - Icons: remaps colliding icons (8993055, 9000002) to 1600000001+, merges
         referenced GL icons + 16 synthetic icons without duplicating v0.2.0 PKs.
       - AI: merges 143 new + 4 colliding AI groups (106, 109, 325141004, 508001000)
         cloned to 2070000001..2070000004.
       - CoW mission normalization: gQR24kST='50'->'0', CQN15Hgr='50'->'0'.
       - Fallbacks: orphan battle BGs 100075/106014->100001; mission 9000405
         first-clear 22:1500000005:1:100; mission 10660804 first-clear GL-1074
         materials 20:1209001433..1436 x140.
  4. Full reward/quest/emblem/USC/morale/gambit/resource merge + Korean localization
     (translations/gl-events-ko/translated_ko.json + vortex_5x5_manifest.json).
  5. Exports build/engine_overlay/gl_remap.json & rebuilds build/engine_overlay/jp_valid_ids.json
     with a strict ZERO Null-Item assertion across all missions, challenges, drops,
     CoW rewards, USC rewards, quests, non-CoW season/raid rewards, recipes, and 16 shops.
  6. Re-encodes all modified Ver*_*.dat masters (round-trip exact) and packages
     build/out/v021_gl_events/jpkr-gl-events-r1.zip + summary.json.

Usage:
  python -I -X utf8 build/port_gl_events.py
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MAIN_ROOT = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
DEFAULT_UPSTREAM = Path(
    r"C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server"
)
DEFAULT_V020_DIR = ROOT / "build" / "out" / "v020_gl_port"
DEFAULT_OUT_DIR = ROOT / "build" / "out" / "v021_gl_events"
DEFAULT_KO_DIR = ROOT / "translations" / "gl-events-ko"
DEFAULT_OVERLAY_DIR = ROOT / "build" / "engine_overlay"

sys.path.insert(0, str(ROOT / "build"))
sys.path.insert(0, str(ROOT / "build" / "engine_overlay"))
import port_gl_units as P  # noqa: E402
from jp_versions import VERSION_BUMP  # noqa: E402

# --------------------------------------------------------------------------- #
# Spec constants
# --------------------------------------------------------------------------- #
SPEC_COLLIDING_AREAS = frozenset({
    "7100", "7101", "970", "1007", "1104",
    "906", "912", "913", "960", "964", "966", "967", "968", "969",
    "975", "979", "981", "983", "984", "985", "995", "1004", "1006",
    "1101", "1102", "1103", "1108",
})
SPEC_SHARED_AREAS = frozenset({"899", "1199"})
# Split GL-only Raid/Dungeon entries 90002..90005 out of JP Challenge of the Brave (902..905)
# into dedicated GL event areas 9812..9815 (4-2, wire=53) without pulling JP 90201..90501 duplicates.
SPLIT_GL_DUNGEON_TO_AREA: dict[str, str] = {
    "90002": "9812",
    "90003": "9813",
    "90004": "9814",
    "90005": "9815",
}
SPLIT_GL_AREA_SPEC: dict[str, tuple[str, str, str]] = {
    "9812": ("90002", "망자의 성 (GL)", "1600000002"),
    "9813": ("90003", "펌킨 라이더의 습격 (GL)", "9000003"),
    "9814": ("90004", "펌프킹 리퍼 등장 (GL)", "9000004"),
    "9815": ("90005", "혹한의 공세 (GL)", "9000005"),
}
OP1027_ABILITY_IDS = frozenset({str(x) for x in range(918284, 918293)} | {"918378"})
SPEC_FIELD_EFFECT_IDS = frozenset({"900000015", "900000018", "900000032"})

# 20 stale JP Behemoth Chronicle Battle challenge rows left on GL CoW S1 (7100)
STALE_COW_S1_CHALLENGES = frozenset(
    f"7100010{tier}{slot}" for tier in range(1, 6) for slot in range(0, 4)
)
COW_S1_RAW_MISSIONS = frozenset({f"7100010{tier}" for tier in range(1, 6)})

# CoW echelon/level mission name suffixes and progressive battle BG helper
COW_TIER_LABEL_KO: dict[int, str] = {
    1: "(1단계 · Lv.15)",
    2: "(2단계 · Lv.35)",
    3: "(3단계 · Lv.60)",
    4: "(4단계 · Lv.80)",
    5: "(5단계 · Lv.99)",
}


def cow_progressive_bg_id(raw_area_id: str, tier: int) -> str:
    """Return CoW 5-tier progressive battle BG ID (S06 9500: 1000060..64, others: 1000052..56)."""
    t = max(1, min(5, int(tier)))
    return str(1000059 + t) if str(raw_area_id) == "9500" else str(1000051 + t)

# Deterministic fallback rewards (spec §1.2 & §6.2)
MISSION_9000405_FALLBACK_REWARD = "22:1500000005:1:100"
MISSION_10660804_FALLBACK_REWARDS = (
    "20:1209001433:140:100",
    "20:1209001434:140:100",
    "20:1209001435:140:100",
    "20:1209001436:140:100",
)

# Clean KO overrides for extra reward items absent from build_v021_source extraction
EXTRA_ITEM_KO = {
    "1209001163": {
        "name": "데일리 코인",
        "short": "교환소에서 아이템과 교환할 수 있는 코인.",
        "long": "교환소에서 아이템과 교환할 수 있는 코인. 일일 퀘스트 및 차원의 틈 클리어로 획득.",
    },
    "1209000976": {
        "name": "자수정 코인",
        "short": "자수정 코인",
        "long": "자수정 코인",
    },
    "1209001443": {
        "name": "상시 비전 카드 선택 티켓",
        "short": "상시 비전 카드와 교환할 수 있는 티켓.",
        "long": "교환소에서 상시 비전 카드와 교환할 수 있는 티켓.",
    },
    "1209001713": {
        "name": "교환 코인 (2B EX 어빌리티)",
        "short": "2B 전용 EX 어빌리티와 교환할 수 있는 코인.",
        "long": "교환소에서 2B (네오 비전) 전용 EX 어빌리티와 교환할 수 있는 코인.",
    },
    "1209001714": {
        "name": "교환 코인 (A2 EX 어빌리티)",
        "short": "A2 전용 EX 어빌리티와 교환할 수 있는 코인.",
        "long": "교환소에서 A2 (네오 비전) 전용 EX 어빌리티와 교환할 수 있는 코인.",
    },
}

# Clean KO overrides for EX+2 awakening recipe books self-healed from v0.2.0 F_NV_EX_CLASS_UP_MST
EXTRA_RECIPE_KO = {
    "1000000497": {
        "book": "아스트라이우스 암+",
        "desc": "아스트라이우스 암+의 레시피",
    },
    "1000000498": {
        "book": "옵스큐라 블레이드+",
        "desc": "옵스큐라 블레이드+의 레시피",
    },
}

NUM_RE = re.compile(r"\d+")
VALID_REWARD_KINDS = frozenset({"10", "20", "21", "22", "23", "27", "60"})
DROP_COLS = (
    "9BetM2Ds", "MZn8LC6H", "g4voc2Aw", "3frn4ILX",
    "IRf10dwx", "ATM35pjf", "e5xoiC84", "Vf5DGw07",
)
EQUIP_ABILITY_COLS = ("GiBvPK84", "t42Xb3jV", "5Sx0haBw", "82PrpZU6")
MATERIA_ABILITY_COLS = ("GiBvPK84", "t42Xb3jV", "uR70J6Lr", "g5bs7Y4j")


def log(msg: str) -> None:
    print(msg, flush=True)


def load_ndjson(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def dump_ndjson(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            fh.write("\n")


def parse_reward_tokens(text: object, out: dict[str, set[str]]) -> None:
    if not isinstance(text, str) or ":" not in text:
        return
    for part in text.split(","):
        segs = part.strip().split(":")
        if len(segs) >= 2 and segs[0] in VALID_REWARD_KINDS and segs[1].isdigit():
            out[segs[0]].add(segs[1])


# Dead GL-only EX+1 exchange items with no active shop/exchange anywhere in JP/GL offline server:
#   1209001443 = Regular VC Select Ticket, 1209001713 = 2B EX Ability Coin, 1209001714 = A2 EX Ability Coin
DEAD_NV_EX_ITEM_IDS = frozenset({"1209001443", "1209001713", "1209001714"})


def _normalize_fixed_reward_rate(raw: str) -> str:
    """Normalize non-100 rate fields (fields[3]) on fixed reward tuples so exvius_rewards.parse never raises."""
    if not raw:
        return ""
    out: list[str] = []
    for part in str(raw).split(","):
        part = part.strip()
        if not part:
            continue
        segs = [s.strip() for s in part.split(":")]
        if len(segs) > 3 and segs[3] != "100":
            segs[3] = "100"
        out.append(":".join(segs))
    return ",".join(out)


def normalize_nv_ex_class_up_rewards(
    nv_ex_rows: list[dict],
) -> tuple[list[dict], dict[str, int]]:
    """Normalize GL F_NV_EX_CLASS_UP_MST dX6cor8j rows for JP UnitExClassUpStatusScene.

    JP libgame.so UnitExClassUpStatusScene (unlike GL, which added isFoundVisionCard()
    checking tokens[0] only) triggers setLayoutObtainVisionCard() whenever ANY token in
    dX6cor8j has kind=27, but setLayoutObtainVisionCard() parses splitInt(dX6cor8j, ":")[1]
    (token 0's ID only) without splitting by "," first.
      1) Rows without kind 10/26 where kind=27 appears after another token (10 GL Premium
         EX+1 rows with dead VC-select-ticket 20:1209001443:* and shop-less NieR EX coins
         20:1209001713:* / 20:1209001714:*): drop the dead shop-less item tokens and prepend
         the same group's EX+3 signature Vision Card (27:<ex3_vc_id>:1:100:1) at index 0
         before 27:900020101:3:100:1, matching the other 51 GL NV EX+1 rows.
      2) Rows starting with kind 10/26 (STMR Moogle) that also contain 27:900020101:<cnt>
         (61 GL EX+2 rows): strip 27:900020101 from EX+2 (preventing State 12 -> blank
         setLayoutObtainVisionCard) and fold its count into the same group's EX+3
         27:900020101 token so total EX+1..3 VC EXP rewards are 100% preserved.
    """
    rows = copy.deepcopy(nv_ex_rows)
    by_grp_lv: dict[tuple[str, str], dict] = {
        (str(r.get("JPW8Vs40", "")), str(r.get("f8vk4JrD", ""))): r for r in rows
    }
    ex1_reordered = 0
    ex1_dead_tokens_removed = 0
    ex2_cactuar_folded = 0
    cactuar_count_folded = 0

    for r in rows:
        raw = str(r.get("dX6cor8j") or "").strip()
        if not raw:
            continue
        toks = [t.strip() for t in raw.split(",") if t.strip()]
        if len(toks) < 2:
            continue
        kinds = [t.split(":")[0] for t in toks]
        if "27" not in kinds:
            continue

        # Case 1: GL Premium EX+1 rows where token 0 is not kind 27 (e.g. 20:1209001443:1,...).
        # Drop dead shop-less ticket/coin tokens and prepend the group's EX+3 signature VC.
        if kinds[0] != "27" and "10" not in kinds and "26" not in kinds:
            grp = str(r.get("JPW8Vs40", ""))
            ex3 = by_grp_lv.get((grp, "3"))
            assert ex3 is not None, f"missing EX+3 row for {grp}"
            ex3_toks = [t.strip() for t in str(ex3.get("dX6cor8j") or "").split(",") if t.strip()]
            sig_vc_tok = next(
                (
                    et
                    for et in ex3_toks
                    if et.split(":")[0] == "27"
                    and len(et.split(":")) >= 2
                    and et.split(":")[1] != "900020101"
                ),
                None,
            )
            assert sig_vc_tok is not None, f"missing signature VC in {grp} EX+3: {ex3.get('dX6cor8j')}"
            kept_ex1: list[str] = []
            for t in toks:
                segs = t.split(":")
                if segs[0] == "20" and len(segs) >= 2 and segs[1] in DEAD_NV_EX_ITEM_IDS:
                    ex1_dead_tokens_removed += 1
                    continue
                kept_ex1.append(t)
            assert sig_vc_tok not in kept_ex1, f"duplicate signature VC {sig_vc_tok} in {grp} EX+1"
            r["dX6cor8j"] = ",".join([sig_vc_tok] + kept_ex1)
            ex1_reordered += 1
            continue

        # Case 2: Row has kind 10/26 (setLayoutReward) AND kind 27 (State 12 -> blank VC screen).
        if ("10" in kinds or "26" in kinds) and "27" in kinds:
            kept: list[str] = []
            removed_cactuar = 0
            for t in toks:
                segs = t.split(":")
                if segs[0] == "27":
                    assert segs[1] == "900020101", (
                        f"unexpected non-cactuar VC {t} alongside kind 10/26 in "
                        f"{r.get('JPW8Vs40')} EX+{r.get('f8vk4JrD')}"
                    )
                    removed_cactuar += int(segs[2])
                else:
                    kept.append(t)
            r["dX6cor8j"] = ",".join(kept)
            ex2_cactuar_folded += 1
            cactuar_count_folded += removed_cactuar

            # Fold removed Metal Gigantuar VC count into the same group's EX+3 row.
            ex3 = by_grp_lv.get((str(r.get("JPW8Vs40", "")), "3"))
            assert ex3 is not None, f"missing EX+3 row for {r.get('JPW8Vs40')}"
            ex3_toks = [t.strip() for t in str(ex3.get("dX6cor8j") or "").split(",") if t.strip()]
            folded = False
            for idx, et in enumerate(ex3_toks):
                esegs = et.split(":")
                if len(esegs) >= 3 and esegs[0] == "27" and esegs[1] == "900020101":
                    esegs[2] = str(int(esegs[2]) + removed_cactuar)
                    ex3_toks[idx] = ":".join(esegs)
                    folded = True
                    break
            assert folded, (
                f"cannot fold {removed_cactuar}x 27:900020101 into {r.get('JPW8Vs40')} EX+3: "
                f"{ex3.get('dX6cor8j')}"
            )
            ex3["dX6cor8j"] = ",".join(ex3_toks)

    return rows, {
        "nv_ex1_vc_reordered": ex1_reordered,
        "nv_ex1_dead_tokens_removed": ex1_dead_tokens_removed,
        "nv_ex2_cactuar_folded_to_ex3": ex2_cactuar_folded,
        "nv_ex2_cactuar_count_folded": cactuar_count_folded,
    }


def walk_json_rewards(obj: object, out: dict[str, set[str]]) -> None:
    if isinstance(obj, str):
        parse_reward_tokens(obj, out)
    elif isinstance(obj, list):
        for item in obj:
            walk_json_rewards(item, out)
    elif isinstance(obj, dict):
        cur = obj.get("currency")
        if isinstance(cur, list) and len(cur) >= 2:
            ck, cid = str(cur[0]), str(cur[1])
            if ck in VALID_REWARD_KINDS and cid.isdigit():
                out[ck].add(cid)
        for k_field, id_field in (
            ("kind", "id"),
            ("reward_type", "reward_id"),
            ("currency_kind", "currency_id"),
            ("cost_kind", "cost_id"),
        ):
            if k_field in obj and id_field in obj:
                rk, rid = str(obj[k_field]), str(obj[id_field])
                if rk in VALID_REWARD_KINDS and rid.isdigit():
                    out[rk].add(rid)
        for v in obj.values():
            walk_json_rewards(v, out)


def parse_switch_list(val: object) -> list[str]:
    return [t.strip() for t in str(val or "").split(",") if t.strip() and t.strip() != "0"]


def format_switch_list(switches: list[str], orig_val: object) -> str:
    if switches:
        return ",".join(switches)
    return "0" if str(orig_val or "").strip() == "0" else ""


def ai_group_signature(rows: list[dict]) -> list[tuple]:
    cols = (
        "w7VR6ypY", "B2FW5Qjq", "ry3J4UNG", "9Fe2mBtK", "0wEykBj5",
        "J38o4DRA", "8vTj4XRb", "piK07TV4", "VuUTL8v6", "z5hB3P01", "ixDq7yJ8",
    )
    return sorted(tuple(str(r.get(c, "")) for c in cols) for r in rows)


def append_reward_csv(existing: str, additions: tuple[str, ...]) -> str:
    parts = [p.strip() for p in str(existing or "").split(",") if p.strip()]
    have = set(parts)
    for add in additions:
        if add not in have:
            parts.append(add)
            have.add(add)
    return ",".join(parts)


def load_ftext_map(text_dir: Path, filename: str) -> dict[str, str]:
    p = text_dir / filename
    if not p.is_file():
        return {}
    out: dict[str, str] = {}
    for row in load_ndjson(p):
        vals = row.get("v") or []
        val = P.clean_text_whitespace(vals[0] if vals else "")
        if val and val not in P.BLANK_TOKENS:
            out[str(row["key"])] = val
    return out


class BaseMasterLoader:
    """Cumulative master loader: v0.2.0 ndjson -> dev_overlay/mst_ko (VERSION_BUMP) -> ko_names/mst_ko -> JP mst_decoded."""

    def __init__(
        self,
        v020_mst_dir: Path,
        jp_mst_dir: Path,
        ko_mst_dir: Path,
        patch_path: Path,
        tokens: dict[str, tuple[str, str]],
        dev_mst_dir: Path | None = None,
    ) -> None:
        self.v020_mst_dir = v020_mst_dir
        self.jp_mst_dir = jp_mst_dir
        self.ko_mst_dir = ko_mst_dir
        self.dev_mst_dir = dev_mst_dir
        self.tokens = tokens
        self.sources: dict[str, str] = {}
        self._base_cache: dict[str, list[dict]] = {}
        self._gl_cache: dict[str, list[dict]] = {}

        self.dev_dats_by_name: dict[str, Path] = {}
        self.dev_dats_by_tok: dict[str, Path] = {}
        if dev_mst_dir and dev_mst_dir.is_dir():
            for p in sorted(dev_mst_dir.glob("Ver*_*.dat")):
                self.dev_dats_by_name[p.name] = p
                ver_part, tok = p.stem.split("_", 1)
                ver_num = int(ver_part[3:]) if ver_part.startswith("Ver") and ver_part[3:].isdigit() else -1
                prev = self.dev_dats_by_tok.get(tok)
                if prev is None:
                    self.dev_dats_by_tok[tok] = p
                else:
                    prev_ver = prev.stem.split("_", 1)[0]
                    prev_num = int(prev_ver[3:]) if prev_ver.startswith("Ver") and prev_ver[3:].isdigit() else -1
                    if ver_num > prev_num:
                        self.dev_dats_by_tok[tok] = p

        self.ko_dats: dict[str, Path] = {}
        if ko_mst_dir and ko_mst_dir.is_dir():
            for p in ko_mst_dir.glob("Ver*_*.dat"):
                tok = p.stem.split("_", 1)[1]
                self.ko_dats.setdefault(tok, p)

        self.patch_files: dict[str, dict] = {}
        if patch_path and patch_path.is_file():
            doc = json.loads(patch_path.read_text(encoding="utf-8"))
            self.patch_files = doc.get("files") or {}

    def base(self, table: str) -> list[dict]:
        if table in self._base_cache:
            return copy.deepcopy(self._base_cache[table])

        v20_path = self.v020_mst_dir / f"{table}.ndjson"
        if v20_path.is_file():
            rows = load_ndjson(v20_path)
            self._base_cache[table] = rows
            self.sources[table] = "v020_gl_port"
            return copy.deepcopy(rows)

        tk = self.tokens.get(table)
        if tk is not None:
            tok, key = tk
            dev_path = None
            if table in VERSION_BUMP:
                bumped_name = f"Ver{VERSION_BUMP[table]}_{tok}.dat"
                dev_path = self.dev_dats_by_name.get(bumped_name)
                if dev_path is None:
                    raise RuntimeError(
                        f"VERSION_BUMP base .dat missing in dev_overlay/mst_ko: {bumped_name} ({table})"
                    )
            elif tok in self.dev_dats_by_tok:
                dev_path = self.dev_dats_by_tok[tok]
            if dev_path is not None:
                rows, _ = P.decode_dat(dev_path.read_bytes(), key)
                self._base_cache[table] = rows
                self.sources[table] = f"dev_overlay({dev_path.name})"
                return copy.deepcopy(rows)

        ko_path = self.ko_dats.get(tk[0]) if tk else None
        if ko_path is not None:
            _, key = tk
            raw = ko_path.read_bytes()
            src_tag = "mst_ko"
            spec = self.patch_files.get(ko_path.name)
            if spec:
                if P.sha256_bytes(raw) == spec["sha256"]:
                    src_tag = "mst_ko(patch_ok)"
                else:
                    lines = raw.decode("ascii").splitlines()
                    if len(lines) != spec["total_lines"]:
                        raise RuntimeError(
                            f"jp_mst_ko_patch line mismatch for {ko_path.name}: "
                            f"{len(lines)} != {spec['total_lines']}"
                        )
                    for idx_str, new_line in spec["lines"].items():
                        lines[int(idx_str)] = new_line
                    eol = spec["eol"]
                    patched_raw = (eol.join(lines) + eol).encode("ascii")
                    if P.sha256_bytes(patched_raw) != spec["sha256"]:
                        raise RuntimeError(
                            f"jp_mst_ko_patch sha256 mismatch for {ko_path.name}"
                        )
                    raw = patched_raw
                    src_tag = f"mst_ko+patch({len(spec['lines'])}L)"
            rows, _ = P.decode_dat(raw, key)
            self._base_cache[table] = rows
            self.sources[table] = src_tag
            return copy.deepcopy(rows)

        jp_path = self.jp_mst_dir / f"{table}.ndjson"
        rows = load_ndjson(jp_path)
        self._base_cache[table] = rows
        self.sources[table] = "jp_mst_decoded"
        return copy.deepcopy(rows)

    def gl(self, table: str) -> list[dict]:
        if table not in self._gl_cache:
            p = self.jp_mst_dir / f"{table}.ndjson.global"
            if not p.is_file():
                p = self.jp_mst_dir / f"{table}.ndjson"
            self._gl_cache[table] = load_ndjson(p)
        return self._gl_cache[table]


def verify_and_sever_switches(
    ported_areas: list[dict],
    ported_dungeons: list[dict],
    ported_missions: list[dict],
    jp_sw_by_id: dict[str, dict],
    gl_sw_by_id: dict[str, dict],
    jp_missions_base: list[dict],
    pinned: dict | None = None,
) -> tuple[list[dict], dict[str, str]]:
    """Sever unreachable prereq switches and synthesize JP type='101' F_SWITCH_MST rows.

    When `pinned` (from gl_remap_v021_pinned.json) is supplied, every existing switch ID,
    (5opcUT9t, QLfe23bu) bit position, and step-4b mission clear switch is pinned to its
    exact v0.2.1 slot, retired slots remain reserved in F_SWITCH_MST & gl_remap['switches']
    (zero gaps, 100% save & gl-events-r1 compatibility), and brand-new switches are
    allocated strictly above the v0.2.1 maximum.

    Returns (new_switch_rows, switch_orig_to_new).
    Asserts:
      1. Every non-empty/non-zero juA0Z4m7/dIPkNn61 exists in final F_SWITCH_MST with 5opcUT9t < 9000.
      2. Zero (5opcUT9t, QLfe23bu) bit collisions with base JP F_SWITCH_MST.
      3. 100% BFS reachability of all ported dungeons and missions from unlocked roots.
    """
    jp_granted = {
        s for r in jp_missions_base for s in parse_switch_list(r.get("dIPkNn61"))
    }
    target_granted = {
        s for r in ported_missions for s in parse_switch_list(r.get("dIPkNn61"))
    }

    def is_identical_jp_switch(sid: str) -> bool:
        return (
            sid in jp_sw_by_id
            and sid in gl_sw_by_id
            and jp_sw_by_id[sid] == gl_sw_by_id[sid]
            and str(jp_sw_by_id[sid].get("5opcUT9t", "")).isdigit()
            and int(jp_sw_by_id[sid]["5opcUT9t"]) < 9000
        )

    # 1. Sever any prereq switch not granted by surviving target missions (or identical JP mission switch)
    allowed_prereqs = target_granted | {
        s for s in jp_granted if is_identical_jp_switch(s)
    }
    for row in ported_areas:
        kept = [s for s in parse_switch_list(row.get("juA0Z4m7")) if s in allowed_prereqs]
        row["juA0Z4m7"] = format_switch_list(kept, row.get("juA0Z4m7"))
    for row in ported_dungeons:
        kept = [s for s in parse_switch_list(row.get("juA0Z4m7")) if s in allowed_prereqs]
        row["juA0Z4m7"] = format_switch_list(kept, row.get("juA0Z4m7"))
    for row in ported_missions:
        kept = [s for s in parse_switch_list(row.get("juA0Z4m7")) if s in allowed_prereqs]
        row["juA0Z4m7"] = format_switch_list(kept, row.get("juA0Z4m7"))

    # 2. Iterative BFS reachability from unlocked roots; sever any cyclic/unreachable prereq edges
    area_by_id = {str(r["uv60hgDW"]): r for r in ported_areas}
    dun_by_id = {str(r["U9iHsau3"]): r for r in ported_dungeons}
    jp_free_switches = {s for s in jp_granted if is_identical_jp_switch(s)}

    def compute_reachable() -> tuple[set[str], set[str], set[str]]:
        unlocked_sw = set(jp_free_switches)
        reach_d: set[str] = set()
        reach_m: set[str] = set()
        changed = True
        while changed:
            changed = False
            for d in ported_dungeons:
                did = str(d["U9iHsau3"])
                if did in reach_d:
                    continue
                ar = area_by_id.get(str(d["uv60hgDW"]))
                a_req = parse_switch_list(ar.get("juA0Z4m7")) if ar else []
                d_req = parse_switch_list(d.get("juA0Z4m7"))
                if all(s in unlocked_sw for s in a_req) and all(s in unlocked_sw for s in d_req):
                    reach_d.add(did)
                    changed = True
            for m in ported_missions:
                mid = str(m["qo3PECw6"])
                if mid in reach_m:
                    continue
                did = str(m["U9iHsau3"])
                if did in dun_by_id and did not in reach_d:
                    continue
                m_req = parse_switch_list(m.get("juA0Z4m7"))
                if all(s in unlocked_sw for s in m_req):
                    reach_m.add(mid)
                    for g in parse_switch_list(m.get("dIPkNn61")):
                        unlocked_sw.add(g)
                    changed = True
        return unlocked_sw, reach_d, reach_m

    for _ in range(8):
        unlocked_sw, reach_d, reach_m = compute_reachable()
        if len(reach_d) == len(ported_dungeons) and len(reach_m) == len(ported_missions):
            break
        for d in ported_dungeons:
            if str(d["U9iHsau3"]) not in reach_d:
                kept = [s for s in parse_switch_list(d.get("juA0Z4m7")) if s in unlocked_sw]
                d["juA0Z4m7"] = format_switch_list(kept, d.get("juA0Z4m7"))
        for m in ported_missions:
            if str(m["qo3PECw6"]) not in reach_m:
                kept = [s for s in parse_switch_list(m.get("juA0Z4m7")) if s in unlocked_sw]
                m["juA0Z4m7"] = format_switch_list(kept, m.get("juA0Z4m7"))

    # 3. Synthesize JP standard type='101' rows for all non-identical switches
    referenced_sw: set[str] = set()
    for row in ported_areas:
        referenced_sw.update(parse_switch_list(row.get("juA0Z4m7")))
    for row in ported_dungeons:
        referenced_sw.update(parse_switch_list(row.get("juA0Z4m7")))
    for row in ported_missions:
        referenced_sw.update(parse_switch_list(row.get("juA0Z4m7")))
        referenced_sw.update(parse_switch_list(row.get("dIPkNn61")))

    pinned_switches: dict[str, str] = {
        str(k): str(v) for k, v in ((pinned or {}).get("switches") or {}).items()
    }
    pinned_sw_pos: dict[str, tuple[str, str]] = {
        str(k): (str(v[0]), str(v[1]))
        for k, v in ((pinned or {}).get("switch_positions") or {}).items()
    }
    pinned_mission_clear: dict[str, str] = {
        str(k): str(v) for k, v in ((pinned or {}).get("mission_clear_switches") or {}).items()
    }

    used_sw_ids = set(jp_sw_by_id) | set(gl_sw_by_id) | set(pinned_sw_pos) | set(pinned_switches.values())
    jp_used_pairs = {
        (str(r.get("5opcUT9t")), str(r.get("QLfe23bu"))) for r in jp_sw_by_id.values()
    } | set(pinned_sw_pos.values())
    next_sw_id = max([980000001] + [int(s) + 1 for s in (set(pinned_sw_pos) | set(pinned_switches.values()))])
    next_bit = max([15000] + [int(b) + 1 for t, b in pinned_sw_pos.values() if t == "101"])

    switch_orig_to_new: dict[str, str] = {}
    new_switch_rows_by_id: dict[str, dict] = {}

    for orig_sid in sorted(referenced_sw, key=int):
        if is_identical_jp_switch(orig_sid):
            continue
        if orig_sid in pinned_switches:
            new_sid = pinned_switches[orig_sid]
            assert new_sid in pinned_sw_pos, f"pinned switch {orig_sid}->{new_sid} missing from switch_positions"
            sw_type, new_bit = pinned_sw_pos[new_sid]
        else:
            while str(next_sw_id) in used_sw_ids:
                next_sw_id += 1
            while ("101", str(next_bit)) in jp_used_pairs:
                next_bit += 1
            new_sid = str(next_sw_id)
            sw_type = "101"
            new_bit = str(next_bit)
            used_sw_ids.add(new_sid)
            jp_used_pairs.add((sw_type, new_bit))
            next_sw_id += 1
            next_bit += 1
        switch_orig_to_new[orig_sid] = new_sid
        new_switch_rows_by_id[new_sid] = {
            "8vAYn3IX": new_sid,
            "5opcUT9t": sw_type,
            "QLfe23bu": new_bit,
        }

    # 4. Rewrite juA0Z4m7 / dIPkNn61 on ported rows
    def rewrite_sw(val: object) -> str:
        sws = [switch_orig_to_new.get(s, s) for s in parse_switch_list(val)]
        return format_switch_list(sws, val)

    for row in ported_areas:
        row["juA0Z4m7"] = rewrite_sw(row.get("juA0Z4m7"))
    for row in ported_dungeons:
        row["juA0Z4m7"] = rewrite_sw(row.get("juA0Z4m7"))
    for row in ported_missions:
        row["juA0Z4m7"] = rewrite_sw(row.get("juA0Z4m7"))
        row["dIPkNn61"] = rewrite_sw(row.get("dIPkNn61"))

    # 4b. Synthesize clear switches for any ported GL mission with empty dIPkNn61
    #     (e.g. 175 CoW + 135 GL Story Event + GL Daily Gil 10380101) so
    #     UserSwitchInfo::isSwitchOn() flips NEW -> CLEAR on completion.
    #     Keep juA0Z4m7 untouched (e.g. CoW stays "0" so all 5 tiers stay selectable).
    for row in sorted(ported_missions, key=lambda r: int(r["qo3PECw6"])):
        if parse_switch_list(row.get("dIPkNn61")):
            continue
        mid = str(row["qo3PECw6"])
        if mid in pinned_mission_clear:
            new_sid = pinned_mission_clear[mid]
            assert new_sid in pinned_sw_pos, f"pinned mission clear switch {mid}->{new_sid} missing from switch_positions"
            sw_type, new_bit = pinned_sw_pos[new_sid]
        else:
            while str(next_sw_id) in used_sw_ids:
                next_sw_id += 1
            while ("101", str(next_bit)) in jp_used_pairs:
                next_bit += 1
            new_sid = str(next_sw_id)
            sw_type = "101"
            new_bit = str(next_bit)
            used_sw_ids.add(new_sid)
            jp_used_pairs.add((sw_type, new_bit))
            next_sw_id += 1
            next_bit += 1
        row["dIPkNn61"] = new_sid
        new_switch_rows_by_id[new_sid] = {
            "8vAYn3IX": new_sid,
            "5opcUT9t": sw_type,
            "QLfe23bu": new_bit,
        }

    # 4c. Preserve retired pinned v0.2.1 switches & F_SWITCH_MST rows so existing saves
    #     and gl-events-r1 clients see zero gaps and zero bit-position shifts.
    for orig_sid, new_sid in pinned_switches.items():
        switch_orig_to_new.setdefault(orig_sid, new_sid)
    for new_sid, (sw_type, bit_idx) in pinned_sw_pos.items():
        if new_sid not in new_switch_rows_by_id:
            new_switch_rows_by_id[new_sid] = {
                "8vAYn3IX": new_sid,
                "5opcUT9t": sw_type,
                "QLfe23bu": bit_idx,
            }

    new_switch_rows = [
        new_switch_rows_by_id[k] for k in sorted(new_switch_rows_by_id, key=int)
    ]

    # 5. Final hard assertions
    empty_clear_mids = [
        str(r["qo3PECw6"])
        for r in ported_missions
        if not parse_switch_list(r.get("dIPkNn61"))
    ]
    assert not empty_clear_mids, (
        f"ported GL missions missing dIPkNn61 clear switch ({len(empty_clear_mids)}): {empty_clear_mids[:10]}"
    )
    final_sw_by_id = dict(jp_sw_by_id)
    base_pairs = {
        (str(r.get("5opcUT9t")), str(r.get("QLfe23bu"))) for r in jp_sw_by_id.values()
    }
    for r in new_switch_rows:
        pair = (str(r["5opcUT9t"]), str(r["QLfe23bu"]))
        assert pair not in base_pairs, f"switch bit collision with JP: {r}"
        assert int(r["5opcUT9t"]) < 9000, f"GL-only switch type leaked: {r}"
        final_sw_by_id[str(r["8vAYn3IX"])] = r

    for kind_label, rows_chk, cols_chk in (
        ("area", ported_areas, ("juA0Z4m7",)),
        ("dungeon", ported_dungeons, ("juA0Z4m7",)),
        ("mission", ported_missions, ("juA0Z4m7", "dIPkNn61")),
    ):
        for r in rows_chk:
            for col in cols_chk:
                for sid in parse_switch_list(r.get(col)):
                    assert sid in final_sw_by_id, f"dangling {kind_label} switch {sid}"
                    st = int(final_sw_by_id[sid]["5opcUT9t"])
                    assert st < 9000, f"GL-only switch type {st} on {kind_label}: {sid}"

    # Verify post-rewrite 100% BFS reachability
    unlocked_final = set(jp_free_switches)
    reach_d_f: set[str] = set()
    reach_m_f: set[str] = set()
    changed = True
    while changed:
        changed = False
        for d in ported_dungeons:
            did = str(d["U9iHsau3"])
            if did in reach_d_f:
                continue
            ar = area_by_id.get(str(d["uv60hgDW"]))
            a_req = parse_switch_list(ar.get("juA0Z4m7")) if ar else []
            d_req = parse_switch_list(d.get("juA0Z4m7"))
            if all(s in unlocked_final for s in a_req) and all(s in unlocked_final for s in d_req):
                reach_d_f.add(did)
                changed = True
        for m in ported_missions:
            mid = str(m["qo3PECw6"])
            if mid in reach_m_f:
                continue
            did = str(m["U9iHsau3"])
            if did in dun_by_id and did not in reach_d_f:
                continue
            m_req = parse_switch_list(m.get("juA0Z4m7"))
            if all(s in unlocked_final for s in m_req):
                reach_m_f.add(mid)
                for g in parse_switch_list(m.get("dIPkNn61")):
                    unlocked_final.add(g)
                changed = True

    assert len(reach_d_f) == len(ported_dungeons), (
        f"unreachable dungeons: {len(ported_dungeons) - len(reach_d_f)}"
    )
    assert len(reach_m_f) == len(ported_missions), (
        f"unreachable missions: {len(ported_missions) - len(reach_m_f)}"
    )
    return new_switch_rows, switch_orig_to_new


def build_v021(args: argparse.Namespace) -> dict:
    main_root: Path = args.main_root
    out_dir: Path = args.out_dir
    v020_dir: Path = args.v020_dir
    ko_dir: Path = args.ko_dir
    overlay_dir: Path = args.overlay_dir
    upstream_dir: Path = args.upstream_dir

    v020_mst_dir = v020_dir / "static" / "mst_decoded"
    assert v020_mst_dir.is_dir(), f"v0.2.0 mst_decoded dir not found: {v020_mst_dir}"
    v020_summary_path = v020_dir / "summary.json"
    assert v020_summary_path.is_file(), f"v0.2.0 summary.json not found: {v020_summary_path}"

    jp_mst_dir = ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
    if not jp_mst_dir.is_dir():
        jp_mst_dir = main_root / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
    assert jp_mst_dir.is_dir(), f"jp_offline mst_decoded dir not found: {jp_mst_dir}"

    ko_mst_dir = args.ko_mst_dir
    if ko_mst_dir is None:
        cand = ROOT / "build" / "out" / "ko_names" / "mst_ko"
        ko_mst_dir = cand if cand.is_dir() else (main_root / "build" / "out" / "ko_names" / "mst_ko")
    assert ko_mst_dir.is_dir(), f"JP Korean mst_ko dir not found: {ko_mst_dir}"

    dev_mst_dir = args.dev_mst_dir
    if dev_mst_dir is None:
        cand_dev = ROOT / "build" / "out" / "release" / "dev_overlay" / "mst_ko"
        dev_mst_dir = (
            cand_dev
            if cand_dev.is_dir()
            else (main_root / "build" / "out" / "release" / "dev_overlay" / "mst_ko")
        )
    assert dev_mst_dir.is_dir(), f"dev_overlay mst_ko dir not found: {dev_mst_dir}"

    text_dir = main_root / "build" / "out" / "jp_offline" / "engine" / "static" / "text_decoded"
    patch_path = overlay_dir / "jp_mst_ko_patch.json"
    if not patch_path.is_file():
        patch_path = main_root / "build" / "engine_overlay" / "jp_mst_ko_patch.json"

    manifest_path = out_dir / "vortex_5x5_manifest.json"
    res_entries_path = out_dir / "assets_pack" / "resource_entries.json"
    sp_challenge_path = out_dir / "quests_ko" / "sp_challenge_v021.json"
    tr_path = ko_dir / "translated_ko.json"
    if not tr_path.is_file():
        tr_path = out_dir / "translations_ko" / "translated_ko.json"

    for p in (manifest_path, res_entries_path, sp_challenge_path, tr_path):
        assert p.is_file(), f"required v0.2.1 input not found: {p}"

    log("[1/10] loading manifests, v0.2.0 summary, translations, and master tokens")
    v020_summary = json.loads(v020_summary_path.read_text(encoding="utf-8"))
    v020_ability_remap: dict[str, str] = {
        str(k): str(v) for k, v in (v020_summary.get("ability_remap") or {}).items()
    }
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    res_entries = json.loads(res_entries_path.read_text(encoding="utf-8"))
    sp_challenge_doc = json.loads(sp_challenge_path.read_text(encoding="utf-8"))
    translated_ko = json.loads(tr_path.read_text(encoding="utf-8"))
    tr_tables: dict[str, dict[str, dict[str, str]]] = translated_ko.get("tables") or {}
    tr_by_en: dict[str, str] = translated_ko.get("by_en") or {}
    tr_by_cat: dict[str, dict[str, str]] = translated_ko.get("by_category") or {}

    gl_units_ko_path = ROOT / "translations" / "gl-units-ko" / "translated_ko.json"
    v020_by_en: dict[str, str] = {}
    if gl_units_ko_path.is_file():
        v020_by_en = (json.loads(gl_units_ko_path.read_text(encoding="utf-8")).get("by_en") or {})

    tokens = P.token_manifest()
    dat_files = P.jp_dat_files()
    loader = BaseMasterLoader(
        v020_mst_dir, jp_mst_dir, ko_mst_dir, patch_path, tokens, dev_mst_dir=dev_mst_dir
    )

    # Load upstream event JSONs
    ev_arch = json.loads((upstream_dir / "event_archive.json").read_text(encoding="utf-8"))
    ev_enc = json.loads((upstream_dir / "event_encounters.json").read_text(encoding="utf-8"))
    ev_bat = json.loads((upstream_dir / "event_battles.json").read_text(encoding="utf-8"))
    resp = json.loads((upstream_dir / "responses.json").read_text(encoding="utf-8"))
    clash_rewards = json.loads((upstream_dir / "content" / "clash_level_rewards.json").read_text(encoding="utf-8"))
    perm_shops = json.loads((upstream_dir / "content" / "permanent_shops.json").read_text(encoding="utf-8"))

    # Load F_TEXT fallback maps for any transitive abilities/items/explains not in translated_ko
    ft_ab_name = load_ftext_map(text_dir, "F_TEXT_ABILITY_NAME.ndjson")
    ft_ab_desc = load_ftext_map(text_dir, "F_TEXT_ABILITY_EXPLAIN_SHORT.ndjson")
    ft_param_msg = load_ftext_map(text_dir, "F_TEXT_ABILITY_PARAM_MSG.ndjson")
    ft_item_name = load_ftext_map(text_dir, "F_TEXT_ITEM_NAME.ndjson")
    ft_item_short = load_ftext_map(text_dir, "F_TEXT_ITEM_EXPLAIN_SHORT.ndjson")
    ft_item_long = load_ftext_map(text_dir, "F_TEXT_ITEM_EXPLAIN_LONG.ndjson")
    ft_morale_before = load_ftext_map(text_dir, "F_TEXT_MORALE_BEFORE_BATTLE_RULE_EXPLAIN.ndjson")
    ft_morale_in = load_ftext_map(text_dir, "F_TEXT_MORALE_IN_BATTLE_RULE_EXPLAIN.ndjson")

    # ----------------------------------------------------------------------- #
    # [2/10] Determine exact v0.2.1 event scope (182 standalone + 7 shared)
    # ----------------------------------------------------------------------- #
    log("[2/10] computing exact 182 standalone + 7 shared JP areas scope")
    base_areas = loader.base("F_AREA_MST")
    base_dungeons = loader.base("F_DUNGEON_MST")
    base_missions = loader.base("F_MISSION_MST")
    base_challenges = loader.base("F_CHALLENGE_MST")

    jp_area_ids = {str(r["uv60hgDW"]) for r in base_areas}
    jp_dun_ids = {str(r["U9iHsau3"]) for r in base_dungeons}
    jp_mis_ids = {str(r["qo3PECw6"]) for r in base_missions}
    jp_chal_ids = {str(r["V36ygRYs"]) for r in base_challenges}

    gl_area_by_id = {str(r["uv60hgDW"]): r for r in loader.gl("F_AREA_MST")}
    gl_dun_by_id = {str(r["U9iHsau3"]): r for r in loader.gl("F_DUNGEON_MST")}
    gl_mis_by_id = {str(r["qo3PECw6"]): r for r in loader.gl("F_MISSION_MST")}
    gl_chal_rows = loader.gl("F_CHALLENGE_MST")

    resp_mids = {k.split("@", 1)[1] for k in resp if k.startswith("jnw49dUq@")}
    playable_mids = (
        set(ev_enc["missions"])
        | set(ev_bat["missions"])
        | set(ev_bat.get("resource_missions", {}))
        | resp_mids
    )
    arch_areas = {str(e["area"]): e for e in ev_arch["events"]}
    vortex_gl = {aid: r for aid, r in gl_area_by_id.items() if str(r.get("9Pb24aSy")) == "2"}

    standalone_areas = {
        aid
        for aid in (set(vortex_gl) - jp_area_ids) | SPEC_COLLIDING_AREAS
        if aid in arch_areas
        and any(
            m in playable_mids and str(gl_mis_by_id[m].get("Y4VoF8yu")) == "1"
            for m, r in gl_mis_by_id.items()
            if str(r["uv60hgDW"]) == aid
        )
    }
    assert len(standalone_areas) == 182, f"expected 182 standalone areas, got {len(standalone_areas)}"

    target_mids = {
        m
        for m, r in gl_mis_by_id.items()
        if m in playable_mids
        and str(r.get("Y4VoF8yu")) == "1"
        and (
            str(r["uv60hgDW"]) in standalone_areas
            or str(r["U9iHsau3"]) in SPLIT_GL_DUNGEON_TO_AREA
            or (str(r["uv60hgDW"]) in SPEC_SHARED_AREAS and str(r["U9iHsau3"]) not in jp_dun_ids)
        )
    }
    target_duns = {str(gl_mis_by_id[m]["U9iHsau3"]) for m in target_mids}
    shared_gl_duns = {
        d for d in target_duns if str(gl_dun_by_id[d]["uv60hgDW"]) in SPEC_SHARED_AREAS
    }
    assert len(shared_gl_duns) == 6, f"expected 6 shared GL dungeons, got {len(shared_gl_duns)}"
    assert len(target_duns) == 334, f"expected 334 dungeons, got {len(target_duns)}"
    assert len(target_mids) == 1353, f"expected 1353 missions, got {len(target_mids)}"

    active_gl_items = [
        it for st in manifest["subtabs"] for it in st["items"] if it["source"] == "GL"
    ]
    active_jp_items = [
        it for st in manifest["subtabs"] for it in st["items"] if it["source"] == "JP"
    ]
    active_gl_raw_areas = {str(it["raw_area_id"]) for it in active_gl_items}
    assert len(active_gl_raw_areas) == 112, f"expected 112 active GL areas, got {len(active_gl_raw_areas)}"
    assert (active_gl_raw_areas - set(SPLIT_GL_AREA_SPEC)) <= standalone_areas, (
        "active non-split GL areas must be subset of 182 pool"
    )
    log(
        f"      scope verified: 182 standalone + 4 split ({len(active_gl_raw_areas)} active) "
        f"+ 2 shared ({len(shared_gl_duns)} GL dungeons) = {len(target_duns)} dungeons, "
        f"{len(target_mids)} missions"
    )

    # ----------------------------------------------------------------------- #
    # [3/10] Deterministic collision remaps (Areas, Dungeons, Missions, Challenges, Icons, AI)
    # ----------------------------------------------------------------------- #
    pinned_path = overlay_dir / "gl_remap_v021_pinned.json"
    pinned_remap: dict = (
        json.loads(pinned_path.read_text(encoding="utf-8"))
        if pinned_path.is_file()
        else {}
    )
    pinned_areas: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("areas") or {}).items()
    }
    pinned_dungeons: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("dungeons") or {}).items()
    }
    pinned_missions: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("missions") or {}).items()
    }
    pinned_challenges: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("challenges") or {}).items()
    }
    pinned_abilities: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("abilities") or {}).items()
    }
    pinned_ai: dict[str, str] = {
        str(k): str(v) for k, v in (pinned_remap.get("ai") or {}).items()
    }
    log(
        f"[3/10] building deterministic collision remap tables "
        f"(pinned baseline: {pinned_path.name if pinned_remap else 'none'}, "
        f"switches={len(pinned_remap.get('switches') or {})}, "
        f"switch_positions={len(pinned_remap.get('switch_positions') or {})})"
    )
    # 3a. Area remaps: 14 active from vortex_5x5_manifest.json + 13 extra at 9820+
    manifest_area_remap: dict[str, str] = {
        str(k): str(v) for k, v in manifest["gl_area_remap"]["raw_to_served"].items()
    }
    all_used_area_ids = jp_area_ids | set(gl_area_by_id) | set(pinned_areas.values())
    area_remap: dict[str, str] = dict(manifest_area_remap)
    for raw_a, served_a in manifest_area_remap.items():
        if raw_a in pinned_areas:
            assert pinned_areas[raw_a] == served_a, (
                f"manifest area remap shifted vs pinned v0.2.1: {raw_a} -> {served_a} != {pinned_areas[raw_a]}"
            )
        else:
            assert served_a not in all_used_area_ids, f"manifest served_area_id collides: {served_a}"
        all_used_area_ids.add(served_a)
    next_extra_area = max(
        [9820] + [int(v) + 1 for v in pinned_areas.values() if 9820 <= int(v) <= 9899]
    )
    for raw_a in sorted(standalone_areas & jp_area_ids, key=int):
        if raw_a in area_remap:
            continue
        if raw_a in pinned_areas:
            served_a = pinned_areas[raw_a]
        else:
            while str(next_extra_area) in all_used_area_ids:
                next_extra_area += 1
            served_a = str(next_extra_area)
            next_extra_area += 1
        area_remap[raw_a] = served_a
        all_used_area_ids.add(served_a)
    area_remap_rev = {v: k for k, v in area_remap.items()}

    # 3b. Dungeon remaps: 14 active colliding first, then 11 non-exposed at 980000+
    all_used_dun_ids = jp_dun_ids | set(gl_dun_by_id) | set(pinned_dungeons.values())
    coll_duns_all = sorted(target_duns & jp_dun_ids, key=int)
    coll_duns_active = [
        d for d in coll_duns_all if str(gl_dun_by_id[d]["uv60hgDW"]) in active_gl_raw_areas
    ]
    coll_duns_extra = [d for d in coll_duns_all if d not in set(coll_duns_active)]
    dungeon_remap: dict[str, str] = {}
    next_dun = max([980000] + [int(v) + 1 for v in pinned_dungeons.values()])
    for orig_d in coll_duns_active + coll_duns_extra:
        if orig_d in pinned_dungeons:
            served_d = pinned_dungeons[orig_d]
        else:
            while str(next_dun) in all_used_dun_ids:
                next_dun += 1
            served_d = str(next_dun)
            next_dun += 1
        dungeon_remap[orig_d] = served_d
        all_used_dun_ids.add(served_d)

    # 3c. Mission remaps: exact 22 active from sp_challenge_v021.json + 18 extra at 98000023+
    sp_m_remap: dict[str, str] = {
        str(k): str(v)
        for k, v in sp_challenge_doc["_meta"]["deterministic_remap_rules"][
            "colliding_active_gl_missions_raw_to_served"
        ].items()
    }
    all_used_mis_ids = jp_mis_ids | set(gl_mis_by_id) | set(pinned_missions.values())
    mission_remap: dict[str, str] = dict(sp_m_remap)
    for raw_m, served_m in sp_m_remap.items():
        assert raw_m in target_mids and raw_m in jp_mis_ids, f"unexpected sp_m_remap key: {raw_m}"
        if raw_m in pinned_missions:
            assert pinned_missions[raw_m] == served_m, (
                f"sp_m_remap shifted vs pinned v0.2.1: {raw_m} -> {served_m} != {pinned_missions[raw_m]}"
            )
        else:
            assert served_m not in all_used_mis_ids, f"sp_m_remap target collides: {served_m}"
        all_used_mis_ids.add(served_m)
    next_mis = max(
        [int(v) + 1 for v in mission_remap.values()]
        + [int(v) + 1 for v in pinned_missions.values()]
    )
    for raw_m in sorted(target_mids & jp_mis_ids, key=int):
        if raw_m in mission_remap:
            continue
        if raw_m in pinned_missions:
            served_m = pinned_missions[raw_m]
        else:
            while str(next_mis) in all_used_mis_ids:
                next_mis += 1
            served_m = str(next_mis)
            next_mis += 1
        mission_remap[raw_m] = served_m
        all_used_mis_ids.add(served_m)
    mission_remap_rev = {v: k for k, v in mission_remap.items()}

    # 3d. Icon remaps (2 colliding banner icons 8993055, 9000002 -> 1600000001+)
    base_icons = loader.base("F_ICON_MST")
    base_icon_by_id = {str(r["0HUPxDf1"]): r for r in base_icons}
    gl_icon_by_id = {str(r["0HUPxDf1"]): r for r in loader.gl("F_ICON_MST")}
    all_used_icon_ids = set(base_icon_by_id) | set(gl_icon_by_id)
    icon_remap: dict[str, str] = {}
    next_icon = 1600000001
    event_icon_refs: set[str] = set()
    for aid in standalone_areas:
        ic = str(gl_area_by_id[aid].get("0HUPxDf1", "")).strip()
        if ic and ic != "0":
            event_icon_refs.add(ic)
    for did in target_duns:
        for col in ("0HUPxDf1", "amG29ZFs"):
            ic = str(gl_dun_by_id[did].get(col, "")).strip()
            if ic and ic != "0":
                event_icon_refs.add(ic)
    for ic in sorted(event_icon_refs, key=int):
        if (
            ic in base_icon_by_id
            and ic in gl_icon_by_id
            and base_icon_by_id[ic].get("qtkvrS60") != gl_icon_by_id[ic].get("qtkvrS60")
        ):
            while str(next_icon) in all_used_icon_ids:
                next_icon += 1
            icon_remap[ic] = str(next_icon)
            all_used_icon_ids.add(str(next_icon))
            next_icon += 1

    log(
        f"      remaps: areas={len(area_remap)} (14 active + {len(area_remap)-14} extra), "
        f"dungeons={len(dungeon_remap)}, missions={len(mission_remap)} "
        f"(22 active + {len(mission_remap)-22} extra), icons={len(icon_remap)}"
    )

    # ----------------------------------------------------------------------- #
    # [4/10] Collect ALL reward/recipe/ability/monster/AI/emblem entities
    # ----------------------------------------------------------------------- #
    log("[4/10] collecting full reward, recipe, ability, monster, AI, and emblem closures")
    base_items = loader.base("F_ITEM_MST")
    base_item_ex = loader.base("F_ITEM_EXPLAIN_MST")
    base_equips = loader.base("F_EQUIP_ITEM_MST")
    base_equip_ex = loader.base("F_EQUIP_ITEM_EXPLAIN_MST")
    base_materias = loader.base("F_MATERIA_MST")
    base_imps = loader.base("F_IMPORTANT_ITEM_MST")
    base_imp_ex = loader.base("F_IMPORTANT_ITEM_EXPLAIN_MST")
    base_recipes = loader.base("F_RECIPE_MST")
    base_recbooks = loader.base("F_RECIPE_BOOK_MST")
    base_abilities = loader.base("F_ABILITY_MST")
    base_ability_ex = loader.base("F_ABILITY_EXPLAIN_MST")
    base_effects = loader.base("F_EFFECT_MST")
    base_field_effects = loader.base("F_FIELD_EFFECT_MST")
    base_emblems = loader.base("F_EMBLEM_ITEM_MST")

    ex_item_ids = {str(r["tL6G9egd"]) for r in base_items}
    ex_item_ex_ids = {str(r["tL6G9egd"]) for r in base_item_ex}
    ex_equip_ids = {str(r["J1YX9kmM"]) for r in base_equips}
    ex_equip_ex_ids = {str(r["J1YX9kmM"]) for r in base_equip_ex}
    ex_mat_ids = {str(r["H5jBL0Vf"]) for r in base_materias}
    ex_imp_ids = {str(r["2dfixko3"]) for r in base_imps}
    ex_imp_ex_ids = {str(r["2dfixko3"]) for r in base_imp_ex}
    ex_rec_ids = {str(r["MpNE6gB5"]) for r in base_recipes}
    ex_recbook_ids = {str(r["staFu8U1"]) for r in base_recbooks}
    base_ab_by_id = {str(r["Ga5V42LZ"]): r for r in base_abilities}
    ex_ab_ex_ids = {str(r["Ga5V42LZ"]) for r in base_ability_ex}
    ex_eff_ids = {str(r["h5t4yBm2"]) for r in base_effects}
    ex_fe_ids = {str(r["Kj4V1iGe"]) for r in base_field_effects}
    ex_emblem_ids = {str(r["0w6XzofV"]) for r in base_emblems}

    gl_item_by_id = {str(r["tL6G9egd"]): r for r in loader.gl("F_ITEM_MST")}
    gl_item_ex_by_id = {str(r["tL6G9egd"]): r for r in loader.gl("F_ITEM_EXPLAIN_MST")}
    gl_equip_by_id = {str(r["J1YX9kmM"]): r for r in loader.gl("F_EQUIP_ITEM_MST")}
    gl_equip_ex_by_id = {str(r["J1YX9kmM"]): r for r in loader.gl("F_EQUIP_ITEM_EXPLAIN_MST")}
    gl_mat_by_id = {str(r["H5jBL0Vf"]): r for r in loader.gl("F_MATERIA_MST")}
    gl_imp_by_id = {str(r["2dfixko3"]): r for r in loader.gl("F_IMPORTANT_ITEM_MST")}
    gl_imp_ex_by_id = {str(r["2dfixko3"]): r for r in loader.gl("F_IMPORTANT_ITEM_EXPLAIN_MST")}
    gl_rec_by_id = {str(r["MpNE6gB5"]): r for r in loader.gl("F_RECIPE_MST")}
    gl_recbook_by_id = {str(r["staFu8U1"]): r for r in loader.gl("F_RECIPE_BOOK_MST")}
    gl_ab_by_id = {str(r["Ga5V42LZ"]): r for r in loader.gl("F_ABILITY_MST")}
    gl_ab_ex_by_id = {str(r["Ga5V42LZ"]): r for r in loader.gl("F_ABILITY_EXPLAIN_MST")}
    gl_eff_by_id = {str(r["h5t4yBm2"]): r for r in loader.gl("F_EFFECT_MST")}
    gl_fe_by_id = {str(r["Kj4V1iGe"]): r for r in loader.gl("F_FIELD_EFFECT_MST")}
    gl_emblem_by_id = {str(r["0w6XzofV"]): r for r in loader.gl("F_EMBLEM_ITEM_MST")}

    gl_usc_rows = loader.base("F_UNIT_SERIES_CHALLENGE_MST")
    gl_morale_mis = loader.base("F_MORALE_MISSION_MST")
    gl_morale_before = loader.base("F_MORALE_BEFORE_BATTLE_RULE_MST")
    gl_morale_in = loader.base("F_MORALE_IN_BATTLE_RULE_MST")
    gl_gambit = loader.base("F_TFA_GAMBIT_MST")
    gl_gambit_evt = loader.base("F_TFA_GAMBIT_EVENT_MST")

    # Collect ALL reward references across every v0.2.1 source
    ref_rewards: dict[str, set[str]] = defaultdict(set)

    # (a) Ported missions & challenges (dX6cor8j only for challenges; reward cols for missions)
    for mid in target_mids:
        mr = gl_mis_by_id[mid]
        for v in mr.values():
            parse_reward_tokens(v, ref_rewards)
        b = resp.get(f"jnw49dUq@{mid}") or (ev_enc["missions"].get(mid) or {}).get("bundle")
        if isinstance(b, dict):
            for r in b.get("y35YvQjZ") or []:
                for col in DROP_COLS:
                    parse_reward_tokens(r.get(col), ref_rewards)
    for ch in gl_chal_rows:
        if str(ch.get("qo3PECw6")) in target_mids and str(ch.get("V36ygRYs")) not in STALE_COW_S1_CHALLENGES:
            parse_reward_tokens(ch.get("dX6cor8j"), ref_rewards)

    # (b) Explicit fallback rewards (9000405 -> 1500000005, 10660804 -> 1209001433..1436)
    parse_reward_tokens(MISSION_9000405_FALLBACK_REWARD, ref_rewards)
    for rw in MISSION_10660804_FALLBACK_REWARDS:
        parse_reward_tokens(rw, ref_rewards)

    # (c) CoW clash_level_rewards.json & 16 permanent_shops.json
    walk_json_rewards(clash_rewards, ref_rewards)
    walk_json_rewards(perm_shops, ref_rewards)

    # (d) F_UNIT_SERIES_CHALLENGE_MST (391 rows)
    for row in gl_usc_rows:
        parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)

    # (e) Non-CoW F_SEASON_EVENT_REWARD_MST + raid_archive.json + raid_rewards.json
    for row in loader.gl("F_SEASON_EVENT_REWARD_MST"):
        pv = str(row.get("pvS5A4kE", ""))
        if pv.isdigit() and not (7000000 <= int(pv) < 8000000):
            parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)
    for fn in ("raid_archive.json", "raid_rewards.json"):
        rp = upstream_dir / fn
        if rp.is_file():
            walk_json_rewards(json.loads(rp.read_text(encoding="utf-8")), ref_rewards)

    # (f) sp_challenge_v021.json (553 rows + panel full-clear & line rewards)
    for row in sp_challenge_doc["rows"]:
        parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)
    for gm in sp_challenge_doc["groups"]:
        parse_reward_tokens(gm.get("full_clear_reward"), ref_rewards)
        for lr in gm.get("panel_line_rewards") or ():
            parse_reward_tokens(lr, ref_rewards)

    # (g) Union with all translated reward entities so nothing translated is left unmerged
    ref_rewards["20"].update(tr_tables.get("F_ITEM_MST", {}).keys())
    ref_rewards["21"].update(tr_tables.get("F_EQUIP_ITEM_MST", {}).keys())
    ref_rewards["22"].update(tr_tables.get("F_MATERIA_MST", {}).keys())
    ref_rewards["23"].update(tr_tables.get("F_IMPORTANT_ITEM_MST", {}).keys())
    ref_rewards["60"].update(tr_tables.get("F_RECIPE_MST", {}).keys())
    ref_rewards["60"].update(tr_tables.get("F_RECIPE_BOOK_MST", {}).keys())

    # (g2) Self-heal ALL v0.2.0 F_NV_EX_CLASS_UP_MST & F_UNIT_CLASS_UP_MST costs & rewards
    # (prevents unit_ex_class_up Refused("unknown master product") -> 4-star EX+0 bug on Richt/Eithne/2B/A2/FF)
    v20_nv_ex_rows = loader.base("F_NV_EX_CLASS_UP_MST")
    v20_unit_cu_rows = loader.base("F_UNIT_CLASS_UP_MST")
    for row in v20_nv_ex_rows:
        parse_reward_tokens(row.get("KCk8u0am"), ref_rewards)
        parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)
    for row in v20_unit_cu_rows:
        parse_reward_tokens(row.get("KCk8u0am"), ref_rewards)
        parse_reward_tokens(row.get("dX6cor8j"), ref_rewards)

    # (h) Transitive recipe closure (outputs + materials + GL recipes consuming new event items)
    expanded_recipes: set[str] = set(ref_rewards["60"])
    changed = True
    while changed:
        changed = False
        for rid_rec in list(expanded_recipes):
            rec = gl_rec_by_id.get(rid_rec)
            if not rec:
                continue
            ok = str(rec.get("gak9Gb3N", "")).strip()
            oi = str(rec.get("6uIYE15X", "")).strip()
            if ok in VALID_REWARD_KINDS and oi.isdigit():
                if oi not in ref_rewards[ok]:
                    ref_rewards[ok].add(oi)
                    changed = True
                if ok == "60" and oi not in expanded_recipes:
                    expanded_recipes.add(oi)
                    changed = True
            for col in ("HS7V6Ww1", "SKz5q4NQ"):
                before = sum(len(v) for v in ref_rewards.values())
                parse_reward_tokens(rec.get(col), ref_rewards)
                if sum(len(v) for v in ref_rewards.values()) > before:
                    changed = True
        new_items_now = ref_rewards["20"] - ex_item_ids
        for rid_rec, rec in gl_rec_by_id.items():
            if rid_rec in ex_rec_ids or rid_rec in expanded_recipes:
                continue
            mats = str(rec.get("HS7V6Ww1", ""))
            for part in mats.split(","):
                segs = part.strip().split(":")
                if len(segs) >= 2 and segs[0] == "20" and segs[1] in new_items_now:
                    expanded_recipes.add(rid_rec)
                    ref_rewards["60"].add(rid_rec)
                    changed = True
                    break

    new_item_ids = sorted((ref_rewards["20"] - ex_item_ids) & set(gl_item_by_id), key=int)
    new_equip_ids = sorted((ref_rewards["21"] - ex_equip_ids) & set(gl_equip_by_id), key=int)
    new_mat_ids = sorted((ref_rewards["22"] - ex_mat_ids) & set(gl_mat_by_id), key=int)
    new_imp_ids = sorted((ref_rewards["23"] - ex_imp_ids) & set(gl_imp_by_id), key=int)
    new_rec_ids = sorted((expanded_recipes - ex_rec_ids) & set(gl_rec_by_id), key=int)
    new_recbook_ids = sorted((expanded_recipes - ex_recbook_ids) & set(gl_recbook_by_id), key=int)
    new_emblem_ids = sorted(set(gl_emblem_by_id) - ex_emblem_ids, key=int)
    new_fe_ids = sorted((SPEC_FIELD_EFFECT_IDS - ex_fe_ids) & set(gl_fe_by_id), key=int)

    log(
        f"      new rewards: items={len(new_item_ids)}, equips={len(new_equip_ids)}, "
        f"materias={len(new_mat_ids)}, important={len(new_imp_ids)}, "
        f"recipes={len(new_rec_ids)}, recbooks={len(new_recbook_ids)}, "
        f"emblems={len(new_emblem_ids)}, field_effects={len(new_fe_ids)}"
    )

    # Collect all abilities referenced by new equips, materias, morale actions, op 1027, translated_ko
    needed_ab_ids: set[str] = set(OP1027_ABILITY_IDS) | set(tr_tables.get("F_ABILITY_MST", {}).keys())
    for eid in new_equip_ids:
        row = gl_equip_by_id[eid]
        for col in EQUIP_ABILITY_COLS:
            for tok in NUM_RE.findall(str(row.get(col, ""))):
                if tok in gl_ab_by_id and tok != "0":
                    needed_ab_ids.add(tok)
    for mid_m in new_mat_ids:
        row = gl_mat_by_id[mid_m]
        for col in MATERIA_ABILITY_COLS:
            for tok in NUM_RE.findall(str(row.get(col, ""))):
                if tok in gl_ab_by_id and tok != "0":
                    needed_ab_ids.add(tok)
    for row in gl_morale_mis:
        for col in ("545813a0", "57f09e93"):
            for part in str(row.get(col, "")).split(","):
                aid = part.split(":")[0].strip()
                if aid and aid in gl_ab_by_id:
                    needed_ab_ids.add(aid)

    # Transitive BFS over Ha9G5sCS for passive/triggered sub-abilities (e.g. CoW gear effects)
    ab_queue = list(needed_ab_ids)
    while ab_queue:
        aid = ab_queue.pop()
        row = gl_ab_by_id.get(aid)
        if not row:
            continue
        for tok in NUM_RE.findall(str(row.get("Ha9G5sCS", ""))):
            if len(tok) >= 5 and tok in gl_ab_by_id and tok not in needed_ab_ids:
                needed_ab_ids.add(tok)
                ab_queue.append(tok)

    # Resolve abilities against base (JP+v0.2.0) + v020_ability_remap; new collisions start above pinned v0.2.1 max
    jp_ab_cols = list(base_abilities[0].keys())
    used_ab_ids = set(base_ab_by_id) | set(gl_ab_by_id) | set(v020_ability_remap.values()) | set(pinned_abilities.values())
    next_v021_ab = max(
        [9901001] + [int(v) + 1 for v in pinned_abilities.values() if int(v) >= 9901001]
    )
    v021_ability_remap: dict[str, str] = {}
    new_ability_rows: list[dict] = []
    ported_ab_orig_by_final: dict[str, str] = {}
    ab_reused_v20 = 0
    ab_reused_same = 0

    for aid in sorted(needed_ab_ids, key=lambda x: (len(x), x)):
        if aid not in gl_ab_by_id:
            continue
        if aid in v020_ability_remap:
            ab_reused_v20 += 1
            continue
        gl_row = gl_ab_by_id[aid]
        if aid not in base_ab_by_id:
            aligned = P.align_ability_row(gl_row, jp_ab_cols)
            new_ability_rows.append(aligned)
            ported_ab_orig_by_final[aid] = aid
            continue
        base_row = base_ab_by_id[aid]
        if P.ability_identity(gl_row, jp_ab_cols) == P.ability_identity(base_row, jp_ab_cols):
            ab_reused_same += 1
            continue
        if aid in pinned_abilities:
            new_id = pinned_abilities[aid]
        else:
            while str(next_v021_ab) in used_ab_ids:
                next_v021_ab += 1
            new_id = str(next_v021_ab)
            next_v021_ab += 1
        used_ab_ids.add(new_id)
        v021_ability_remap[aid] = new_id
        aligned = P.align_ability_row(gl_row, jp_ab_cols, new_id=new_id)
        new_ability_rows.append(aligned)
        ported_ab_orig_by_final[new_id] = aid

    ability_remap_all: dict[str, str] = {**v020_ability_remap, **v021_ability_remap}
    ab_replacer = P.make_token_replacer(ability_remap_all)

    # Rewrite ability references inside newly ported ability rows themselves
    for row in new_ability_rows:
        for col, val in list(row.items()):
            if isinstance(val, str) and col not in ("0HUPxDf1", "Ga5V42LZ", "G4L0YIB2"):
                row[col] = ab_replacer(val)

    # Do NOT port GL-only F_EFFECT_MST rows whose .bmb VFX files are absent from JP/v0.2.0 CPKs
    # (libgame.so safely null-checks missing EffectMst*, matching port_gl_units.py contract).
    log(
        f"      abilities: needed={len(needed_ab_ids)}, new_rows={len(new_ability_rows)}, "
        f"v020_remap_reused={ab_reused_v20}, same_reused={ab_reused_same}, "
        f"v021_new_remaps={len(v021_ability_remap)} ({v021_ability_remap})"
    )

    # ----------------------------------------------------------------------- #
    # [5/10] Build ported Area / Dungeon / Mission / Challenge / Switch / Capture / AI / Monster rows
    # ----------------------------------------------------------------------- #
    log("[5/10] constructing ported Area, Dungeon, Mission, Challenge, Switch, Capture, AI, Monster rows")
    orphan_bg_fb: dict[str, str] = {
        str(k): str(v) for k, v in (res_entries.get("orphan_battle_bg_fallback") or {}).items()
    }

    # Build area title map from vortex_5x5_manifest.json (847 JP + 113 GL)
    manifest_jp_titles = {
        str(it["served_area_id"]): P.safe_master_text(str(it["title_ko"]))
        for it in active_jp_items
        if it.get("title_ko")
    }
    manifest_gl_titles = {
        str(it["raw_area_id"]): P.safe_master_text(str(it["title_ko"]))
        for it in active_gl_items
        if it.get("title_ko")
    }

    # Update JP active areas in base_areas with vortex_5x5_manifest Korean titles
    jp_area_titles_updated = 0
    for row in base_areas:
        aid = str(row["uv60hgDW"])
        if aid in manifest_jp_titles:
            row["G4L0YIB2"] = manifest_jp_titles[aid]
            jp_area_titles_updated += 1

    # Helper for translation lookup
    def lookup_ko(table: str, orig_id: str, col: str, fallback: str = "") -> str:
        t_row = tr_tables.get(table, {}).get(orig_id)
        if t_row and isinstance(t_row.get(col), str) and t_row[col].strip():
            return P.safe_master_text(t_row[col])
        return P.safe_master_text(fallback)

    # 5a. Ported F_AREA_MST (182 standalone GL areas + 4 split GL areas 9812..9815)
    cow_season_banners: list[dict] = list(res_entries.get("cow_season_banners") or [])
    cow_icon_by_raw_area: dict[str, str] = {
        str(e["raw_area_id"]): str(e["icon_id"]) for e in cow_season_banners
    }
    ported_areas: list[dict] = []
    for orig_aid in sorted(standalone_areas, key=int):
        row = dict(gl_area_by_id[orig_aid])
        row["uv60hgDW"] = area_remap.get(orig_aid, orig_aid)
        ic = str(row.get("0HUPxDf1", "")).strip()
        if orig_aid in cow_icon_by_raw_area:
            row["0HUPxDf1"] = cow_icon_by_raw_area[orig_aid]
        elif ic in icon_remap:
            row["0HUPxDf1"] = icon_remap[ic]
        if orig_aid in manifest_gl_titles:
            row["G4L0YIB2"] = manifest_gl_titles[orig_aid]
        else:
            row["G4L0YIB2"] = lookup_ko("F_AREA_MST", orig_aid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        ported_areas.append(row)

    tmpl_902 = {k: ("" if v is None else v) for k, v in gl_area_by_id["902"].items()}
    for split_aid in sorted(SPLIT_GL_AREA_SPEC, key=int):
        _, default_ko, icon_id = SPLIT_GL_AREA_SPEC[split_aid]
        assert split_aid not in jp_area_ids and split_aid not in gl_area_by_id, (
            f"split area ID collision: {split_aid}"
        )
        row = dict(tmpl_902)
        row["uv60hgDW"] = split_aid
        row["0HUPxDf1"] = icon_id
        row["G4L0YIB2"] = manifest_gl_titles.get(split_aid, P.safe_master_text(default_ko))
        row["juA0Z4m7"] = "0"
        ported_areas.append(row)

    # 5b. Ported F_DUNGEON_MST (334 dungeons: 324 standalone + 4 split + 6 shared)
    cow_blue_pearl_dungeons = frozenset({"952701", "952801", "952901"})
    ported_dungeons: list[dict] = []
    for orig_did in sorted(target_duns, key=int):
        row = dict(gl_dun_by_id[orig_did])
        orig_aid = str(row["uv60hgDW"])
        row["U9iHsau3"] = dungeon_remap.get(orig_did, orig_did)
        row["uv60hgDW"] = SPLIT_GL_DUNGEON_TO_AREA.get(orig_did, area_remap.get(orig_aid, orig_aid))
        for col in ("0HUPxDf1", "amG29ZFs"):
            ic = str(row.get(col, "")).strip()
            if orig_aid in cow_icon_by_raw_area:
                row[col] = cow_icon_by_raw_area[orig_aid]
            elif ic in icon_remap:
                row[col] = icon_remap[ic]
        bg = str(row.get("DYTx1Is3", "")).strip()
        if bg in orphan_bg_fb:
            row["DYTx1Is3"] = orphan_bg_fb[bg]
        if orig_did in cow_blue_pearl_dungeons:
            existing_obtain = [x.strip() for x in str(row.get("4TMf2Kjy", "")).split(",") if x.strip()]
            if "20:1209002041" not in existing_obtain:
                existing_obtain.append("20:1209002041")
            row["4TMf2Kjy"] = ",".join(existing_obtain)
        row["G4L0YIB2"] = lookup_ko("F_DUNGEON_MST", orig_did, "G4L0YIB2", row.get("G4L0YIB2", ""))
        ported_dungeons.append(row)

    # 5c. Ported F_MISSION_MST (1,359 playable missions)
    ported_missions: list[dict] = []
    cow_normalized_cnt = 0
    orphan_bg_replaced = 0
    for orig_mid in sorted(target_mids, key=int):
        row = dict(gl_mis_by_id[orig_mid])
        orig_aid = str(row["uv60hgDW"])
        orig_did = str(row["U9iHsau3"])
        row["qo3PECw6"] = mission_remap.get(orig_mid, orig_mid)
        row["uv60hgDW"] = SPLIT_GL_DUNGEON_TO_AREA.get(orig_did, area_remap.get(orig_aid, orig_aid))
        row["U9iHsau3"] = dungeon_remap.get(orig_did, orig_did)
        is_cow_mission = str(row.get("gQR24kST")) == "50" or str(row.get("CQN15Hgr")) == "50"
        if is_cow_mission:
            row["gQR24kST"] = "0"
            row["CQN15Hgr"] = "0"
            cow_normalized_cnt += 1
            cow_tier = int(row.get("Z0EN6jSh") or 1)
            row["DYTx1Is3"] = cow_progressive_bg_id(orig_aid, cow_tier)
        else:
            bg = str(row.get("DYTx1Is3", "")).strip()
            if bg in orphan_bg_fb:
                row["DYTx1Is3"] = orphan_bg_fb[bg]
                orphan_bg_replaced += 1
        if orig_mid == "9000405":
            row["1x4bG2J8"] = append_reward_csv(
                str(row.get("1x4bG2J8", "")), (MISSION_9000405_FALLBACK_REWARD,)
            )
        elif orig_mid == "10660804":
            row["1x4bG2J8"] = append_reward_csv(
                str(row.get("1x4bG2J8", "")), MISSION_10660804_FALLBACK_REWARDS
            )
        mis_name = lookup_ko("F_MISSION_MST", orig_mid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        if is_cow_mission:
            tier_suffix = COW_TIER_LABEL_KO.get(int(row.get("Z0EN6jSh") or 1), "")
            if tier_suffix and not mis_name.endswith(tier_suffix):
                mis_name = P.safe_master_text(f"{mis_name} {tier_suffix}")
        row["G4L0YIB2"] = mis_name
        ported_missions.append(row)

    # 5d. Ported F_SWITCH_MST synthesis & reachability gate (pinned to v0.2.1 IDs & bit positions)
    base_switches = loader.base("F_SWITCH_MST")
    jp_sw_by_id = {str(r["8vAYn3IX"]): r for r in base_switches}
    gl_sw_by_id = {str(r["8vAYn3IX"]): r for r in loader.gl("F_SWITCH_MST")}
    new_switch_rows, switch_remap = verify_and_sever_switches(
        ported_areas,
        ported_dungeons,
        ported_missions,
        jp_sw_by_id,
        gl_sw_by_id,
        base_missions,
        pinned=pinned_remap,
    )

    # 5e. Ported F_CHALLENGE_MST (filter out 20 stale JP Behemoth rows on CoW S1!)
    all_used_chal_ids = (
        set(jp_chal_ids)
        | {str(r["V36ygRYs"]) for r in gl_chal_rows}
        | set(pinned_challenges.values())
    )
    emitted_chal_pks = set(jp_chal_ids)
    next_chal = max([1200000001] + [int(v) + 1 for v in pinned_challenges.values()])
    challenge_remap: dict[str, str] = {}
    ported_challenges: list[dict] = []
    skipped_stale_cow_s1 = 0
    for ch in gl_chal_rows:
        orig_mid = str(ch.get("qo3PECw6", ""))
        if orig_mid not in target_mids:
            continue
        orig_cid = str(ch.get("V36ygRYs", ""))
        if orig_cid in STALE_COW_S1_CHALLENGES or orig_mid in COW_S1_RAW_MISSIONS:
            skipped_stale_cow_s1 += 1
            continue
        row = dict(ch)
        row["qo3PECw6"] = mission_remap.get(orig_mid, orig_mid)
        if orig_cid in emitted_chal_pks:
            if orig_cid in pinned_challenges and pinned_challenges[orig_cid] not in emitted_chal_pks:
                new_cid = pinned_challenges[orig_cid]
            else:
                while str(next_chal) in all_used_chal_ids:
                    next_chal += 1
                new_cid = str(next_chal)
                next_chal += 1
            all_used_chal_ids.add(new_cid)
            challenge_remap.setdefault(orig_cid, new_cid)
            row["V36ygRYs"] = new_cid
            emitted_chal_pks.add(new_cid)
        else:
            emitted_chal_pks.add(orig_cid)
        row["G4L0YIB2"] = lookup_ko("F_CHALLENGE_MST", orig_cid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        if row.get("dX6cor8j"):
            row["dX6cor8j"] = _normalize_fixed_reward_rate(row["dX6cor8j"])
        ported_challenges.append(row)
    assert skipped_stale_cow_s1 == 20, f"expected 20 stale CoW S1 Behemoth challenges skipped, got {skipped_stale_cow_s1}"

    # 5f. Ported F_MONSTER_DICTIONARY_MST, F_MONSTER_DICTIONARY_EXPLAIN_MST, F_MONSTER_SKILL_SET_MST
    base_mon_dic = loader.base("F_MONSTER_DICTIONARY_MST")
    base_mon_ex = loader.base("F_MONSTER_DICTIONARY_EXPLAIN_MST")
    base_mon_ss = loader.base("F_MONSTER_SKILL_SET_MST")
    jp_mon_ids = {str(r["V9j8wJcC"]) for r in base_mon_dic}
    jp_mon_ex_ids = {str(r["V9j8wJcC"]) for r in base_mon_ex}
    jp_mon_ss_ids = {str(r["A5x02C6a"]) for r in base_mon_ss}

    gl_mon_dic_by_id = {str(r["V9j8wJcC"]): r for r in loader.gl("F_MONSTER_DICTIONARY_MST")}
    gl_mon_ex_by_id = {str(r["V9j8wJcC"]): r for r in loader.gl("F_MONSTER_DICTIONARY_EXPLAIN_MST")}
    gl_mon_ss_by_id = {str(r["A5x02C6a"]): r for r in loader.gl("F_MONSTER_SKILL_SET_MST")}

    new_mon_dic: list[dict] = []
    for mid_d in sorted(set(gl_mon_dic_by_id) - jp_mon_ids, key=int):
        row = dict(gl_mon_dic_by_id[mid_d])
        row["G4L0YIB2"] = lookup_ko("F_MONSTER_DICTIONARY_MST", mid_d, "G4L0YIB2", row.get("G4L0YIB2", ""))
        new_mon_dic.append(row)
    new_mon_ex: list[dict] = []
    for mid_d in sorted(set(gl_mon_ex_by_id) - jp_mon_ex_ids, key=int):
        row = dict(gl_mon_ex_by_id[mid_d])
        row["T7aEx3Mj"] = lookup_ko("F_MONSTER_DICTIONARY_EXPLAIN_MST", mid_d, "T7aEx3Mj", row.get("T7aEx3Mj", ""))
        row["VC9F3eJn"] = lookup_ko("F_MONSTER_DICTIONARY_EXPLAIN_MST", mid_d, "VC9F3eJn", row.get("VC9F3eJn", ""))
        new_mon_ex.append(row)
    new_mon_ss = [
        dict(gl_mon_ss_by_id[sid]) for sid in sorted(set(gl_mon_ss_by_id) - jp_mon_ss_ids, key=int)
    ]
    merged_mon_ids = jp_mon_ids | {str(r["V9j8wJcC"]) for r in new_mon_dic}

    # 5g. Ported F_CAPTURE_MST
    base_captures = loader.base("F_CAPTURE_MST")
    jp_cap_pks = {str(r["1tA8EWxe"]) for r in base_captures}
    gl_cap_rows = loader.gl("F_CAPTURE_MST")
    all_used_cap_pks = set(jp_cap_pks) | {str(r["1tA8EWxe"]) for r in gl_cap_rows}
    emitted_cap_pks = set(jp_cap_pks)
    next_cap_pk = 2010000001
    capture_remap: dict[str, str] = {}
    ported_captures: list[dict] = []
    skipped_cap_bad_mon = 0
    for cap in gl_cap_rows:
        orig_mid = str(cap.get("qo3PECw6", ""))
        if orig_mid not in target_mids:
            continue
        mon_ref = str(cap.get("v7aU2jer", "")).split(":")[0].strip()
        if mon_ref and mon_ref != "0" and mon_ref not in merged_mon_ids:
            skipped_cap_bad_mon += 1
            continue
        row = dict(cap)
        orig_pk = str(row["1tA8EWxe"])
        row["qo3PECw6"] = mission_remap.get(orig_mid, orig_mid)
        if orig_pk in emitted_cap_pks or orig_mid in mission_remap:
            while str(next_cap_pk) in all_used_cap_pks:
                next_cap_pk += 1
            new_pk = str(next_cap_pk)
            all_used_cap_pks.add(new_pk)
            next_cap_pk += 1
            capture_remap.setdefault(orig_pk, new_pk)
            row["1tA8EWxe"] = new_pk
            emitted_cap_pks.add(new_pk)
        else:
            emitted_cap_pks.add(orig_pk)
        row["ABv20RFN"] = P.safe_master_text(str(row.get("ABv20RFN", "")))
        ported_captures.append(row)

    # 5h. Ported F_AI_MST (143 new + 4 colliding cloned to 2070000001..2070000004)
    base_ai_rows = loader.base("F_AI_MST")
    jp_ai_by_id: dict[str, list[dict]] = defaultdict(list)
    for r in base_ai_rows:
        jp_ai_by_id[str(r["8a6gAwN9"])].append(r)
    gl_ai_by_id: dict[str, list[dict]] = defaultdict(list)
    for r in loader.gl("F_AI_MST"):
        gl_ai_by_id[str(r["8a6gAwN9"])].append(r)

    ref_ai_ids: set[str] = set()
    for mid in target_mids:
        b = resp.get(f"jnw49dUq@{mid}") or (ev_enc["missions"].get(mid) or {}).get("bundle")
        if isinstance(b, dict):
            for part in b.get("bV34YIJQ") or []:
                aid = str(part.get("8a6gAwN9", "")).strip()
                if aid and aid != "0":
                    ref_ai_ids.add(aid)

    used_ai_ids = set(jp_ai_by_id) | set(gl_ai_by_id) | set(pinned_ai.values())
    next_ai = max([2070000001] + [int(v) + 1 for v in pinned_ai.values()])
    ai_remap: dict[str, str] = {}
    new_ai_rows: list[dict] = []
    ai_new_groups = 0
    for aid in sorted(ref_ai_ids, key=int):
        if aid not in gl_ai_by_id:
            continue
        if aid not in jp_ai_by_id:
            for r in gl_ai_by_id[aid]:
                new_ai_rows.append(dict(r))
            ai_new_groups += 1
        elif ai_group_signature(gl_ai_by_id[aid]) != ai_group_signature(jp_ai_by_id[aid]):
            if aid in pinned_ai:
                new_aid = pinned_ai[aid]
            else:
                while str(next_ai) in used_ai_ids:
                    next_ai += 1
                new_aid = str(next_ai)
                next_ai += 1
            used_ai_ids.add(new_aid)
            ai_remap[aid] = new_aid
            for r in gl_ai_by_id[aid]:
                cloned = dict(r)
                cloned["8a6gAwN9"] = new_aid
                new_ai_rows.append(cloned)

    log(
        f"      ported: areas={len(ported_areas)} (JP titles updated={jp_area_titles_updated}), "
        f"dungeons={len(ported_dungeons)}, missions={len(ported_missions)} (CoW norm={cow_normalized_cnt}, "
        f"orphan BG fixed={orphan_bg_replaced}), challenges={len(ported_challenges)} (stale S1 skipped={skipped_stale_cow_s1}), "
        f"switches_synth={len(new_switch_rows)}, captures={len(ported_captures)}, "
        f"ai_groups={ai_new_groups}+{len(ai_remap)} remapped"
    )

    # ----------------------------------------------------------------------- #
    # [6/10] Localize & merge rewards, recipes, abilities, emblems, morale, gambit, USC, SP_CHALLENGE, resources
    # ----------------------------------------------------------------------- #
    log("[6/10] merging rewards, recipes, abilities, emblems, USC, morale, gambit, SP_CHALLENGE, resources")

    def resolve_ability_text(final_aid: str, orig_aid: str, raw_name: str, raw_desc: str) -> tuple[str, str]:
        # 1. Exact translated_ko table entry
        ko_nm = tr_tables.get("F_ABILITY_MST", {}).get(orig_aid, {}).get("G4L0YIB2")
        ko_ds = tr_tables.get("F_ABILITY_EXPLAIN_MST", {}).get(orig_aid, {}).get("T7aEx3Mj")
        # 2. If remapped from an existing JP/v0.2.0 ability (e.g. 100730/107010/217620), inherit its Korean name/desc
        if not ko_nm and orig_aid in base_ab_by_id:
            ko_nm = str(base_ab_by_id[orig_aid].get("G4L0YIB2", "")).strip()
        if not ko_ds and orig_aid in ex_ab_ex_ids:
            base_ex_map = {str(r["Ga5V42LZ"]): str(r.get("T7aEx3Mj", "")) for r in base_ability_ex}
            ko_ds = base_ex_map.get(orig_aid, "").strip()
        # 3. F_TEXT English -> translated_ko / v020 by_en fallback
        en_nm = ft_ab_name.get(f"MST_ABILITY_NAME_{orig_aid}") or P.clean_text_whitespace(raw_name)
        en_ds = ft_ab_desc.get(f"MST_ABILITY_SHORTDESCRIPTION_{orig_aid}") or P.clean_text_whitespace(raw_desc)
        if not ko_nm and en_nm:
            ko_nm = (
                tr_by_cat.get("abilities", {}).get(en_nm)
                or tr_by_en.get(en_nm)
                or v020_by_en.get(en_nm)
                or en_nm
            )
        if not ko_ds and en_ds:
            ko_ds = (
                tr_by_cat.get("abilities_desc", {}).get(en_ds)
                or tr_by_en.get(en_ds)
                or v020_by_en.get(en_ds)
                or en_ds
            )
        return P.safe_master_text(ko_nm or ""), P.safe_master_text(ko_ds or "")

    # 6a. F_ITEM_MST & F_ITEM_EXPLAIN_MST
    item_ex_cols = list(base_item_ex[0].keys())
    new_items: list[dict] = []
    new_item_ex: list[dict] = []
    for iid in new_item_ids:
        row = dict(gl_item_by_id[iid])
        if iid in EXTRA_ITEM_KO:
            row["G4L0YIB2"] = P.safe_master_text(EXTRA_ITEM_KO[iid]["name"])
        else:
            en_nm = ft_item_name.get(f"MST_ITEM_NAME_{iid}") or str(row.get("G4L0YIB2", ""))
            row["G4L0YIB2"] = lookup_ko("F_ITEM_MST", iid, "G4L0YIB2", tr_by_en.get(en_nm, en_nm))
        new_items.append(row)
        if iid not in ex_item_ex_ids:
            ex_src = gl_item_ex_by_id.get(iid) or {c: "" for c in item_ex_cols}
            ex_row = {c: str(ex_src.get(c, "")) for c in item_ex_cols}
            ex_row["tL6G9egd"] = iid
            if iid in EXTRA_ITEM_KO:
                ex_row["T7aEx3Mj"] = P.safe_master_text(EXTRA_ITEM_KO[iid]["short"])
                ex_row["VC9F3eJn"] = P.safe_master_text(EXTRA_ITEM_KO[iid]["long"])
            else:
                en_s = ft_item_short.get(f"MST_ITEM_SHORTDESCRIPTION_{iid}") or ex_row.get("T7aEx3Mj", "")
                en_l = ft_item_long.get(f"MST_ITEM_LONGDESCRIPTION_{iid}") or ex_row.get("VC9F3eJn", "")
                ex_row["T7aEx3Mj"] = lookup_ko("F_ITEM_EXPLAIN_MST", iid, "T7aEx3Mj", tr_by_en.get(en_s, en_s))
                ex_row["VC9F3eJn"] = lookup_ko("F_ITEM_EXPLAIN_MST", iid, "VC9F3eJn", tr_by_en.get(en_l, en_l))
            new_item_ex.append(ex_row)

    # 6b. F_EQUIP_ITEM_MST & F_EQUIP_ITEM_EXPLAIN_MST (apply ability_remap_all!)
    equip_ex_cols = list(base_equip_ex[0].keys())
    new_equips: list[dict] = []
    new_equip_ex: list[dict] = []
    for eid in new_equip_ids:
        row = dict(gl_equip_by_id[eid])
        for col in EQUIP_ABILITY_COLS:
            if col in row and isinstance(row[col], str):
                row[col] = ab_replacer(row[col])
        ko_nm = lookup_ko("F_EQUIP_ITEM_MST", eid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = ko_nm
        if "cnLF6Cz1" in row:
            row["cnLF6Cz1"] = ko_nm
        new_equips.append(row)
        if eid not in ex_equip_ex_ids:
            ex_src = gl_equip_ex_by_id.get(eid) or {c: "" for c in equip_ex_cols}
            ex_row = {c: str(ex_src.get(c, "")) for c in equip_ex_cols}
            ex_row["J1YX9kmM"] = eid
            ex_row["T7aEx3Mj"] = lookup_ko("F_EQUIP_ITEM_EXPLAIN_MST", eid, "T7aEx3Mj", ex_row.get("T7aEx3Mj", ""))
            ex_row["VC9F3eJn"] = lookup_ko("F_EQUIP_ITEM_EXPLAIN_MST", eid, "VC9F3eJn", ex_row.get("VC9F3eJn", ""))
            new_equip_ex.append(ex_row)

    # 6c. F_MATERIA_MST (apply ability_remap_all!)
    new_materias: list[dict] = []
    for mid_m in new_mat_ids:
        row = dict(gl_mat_by_id[mid_m])
        for col in MATERIA_ABILITY_COLS:
            if col in row and isinstance(row[col], str):
                row[col] = ab_replacer(row[col])
        ko_nm = lookup_ko("F_MATERIA_MST", mid_m, "G4L0YIB2", row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = ko_nm
        if "cnLF6Cz1" in row:
            row["cnLF6Cz1"] = ko_nm
        new_materias.append(row)

    # 6d. F_IMPORTANT_ITEM_MST & F_IMPORTANT_ITEM_EXPLAIN_MST
    imp_ex_cols = list(base_imp_ex[0].keys())
    new_imps: list[dict] = []
    new_imp_ex: list[dict] = []
    for iid in new_imp_ids:
        row = dict(gl_imp_by_id[iid])
        row["G4L0YIB2"] = lookup_ko("F_IMPORTANT_ITEM_MST", iid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        new_imps.append(row)
        if iid not in ex_imp_ex_ids:
            ex_src = gl_imp_ex_by_id.get(iid) or {c: "" for c in imp_ex_cols}
            ex_row = {c: str(ex_src.get(c, "")) for c in imp_ex_cols}
            ex_row["2dfixko3"] = iid
            for col in ("T7aEx3Mj", "VC9F3eJn", "ShTbN3q9"):
                if col in ex_row:
                    ex_row[col] = lookup_ko("F_IMPORTANT_ITEM_EXPLAIN_MST", iid, col, ex_row.get(col, ""))
            new_imp_ex.append(ex_row)

    # 6e. F_RECIPE_MST & F_RECIPE_BOOK_MST
    new_recipes: list[dict] = []
    for rid_rec in new_rec_ids:
        row = dict(gl_rec_by_id[rid_rec])
        if rid_rec in EXTRA_RECIPE_KO:
            row["VC9F3eJn"] = P.safe_master_text(EXTRA_RECIPE_KO[rid_rec]["desc"])
        else:
            row["VC9F3eJn"] = lookup_ko("F_RECIPE_MST", rid_rec, "VC9F3eJn", row.get("VC9F3eJn", ""))
        new_recipes.append(row)
    new_recbooks: list[dict] = []
    for rbid in new_recbook_ids:
        row = dict(gl_recbook_by_id[rbid])
        if rbid in EXTRA_RECIPE_KO:
            row["G4L0YIB2"] = P.safe_master_text(EXTRA_RECIPE_KO[rbid]["book"])
        else:
            row["G4L0YIB2"] = lookup_ko("F_RECIPE_BOOK_MST", rbid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        new_recbooks.append(row)

    # 6f. F_ABILITY_MST & F_ABILITY_EXPLAIN_MST localization + MST_ABILITY_PARAM_MSG resolution
    ab_ex_cols = list(base_ability_ex[0].keys())
    new_ability_ex: list[dict] = []
    for row in new_ability_rows:
        final_aid = str(row["Ga5V42LZ"])
        orig_aid = ported_ab_orig_by_final[final_aid]
        ex_src = gl_ab_ex_by_id.get(orig_aid) or {"Ga5V42LZ": orig_aid, "T7aEx3Mj": ""}
        ko_nm, ko_ds = resolve_ability_text(
            final_aid, orig_aid, str(row.get("G4L0YIB2", "")), str(ex_src.get("T7aEx3Mj", ""))
        )
        row["G4L0YIB2"] = ko_nm
        if "Ha9G5sCS" in row and "MST_ABILITY_PARAM_MSG_" in str(row["Ha9G5sCS"]):
            row["Ha9G5sCS"] = P.PARAM_MSG_RE.sub(
                lambda m: P.safe_master_text(
                    tr_by_en.get(ft_param_msg.get(m.group(0), ""), ft_param_msg.get(m.group(0), "")),
                    is_param_msg=True,
                ),
                str(row["Ha9G5sCS"]),
            )
        if final_aid not in ex_ab_ex_ids:
            ex_row = {c: "" for c in ab_ex_cols}
            ex_row["Ga5V42LZ"] = final_aid
            ex_row["T7aEx3Mj"] = ko_ds
            new_ability_ex.append(ex_row)
            ex_ab_ex_ids.add(final_aid)

    # 6h. F_FIELD_EFFECT_MST (+3)
    new_field_effects: list[dict] = []
    for fid in new_fe_ids:
        row = dict(gl_fe_by_id[fid])
        row["T7aEx3Mj"] = lookup_ko("F_FIELD_EFFECT_MST", fid, "T7aEx3Mj", row.get("T7aEx3Mj", ""))
        row["VC9F3eJn"] = lookup_ko("F_FIELD_EFFECT_MST", fid, "VC9F3eJn", row.get("VC9F3eJn", ""))
        new_field_effects.append(row)

    # 6i. F_EMBLEM_ITEM_MST (182 GL-only emblems)
    new_emblems: list[dict] = []
    for emid in new_emblem_ids:
        row = dict(gl_emblem_by_id[emid])
        row["G4L0YIB2"] = lookup_ko("F_EMBLEM_ITEM_MST", emid, "G4L0YIB2", row.get("G4L0YIB2", ""))
        row["T7aEx3Mj"] = lookup_ko("F_EMBLEM_ITEM_MST", emid, "T7aEx3Mj", row.get("T7aEx3Mj", ""))
        new_emblems.append(row)

    # 6j. F_SEASON_EVENT_REWARD_MST (non-CoW GL-only rows)
    base_season_rew = loader.base("F_SEASON_EVENT_REWARD_MST")
    jp_ser_pks = {str(r["rYGk3Q7t"]) for r in base_season_rew}
    new_season_rew: list[dict] = []
    for row in loader.gl("F_SEASON_EVENT_REWARD_MST"):
        pv = str(row.get("pvS5A4kE", ""))
        pk = str(row.get("rYGk3Q7t", ""))
        if pv.isdigit() and not (7000000 <= int(pv) < 8000000) and pk not in jp_ser_pks:
            out_row = dict(row)
            if out_row.get("dX6cor8j"):
                out_row["dX6cor8j"] = _normalize_fixed_reward_rate(out_row["dX6cor8j"])
            new_season_rew.append(out_row)
            jp_ser_pks.add(pk)

    # 6k. F_SP_CHALLENGE_MST (+553 pre-verified Korean rows from sp_challenge_v021.json)
    base_sp_chal = loader.base("F_SP_CHALLENGE_MST")
    jp_sp_cols = list(base_sp_chal[0].keys())
    jp_sp_pks = {str(r["V36ygRYs"]) for r in base_sp_chal}
    new_sp_chal: list[dict] = []
    for r in sp_challenge_doc["rows"]:
        qid = str(r["V36ygRYs"])
        assert qid not in jp_sp_pks, f"F_SP_CHALLENGE_MST PK collision: {qid}"
        assert list(r.keys()) == jp_sp_cols or set(r.keys()) == set(jp_sp_cols), (
            f"F_SP_CHALLENGE_MST column mismatch on {qid}"
        )
        out_r = {c: str(r[c]) for c in jp_sp_cols}
        if out_r.get("dX6cor8j"):
            out_r["dX6cor8j"] = _normalize_fixed_reward_rate(out_r["dX6cor8j"])
        new_sp_chal.append(out_r)
        jp_sp_pks.add(qid)
    assert len(new_sp_chal) == 553, f"expected 553 sp_challenge rows, got {len(new_sp_chal)}"

    # 6l. GL-only server tables (USC, Morale, Gambit)
    merged_usc: list[dict] = []
    for row in gl_usc_rows:
        out_r = dict(row)
        orig_mid = str(out_r.get("qo3PECw6", ""))
        if orig_mid in mission_remap:
            out_r["qo3PECw6"] = mission_remap[orig_mid]
        merged_usc.append(out_r)

    merged_morale_mis: list[dict] = []
    for row in gl_morale_mis:
        out_r = dict(row)
        orig_mid = str(out_r.get("qo3PECw6", ""))
        if orig_mid in mission_remap:
            out_r["qo3PECw6"] = mission_remap[orig_mid]
        for col in ("545813a0", "57f09e93"):
            val = str(out_r.get(col) or "")
            if val:
                new_parts = []
                for part in val.split(","):
                    segs = part.split(":")
                    if segs and segs[0].strip() in ability_remap_all:
                        segs[0] = ability_remap_all[segs[0].strip()]
                    new_parts.append(":".join(segs))
                out_r[col] = ",".join(new_parts)
        merged_morale_mis.append(out_r)

    merged_morale_before: list[dict] = []
    for row in gl_morale_before:
        out_r = dict(row)
        rid = str(out_r.get("fdbe5c9b", ""))
        raw_key = str(out_r.get("6uvHX2JG", ""))
        if rid in tr_tables.get("F_MORALE_BEFORE_BATTLE_RULE_MST", {}):
            out_r["6uvHX2JG"] = lookup_ko("F_MORALE_BEFORE_BATTLE_RULE_MST", rid, "6uvHX2JG", raw_key)
        elif raw_key in ft_morale_before:
            en = ft_morale_before[raw_key]
            out_r["6uvHX2JG"] = P.safe_master_text(tr_by_en.get(en, en))
        merged_morale_before.append(out_r)

    merged_morale_in: list[dict] = []
    for row in gl_morale_in:
        out_r = dict(row)
        rid = str(out_r.get("bab41cb1", ""))
        raw_key = str(out_r.get("6uvHX2JG", ""))
        if rid in tr_tables.get("F_MORALE_IN_BATTLE_RULE_MST", {}):
            out_r["6uvHX2JG"] = lookup_ko("F_MORALE_IN_BATTLE_RULE_MST", rid, "6uvHX2JG", raw_key)
        elif raw_key in ft_morale_in:
            en = ft_morale_in[raw_key]
            out_r["6uvHX2JG"] = P.safe_master_text(tr_by_en.get(en, en))
        merged_morale_in.append(out_r)

    merged_gambit = [dict(r) for r in gl_gambit]
    # F_TFA_GAMBIT_EVENT_MST.pvS5A4kE stores CoW season IDs 7100000..7100034
    # (exvius_fortuna.py looks up str(7100000 + season_index(area))), not area_ids.
    merged_gambit_evt = [dict(r) for r in gl_gambit_evt]

    # 6m. Resource tables (F_RESOURCE_MST, F_RESOURCE_MAP_MST, F_BATTLE_BG_MST, F_ICON_MST)
    base_res = loader.base("F_RESOURCE_MST")
    res_pks = {str(r["9ZCEWn0z"]) for r in base_res}
    res_files = {str(r["pJ56sAEo"]) for r in base_res}
    new_res: list[dict] = []
    for r in res_entries["F_RESOURCE_MST"]:
        pk = str(r["9ZCEWn0z"])
        fn = str(r["pJ56sAEo"])
        if pk in res_pks or fn in res_files:
            continue
        new_res.append(dict(r))
        res_pks.add(pk)
        res_files.add(fn)

    # Repoint 12 unshipped JP SP4 preview rows (127034..127045: 700010304..700010405.cpk) to existing
    # res/flat/ stubs so LumpDownloadCheckScene::checkResourceVersionEv ("일괄 다운로드") resolves
    # 5,739 / 5,739 F_RESOURCE_MAP_MST entries without LocalLoad:cri_missing (-3997).
    unshipped_sp4_stubs = {
        **{str(rid): ("300", "999000101.cpk") for rid in (*range(127034, 127040), *range(127041, 127046))},
        "127040": ("200", "151010100.cpk"),
    }
    base_rmap: list[dict] = []
    repointed_sp4 = 0
    for r in loader.base("F_RESOURCE_MAP_MST"):
        row = dict(r)
        pk = str(row.get("Nnb20keZ") or "")
        if pk in unshipped_sp4_stubs:
            exp_kind, stub_cpk = unshipped_sp4_stubs[pk]
            assert str(row.get("dX0SkK3j")) == exp_kind, (
                f"F_RESOURCE_MAP_MST {pk} unexpected kind {row.get('dX0SkK3j')} != {exp_kind}"
            )
            row["pJ56sAEo"] = stub_cpk
            repointed_sp4 += 1
        base_rmap.append(row)
    assert repointed_sp4 == 12, f"expected 12 SP4 repointed rows, got {repointed_sp4}"
    rmap_pks = {str(r["Nnb20keZ"]) for r in base_rmap}
    new_rmap: list[dict] = []
    for r in res_entries["F_RESOURCE_MAP_MST"]:
        pk = str(r["Nnb20keZ"])
        if pk in rmap_pks:
            continue
        new_rmap.append(dict(r))
        rmap_pks.add(pk)

    base_bg = loader.base("F_BATTLE_BG_MST")
    bg_pks = {str(r["DYTx1Is3"]) for r in base_bg}
    new_bg: list[dict] = []
    for r in res_entries["F_BATTLE_BG_MST"]:
        pk = str(r["DYTx1Is3"])
        if pk in bg_pks:
            continue
        new_bg.append(dict(r))
        bg_pks.add(pk)
    # Ensure orphan BG fallback target (100001) resolves to a valid JP battleBg1.cpk entry
    for fb_bg in sorted(set(orphan_bg_fb.values())):
        if fb_bg not in bg_pks:
            tmpl = next((r for r in base_bg if str(r["DYTx1Is3"]) == "100021"), base_bg[0])
            alias = dict(tmpl)
            alias["DYTx1Is3"] = fb_bg
            new_bg.append(alias)
            bg_pks.add(fb_bg)

    # F_ICON_MST: add remapped icons (1600000001+), all referenced GL icons missing from base, + 16 synthetic icons
    icon_cols = list(base_icons[0].keys())
    have_icon_pks = set(base_icon_by_id)
    new_icons: list[dict] = []

    def add_icon_row(pk: str, name: str, filename: str) -> None:
        if pk in have_icon_pks:
            return
        row = {c: "" for c in icon_cols}
        row["0HUPxDf1"] = pk
        row["G4L0YIB2"] = P.safe_master_text(name)
        row["qtkvrS60"] = filename
        new_icons.append(row)
        have_icon_pks.add(pk)

    for orig_ic, new_ic in sorted(icon_remap.items(), key=lambda kv: int(kv[1])):
        src = gl_icon_by_id[orig_ic]
        add_icon_row(new_ic, str(src.get("G4L0YIB2", "")), str(src.get("qtkvrS60", "")))

    all_needed_icon_ids: set[str] = set(event_icon_refs)
    for rows_src in (new_items, new_equips, new_materias, new_imps, new_emblems, new_ability_rows):
        for r in rows_src:
            ic = str(r.get("0HUPxDf1", "")).strip()
            if ic and ic != "0":
                all_needed_icon_ids.add(ic)
    # Known upstream GL F_ICON_MST filename mislinks:
    # - 9000112 ("Save Your Elf") wrongly pointed to global_spd_bn_list_00091.png (Noctis Unit Intro Quest);
    #   repoint to event_992.png (clean Save Your Elf banner in spdungeon_gl.cpk & jp_event_art.json).
    ICON_FILENAME_OVERRIDES: dict[str, str] = {
        "9000112": "event_992.png",
    }

    for ic in sorted(all_needed_icon_ids, key=int):
        if ic in icon_remap or ic in have_icon_pks:
            continue
        if ic in gl_icon_by_id:
            src = gl_icon_by_id[ic]
            fn = ICON_FILENAME_OVERRIDES.get(ic, str(src.get("qtkvrS60", "")))
            add_icon_row(ic, str(src.get("G4L0YIB2", "")), fn)

    for srow in res_entries.get("synthetic_F_ICON_MST") or []:
        ic = str(srow["0HUPxDf1"])
        add_icon_row(ic, str(srow.get("G4L0YIB2", "")), str(srow.get("qtkvrS60", "")))

    for crow in cow_season_banners:
        ic = str(crow["icon_id"])
        assert ic not in have_icon_pks, f"CoW season icon ID collision: {ic}"
        add_icon_row(ic, str(crow.get("title_ko", "")), str(crow["filename"]))

    # Self-heal v0.2.0 Vision Card activation rules & full F_MISSION_MST.Kn03YQLk rule closure:
    # merge all missing GL F_RULE_MST rows referenced by F_VISION_CARD_ABILITY_ACT_COND_MST
    # (9501..9520) and ported_missions (Kn03YQLk), remap Tomb Raider series 90008 -> 20023 in
    # rule 9502, and unify "의지의 격돌" -> "이계의 결전".
    base_rules = loader.base("F_RULE_MST")
    rule_cols = list(base_rules[0].keys())
    base_rule_ids = {str(r["Nd1B6ioG"]) for r in base_rules}
    gl_rule_by_id = {str(r["Nd1B6ioG"]): r for r in loader.gl("F_RULE_MST")}

    _ITEM_REQ_EXPLAIN_KO = (
        "이 퀘스트를 진행하려면 체력과는 별개로 <color=255:255:0>전용 아이템</color>이 필요합니다."
        "<br><br>　<br><color=255:165:0>【필요 아이템】</color><br><param=item1>　<param=require_num1>개"
    )
    _ITEM_REQ_SHORT_KO = "<param=item1>ｘ<param=require_num1>"
    GL_MISSION_RULE_KO_TEXT: dict[str, tuple[str, str, str]] = {
        "9001": ("다이아몬드 각성의 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "9002": ("황금 각성 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "9003": ("은빛 각성의 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "9004": ("브론즈 각성의 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "9056": ("럭키 세븐 기념 열쇠", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "10410101": ("월간 보상 던전 필요 아이템", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "10450101": ("월간 보상 던전 필요 아이템 (2021년 1월)", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "10520101": ("월간 보상 던전 필요 아이템 (2021년 2월)", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
        "10540101": ("월간 보상 던전 필요 아이템 (2021년 3월)", _ITEM_REQ_EXPLAIN_KO, _ITEM_REQ_SHORT_KO),
    }

    base_vc_conds = loader.base("F_VISION_CARD_ABILITY_ACT_COND_MST")
    vc_cond_cow_fixed = 0
    needed_rule_ids: set[str] = set()
    for r in base_vc_conds:
        txt = r.get("6uvHX2JG")
        if isinstance(txt, str) and "의지의 격돌" in txt:
            r["6uvHX2JG"] = txt.replace("의지의 격돌", "이계의 결전")
            vc_cond_cow_fixed += 1
        for rid in (t.strip() for t in str(r.get("9qQg2zjH", "")).split(",")):
            if rid and rid != "0" and rid not in base_rule_ids:
                needed_rule_ids.add(rid)
    for m in ported_missions:
        for rid in (t.strip() for t in str(m.get("Kn03YQLk", "")).split(",")):
            if rid and rid != "0" and rid not in base_rule_ids and rid in gl_rule_by_id:
                needed_rule_ids.add(rid)

    new_rules: list[dict] = []
    for rid in sorted(needed_rule_ids, key=int):
        assert rid in gl_rule_by_id, f"missing GL F_RULE_MST row for rule {rid}"
        src = gl_rule_by_id[rid]
        row = {c: ("" if src.get(c) is None else str(src.get(c))) for c in rule_cols}
        row["Pzn5h0Ga"] = P.remap_rule_condition(row.get("Pzn5h0Ga", ""))
        ko_override = P.GL_RULE_KO_TEXT.get(rid) or GL_MISSION_RULE_KO_TEXT.get(rid)
        if ko_override is not None:
            n_ko, e_ko, s_ko = ko_override
            row["G4L0YIB2"] = P.safe_master_text(n_ko)
            row["6uvHX2JG"] = P.safe_master_text(e_ko)
            row["rmhN3X5F"] = P.safe_master_text(s_ko)
        else:
            for col in ("G4L0YIB2", "6uvHX2JG", "rmhN3X5F"):
                row[col] = P.safe_master_text(row.get(col, ""))
        new_rules.append(row)

    # Normalize GL F_NV_EX_CLASS_UP_MST dX6cor8j rewards for JP UnitExClassUpStatusScene
    normalized_nv_ex_rows, nv_ex_fix_stats = normalize_nv_ex_class_up_rewards(v20_nv_ex_rows)

    # DCInside #118161: raise Blue Pearl (푸른 구슬, 1209002041) stack limit 999 -> 99999 so CoW S33~35 (1,800) fit in one stack.
    blue_pearl_updated = False
    for it_row in base_items + new_items:
        if str(it_row.get("tL6G9egd")) == "1209002041":
            it_row["9J6uRe8f"] = "99999"
            blue_pearl_updated = True
    assert blue_pearl_updated, "1209002041 (푸른 구슬) not found in F_ITEM_MST!"

    # Assemble all final merged tables
    merged: dict[str, list[dict]] = {
        "F_AREA_MST": base_areas + ported_areas,
        "F_DUNGEON_MST": base_dungeons + ported_dungeons,
        "F_MISSION_MST": base_missions + ported_missions,
        "F_CHALLENGE_MST": base_challenges + ported_challenges,
        "F_SWITCH_MST": base_switches + new_switch_rows,
        "F_CAPTURE_MST": base_captures + ported_captures,
        "F_AI_MST": base_ai_rows + new_ai_rows,
        "F_ICON_MST": base_icons + new_icons,
        "F_MONSTER_DICTIONARY_MST": base_mon_dic + new_mon_dic,
        "F_MONSTER_DICTIONARY_EXPLAIN_MST": base_mon_ex + new_mon_ex,
        "F_MONSTER_SKILL_SET_MST": base_mon_ss + new_mon_ss,
        "F_FIELD_EFFECT_MST": base_field_effects + new_field_effects,
        "F_BATTLE_BG_MST": base_bg + new_bg,
        "F_RESOURCE_MST": base_res + new_res,
        "F_RESOURCE_MAP_MST": base_rmap + new_rmap,
        "F_ITEM_MST": base_items + new_items,
        "F_ITEM_EXPLAIN_MST": base_item_ex + new_item_ex,
        "F_EQUIP_ITEM_MST": base_equips + new_equips,
        "F_EQUIP_ITEM_EXPLAIN_MST": base_equip_ex + new_equip_ex,
        "F_MATERIA_MST": base_materias + new_materias,
        "F_IMPORTANT_ITEM_MST": base_imps + new_imps,
        "F_IMPORTANT_ITEM_EXPLAIN_MST": base_imp_ex + new_imp_ex,
        "F_RECIPE_MST": base_recipes + new_recipes,
        "F_RECIPE_BOOK_MST": base_recbooks + new_recbooks,
        "F_ABILITY_MST": base_abilities + new_ability_rows,
        "F_ABILITY_EXPLAIN_MST": base_ability_ex + new_ability_ex,
        "F_EMBLEM_ITEM_MST": base_emblems + new_emblems,
        "F_SEASON_EVENT_REWARD_MST": base_season_rew + new_season_rew,
        "F_SP_CHALLENGE_MST": base_sp_chal + new_sp_chal,
        "F_RULE_MST": base_rules + new_rules,
        "F_VISION_CARD_ABILITY_ACT_COND_MST": base_vc_conds,
        "F_NV_EX_CLASS_UP_MST": normalized_nv_ex_rows,
        "F_UNIT_SERIES_CHALLENGE_MST": merged_usc,
        "F_MORALE_MISSION_MST": merged_morale_mis,
        "F_MORALE_BEFORE_BATTLE_RULE_MST": merged_morale_before,
        "F_MORALE_IN_BATTLE_RULE_MST": merged_morale_in,
        "F_TFA_GAMBIT_MST": merged_gambit,
        "F_TFA_GAMBIT_EVENT_MST": merged_gambit_evt,
    }

    # ----------------------------------------------------------------------- #
    # [7/10] Strict integrity & ZERO Null-Item assertions + rebuild jp_valid_ids.json
    # ----------------------------------------------------------------------- #
    log("[7/10] running strict integrity, PK uniqueness, unsafe-char, and ZERO Null-Item gates")
    # 7a. PK uniqueness on single-PK tables
    single_pks = {
        "F_AREA_MST": "uv60hgDW",
        "F_DUNGEON_MST": "U9iHsau3",
        "F_MISSION_MST": "qo3PECw6",
        "F_CHALLENGE_MST": "V36ygRYs",
        "F_SWITCH_MST": "8vAYn3IX",
        "F_CAPTURE_MST": "1tA8EWxe",
        "F_ICON_MST": "0HUPxDf1",
        "F_MONSTER_DICTIONARY_MST": "V9j8wJcC",
        "F_MONSTER_DICTIONARY_EXPLAIN_MST": "V9j8wJcC",
        "F_MONSTER_SKILL_SET_MST": "A5x02C6a",
        "F_FIELD_EFFECT_MST": "Kj4V1iGe",
        "F_BATTLE_BG_MST": "DYTx1Is3",
        "F_RESOURCE_MST": "9ZCEWn0z",
        "F_RESOURCE_MAP_MST": "Nnb20keZ",
        "F_ITEM_MST": "tL6G9egd",
        "F_ITEM_EXPLAIN_MST": "tL6G9egd",
        "F_EQUIP_ITEM_MST": "J1YX9kmM",
        "F_EQUIP_ITEM_EXPLAIN_MST": "J1YX9kmM",
        "F_MATERIA_MST": "H5jBL0Vf",
        "F_IMPORTANT_ITEM_MST": "2dfixko3",
        "F_IMPORTANT_ITEM_EXPLAIN_MST": "2dfixko3",
        "F_RECIPE_MST": "MpNE6gB5",
        "F_RECIPE_BOOK_MST": "staFu8U1",
        "F_ABILITY_MST": "Ga5V42LZ",
        "F_ABILITY_EXPLAIN_MST": "Ga5V42LZ",
        "F_EMBLEM_ITEM_MST": "0w6XzofV",
        "F_SEASON_EVENT_REWARD_MST": "rYGk3Q7t",
        "F_SP_CHALLENGE_MST": "V36ygRYs",
        "F_RULE_MST": "Nd1B6ioG",
    }
    for tbl, pk_col in single_pks.items():
        pks = [str(r[pk_col]) for r in merged[tbl]]
        assert len(pks) == len(set(pks)), f"duplicate PK in {tbl} ({pk_col}): {len(pks)} vs {len(set(pks))}"

    # 7b. Verify v0.2.0 inheritance preserved (all v0.2.0 units, VCs, equips, materias, abilities, icons, resources)
    v20_units = loader.base("F_UNIT_MST")
    v20_vcs = loader.base("F_VISION_CARD_MST")
    final_ab_ids = {str(r["Ga5V42LZ"]) for r in merged["F_ABILITY_MST"]}
    for old_a, new_a in v020_ability_remap.items():
        assert new_a in final_ab_ids, f"v0.2.0 remapped ability {old_a}->{new_a} lost!"
    assert "1500000005" in {str(r["H5jBL0Vf"]) for r in merged["F_MATERIA_MST"]}, "materia 1500000005 missing"

    # 7c. Verify zero unsafe JSON/wire characters in all newly added/modified text rows
    unsafe_hits = []
    for tbl, new_list in (
        ("F_AREA_MST", ported_areas),
        ("F_DUNGEON_MST", ported_dungeons),
        ("F_MISSION_MST", ported_missions),
        ("F_CHALLENGE_MST", ported_challenges),
        ("F_ITEM_MST", new_items),
        ("F_ITEM_EXPLAIN_MST", new_item_ex),
        ("F_EQUIP_ITEM_MST", new_equips),
        ("F_EQUIP_ITEM_EXPLAIN_MST", new_equip_ex),
        ("F_MATERIA_MST", new_materias),
        ("F_IMPORTANT_ITEM_MST", new_imps),
        ("F_IMPORTANT_ITEM_EXPLAIN_MST", new_imp_ex),
        ("F_RECIPE_MST", new_recipes),
        ("F_RECIPE_BOOK_MST", new_recbooks),
        ("F_ABILITY_MST", new_ability_rows),
        ("F_ABILITY_EXPLAIN_MST", new_ability_ex),
        ("F_EMBLEM_ITEM_MST", new_emblems),
        ("F_FIELD_EFFECT_MST", new_field_effects),
        ("F_SP_CHALLENGE_MST", new_sp_chal),
        ("F_ICON_MST", new_icons),
        ("F_RULE_MST", new_rules),
        ("F_VISION_CARD_ABILITY_ACT_COND_MST", base_vc_conds),
    ):
        for r in new_list:
            for col, val in r.items():
                if isinstance(val, str) and any(c in val for c in ('"', "\\", "\n", "\r")):
                    unsafe_hits.append((tbl, col, val[:50]))
    assert not unsafe_hits, f"unsafe wire characters found: {unsafe_hits[:5]}"

    # 7d. Verify every ported mission's battle BG exists in merged F_BATTLE_BG_MST
    merged_bg_ids = {str(r["DYTx1Is3"]) for r in merged["F_BATTLE_BG_MST"]}
    bad_bgs = [
        (r["qo3PECw6"], r["DYTx1Is3"])
        for r in ported_missions
        if str(r.get("DYTx1Is3", "")).strip() not in ("", "0")
        and str(r.get("DYTx1Is3", "")).strip() not in merged_bg_ids
    ]
    assert not bad_bgs, f"dangling battle BG refs on ported missions: {bad_bgs[:10]}"

    # 7e. Verify zero CoW subType=50 / costType=50 remain on ported missions
    bad_cow = [
        r["qo3PECw6"]
        for r in ported_missions
        if str(r.get("gQR24kST")) == "50" or str(r.get("CQN15Hgr")) == "50"
    ]
    assert not bad_cow, f"unnormalized CoW missions: {bad_cow[:5]}"

    # 7f. Verify all 20 stale CoW S1 Behemoth challenges are absent on remapped CoW S1 missions
    cow_s1_served_mids = {mission_remap[m] for m in COW_S1_RAW_MISSIONS}
    leaked_behemoth = [
        r["V36ygRYs"]
        for r in merged["F_CHALLENGE_MST"]
        if str(r.get("qo3PECw6")) in cow_s1_served_mids
    ]
    assert not leaked_behemoth, f"stale CoW S1 challenges leaked: {leaked_behemoth}"

    # 7g. Build cumulative jp_valid_ids.json (JP + v0.2.0 + v0.2.1) & assert ZERO Null-Items!
    valid_by_kind = {
        "10": sorted({str(r["3HriTp6B"]) for r in v20_units}),
        "20": sorted({str(r["tL6G9egd"]) for r in merged["F_ITEM_MST"]}),
        "21": sorted({str(r["J1YX9kmM"]) for r in merged["F_EQUIP_ITEM_MST"]}),
        "22": sorted({str(r["H5jBL0Vf"]) for r in merged["F_MATERIA_MST"]}),
        "23": sorted({str(r["2dfixko3"]) for r in merged["F_IMPORTANT_ITEM_MST"]}),
        "27": sorted({str(r["5giCMUd2"]) for r in v20_vcs}),
        "60": sorted({str(r["staFu8U1"]) for r in merged["F_RECIPE_BOOK_MST"]}),
    }
    valid_sets = {k: set(v) for k, v in valid_by_kind.items()}
    merged_rec_ids = {str(r["MpNE6gB5"]) for r in merged["F_RECIPE_MST"]}

    null_items: list[tuple[str, str, str]] = []
    for k, ids in sorted(ref_rewards.items()):
        if k not in valid_sets:
            continue
        for iid in sorted(ids):
            if iid not in valid_sets[k]:
                null_items.append((k, iid, "missing_from_valid_ids"))
            if k == "60" and iid not in merged_rec_ids:
                null_items.append((k, iid, "missing_from_F_RECIPE_MST"))
    assert not null_items, f"Null-Item gate FAILED ({len(null_items)}): {null_items[:15]}"

    # 7g2. Hard EX/Unit awakening closure gate: 100% of ALL KCk8u0am and dX6cor8j entries
    # across ALL rows of F_NV_EX_CLASS_UP_MST (2,163) and F_UNIT_CLASS_UP_MST (1,924) must exist
    # in merged v0.2.1 masters AND jp_valid_ids.json (and F_RECIPE_MST for kind 60).
    assert len(normalized_nv_ex_rows) == 2163, f"unexpected F_NV_EX_CLASS_UP_MST rows: {len(normalized_nv_ex_rows)}"
    assert len(v20_unit_cu_rows) == 1924, f"unexpected F_UNIT_CLASS_UP_MST rows: {len(v20_unit_cu_rows)}"
    awakening_refs: dict[str, set[str]] = defaultdict(set)
    for tbl_rows in (normalized_nv_ex_rows, v20_unit_cu_rows):
        for r in tbl_rows:
            parse_reward_tokens(r.get("KCk8u0am"), awakening_refs)
            parse_reward_tokens(r.get("dX6cor8j"), awakening_refs)
    awakening_missing: list[tuple[str, str, str]] = []
    for k, ids in sorted(awakening_refs.items()):
        if k not in valid_sets:
            continue
        for iid in sorted(ids):
            if iid not in valid_sets[k]:
                awakening_missing.append((k, iid, "missing_from_valid_ids"))
            if k == "60" and iid not in merged_rec_ids:
                awakening_missing.append((k, iid, "missing_from_F_RECIPE_MST"))
    assert not awakening_missing, (
        f"EX/Unit awakening master closure gate FAILED ({len(awakening_missing)}): {awakening_missing[:15]}"
    )

    # 7g3. Hard JP UnitExClassUpStatusScene display compatibility gate across all 2,163 rows:
    # - Any row triggering setLayoutObtainVisionCard (contains kind=27) MUST have kind=27 at
    #   token 0 with a valid VisionCardMst ID, and MUST NOT also have kind 10/26 (which would
    #   trigger State 12 -> setLayoutObtainVisionCard reading token 0's unit/emblem ID -> NULL).
    # - Any row triggering setLayoutReward (contains kind 10/26) MUST have kind 10/26 at token 0.
    v20_vc_ids = {str(r["5giCMUd2"]) for r in v20_vcs}
    ex_display_broken: list[tuple[str, str, str, str]] = []
    for r in normalized_nv_ex_rows:
        raw = str(r.get("dX6cor8j") or "").strip()
        if not raw:
            continue
        toks = [t.strip() for t in raw.split(",") if t.strip()]
        f_segs = toks[0].split(":")
        fk, fid = f_segs[0], f_segs[1]
        kinds = [t.split(":")[0] for t in toks]
        if "27" in kinds:
            if fk != "27" or fid not in v20_vc_ids:
                ex_display_broken.append((str(r["JPW8Vs40"]), str(r["f8vk4JrD"]), raw, "vc_first_mismatch"))
            if "10" in kinds or "26" in kinds:
                ex_display_broken.append((str(r["JPW8Vs40"]), str(r["f8vk4JrD"]), raw, "state12_vc_conflict"))
        if ("10" in kinds or "26" in kinds) and fk not in ("10", "26"):
            ex_display_broken.append((str(r["JPW8Vs40"]), str(r["f8vk4JrD"]), raw, "reward_first_mismatch"))
        for t in toks:
            segs = t.split(":")
            if segs[0] == "20" and len(segs) >= 2 and segs[1] in DEAD_NV_EX_ITEM_IDS:
                ex_display_broken.append((str(r["JPW8Vs40"]), str(r["f8vk4JrD"]), raw, f"dead_item_{segs[1]}"))
    assert not ex_display_broken, (
        f"UnitExClassUpStatusScene display gate FAILED ({len(ex_display_broken)}): {ex_display_broken[:10]}"
    )

    # Also verify all ported equip/materia/morale/op1027 ability references exist in final F_ABILITY_MST
    dangling_abs: list[tuple[str, str, str]] = []
    for r in new_equips:
        for col in EQUIP_ABILITY_COLS:
            for tok in NUM_RE.findall(str(r.get(col, ""))):
                if tok in gl_ab_by_id and tok != "0" and tok not in final_ab_ids:
                    dangling_abs.append(("F_EQUIP_ITEM_MST", r["J1YX9kmM"], tok))
    for r in new_materias:
        for col in MATERIA_ABILITY_COLS:
            for tok in NUM_RE.findall(str(r.get(col, ""))):
                if tok in gl_ab_by_id and tok != "0" and tok not in final_ab_ids:
                    dangling_abs.append(("F_MATERIA_MST", r["H5jBL0Vf"], tok))
    for r in merged_morale_mis:
        for col in ("545813a0", "57f09e93"):
            for part in str(r.get(col) or "").split(","):
                a = part.split(":")[0].strip()
                if a and a not in final_ab_ids:
                    dangling_abs.append(("F_MORALE_MISSION_MST", r["qo3PECw6"], a))
    for a in OP1027_ABILITY_IDS:
        if a not in final_ab_ids:
            dangling_abs.append(("OP1027", a, a))
    assert not dangling_abs, f"dangling ability refs: {dangling_abs[:10]}"

    # Also verify all referenced emblems exist in merged F_EMBLEM_ITEM_MST
    merged_emblem_ids = {str(r["0w6XzofV"]) for r in merged["F_EMBLEM_ITEM_MST"]}
    for s_obj in clash_rewards.get("seasons", {}).values():
        for lv_obj in s_obj.get("levels", {}).values():
            for em in lv_obj.get("emblems", []):
                assert str(em) in merged_emblem_ids, f"missing CoW emblem {em}"

    # 7h. Hard Vision Card + Mission Kn03YQLk F_RULE_MST closure & unit-match verification gate
    merged_rules_by_id = {str(r["Nd1B6ioG"]): r for r in merged["F_RULE_MST"]}
    missing_vc_rules = [
        (str(r["5giCMUd2"]), rid)
        for r in merged["F_VISION_CARD_ABILITY_ACT_COND_MST"]
        for rid in (t.strip() for t in str(r.get("9qQg2zjH", "")).split(","))
        if rid and rid != "0" and rid not in merged_rules_by_id
    ]
    assert not missing_vc_rules, f"missing F_RULE_MST IDs referenced by VCs: {missing_vc_rules[:10]}"
    missing_mission_rules = [
        (str(r["qo3PECw6"]), rid)
        for r in merged["F_MISSION_MST"]
        for rid in (t.strip() for t in str(r.get("Kn03YQLk", "")).split(","))
        if rid and rid != "0" and rid not in merged_rules_by_id
    ]
    assert not missing_mission_rules, (
        f"missing F_RULE_MST IDs referenced by missions: {missing_mission_rules[:10]}"
    )
    assert merged_rules_by_id["9502"]["Pzn5h0Ga"] == "1003:0:20023", (
        f"rule 9502 series remap failed: {merged_rules_by_id['9502']['Pzn5h0Ga']}"
    )
    unit_ids_set = {str(u["3HriTp6B"]) for u in v20_units}
    unit_series_set = {str(u.get("taQ69cIx", "")) for u in v20_units}
    unit_cat_set = {
        t.strip()
        for u in v20_units
        for t in str(u.get("GPUkhv72", "")).split(",")
        if t.strip()
    }
    for r in new_rules:
        rid = str(r["Nd1B6ioG"])
        clauses = [c for c in str(r.get("Pzn5h0Ga", "")).split("@") if c]
        assert clauses, f"ported GL rule {rid} has empty Pzn5h0Ga"
        for cl in clauses:
            parts = cl.split(":")
            ctype, vals = parts[0], parts[2:]
            if ctype == "1001":
                assert all(v in unit_ids_set for v in vals), f"rule {rid} unmatched unit(s): {cl}"
            elif ctype == "1003":
                assert all(v in unit_series_set for v in vals), f"rule {rid} unmatched series: {cl}"
            elif ctype == "1021":
                assert all(v in unit_cat_set for v in vals), f"rule {rid} unmatched category: {cl}"
    assert not any(
        "의지의 격돌" in str(r.get("6uvHX2JG", ""))
        for r in merged["F_VISION_CARD_ABILITY_ACT_COND_MST"]
    ), "legacy term '의지의 격돌' leaked in F_VISION_CARD_ABILITY_ACT_COND_MST"
    assert not any(
        "의지의 격돌" in str(r.get(col, ""))
        for r in merged["F_RULE_MST"]
        for col in ("G4L0YIB2", "6uvHX2JG", "rmhN3X5F")
    ), "legacy term '의지의 격돌' leaked in F_RULE_MST"

    # 7i. Hard save-compatibility gate: ZERO ID or F_SWITCH_MST bit-position shifts vs pinned v0.2.1 baseline
    if pinned_remap:
        cur_maps = {
            "areas": area_remap,
            "dungeons": dungeon_remap,
            "missions": mission_remap,
            "challenges": challenge_remap,
            "abilities": ability_remap_all,
            "ai": ai_remap,
            "switches": switch_remap,
        }
        shifted_ids: list[tuple[str, str, str, str]] = []
        for cat, cur_m in cur_maps.items():
            pin_m = pinned_remap.get(cat) or {}
            for k, old_v in pin_m.items():
                if k in cur_m and cur_m[k] != str(old_v):
                    shifted_ids.append((cat, k, str(old_v), cur_m[k]))
        assert not shifted_ids, f"v0.2.1 remap ID shift detected ({len(shifted_ids)}): {shifted_ids[:10]}"

        merged_sw_pos = {
            str(r["8vAYn3IX"]): (str(r["5opcUT9t"]), str(r["QLfe23bu"]))
            for r in merged["F_SWITCH_MST"]
        }
        shifted_bits: list[tuple[str, tuple[str, str], tuple[str, str] | None]] = []
        for sid, old_pair in (pinned_remap.get("switch_positions") or {}).items():
            want = (str(old_pair[0]), str(old_pair[1]))
            got = merged_sw_pos.get(str(sid))
            if got != want:
                shifted_bits.append((str(sid), want, got))
        assert not shifted_bits, (
            f"v0.2.1 F_SWITCH_MST bit-position shift detected ({len(shifted_bits)}): {shifted_bits[:10]}"
        )

        merged_mis_by_id = {str(r["qo3PECw6"]): r for r in merged["F_MISSION_MST"]}
        shifted_4b: list[tuple[str, str, str]] = []
        for mid, old_sid in (pinned_remap.get("mission_clear_switches") or {}).items():
            if mid in merged_mis_by_id:
                got_sid = str(merged_mis_by_id[mid].get("dIPkNn61") or "")
                if got_sid != str(old_sid):
                    shifted_4b.append((mid, str(old_sid), got_sid))
        assert not shifted_4b, (
            f"v0.2.1 mission clear switch shift detected ({len(shifted_4b)}): {shifted_4b[:10]}"
        )

    log(
        "      gates PASSED: PK unique, v0.2.0 preserved, 0 unsafe chars, 0 dangling BGs, "
        "0 stale CoW S1 challenges, 0 Null-Items across all reward/shop/quest/recipe sources, "
        "0 v0.2.1 ID/switch-bit shifts"
    )

    # ----------------------------------------------------------------------- #
    # [8/10] Write overlay JSONs (gl_remap.json + jp_valid_ids.json) & static/mst_decoded/*.ndjson
    # ----------------------------------------------------------------------- #
    log("[8/10] writing gl_remap.json, jp_valid_ids.json, and static/mst_decoded/*.ndjson")
    gl_remap_doc = {
        "areas": dict(sorted(area_remap.items(), key=lambda kv: int(kv[0]))),
        "areas_rev": dict(sorted(area_remap_rev.items(), key=lambda kv: int(kv[0]))),
        "dungeons": dict(sorted(dungeon_remap.items(), key=lambda kv: int(kv[0]))),
        "missions": dict(sorted(mission_remap.items(), key=lambda kv: int(kv[0]))),
        "missions_rev": dict(sorted(mission_remap_rev.items(), key=lambda kv: int(kv[0]))),
        "challenges": dict(sorted(challenge_remap.items(), key=lambda kv: int(kv[0]))),
        "abilities": dict(sorted(ability_remap_all.items(), key=lambda kv: int(kv[0]))),
        "ai": dict(sorted(ai_remap.items(), key=lambda kv: int(kv[0]))),
        "switches": dict(sorted(switch_remap.items(), key=lambda kv: int(kv[0]))),
    }
    overlay_dir.mkdir(parents=True, exist_ok=True)
    gl_remap_path = overlay_dir / "gl_remap.json"
    gl_remap_path.write_text(
        json.dumps(gl_remap_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    valid_ids_path = overlay_dir / "jp_valid_ids.json"
    existing_valid = json.loads(valid_ids_path.read_text(encoding="utf-8"))
    new_valid_doc = {
        "kinds": valid_by_kind,
        "conflict_units": list(existing_valid.get("conflict_units") or []),
        "source": dict(existing_valid.get("source") or {}),
    }
    valid_ids_path.write_text(
        json.dumps(new_valid_doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )

    # Sync 35 distinct CoW season banners into overlay jp_event_art.json (by_area + by_dungeon)
    event_art_path = overlay_dir / "jp_event_art.json"
    if cow_season_banners and event_art_path.is_file():
        art_doc = json.loads(event_art_path.read_text(encoding="utf-8"))
        by_area = art_doc.setdefault("by_area", {})
        by_dungeon = art_doc.setdefault("by_dungeon", {})
        cow_fn_by_served_area = {
            str(e["served_area_id"]): str(e["filename"]) for e in cow_season_banners
        }
        cow_fn_by_raw_area = {
            str(e["raw_area_id"]): str(e["filename"]) for e in cow_season_banners
        }
        for sa, fn in cow_fn_by_served_area.items():
            by_area[sa] = fn
        # Pin Save Your Elf (Area 992 / Dungeon 99201) to event_992.png (avoid Noctis mislink).
        by_area["992"] = "event_992.png"
        by_dungeon["99201"] = "event_992.png"
        for orig_did in sorted(target_duns, key=int):
            orig_aid = str(gl_dun_by_id[orig_did].get("uv60hgDW", ""))
            fn = cow_fn_by_raw_area.get(orig_aid)
            if fn:
                by_dungeon[orig_did] = fn
                served_did = dungeon_remap.get(orig_did, orig_did)
                by_dungeon[served_did] = fn
        event_art_path.write_text(
            json.dumps(art_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    # Sync progressive battle_bg_id & (form1_sprite, form2_sprite) pairs into overlay gl_cow_rewards.json
    cow_rewards_path = overlay_dir / "gl_cow_rewards.json"
    if cow_rewards_path.is_file():
        cow_doc = json.loads(cow_rewards_path.read_text(encoding="utf-8"))
        cap_by_raw_mid: dict[str, list[str]] = defaultdict(list)
        for cap_r in gl_cap_rows:
            c_mid = str(cap_r.get("qo3PECw6", ""))
            c_mon = str(cap_r.get("v7aU2jer", "")).split(":")[0].strip()
            if c_mid and c_mon and c_mon != "0":
                cap_by_raw_mid[c_mid].append(c_mon)

        m2c = cow_doc.get("mission_to_cow") or {}
        form_pairs_recorded = 0
        for sa, s_obj in (cow_doc.get("seasons") or {}).items():
            raw_aid = str(s_obj["raw_area_id"])
            tiers_sorted = sorted(s_obj.get("tiers") or [], key=lambda t: int(t["tier"]))
            assert len(tiers_sorted) == 5, f"CoW season {sa} expected 5 tiers, got {len(tiers_sorted)}"
            t1_rm = str(tiers_sorted[0]["raw_mission_id"])
            t5_rm = str(tiers_sorted[-1]["raw_mission_id"])
            t1_wbet = (ev_enc["missions"].get(t1_rm) or {}).get("bundle", {}).get("wbet57nF") or []
            t5_wbet = (ev_enc["missions"].get(t5_rm) or {}).get("bundle", {}).get("wbet57nF") or []

            f1_sp = f2_sp = None
            if len(t1_wbet) == 1 and len(t5_wbet) == 1:
                enc_sp = str(t1_wbet[0].get("V9j8wJcC") or "").strip()
                cap_f1 = (cap_by_raw_mid.get(t1_rm) or [""])[0]
                cap_f2 = (cap_by_raw_mid.get(t5_rm) or [""])[0]
                if enc_sp and enc_sp != cap_f1 and enc_sp != cap_f2:
                    # S09 Aldhibah: event_encounters uses 900000058 (Base), F_CAPTURE_MST uses variant 900000060/061
                    f1_sp = enc_sp
                    f2_sp = str(int(enc_sp) + 1)
                else:
                    f1_sp, f2_sp = cap_f1, cap_f2
                assert f1_sp and f2_sp and f1_sp != f2_sp, (
                    f"invalid CoW form pair for season {sa} ({raw_aid}): {(f1_sp, f2_sp)}"
                )
                assert f1_sp in merged_mon_ids and f2_sp in merged_mon_ids, (
                    f"CoW sprite missing from F_MONSTER_DICTIONARY_MST for {sa}: {(f1_sp, f2_sp)}"
                )
                s_obj["form1_sprite"] = f1_sp
                s_obj["form2_sprite"] = f2_sp
                form_pairs_recorded += 1
            else:
                s_obj.pop("form1_sprite", None)
                s_obj.pop("form2_sprite", None)

            for t_obj in tiers_sorted:
                t_num = int(t_obj["tier"])
                bg_id = cow_progressive_bg_id(raw_aid, t_num)
                assert bg_id in merged_bg_ids, f"CoW progressive BG {bg_id} missing from F_BATTLE_BG_MST"
                t_obj["battle_bg_id"] = bg_id
                sm = str(t_obj["served_mission_id"])
                if sm in m2c:
                    m2c[sm]["battle_bg_id"] = bg_id
                    if f1_sp and f2_sp:
                        m2c[sm]["form1_sprite"] = f1_sp
                        m2c[sm]["form2_sprite"] = f2_sp
                    else:
                        m2c[sm].pop("form1_sprite", None)
                        m2c[sm].pop("form2_sprite", None)

        assert form_pairs_recorded == 34, f"expected 34 single-boss CoW form pairs, got {form_pairs_recorded}"
        cow_rewards_path.write_text(
            json.dumps(cow_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    static_out = out_dir / "static" / "mst_decoded"
    static_out.mkdir(parents=True, exist_ok=True)
    written_tables = sorted(merged.keys())
    for table in written_tables:
        dump_ndjson(static_out / f"{table}.ndjson", merged[table])

    # ----------------------------------------------------------------------- #
    # [9/10] Re-encode all modified .dat masters (round-trip exact)
    # ----------------------------------------------------------------------- #
    log("[9/10] re-encoding modified Ver*_*.dat masters (round-trip exact verify)")
    mst_out = out_dir / "res" / "mst"
    mst_out.mkdir(parents=True, exist_ok=True)
    for stale_dat in mst_out.glob("Ver*_*.dat"):
        stale_dat.unlink()
    encoded_dats: list[str] = []
    bumped_dat_names: set[str] = set()
    encode_report: dict[str, object] = {}

    for table in written_tables:
        tk = tokens.get(table)
        if not tk:
            encode_report[table] = "server_ndjson_only (no JP token)"
            continue
        tok, key = tk
        bumped_ver = VERSION_BUMP.get(table)
        out_name = f"Ver{bumped_ver}_{tok}.dat" if bumped_ver is not None else None
        src = (loader.dev_dats_by_name.get(out_name) if out_name else None) or dat_files.get(tok)
        if src is None:
            encode_report[table] = "server_ndjson_only (no JP .dat)"
            continue
        if out_name is None:
            out_name = src.name
        else:
            bumped_dat_names.add(out_name)
        _, double = P.decode_dat(src.read_bytes(), key)
        rows = merged[table]
        data = P.encode_dat(rows, key, double)
        dst = mst_out / out_name
        dst.write_bytes(data)
        check_rows, _ = P.decode_dat(dst.read_bytes(), key)
        assert len(check_rows) == len(rows), f"{table} round-trip len mismatch"
        assert check_rows == rows, f"{table} round-trip content mismatch"
        encoded_dats.append(dst.name)
        encode_report[table] = {
            "file": dst.name,
            "rows": len(rows),
            "bytes": len(data),
            "sha256": P.sha256_bytes(data),
        }
    assert "Ver603_4b6NcpLo.dat" in encoded_dats, "F_SP_CHALLENGE_MST .dat missing!"
    assert "Ver2029_24Eka6wL.dat" in encoded_dats, "VERSION_BUMP F_MISSION_MST Ver2029 missing!"
    assert "Ver766_B7LnP2TH.dat" in encoded_dats, "VERSION_BUMP F_RESOURCE_MAP_MST Ver766 missing!"
    assert "Ver269_7s4egUBN.dat" in encoded_dats, "F_RULE_MST Ver269_7s4egUBN.dat missing!"
    assert "Ver199_jTGeKc87.dat" in encoded_dats, "F_VISION_CARD_ABILITY_ACT_COND_MST Ver199_jTGeKc87.dat missing!"
    assert "Ver431_0vf1STU2.dat" in encoded_dats, "F_NV_EX_CLASS_UP_MST Ver431_0vf1STU2.dat missing!"
    assert len(merged["F_RESOURCE_MAP_MST"]) == 5739, (
        f"expected 5739 F_RESOURCE_MAP_MST rows (5420 base + 313 stubs + 6 GL BGMs), got {len(merged['F_RESOURCE_MAP_MST'])}"
    )
    assert len(merged["F_MISSION_MST"]) == 19277, (
        f"expected 19277 F_MISSION_MST rows (17924 base + 1353 GL), got {len(merged['F_MISSION_MST'])}"
    )
    log(f"      re-encoded {len(encoded_dats)} .dat masters (all round-trip exact)")

    # ----------------------------------------------------------------------- #
    # [10/10] Package complete jpkr-gl-events-r1.zip & write summary.json
    # ----------------------------------------------------------------------- #
    log("[10/10] packaging jpkr-gl-events-r1.zip and writing summary.json")
    flat_dir = out_dir / "assets_pack" / "flat"
    required_cpks = (
        "monster_gl.cpk",
        "battleBg_gl.cpk",
        "item_gl_events.cpk",
        "spdungeon_gl.cpk",
    )
    for cpk_name in required_cpks:
        assert (flat_dir / cpk_name).is_file(), f"missing CPK in assets_pack/flat: {cpk_name}"
    bgm_files = sorted(p.name for p in flat_dir.glob("bgm_*.acb"))
    assert len(bgm_files) == 6, f"expected 6 BGM .acb files, got {bgm_files}"

    # Mirror every modified .dat that exists in dev_overlay/mst_ko/ (shipped to files/ffbe/mst_ko/
    # by jpkr-data-012) or VERSION_BUMP into ffbe/mst_ko/ as well as res/mst/ so runtime localize()
    # (which checks ffbe/mst_ko/ before files/) never serves stale copies on Android or iOS.
    mst_ko_dats = sorted(
        d for d in encoded_dats if d in loader.dev_dats_by_name or d in bumped_dat_names
    )
    assert {"Ver1339_1Bj4oy5Q.dat", "Ver2029_24Eka6wL.dat", "Ver766_B7LnP2TH.dat"} <= set(mst_ko_dats), (
        f"missing expected ffbe/mst_ko overlap .dat(s): {mst_ko_dats}"
    )

    zip_path = out_dir / "jpkr-gl-events-r1.zip"
    text_ext = (".json", ".ndjson", ".xml", ".csv", ".txt", ".py", ".fnt")
    seen_targets: dict[str, str] = {}
    zip_entries: list[dict] = []

    def add_entry(z: zipfile.ZipFile, src: Path, arcname: str) -> None:
        if not P._check_updater_destination(arcname):
            raise RuntimeError(f"ZIP entry rejected by updater allowlist: {arcname}")
        target = P._updater_target_path(arcname)
        if target in seen_targets:
            raise RuntimeError(
                f"duplicate updater target {target}: {seen_targets[target]} vs {arcname}"
            )
        seen_targets[target] = arcname
        info = zipfile.ZipInfo(arcname, date_time=(2000, 1, 1, 0, 0, 0))
        info.compress_type = (
            zipfile.ZIP_DEFLATED if arcname.lower().endswith(text_ext) else zipfile.ZIP_STORED
        )
        info.external_attr = 0o100644 << 16
        with z.open(info, "w", force_zip64=True) as dst, src.open("rb") as fh:
            for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
                dst.write(block)
        zip_entries.append({
            "arcname": arcname,
            "target": target,
            "bytes": src.stat().st_size,
            "sha256": P.sha256_file(src),
        })

    if not args.no_zip:
        with zipfile.ZipFile(zip_path, "w", allowZip64=True) as zout:
            for cpk_name in required_cpks:
                add_entry(zout, flat_dir / cpk_name, "res/flat/" + cpk_name)
            for bgm_name in bgm_files:
                add_entry(zout, flat_dir / bgm_name, "res/flat/" + bgm_name)
            for dat_name in sorted(encoded_dats):
                add_entry(zout, mst_out / dat_name, "res/mst/" + dat_name)
            for dat_name in mst_ko_dats:
                add_entry(zout, mst_out / dat_name, "ffbe/mst_ko/" + dat_name)
            for table in written_tables:
                add_entry(zout, static_out / f"{table}.ndjson", f"static/mst_decoded/{table}.ndjson")

        with zipfile.ZipFile(zip_path) as zchk:
            bad = zchk.testzip()
            assert bad is None, f"ZIP CRC failure on: {bad}"

    summary = {
        "version": "v0.2.1",
        "base_sources": loader.sources,
        "scope": {
            "standalone_areas": len(standalone_areas),
            "active_vortex_gl_areas": len(active_gl_raw_areas),
            "shared_jp_areas": len(SPEC_SHARED_AREAS),
            "shared_gl_dungeons": len(shared_gl_duns),
            "total_dungeons": len(target_duns),
            "total_missions": len(target_mids),
            "jp_area_titles_synced": jp_area_titles_updated,
        },
        "remaps": {
            "areas": len(area_remap),
            "dungeons": len(dungeon_remap),
            "missions": len(mission_remap),
            "challenges": len(challenge_remap),
            "switches": len(switch_remap),
            "captures": len(capture_remap),
            "icons": icon_remap,
            "ai": ai_remap,
            "v020_abilities_loaded": len(v020_ability_remap),
            "v021_abilities_new_remaps": v021_ability_remap,
        },
        "special_fixes": {
            "cow_missions_normalized": cow_normalized_cnt,
            "orphan_bgs_replaced": orphan_bg_replaced,
            "stale_cow_s1_behemoth_challenges_filtered": skipped_stale_cow_s1,
            "mission_9000405_fallback_added": MISSION_9000405_FALLBACK_REWARD,
            "mission_10660804_fallback_added": list(MISSION_10660804_FALLBACK_REWARDS),
            "captures_skipped_bad_mon": skipped_cap_bad_mon,
            "gl_vc_rules_ported": len(new_rules),
            "vc_act_cond_cow_term_fixed": vc_cond_cow_fixed,
            **nv_ex_fix_stats,
        },
        "table_counts": {t: len(merged[t]) for t in written_tables},
        "valid_ids_counts": {k: len(v) for k, v in valid_by_kind.items()},
        "encoded_dats_count": len(encoded_dats),
        "encoded_dats": sorted(encoded_dats),
        "mst_ko_dats": mst_ko_dats,
        "encode_report": encode_report,
        "pack": (
            {
                "file": zip_path.name,
                "bytes": zip_path.stat().st_size,
                "sha256": P.sha256_file(zip_path),
                "entry_count": len(zip_entries),
                "cpks": list(required_cpks),
                "bgms": bgm_files,
                "mst_ko_dats": mst_ko_dats,
            }
            if not args.no_zip
            else None
        ),
    }
    summary_path = out_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if not args.no_zip:
        log(
            f"DONE: {zip_path.name} ({zip_path.stat().st_size / 1e6:.2f} MB, "
            f"{len(zip_entries)} entries, sha256={summary['pack']['sha256'][:16]}...)"
        )
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Exvius KR v0.2.1 GL Events master data & incremental pack")
    ap.add_argument("--main-root", type=Path, default=DEFAULT_MAIN_ROOT)
    ap.add_argument("--upstream-dir", type=Path, default=DEFAULT_UPSTREAM)
    ap.add_argument("--v020-dir", type=Path, default=DEFAULT_V020_DIR)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--ko-dir", type=Path, default=DEFAULT_KO_DIR)
    ap.add_argument("--ko-mst-dir", type=Path, default=None)
    ap.add_argument("--dev-mst-dir", type=Path, default=None)
    ap.add_argument("--overlay-dir", type=Path, default=DEFAULT_OVERLAY_DIR)
    ap.add_argument("--no-zip", action="store_true")
    args = ap.parse_args()
    build_v021(args)


if __name__ == "__main__":
    main()
