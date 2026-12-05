"""Exvius KR v0.2.0 -- Track A: GL 155-unit / CPK / pack porter.

Ports all 155 Global-exclusive characters (427 F_UNIT_MST rows), their whole
dependency closure (LBs, series, sublimation, class-up, VCs, equips, materias,
leader skills, effects, abilities), packs the unit / vision-card CPKs, copies
the GL CG-LB movies, re-encodes the JP master ``.dat`` files, updates the
banner / valid-id / vision-card overlays and assembles the incremental
``jpkr-gl-units-r1.zip`` pack following ``build/build_release_data_jp.py``
entry conventions.

Design contract (see ``docs/plans/v020-gl-port-full-spec.md``):

* every ported unit name gets a ``" (GL)"`` suffix (all 155);
* the 7 colliding 7-digit unit/LB prefixes are remapped to 4010201~4010207 on
  GL-origin rows only (never on JP rows) -- enforced with a 0-residue assert;
* every GL ability that collides with JP ``F_ABILITY_MST`` (same id, different
  content) is remapped to ``9900001+`` and every reference is rewritten --
  enforced with a 0-residue assert;
* ``F_ABILITY_MST`` schema alignment (drop 4 GL cols, inject JP ``c8UAx3HX``),
  ``F_UNIT_SUB_CATEGORY_MST`` +10 CW rows, ``F_GAME_TITLE_MST`` id merge +3;
* CPKs are CpkMode=1 CRI CPKs (Filename TOC only, no GTOC -- matching the GL
  reference ``sd/unit`` bundles, 156/157 of which use CpkMode=1) with
  2048-byte aligned TOC/content, masked header+TOC @UTF tables, true CRILAYLA
  ``ExtractSize`` values and a ``Sorted=1`` TOC ordered by the CRI uppercase
  path key; they parse with ``tools/list_cpk.py`` and the native CRI reader;
* every re-encoded ``.dat`` round-trips on decode with exact row counts.

usage:
  python -I -X utf8 build/port_gl_units.py            # full 155 units
  python -I -X utf8 build/port_gl_units.py --pilot    # 3 pilot units
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import plistlib
import re
import struct
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
except ImportError as exc:  # pragma: no cover - release machines ship cryptography
    raise SystemExit("cryptography is required (pip install cryptography): " + str(exc))
try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover - required to slice GL morale UI atlases
    raise SystemExit("Pillow is required (pip install pillow): " + str(exc))

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_MAIN = Path(r"C:\Users\USER\Documents\Projects\exvius-offline-ko")
_DEFAULT_OUT = ROOT / "build" / "out" / "v020_gl_port"
_GL_RELEASE = Path(
    r"C:\Users\USER\Documents\Projects\ffbe_offline_modfix\downloads\release-2026.11.04.9"
)
_GL_APK = Path(
    r"C:\Users\USER\Documents\Projects\ffbe_offline_modfix\downloads"
    r"\FINAL+FANTASY++BRAVE+EXVIUS_9.0.0_APKPure.apk"
)
_JP_DATA = Path(r"D:\Downloads\ffbejpdata\ffbejpdata")
_ENGINE_OVERLAY = _DEFAULT_MAIN / "build" / "engine_overlay"
_IOS_APP = _DEFAULT_MAIN / "build" / "out" / "ios_engine_runtime" / "app"

sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "build"))
from inspect_cpk import utf_table  # noqa: E402
import gacha_restructure as GR  # noqa: E402

# --------------------------------------------------------------------------- #
# Constants from the spec / audit
# --------------------------------------------------------------------------- #
PREFIX_REMAP = {
    "4010085": "4010201",
    "4010086": "4010202",
    "4010087": "4010203",
    "4010142": "4010204",
    "4010143": "4010205",
    "4010145": "4010206",
    "4010146": "4010207",
}
GAME_TITLE_REMAP = {
    "90001": "20009",
    "90002": "20021",
    "90003": "20023",
    "90008": "20023",
    "90006": "20031",
    "90007": "90004",   # Just Cause 4 fused into the new Just Cause 3 title (spec: JC 4명)
    "90010": "20042",
}
NEW_GAME_TITLES = ("90004", "90005", "90009")

# title id -> authored banner id (existing 79 banners, no new banner)
TITLE_BANNER = {
    "10004": "99210004",   # FFIV
    "10012": "99210012",   # FFXII
    "11010": "99211010",   # WOTV
    "20003": "99920003",   # Brave Frontier
    "20010": "99920010",   # NieR
    "20012": "99920012",   # Seiken 3
    "20018": "99920048",   # Star Ocean 3
    "20032": "99920032",   # Fullmetal Alchemist
    "90001": "99920009",   # Ariana Grande
    "90002": "99920021",   # King's Knight
    "90003": "99920023",   # Lara Croft
    "90008": "99920023",   # Tomb Raider (NV)
    "90006": "99920031",   # Katy Perry
    "90010": "99920042",   # Parasite Eve
}
UNMATCHED_TITLES = {"90004", "90005", "90007", "90009"}  # JC3 / DeusEx / Addison (JC4 dupe)
SUMMER_PREFIXES = {"4010053", "4010054", "4010055", "4010056", "4010135"}
SEASON_SPECIAL = {"4010020", "4010137"}  # Grim Lord Sakura, Midnight Queen Lilith
SEASONAL_NAME = re.compile(
    r"halloween|ハロウィン|santa|サンタ|christmas|クリスマス|caroler|winter|valentine|"
    r"cupid|バレンタイン|easter|イースター|lunar|新春|正月|festival|cleome",
    re.IGNORECASE,
)
BANNER_ALL = "99200000"
BANNER_SUMMER = "99100010"
BANNER_SEASON = "99100011"
BANNER_ORIG_I = "99100012"
BANNER_ORIG_II = "99100013"

PILOT_PREFIXES = {"4010011", "4010138", "4010085"}

# tables ported by the pipeline; value = column holding the (first) primary key
PORT_TABLES = {
    "F_UNIT_MST": "3HriTp6B",
    "F_UNIT_EXPLAIN_MST": "3HriTp6B",
    "F_LIMITBURST_MST": "PR2HIc71",
    "F_LIMITBURST_LV_MST": "PR2HIc71",
    "F_UNIT_SERIES_LV_ACQUIRE_MST": "woghJa61",
    "F_SUBLIMATION_RECIPE_MST": "SJ56uhz2",
    "F_MEDAL_EXCHANGE_MST": "S21FT3L8",
    "F_NV_EX_CLASS_UP_MST": "JPW8Vs40",
    "F_CHALLENGE_MST": "qo3PECw6",
    "F_SACRIFICE_MST": "woghJa61",
    "F_UNIT_CLASS_UP_MST": "3HriTp6B",
    "F_VISION_CARD_MST": "5giCMUd2",
    "F_VISION_CARD_EXPLAIN_MST": "5giCMUd2",
    "F_VISION_CARD_ABILITY_ACT_COND_MST": "5giCMUd2",
    "F_VISION_CARD_LV_ACQUIRE_MST": "5giCMUd2",
    "F_GACHA_SELECT_UNIT_MST": "3HriTp6B",
    "F_ABILITY_MST": "Ga5V42LZ",
    "F_ABILITY_EXPLAIN_MST": "Ga5V42LZ",
    "F_EQUIP_ITEM_MST": "J1YX9kmM",
    "F_MAGIC_MST": "QV1HE7Wq",
    "F_MATERIA_MST": "H5jBL0Vf",
    "F_LEADER_SKILL_MST": "Uv6Rj1b0",
    "F_EFFECT_MST": "h5t4yBm2",
    "F_GAME_TITLE_MST": "taQ69cIx",
    "F_RESOURCE_MST": "9ZCEWn0z",
    "F_UNIT_SUB_CATEGORY_MST": "SVT5aU9n",
    "F_UNIT_CHARACTER_MST": "p7esQ2y3",
    "F_NV_SHIFT_MST": "rZhG3M4b",
    "F_UNIT_EXP_PATTERN_MST": "0W7g6YXS",
    "F_JOB_MST": "IWv3u1xX",
    "F_EQUIP_ITEM_EXPLAIN_MST": "J1YX9kmM",
    "F_MAGIC_EXPLAIN_MST": "QV1HE7Wq",
    "F_ICON_MST": "0HUPxDf1",
    "F_ITEM_MST": "tL6G9egd",
    "F_ITEM_EXPLAIN_MST": "tL6G9egd",
    "F_VISION_CARD_EXP_PATTERN_MST": "0W7g6YXS",
    "F_VISION_CARD_GROW_MST": "aU3o2D4t",
    "F_FIELD_EFFECT_MST": "Kj4V1iGe",
    "F_PROCESS_TYPE_MST": "apws18uk",
    "F_PROCESS_PASSIVE_TYPE_MST": "NEG80AtH",
    "F_OVER_DRIVE_MST": "woghJa61",
    "F_RULE_MST": "Nd1B6ioG",
}
# Note: F_EFFECT_GROUP_MST is intentionally NOT ported. The 1,286 GL-only rows
# reference 981 F_EFFECT_MST rows of which 228 .bmb VFX files are absent from
# JP CPKs, while libgame.so safely null-checks EffectGroupMst* via CBZ in
# BattleUnit::playBattleEffect (0x1341760) and BattleFieldEffect::createEffect
# (0x13fce4c). Skipping F_EFFECT_GROUP_MST prevents missing-.bmb hangs/crashes.
#
# leaf dependency tables (resolved via explicit FK edges so numbers inside
# description text or unrelated medal-exchange rows never percolate into BFS).
LEAF_DEP_TABLES = {
    "F_JOB_MST", "F_EQUIP_ITEM_EXPLAIN_MST", "F_MAGIC_EXPLAIN_MST", "F_ICON_MST",
    "F_ITEM_MST", "F_ITEM_EXPLAIN_MST",
    "F_VISION_CARD_EXP_PATTERN_MST", "F_VISION_CARD_GROW_MST",
    "F_FIELD_EFFECT_MST", "F_PROCESS_TYPE_MST", "F_PROCESS_PASSIVE_TYPE_MST",
    "F_RULE_MST",
}
# tables where any of the 155 target prefixes seeds a GL row
FULL_PREFIX_SEED = {
    "F_UNIT_MST", "F_UNIT_EXPLAIN_MST", "F_LIMITBURST_MST", "F_LIMITBURST_LV_MST",
    "F_UNIT_SERIES_LV_ACQUIRE_MST", "F_SUBLIMATION_RECIPE_MST", "F_NV_EX_CLASS_UP_MST",
    "F_UNIT_CLASS_UP_MST", "F_SACRIFICE_MST",
    "F_GACHA_SELECT_UNIT_MST", "F_UNIT_CHARACTER_MST",
    "F_OVER_DRIVE_MST",
}
# Vision Card tables are seeded strictly by explicit GL-only VC IDs (never by
# unit prefix, which would falsely pull in JP VC 401008701 and create ghost 401020301).
VC_SEED_TABLES = {
    "F_VISION_CARD_MST", "F_VISION_CARD_EXPLAIN_MST",
    "F_VISION_CARD_ABILITY_ACT_COND_MST", "F_VISION_CARD_LV_ACQUIRE_MST",
}
# content tables: only the 7 collision prefixes are scanned for the remap proof
COLLISION_SCAN = {"F_MEDAL_EXCHANGE_MST", "F_CHALLENGE_MST"}
# tables whose GL-origin rows carry ability-id references (spec §2-2).  The
# ability remap is applied ONLY here: other tables reuse the same numeric ranges
# (e.g. resource id 101040), so a blanket token rewrite would corrupt them.
ABILITY_REF_TABLES = {
    "F_ABILITY_MST", "F_ABILITY_EXPLAIN_MST", "F_UNIT_MST",
    "F_UNIT_SERIES_LV_ACQUIRE_MST", "F_LIMITBURST_MST", "F_EQUIP_ITEM_MST",
    "F_MATERIA_MST", "F_VISION_CARD_MST", "F_LEADER_SKILL_MST",
    "F_SUBLIMATION_RECIPE_MST", "F_OVER_DRIVE_MST",
}
# identity tables are seeded only from the target unit ids / prefixes.  Following
# their reference tokens during the BFS would pull in every foreign unit that
# shares an ability/LB (the graph percolates), so they are never BFS targets.
SEED_ONLY_TABLES = set(FULL_PREFIX_SEED) | set(VC_SEED_TABLES) | set(COLLISION_SCAN)
DEPENDENCY_TABLES = set(PORT_TABLES) - SEED_ONLY_TABLES - LEAF_DEP_TABLES
# composite / non-trivial primary keys
TABLE_KEYS = {
    "F_LIMITBURST_LV_MST": ["PR2HIc71", "7wV3QZ80", "7LIoPpG9"],
    "F_UNIT_SERIES_LV_ACQUIRE_MST": ["woghJa61", "2EusAP6T", "7wV3QZ80", "i6kc1jN0", "1Zsh27mS"],
    "F_NV_EX_CLASS_UP_MST": ["JPW8Vs40", "f8vk4JrD"],
    "F_VISION_CARD_LV_ACQUIRE_MST": ["5giCMUd2", "7wV3QZ80", "i6kc1jN0", "1Zsh27mS"],
    "F_VISION_CARD_ABILITY_ACT_COND_MST": ["5giCMUd2", "9qQg2zjH"],
    "F_SUBLIMATION_RECIPE_MST": ["SJ56uhz2", "j1z0Nxo9", "59kRbpKz"],
    "F_UNIT_EXP_PATTERN_MST": ["0W7g6YXS", "7wV3QZ80"],
    "F_VISION_CARD_EXP_PATTERN_MST": ["0W7g6YXS", "7wV3QZ80"],
    "F_VISION_CARD_GROW_MST": ["aU3o2D4t", "uk6Wh8mw", "7wV3QZ80"],
    "F_OVER_DRIVE_MST": ["woghJa61", "8o5xdsY4", "f8vk4JrD"],
}
# GL jobs referenced by ported units but absent even from GL F_JOB_MST
MISSING_GL_JOBS_EN_FALLBACK = {
    "9079": "Winged Officer",
    "9080": "Warrior of Crystal",
}
# columns treated as localised text when comparing ability identity
ABILITY_TEXT_COLS = {"G4L0YIB2", "6p90IFnC", "T7aEx3Mj"}
GL_ABILITY_ONLY_COLS = ["2QoE3PtB", "DQ87jGPz", "LNjKzg51", "oL6zdpD0"]
JP_ABILITY_EXTRA_COL = "c8UAx3HX"

NUM_RE = re.compile(r"\d+")
INTERNAL_SUFFIX_RE = re.compile(r"\s+(?:BS|NV|NVA|NVX)$")
PARAM_MSG_RE = re.compile(r"MST_ABILITY_PARAM_MSG_\d+")
EN_DASH_KATA_RE = re.compile(r"(?<=[A-Za-z0-9])ー(?=[A-Za-z0-9])")
BLANK_TOKENS = {"", "<blank>", "none", "None", "null", "NULL"}
IV = b"dZMjkk8gFDzKHlsx"


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def log(msg):
    print(msg, flush=True)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def align(n, a):
    return (n + a - 1) // a * a


def load_ndjson(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def dump_ndjson(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            fh.write("\n")


def digit_tokens(value):
    return NUM_RE.findall(str(value))


def row_key(table, row):
    cols = TABLE_KEYS.get(table)
    if cols:
        return tuple(str(row.get(c, "")) for c in cols)
    return (str(row.get(PORT_TABLES[table], "")),)


# --------------------------------------------------------------------------- #
# Prefix / ability / title remapping (token aware)
# --------------------------------------------------------------------------- #
_PREFIX_PATTERNS = [
    (re.compile(r"(?<!\d)" + re.escape(old) + r"(?!\d)"), new)
    for old, new in PREFIX_REMAP.items()
]
# 7-digit prefix + 0 or 2 trailing digits (unit / LB ids are 9 digits, bare prefix 7)
_PREFIX_ID_PATTERNS = [
    (re.compile(r"(?<!\d)" + re.escape(old) + r"(\d{0,2})(?!\d)"), new)
    for old, new in PREFIX_REMAP.items()
]


_REV_PREFIX_ID_PATTERNS = [
    (re.compile(r"(?<!\d)" + re.escape(new) + r"(\d{0,2})(?!\d)"), old)
    for old, new in PREFIX_REMAP.items()
]
# 10-digit STMR moogle unit refs ('1' + 9-digit unit id, e.g. 1401014207 -> 1401020407)
_STMR_MOOGLE_PATTERNS = [
    (re.compile(r"^1" + re.escape(old) + r"(\d{2})$"), "1" + new)
    for old, new in PREFIX_REMAP.items()
]
_REWARD_COLS = {"dX6cor8j", "7iJpH5zZ"}


def remap_prefix_value(value):
    if not isinstance(value, str):
        return value
    out = value
    for pat, new in _PREFIX_ID_PATTERNS:
        out = pat.sub(lambda m, new=new: new + m.group(1), out)
    return out


def remap_reward_value(value, jp_vc_ids=None):
    """Remap collision prefixes in comma-separated reward strings (e.g. ``dX6cor8j``).

    * Protects ``27:<vc_id>`` when ``vc_id`` is an existing JP Vision Card
      (e.g. ``27:401008701`` stays JP's official VC instead of ghost ``401020301``).
    * Remaps 10-digit STMR moogle unit IDs (``1<old7><2digits>`` ->
      ``1<new7><2digits>``) in ``10:906000103:...:1401014207``.
    """
    if not isinstance(value, str) or not value:
        return value
    jp_vcs = jp_vc_ids or ()
    out_parts = []
    for part in value.split(","):
        if ":" not in part:
            out_parts.append(remap_prefix_value(part))
            continue
        segs = part.split(":")
        kind = segs[0].strip()
        if kind == "27" and len(segs) >= 2:
            vc_id = segs[1].strip()
            if vc_id in jp_vcs:
                out_parts.append(part)
            else:
                segs[1] = remap_prefix_value(segs[1])
                out_parts.append(":".join(segs))
        elif kind == "10" and len(segs) >= 9 and segs[1].strip() == "906000103":
            tok = segs[8].strip()
            for pat, new_p in _STMR_MOOGLE_PATTERNS:
                m = pat.match(tok)
                if m:
                    segs[8] = new_p + m.group(1)
                    break
            out_parts.append(":".join(segs))
        else:
            out_parts.append(":".join(remap_prefix_value(s) for s in segs))
    return ",".join(out_parts)


def format_gl_vc_name(name):
    """Ensure a ported GL-only Vision Card display name ends with exactly ``' [GL]'``."""
    base = re.sub(r"\s*(?:\(GL\)|\[GL\])$", "", str(name or "")).strip()
    return (base + " [GL]") if base else ""


def extract_ex_non9000_vcs(reward_str):
    """Return non-9000* Vision Card IDs (kind 27) from a ``dX6cor8j`` reward string."""
    vcs = []
    for part in str(reward_str or "").split(","):
        segs = part.strip().split(":")
        if len(segs) >= 2 and segs[0] == "27" and segs[1] and not segs[1].startswith("9000"):
            vcs.append(segs[1])
    return vcs


def unmap_prefix_value(value):
    if not isinstance(value, str):
        return value
    out = value
    for pat, old in _REV_PREFIX_ID_PATTERNS:
        out = pat.sub(lambda m, old=old: old + m.group(1), out)
    return out


def remap_row_prefixes(row, table=None, jp_vc_ids=None):
    if table in ("F_NV_EX_CLASS_UP_MST", "F_MEDAL_EXCHANGE_MST"):
        return {
            k: (remap_reward_value(v, jp_vc_ids=jp_vc_ids) if k in _REWARD_COLS else remap_prefix_value(v))
            for k, v in row.items()
        }
    return {k: remap_prefix_value(v) for k, v in row.items()}


def remap_title_value(value):
    return GAME_TITLE_REMAP.get(str(value), value)


# Clean Korean text (G4L0YIB2, 6uvHX2JG, rmhN3X5F) for GL-exclusive Vision Card F_RULE_MST rows
GL_RULE_KO_TEXT = {
    "9501": (
        "【시리즈】FFBE·FFBE 환영전쟁",
        "【시리즈】FFBE·FFBE 환영전쟁이라면 유효",
        "【시리즈】FFBE·FFBE 환영전쟁으로 설정한다",
    ),
    "9502": (
        "시리즈 「툼 레이더」",
        "【시리즈】툼 레이더 유닛이라면 유효",
        "【시리즈】툼 레이더로 설정한다",
    ),
    "9503": (
        "카테고리 「이계의 결전」",
        "【카테고리】이계의 결전이라면 유효",
        "【카테고리】이계의 결전으로 설정한다",
    ),
    "9505": (
        "시리즈 「애디슨 레이」",
        "【시리즈】애디슨 레이 유닛이라면 유효",
        "【시리즈】애디슨 레이로 설정한다",
    ),
    "9516": (
        "명계의 수호자 챠우 전용",
        "명계의 수호자 챠우 전용",
        "명계의 수호자 챠우 전용",
    ),
    "9517": (
        "효우&판테라 울티무스·고독한 전사 빙인의 베리어스 전용",
        "효우&판테라 울티무스·고독한 전사 빙인의 베리어스 전용",
        "효우&판테라 울티무스·고독한 전사 빙인의 베리어스 전용",
    ),
    "9518": (
        "카테고리 「빛」",
        "【카테고리】빛이라면 유효",
        "【카테고리】빛으로 설정한다",
    ),
    "9519": (
        "에이스네·리히트 전용",
        "에이스네·리히트 전용",
        "에이스네·리히트 전용",
    ),
    "9520": (
        "제국의 방패 빌헬름 전용",
        "제국의 방패 빌헬름 전용",
        "제국의 방패 빌헬름 전용",
    ),
}


def remap_rule_condition(value):
    """Rewrite series/unit IDs inside F_RULE_MST.Pzn5h0Ga (e.g. 1003:0:90008 -> 1003:0:20023)."""
    if not isinstance(value, str) or not value:
        return value
    clauses = []
    for clause in value.split("@"):
        parts = clause.split(":")
        if parts and parts[0] == "1003" and len(parts) >= 3:
            parts = parts[:2] + [remap_title_value(p) for p in parts[2:]]
        elif parts and parts[0] == "1001" and len(parts) >= 3:
            parts = parts[:2] + [remap_prefix_value(p) for p in parts[2:]]
        clauses.append(":".join(parts))
    return "@".join(clauses)


def make_token_replacer(mapping):
    """Return a fast standalone-integer-token replacer for ``mapping``.

    A maximal ``\\d+`` run is looked up in a dict (O(1)); this is exactly
    equivalent to matching ``(?<!\\d)old(?!\\d)`` per key, but avoids the
    O(keys) regex scan that made the first pilot run hang on ~9k mappings.
    """
    if not mapping:
        return lambda v: v
    table = {str(k): str(v) for k, v in mapping.items()}

    def repl(value):
        if not isinstance(value, str) or not value:
            return value
        return NUM_RE.sub(lambda m: table.get(m.group(0), m.group(0)), value)

    return repl


# --------------------------------------------------------------------------- #
# Blowfish-free AES-CBC master codec (ffbe_crypto compatible)
# --------------------------------------------------------------------------- #
def key16(token):
    raw = token.encode("utf-8")[:16]
    return raw + b"\x00" * (16 - len(raw))


def cbc_decrypt(key, b64, iv=IV):
    data = base64.b64decode(b64)
    if len(data) % 16:
        raise ValueError("ciphertext not 16-byte aligned")
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    out = dec.update(data) + dec.finalize()
    if not out or not 1 <= out[-1] <= 16 or out[-out[-1]:] != bytes([out[-1]]) * out[-1]:
        raise ValueError("bad PKCS5 padding")
    return out[:-out[-1]]


def cbc_encrypt(key, plain, iv=IV, double_pad=False):
    if double_pad:
        pad = 16 - (len(plain) % 16)
        data = plain + bytes([pad]) * pad + bytes([0x10]) * 16
    else:
        pad = 16 - (len(plain) % 16)
        data = plain + bytes([pad]) * pad
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return base64.b64encode(enc.update(data) + enc.finalize()).decode()


def json_record(raw):
    for _ in range(3):
        try:
            value = json.loads(raw.decode("utf-8"))
            if isinstance(value, dict):
                return value
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
        pad = raw[-1] if raw else 0
        if not 1 <= pad <= 16 or raw[-pad:] != bytes([pad]) * pad:
            raise ValueError("record is neither JSON nor exactly PKCS7 padded")
        raw = raw[:-pad]
    raise ValueError("too many padding layers")


def decode_dat(raw, key):
    lines = [ln for ln in raw.decode("ascii").splitlines() if ln.strip()]
    if not lines:
        raise ValueError("empty master file")
    k = key16(key)
    first = cbc_decrypt(k, lines[0])
    pad = first[-1]
    double = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad
    rows = [json_record(cbc_decrypt(k, ln)) for ln in lines]
    return rows, double


def encode_dat(rows, key, double):
    k = key16(key)
    out = [
        cbc_encrypt(k, json.dumps(r, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                    double_pad=double)
        for r in rows
    ]
    return ("\n".join(out) + "\n").encode("ascii")


# --------------------------------------------------------------------------- #
# CRI CPK (plain, uncompressed) reader / writer
# --------------------------------------------------------------------------- #
def _cpk_unmask(buf, off):
    size = struct.unpack_from("<Q", buf, off + 8)[0]
    if bytes(buf[off + 16:off + 20]) == b"@UTF":
        return
    m, t = 0x655F, 0x4115
    for i in range(off + 16, off + 16 + size):
        buf[i] ^= m & 0xFF
        m = (m * t) & 0xFFFF


def read_cpk(raw, want=None):
    """Return (header, [member dicts], base) for a plain CPK byte string.

    ``want`` is an optional ``predicate(name, dir)``; only matching members have
    their body bytes materialised, which avoids copying hundreds of MB of
    sprite data from bundles that mostly hold other units.
    """
    data = bytearray(raw)
    _cpk_unmask(data, 0)
    header = utf_table(data, 16)[0]
    toc = header["TocOffset"]
    base = min(toc, header["ContentOffset"])
    _cpk_unmask(data, toc)
    rows = utf_table(data, toc + 16)
    members = []
    for r in rows:
        name = r["FileName"]
        folder = r.get("DirName") or ""
        if want is not None and not want(name, folder):
            continue
        body = bytes(data[base + r["FileOffset"]:base + r["FileOffset"] + r["FileSize"]])
        members.append({
            "dir": folder,
            "name": name,
            "file_size": r["FileSize"],
            "extract_size": r["ExtractSize"],
            "body": body,
        })
    return header, members, base


def _make_utf(columns, rows):
    """Serialise a CRI @UTF table. ``columns``: [(name, kind)] kind in str/u32/u64."""
    kind_size = {"str": 4, "u32": 4, "u64": 8}
    kind_id = {"str": 10, "u32": 4, "u64": 6}
    ncols = len(columns)
    row_size = sum(kind_size[k] for _, k in columns)
    if row_size > 0xFFFF:
        raise ValueError("UTF row too large")
    pool = bytearray()
    offsets = {}

    def intern(s):
        s = "" if s is None else str(s)
        if s not in offsets:
            offsets[s] = len(pool)
            pool.extend(s.encode("utf-8"))
            pool.append(0)
        return offsets[s]

    intern("")
    for name, _ in columns:
        intern(name)
    for r in rows:
        for name, kind in columns:
            if kind == "str":
                intern(r.get(name, ""))

    body = bytearray()
    for r in rows:
        for name, kind in columns:
            v = r.get(name)
            if kind == "str":
                body += struct.pack(">I", intern("" if v is None else str(v)))
            elif kind == "u32":
                body += struct.pack(">I", int(v or 0))
            elif kind == "u64":
                body += struct.pack(">Q", int(v or 0))
            else:
                raise ValueError("bad kind " + kind)

    schema_size = 5 * ncols
    rows_rel = 24 + schema_size
    strings_rel = rows_rel + len(body)
    binary_rel = strings_rel + len(pool)
    total_size = 32 + schema_size + len(body) + len(pool)

    out = bytearray(b"@UTF")
    # CRI stores the payload length (total minus the 8-byte magic+size prefix),
    # not the full table length; the native reader validates this exactly.
    out += struct.pack(">I", total_size - 8)
    out += struct.pack(">I", rows_rel)
    out += struct.pack(">I", strings_rel)
    out += struct.pack(">I", binary_rel)
    out += struct.pack(">I", 0)
    out += struct.pack(">H", ncols)
    out += struct.pack(">H", row_size)
    out += struct.pack(">I", len(rows))
    for name, kind in columns:
        flags = 0x50 | kind_id[kind]
        out += struct.pack(">B", flags)
        out += struct.pack(">I", offsets[name])
    out += body
    out += pool
    assert len(out) == total_size, (len(out), total_size)
    return bytes(out)


# CRI CPK layout constants matching the JP ``unit1.cpk`` header.
CPK_ALIGN = 2048
CPK_VERSION = 7
CPK_REVISION = 14
CPK_CPKMODE = 1  # Filename TOC only, no GTOC (GL sd/unit reference: 156/157)
CPK_TVERS = "CPKMC2.49.30, DLL3.24.00"
CPK_HEADER_COLS = [
    ("UpdateDateTime", "u64"), ("FileSize", "u64"), ("ContentOffset", "u64"),
    ("ContentSize", "u64"), ("TocOffset", "u64"), ("TocSize", "u64"),
    ("TocCrc", "u32"), ("HtocOffset", "u64"), ("HtocSize", "u64"),
    ("EtocOffset", "u64"), ("EtocSize", "u64"), ("ItocOffset", "u64"),
    ("ItocSize", "u64"), ("ItocCrc", "u32"), ("GtocOffset", "u64"),
    ("GtocSize", "u64"), ("GtocCrc", "u32"), ("HgtocOffset", "u64"),
    ("HgtocSize", "u64"), ("EnabledPackedSize", "u64"),
    ("EnabledDataSize", "u64"), ("TotalDataSize", "u64"), ("Tocs", "u32"),
    ("Files", "u32"), ("Groups", "u32"), ("Attrs", "u32"),
    ("TotalFiles", "u32"), ("Directories", "u32"), ("Updates", "u32"),
    ("Version", "u32"), ("Revision", "u32"), ("Align", "u32"),
    ("Sorted", "u32"), ("EnableFileName", "u32"), ("EID", "u32"),
    ("CpkMode", "u32"), ("Tvers", "str"), ("Comment", "str"), ("Codec", "u32"),
    ("DpkItoc", "u32"), ("EnableTocCrc", "u32"), ("EnableFileCrc", "u32"),
    ("CrcMode", "u32"),
]
CPK_TOC_COLS = [
    ("DirName", "str"), ("FileName", "str"), ("FileSize", "u32"),
    ("ExtractSize", "u32"), ("FileOffset", "u64"), ("ID", "u32"),
    ("UserString", "str"),
]


def mask_table(raw):
    """Apply CRI's position-keyed XOR mask (m=0x655f, t=0x4115) to a @UTF table."""
    buf = bytearray(raw)
    m, t = 0x655F, 0x4115
    for i in range(len(buf)):
        buf[i] ^= m & 0xFF
        m = (m * t) & 0xFFFF
    return bytes(buf)


def _cri_upper_key(raw):
    """Uppercase ASCII a-z only, matching ``jp_story_patch._cri_upper_key``.

    The native CRI ``criFsBinder_Find`` binary search compares the uppercased
    ``dir/file`` path bytes, so a TOC declared ``Sorted=1`` must be ordered by
    this key (not by the raw lowercase bytes).
    """
    return bytes(b - 32 if 0x61 <= b <= 0x7A else b for b in raw)


def _cri_toc_key(dir_name, file_name):
    path = (str(dir_name) + "/" + str(file_name)) if dir_name else str(file_name)
    return _cri_upper_key(path.encode("utf-8"))


def build_cpk(files):
    """Build a CpkMode=1 CRI CPK matching the GL ``sd/unit`` bundles.

    ``files``: ``[(dir_name, file_name, body, extract_size)]``.  The TOC is
    sorted by the CRI uppercase ``dir/file`` key and flagged ``Sorted=1`` so the
    native binary search matches; both @UTF tables are XOR-masked, the TOC sits
    at a 2048-byte aligned ``TocOffset`` and every payload is 2048-byte aligned,
    so the archive parses with ``tools/list_cpk.py`` and the native CRI reader.
    """
    align_to = CPK_ALIGN
    files = sorted(files, key=lambda f: _cri_toc_key(f[0], f[1]))
    for dir_name, file_name, body, extract_size in files:
        if body[:8] == b"CRILAYLA":
            usize = struct.unpack_from("<I", body, 8)[0]
            if extract_size != 0x100 + usize:
                raise ValueError(
                    f"{dir_name}/{file_name}: CRILAYLA ExtractSize {extract_size} "
                    f"!= 0x100 + {usize}")
        elif extract_size != len(body):
            raise ValueError(
                f"{dir_name}/{file_name}: ExtractSize {extract_size} != {len(body)}")

    placeholder_hdr = _make_utf(CPK_HEADER_COLS, [{
        **{name: 0 for name, _ in CPK_HEADER_COLS},
        "Tvers": CPK_TVERS, "Comment": "",
    }])
    toc_off = align_to
    probe_toc = _make_utf(CPK_TOC_COLS, [{
        "DirName": d, "FileName": n, "FileSize": len(b), "ExtractSize": es,
        "FileOffset": 0, "ID": i, "UserString": "",
    } for i, (d, n, b, es) in enumerate(files)])
    # TocSize is the 2048-byte aligned chunk slot (the CRI reader checks that
    # the 16-byte chunk prefix plus the table payload fit inside it).
    toc_slot = align(16 + len(probe_toc), align_to)
    content_off = toc_off + toc_slot

    positions = []
    pos = content_off
    for _, _, body, _ in files:
        pos = align(pos, align_to)
        positions.append(pos)
        pos += len(body)
    total_size = align(pos, align_to)

    toc_rows = [{
        "DirName": d, "FileName": n, "FileSize": len(b), "ExtractSize": es,
        "FileOffset": positions[i] - toc_off, "ID": i, "UserString": "",
    } for i, (d, n, b, es) in enumerate(files)]
    toc_bytes = _make_utf(CPK_TOC_COLS, toc_rows)
    if len(toc_bytes) != len(probe_toc):
        raise ValueError("TOC size drift")
    if toc_off + 16 + len(toc_bytes) > content_off:
        raise ValueError("TOC overlap")

    header_bytes = _make_utf(CPK_HEADER_COLS, [{
        "UpdateDateTime": 0, "FileSize": total_size,
        "ContentOffset": content_off, "ContentSize": total_size - content_off,
        "TocOffset": toc_off, "TocSize": toc_slot, "TocCrc": 0,
        "HtocOffset": 0, "HtocSize": 0, "EtocOffset": 0, "EtocSize": 0,
        "ItocOffset": 0, "ItocSize": 0, "ItocCrc": 0,
        "GtocOffset": 0, "GtocSize": 0, "GtocCrc": 0,
        "HgtocOffset": 0, "HgtocSize": 0,
        "EnabledPackedSize": sum(len(b) for _, _, b, _ in files),
        "EnabledDataSize": sum(es for _, _, _, es in files),
        "TotalDataSize": total_size - content_off, "Tocs": 1, "Files": len(files),
        "Groups": 0, "Attrs": 0, "TotalFiles": len(files), "Directories": 0,
        "Updates": 0, "Version": CPK_VERSION, "Revision": CPK_REVISION,
        "Align": align_to, "Sorted": 1, "EnableFileName": 1, "EID": 0,
        "CpkMode": CPK_CPKMODE, "Tvers": CPK_TVERS, "Comment": "",
        "Codec": 0, "DpkItoc": 0, "EnableTocCrc": 0, "EnableFileCrc": 0,
        "CrcMode": 0,
    }])
    if len(header_bytes) != len(placeholder_hdr):
        raise ValueError("header size drift")

    out = bytearray()
    out += b"CPK " + struct.pack("<I", 0) + struct.pack("<Q", len(header_bytes))
    out += mask_table(header_bytes)
    out += b"\x00" * (toc_off - len(out))
    out += b"TOC " + struct.pack("<I", 0) + struct.pack("<Q", len(toc_bytes))
    out += mask_table(toc_bytes)
    out += b"\x00" * (content_off - len(out))
    for i, (_, _, body, _) in enumerate(files):
        if len(out) < positions[i]:
            out += b"\x00" * (positions[i] - len(out))
        out += body
    if len(out) < total_size:
        out += b"\x00" * (total_size - len(out))
    return bytes(out)


# --------------------------------------------------------------------------- #
# GL asset extraction (inner unit / vision-card CPK bundles)
# --------------------------------------------------------------------------- #
def inner_cpk_members(raw, want=None):
    return read_cpk(raw, want)[1]


def scan_unit_assets(prefixes):
    """Scan data-006..010 unit bundles and return member manifest for prefixes."""
    manifest = []
    id_re = re.compile(r"(\d{9})")

    def want(name, folder):
        match = id_re.search(name)
        return bool(match and match.group(1)[:7] in prefixes)

    for n in range(6, 11):
        zpath = _GL_RELEASE / f"exvius-data-{n:03d}.zip"
        with zipfile.ZipFile(zpath) as z:
            for inner in z.namelist():
                bn = inner.rsplit("/", 1)[-1]
                if not bn.lower().endswith(".cpk"):
                    continue
                if "/sd/unit/" not in inner:
                    continue
                if "lbmovie" in bn.lower() or "movie" in bn.lower():
                    continue
                try:
                    members = inner_cpk_members(z.read(inner), want)
                except Exception as exc:  # pragma: no cover
                    log(f"  WARN cannot read {inner}: {exc}")
                    continue
                for m in members:
                    match = id_re.search(m["name"])
                    if not match:
                        continue
                    uid = match.group(1)
                    if uid[:7] not in prefixes:
                        continue
                    manifest.append({
                        "zip": f"exvius-data-{n:03d}.zip",
                        "inner": inner,
                        "uid": uid,
                        "prefix": uid[:7],
                        "name": m["name"],
                        "dir": m["dir"],
                        "extract_size": m["extract_size"],
                        "body": m["body"],
                    })
    return manifest


def cpk_toc_names(path):
    """Return the set of TOC filenames in a CPK without copying member bodies."""
    data = bytearray(Path(path).read_bytes())
    _cpk_unmask(data, 0)
    header = utf_table(data, 16)[0]
    toc = header["TocOffset"]
    _cpk_unmask(data, toc)
    return {r["FileName"] for r in utf_table(data, toc + 16)}


def jp_existing_icon_files():
    """Return all icon filenames shipped in JP's item/series/skill CPKs."""
    names = set()
    for cpk_name in ("item1.cpk", "item2.cpk", "series1.cpk", "skill1.cpk"):
        p = _JP_DATA / cpk_name
        if p.is_file():
            names.update(cpk_toc_names(p))
    return names


def scan_gl_icon_assets(wanted_item, wanted_series):
    """Extract missing GL item/ability/equip/materia and series title icon PNGs."""
    item_sources = (
        ("exvius-data-003.zip", "native/common_lang/sd/item/Ver141_item1_sg_common.cpk"),
        ("exvius-data-003.zip", "native/common_lang/sd/item/Ver167_item1_common.cpk"),
        ("exvius-data-003.zip", "native/common_lang/sd/item/Ver26_item2_common.cpk"),
        ("exvius-data-010.zip", "native/en/sd/item/Ver13_item1.cpk"),
    )
    series_sources = (
        ("exvius-data-010.zip", "native/en/sd/series/Ver59_series1.cpk"),
        ("exvius-data-006.zip", "native/common_lang/sd/series/Ver0_series1.cpk"),
    )

    def _collect(wanted, sources):
        remaining = set(wanted)
        found = {}
        for zname, inner in sources:
            if not remaining:
                break
            zpath = _GL_RELEASE / zname
            if not zpath.is_file():
                continue
            with zipfile.ZipFile(zpath) as z:
                if inner not in z.namelist():
                    continue
                _, members, _ = read_cpk(z.read(inner), want=lambda n, d: n in remaining)
            for m in members:
                dec = crilayla_decompress(m["body"])
                if dec[:8] != b"\x89PNG\r\n\x1a\n":
                    raise ValueError(f"icon {m['name']} in {inner} is not a valid PNG")
                found[m["name"]] = {
                    "inner": inner, "name": m["name"], "dir": m["dir"],
                    "extract_size": m["extract_size"], "body": m["body"],
                }
                remaining.discard(m["name"])
        return [found[n] for n in sorted(found)], sorted(remaining)

    item_found, item_missing = _collect(wanted_item, item_sources)
    series_found, series_missing = _collect(wanted_series, series_sources)
    if item_missing:
        raise RuntimeError(f"missing {len(item_missing)} GL item/ability/equip/materia icons: {item_missing[:10]}")
    if series_missing:
        raise RuntimeError(f"missing {len(series_missing)} GL series title icons: {series_missing[:10]}")
    return item_found, series_found


def scan_visioncard_assets(vc_ids):
    out = []
    wanted = set(vc_ids)
    id_re = re.compile(r"(\d{9})")

    def want(name, folder):
        m = id_re.search(name)
        return bool(m and m.group(1) in wanted)

    with zipfile.ZipFile(_GL_RELEASE / "exvius-data-008.zip") as z:
        for inner in z.namelist():
            bn = inner.rsplit("/", 1)[-1]
            if "visioncard" not in bn.lower() or not bn.lower().endswith(".cpk"):
                continue
            for m in inner_cpk_members(z.read(inner), want):
                out.append({"inner": inner, "name": m["name"], "dir": m["dir"],
                            "extract_size": m["extract_size"], "body": m["body"]})
    return out


_BGM_DIR = "native/common_lang/sound/bgm/android/"
_VER_PREFIX = re.compile(r"^Ver\d+_(.+)$")


def scan_bgm_assets(names):
    """Resolve GL BGM resource filenames to their ``Ver*_<name>.acb`` bodies.

    JP master rows reference a bare ``<name>.acb``; the GL release ships it as
    ``Ver<N>_<name>.acb`` under ``native/common_lang/sound/bgm/android/``.
    """
    wanted = set(names)
    found = {}
    if not wanted:
        return []
    for n in (8, 9, 10):
        zpath = _GL_RELEASE / f"exvius-data-{n:03d}.zip"
        if not zpath.exists():
            continue
        with zipfile.ZipFile(zpath) as z:
            for inner in z.namelist():
                if not inner.startswith(_BGM_DIR) or not inner.lower().endswith(".acb"):
                    continue
                base = inner.rsplit("/", 1)[-1]
                match = _VER_PREFIX.match(base)
                if not match or match.group(1) not in wanted:
                    continue
                found.setdefault(match.group(1), {"name": match.group(1),
                                                  "body": z.read(inner)})
    return [found[name] for name in sorted(found)]


def scan_lb_movies(prefixes):
    lb_re = re.compile(r"Ver\d+_LBMovie(\d{7})\d{2}_common\.cpk$")
    out = []
    for n in range(6, 11):
        zpath = _GL_RELEASE / f"exvius-data-{n:03d}.zip"
        with zipfile.ZipFile(zpath) as z:
            for inner in z.namelist():
                bn = inner.rsplit("/", 1)[-1]
                match = lb_re.match(bn)
                if not match:
                    continue
                if match.group(1) not in prefixes:
                    continue
                out.append({"zip": f"exvius-data-{n:03d}.zip", "inner": inner,
                            "name": bn, "body": z.read(inner)})
    return out


# --------------------------------------------------------------------------- #
# GL 9.0.0 Morale Bar UI assets (sprites sliced from tfa atlases + BMFonts)
# --------------------------------------------------------------------------- #
_MORALE_ATLAS_SPECS = (
    (
        "exvius-data-010.zip",
        "native/en/sd/resources/Ver202_resources.cpk",
        "image/ui/tfa",
        "tfa.plist",
        "tfa.png",
        (
            "moralebar_frame.png",
            "moralebar_blue.png",
            "moralebar_red.png",
            "moralebar_yellow.png",
            "tfa_tier_arrows.png",
        ),
    ),
    (
        "exvius-data-010.zip",
        "native/en/sd/resources/Ver202_resources.cpk",
        "image/ui/tfa",
        "tfa_ngauge.plist",
        "tfa_ngauge.png",
        ("moralebar_middlemarker.png",),
    ),
)
_MORALE_FONT_SPEC = (
    "exvius-data-006.zip",
    "native/common_lang/sd/resources/Ver101_resources_common_pretutorial.cpk",
    "font",
    ("morale_num_blue", "morale_num_red"),
)
_PLIST_NUM_RE = re.compile(r"-?\d+")


def crilayla_decompress(src):
    """Decompress a CRILAYLA-packed CPK member (no-op for uncompressed bytes)."""
    if src[:8] != b"CRILAYLA":
        return src
    usize, csize = struct.unpack_from("<II", src, 8)
    out = bytearray(0x100 + usize)
    out[:0x100] = src[0x10 + csize:0x10 + csize + 0x100]
    pos = 0x10 + csize - 1
    pool = 0
    left = 0
    done = 0
    end = 0x100 + usize - 1

    def bits(count):
        nonlocal pos, pool, left
        value = 0
        got = 0
        while got < count:
            if left == 0:
                pool = src[pos]
                left = 8
                pos -= 1
            take = min(left, count - got)
            value = (value << take) | ((pool >> (left - take)) & ((1 << take) - 1))
            left -= take
            got += take
        return value

    while done < usize:
        if bits(1):
            ref = end - done + bits(13) + 3
            length = 3
            for level in (2, 3, 5):
                value = bits(level)
                length += value
                if value != (1 << level) - 1:
                    break
            else:
                while True:
                    value = bits(8)
                    length += value
                    if value != 0xFF:
                        break
            for _ in range(length):
                out[end - done] = out[ref]
                ref -= 1
                done += 1
        else:
            out[end - done] = bits(8)
            done += 1
    return bytes(out)


def _slice_plist_sprite(atlas_img, frame_meta):
    """Crop a single Cocos2d-x TexturePacker frame from an RGBA atlas image."""
    rect_str = frame_meta.get("frame") or frame_meta.get("textureRect")
    x, y, w, h = [int(v) for v in _PLIST_NUM_RE.findall(rect_str)[:4]]
    rotated = bool(frame_meta.get("rotated") or frame_meta.get("textureRotated"))
    if rotated:
        crop = atlas_img.crop((x, y, x + h, y + w)).rotate(90, expand=True)
    else:
        crop = atlas_img.crop((x, y, x + w, y + h))
    buf = io.BytesIO()
    crop.save(buf, format="PNG")
    return buf.getvalue()


def _patch_bmfont_fnt(face, raw_fnt, png_bytes):
    """Ensure Cocos2d-x BMFontConfiguration info/common headers are present."""
    with Image.open(io.BytesIO(png_bytes)) as img:
        scale_w, scale_h = img.size
    text = raw_fnt.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln for ln in text.split("\n") if ln.strip()]
    heights = [int(m.group(1)) for ln in lines for m in [re.search(r"\bheight=(\d+)", ln)] if m]
    line_h = max(heights) if heights else scale_h
    png_name = f"{face}.png"
    fixed_lines = []
    has_info = any(ln.startswith("info ") for ln in lines)
    has_common = any(ln.startswith("common ") for ln in lines)
    if not has_info:
        fixed_lines.append(
            f'info face="{face}" size={line_h} bold=0 italic=0 charset="" '
            f'unicode=1 stretchH=100 smooth=1 aa=1 padding=0,0,0,0 spacing=0,0'
        )
    if not has_common:
        fixed_lines.append(
            f"common lineHeight={line_h} base={line_h} scaleW={scale_w} "
            f"scaleH={scale_h} pages=1 packed=0"
        )
    for ln in lines:
        if ln.startswith("page "):
            ln = re.sub(r'file="[^"]*"', f'file="{png_name}"', ln)
        fixed_lines.append(ln)
    return ("\n".join(fixed_lines) + "\n").encode("utf-8")


def extract_morale_ui_assets():
    """Extract the 10 GL 9.0.0 Morale Bar UI assets directly from GL release CPKs.

    Returns ``{filename: bytes}`` for the 6 sliced sprites + 2 BMFont PNGs +
    2 header-patched BMFont ``.fnt`` files (no dependency on temp folders).
    """
    assets = {}
    cpk_cache = {}

    def read_gl_cpk_members(zname, inner, want_pairs):
        key = (zname, inner)
        if key not in cpk_cache:
            zpath = _GL_RELEASE / zname
            if not zpath.is_file():
                raise SystemExit(f"GL release zip not found for morale UI: {zpath}")
            with zipfile.ZipFile(zpath) as z:
                cpk_cache[key] = z.read(inner)
        want_set = set(want_pairs)

        def want(name, folder):
            return (folder, name) in want_set

        _, members, _ = read_cpk(cpk_cache[key], want)
        return {(m["dir"], m["name"]): crilayla_decompress(m["body"]) for m in members}

    # 1. Slice the 6 sprites from tfa.plist/png and tfa_ngauge.plist/png
    for zname, inner, folder, plist_name, png_name, sprite_names in _MORALE_ATLAS_SPECS:
        found = read_gl_cpk_members(zname, inner, [(folder, plist_name), (folder, png_name)])
        plist_raw = found.get((folder, plist_name))
        atlas_raw = found.get((folder, png_name))
        if not plist_raw or not atlas_raw:
            raise SystemExit(f"missing {folder}/{plist_name} or {png_name} in {inner}")
        frames = plistlib.loads(plist_raw).get("frames", {})
        with Image.open(io.BytesIO(atlas_raw)) as atlas_img:
            rgba = atlas_img.convert("RGBA")
            for sp_name in sprite_names:
                if sp_name not in frames:
                    raise SystemExit(f"sprite {sp_name} not found in {plist_name}")
                assets[sp_name] = _slice_plist_sprite(rgba, frames[sp_name])

    # 2. Extract and patch the 2 BMFonts (blue + red)
    zname, inner, folder, faces = _MORALE_FONT_SPEC
    want_fonts = [(folder, f"{face}.{ext}") for face in faces for ext in ("fnt", "png")]
    found = read_gl_cpk_members(zname, inner, want_fonts)
    for face in faces:
        fnt_raw = found.get((folder, f"{face}.fnt"))
        png_raw = found.get((folder, f"{face}.png"))
        if not fnt_raw or not png_raw:
            raise SystemExit(f"missing BMFont {face}.fnt/.png in {inner}")
        assets[f"{face}.png"] = png_raw
        assets[f"{face}.fnt"] = _patch_bmfont_fnt(face, fnt_raw, png_raw)

    assert len(assets) == 10, f"expected 10 morale UI assets, got {len(assets)}"
    return assets


# --------------------------------------------------------------------------- #
# GL master token manifest (filename lookup for .dat round-trip)
# --------------------------------------------------------------------------- #
_TRIPLET = re.compile(rb"(F_[A-Z0-9_]+)\x00([A-Za-z0-9]{8})\x00([A-Za-z0-9]{8})\x00")


def token_manifest():
    with zipfile.ZipFile(_GL_APK) as z:
        native = z.read("lib/arm64-v8a/libgame.so")
    man = {}
    for match in _TRIPLET.finditer(native):
        name, token, key = (v.decode("ascii") for v in match.groups())
        man.setdefault(name, (token, key))
    return man


def jp_dat_files():
    files = {}
    for p in _JP_DATA.glob("Ver*_*.dat"):
        token = p.stem.split("_", 1)[1]
        files.setdefault(token, p)
    return files


# --------------------------------------------------------------------------- #
# Master tables
# --------------------------------------------------------------------------- #
class Masters:
    def __init__(self, decoded_dir):
        self.decoded = decoded_dir
        self._cache = {}

    def rows(self, table, gl=False):
        key = (table, gl)
        if key not in self._cache:
            name = table + (".ndjson.global" if gl else ".ndjson")
            path = self.decoded / name
            self._cache[key] = load_ndjson(path) if path.exists() else []
        return self._cache[key]


def compute_closure(gl_by_table, target_prefixes, target_unit_ids, collision_prefixes, vc_ids):
    """BFS reference closure restricted to the real dependency tables.

    Seeds are taken from the identity tables only (the 427 target unit rows,
    their prefix-linked LB/series/class-up rows, the 92 GL VCs and the 7
    collision prefixes).  The BFS then follows numeric tokens into dependency
    tables only (abilities, effects, equips, ...), never back into another
    unit's identity rows.  Without this restriction the graph percolates into
    thousands of foreign units (and broke the ``ported == selected`` assert).
    """
    pk_index = defaultdict(list)  # token -> [(dep-table, row)]
    for table in DEPENDENCY_TABLES:
        col = PORT_TABLES[table]
        for row in gl_by_table.get(table, []):
            pk = str(row.get(col, ""))
            if pk:
                pk_index[pk].append((table, row))

    leaf_pk_index = {t: defaultdict(list) for t in LEAF_DEP_TABLES}
    for table in LEAF_DEP_TABLES:
        col = PORT_TABLES[table]
        for row in gl_by_table.get(table, []):
            pk = str(row.get(col, ""))
            if pk:
                leaf_pk_index[table][pk].append(row)

    reached = {t: set() for t in PORT_TABLES}
    queue = []

    def add(table, row):
        pk = row_key(table, row)
        if pk in reached[table]:
            return
        reached[table].add(pk)
        if table not in LEAF_DEP_TABLES:
            queue.append((table, row))

    collision_set = set(collision_prefixes)
    unit_id_seed_tables = {"F_UNIT_MST", "F_UNIT_EXPLAIN_MST"}
    for table in SEED_ONLY_TABLES:
        for row in gl_by_table.get(table, []):
            seed = False
            if table in unit_id_seed_tables:
                seed = str(row.get(PORT_TABLES[table], "")) in target_unit_ids
            elif table in VC_SEED_TABLES:
                seed = str(row.get("5giCMUd2", "")) in vc_ids
            else:
                tokens = [t for v in row.values() for t in digit_tokens(v)]
                tok7 = {t[:7] for t in tokens if len(t) >= 7}
                if table in FULL_PREFIX_SEED and (tok7 & target_prefixes):
                    seed = True
                if table in COLLISION_SCAN and (tok7 & collision_set):
                    seed = True
            if seed:
                add(table, row)

    visited_rows = 0
    while queue:
        table, row = queue.pop()
        visited_rows += 1
        if visited_rows > 400000:
            raise RuntimeError("closure explosion guard tripped")
        tokens = set()
        for v in row.values():
            for t in digit_tokens(v):
                if 5 <= len(t) <= 12:
                    tokens.add(t)
        for tok in tokens:
            for table2, row2 in pk_index.get(tok, ()):
                add(table2, row2)
        # Follow short-ID and leaf-table foreign keys explicitly without
        # lowering the global 5..12 digit filter or scanning free-text numbers:
        #   F_UNIT_MST.rZhG3M4b -> F_NV_SHIFT_MST (4-digit GL NV shift ids 9000..9004)
        #   F_UNIT_MST.0W7g6YXS -> F_UNIT_EXP_PATTERN_MST (2-digit Katy Perry pattern '99')
        #   F_UNIT_MST.IWv3u1xX -> F_JOB_MST (4-digit GL job ids 9001..9078)
        #   F_EQUIP_ITEM_MST.J1YX9kmM -> F_EQUIP_ITEM_EXPLAIN_MST
        #   F_MAGIC_MST.QV1HE7Wq -> F_MAGIC_EXPLAIN_MST
        #   F_VISION_CARD_MST -> F_VISION_CARD_EXP_PATTERN_MST, F_VISION_CARD_GROW_MST
        #   Skill tables -> F_FIELD_EFFECT_MST, F_PROCESS_TYPE_MST, F_PROCESS_PASSIVE_TYPE_MST
        # (F_ITEM_MST + F_ITEM_EXPLAIN_MST are resolved post-merge in step [6/9]
        # from actual ported non-JP rows so JP-duplicate rows never leak items.)
        if table == "F_UNIT_MST":
            for fk_col, fk_table in (
                ("rZhG3M4b", "F_NV_SHIFT_MST"),
                ("0W7g6YXS", "F_UNIT_EXP_PATTERN_MST"),
            ):
                fk_val = str(row.get(fk_col, "")).strip()
                if fk_val and fk_val != "0":
                    for table2, row2 in pk_index.get(fk_val, ()):
                        if table2 == fk_table:
                            add(table2, row2)
            job_id = str(row.get("IWv3u1xX", "")).strip()
            if job_id and job_id != "0":
                for row2 in leaf_pk_index["F_JOB_MST"].get(job_id, ()):
                    add("F_JOB_MST", row2)
        elif table == "F_VISION_CARD_MST":
            exp_pat = str(row.get("0W7g6YXS", "")).strip()
            if exp_pat:
                for row2 in leaf_pk_index["F_VISION_CARD_EXP_PATTERN_MST"].get(exp_pat, ()):
                    add("F_VISION_CARD_EXP_PATTERN_MST", row2)
            grow_a = str(row.get("aU3o2D4t", "")).strip()
            grow_u = str(row.get("uk6Wh8mw", "")).strip()
            if grow_a and grow_u:
                for row2 in leaf_pk_index["F_VISION_CARD_GROW_MST"].get(grow_a, ()):
                    if str(row2.get("uk6Wh8mw", "")).strip() == grow_u:
                        add("F_VISION_CARD_GROW_MST", row2)
        elif table == "F_VISION_CARD_ABILITY_ACT_COND_MST":
            for rid in (t.strip() for t in str(row.get("9qQg2zjH", "")).split(",")):
                if rid and rid != "0":
                    for row2 in leaf_pk_index["F_RULE_MST"].get(rid, ()):
                        add("F_RULE_MST", row2)
        elif table == "F_EQUIP_ITEM_MST":
            eid = str(row.get("J1YX9kmM", "")).strip()
            if eid:
                for row2 in leaf_pk_index["F_EQUIP_ITEM_EXPLAIN_MST"].get(eid, ()):
                    add("F_EQUIP_ITEM_EXPLAIN_MST", row2)
        elif table == "F_MAGIC_MST":
            mid = str(row.get("QV1HE7Wq", "")).strip()
            if mid:
                for row2 in leaf_pk_index["F_MAGIC_EXPLAIN_MST"].get(mid, ()):
                    add("F_MAGIC_EXPLAIN_MST", row2)

        if table in ("F_ABILITY_MST", "F_MAGIC_MST", "F_LIMITBURST_LV_MST", "F_LEADER_SKILL_MST"):
            pt_col = str(row.get("2kq0BpnD", ""))
            ha_col = str(row.get("Ha9G5sCS", ""))
            pts = [p.strip() for p in pt_col.split("@") if p.strip() and p.strip() != "0"]
            for pt in pts:
                for row2 in leaf_pk_index["F_PROCESS_TYPE_MST"].get(pt, ()):
                    add("F_PROCESS_TYPE_MST", row2)
                for row2 in leaf_pk_index["F_PROCESS_PASSIVE_TYPE_MST"].get(pt, ()):
                    add("F_PROCESS_PASSIVE_TYPE_MST", row2)
            for pt, ha in zip(pt_col.split("@"), ha_col.split("@")):
                if pt.strip() == "160":
                    for tok in digit_tokens(ha):
                        for row2 in leaf_pk_index["F_FIELD_EFFECT_MST"].get(tok, ()):
                            add("F_FIELD_EFFECT_MST", row2)
            for tok in digit_tokens(ha_col):
                if len(tok) >= 6:
                    for row2 in leaf_pk_index["F_FIELD_EFFECT_MST"].get(tok, ()):
                        add("F_FIELD_EFFECT_MST", row2)
    return reached


def merge_table(table, gl_by_table, reached, jp_rows, ability_map, text_gl=True, jp_vc_ids=None):
    """Return (merged_rows, added, skipped_dup) for a non-ability table."""
    jp_keys = {row_key(table, r) for r in jp_rows}
    align_to_jp = bool(jp_rows) and (table in LEAF_DEP_TABLES or table == "F_OVER_DRIVE_MST")
    jp_cols = list(jp_rows[0].keys()) if align_to_jp else None
    added = 0
    skipped = 0
    new_rows = []
    for row in gl_by_table.get(table, []):
        if row_key(table, row) not in reached.get(table, set()):
            continue
        out = remap_row_prefixes(dict(row), table=table, jp_vc_ids=jp_vc_ids)
        if jp_cols is not None:
            if table == "F_OVER_DRIVE_MST":
                out = {col: out.get(col, "0" if col == "8o5xdsY4" else "") for col in jp_cols}
            else:
                out = {col: out.get(col, "") for col in jp_cols}
        if "taQ69cIx" in out:
            out["taQ69cIx"] = remap_title_value(out["taQ69cIx"])
        if table == "F_RULE_MST" and "Pzn5h0Ga" in out:
            out["Pzn5h0Ga"] = remap_rule_condition(out["Pzn5h0Ga"])
        if table == "F_UNIT_MST":
            name = out.get("G4L0YIB2", "")
            if not name.endswith(" (GL)"):
                out["G4L0YIB2"] = name + " (GL)"
        if ability_map:
            out = {k: (ability_map(v) if isinstance(v, str) and k != "0HUPxDf1" else v)
                   for k, v in out.items()}
        key = row_key(table, out)
        if key in jp_keys:
            skipped += 1
            continue
        jp_keys.add(key)
        new_rows.append(out)
        added += 1
    new_rows.sort(key=lambda r: row_key(table, r))
    return jp_rows + new_rows, added, skipped


def align_ability_row(gl_row, jp_cols, new_id=None):
    src = remap_row_prefixes(gl_row)
    out = {col: src.get(col, "") for col in jp_cols if col not in GL_ABILITY_ONLY_COLS}
    out[JP_ABILITY_EXTRA_COL] = "0"
    if new_id is not None:
        out["Ga5V42LZ"] = new_id
    # preserve JP column order exactly
    ordered = {}
    for col in jp_cols:
        ordered[col] = out.get(col, "0" if col == JP_ABILITY_EXTRA_COL else "")
    return ordered


def ability_identity(row, jp_cols):
    cols = [c for c in jp_cols
            if c in row and c not in ABILITY_TEXT_COLS
            and c != JP_ABILITY_EXTRA_COL and c not in GL_ABILITY_ONLY_COLS]
    return tuple(str(row.get(c, "")) for c in cols)


def merge_abilities(gl_rows, jp_rows, reached_ids, jp_cols):
    """Port GL-only abilities + remap colliding shared abilities.

    Returns (merged_rows, old_to_new, ported_new, remapped, reused, explain_rows_lookup)
    """
    jp_by_id = {}
    for r in jp_rows:
        jp_by_id[str(r.get("Ga5V42LZ"))] = r
    jp_ids = set(jp_by_id)
    gl_by_id = {}
    for r in gl_rows:
        gl_by_id.setdefault(str(r.get("Ga5V42LZ")), r)

    used = set(jp_ids) | set(gl_by_id)
    next_id = 9900001

    def take_id():
        nonlocal next_id
        while str(next_id) in used:
            next_id += 1
        value = str(next_id)
        used.add(value)
        next_id += 1
        return value

    old_to_new = {}
    ported = []
    remapped = 0
    reused = 0
    for aid in sorted(reached_ids, key=lambda x: (len(x), x)):
        if aid not in gl_by_id:
            continue
        gl = gl_by_id[aid]
        if aid not in jp_ids:
            ported.append(align_ability_row(gl, jp_cols))
            continue
        jp = jp_by_id[aid]
        if ability_identity(gl, jp_cols) == ability_identity(jp, jp_cols):
            reused += 1
            continue
        new_id = take_id()
        old_to_new[aid] = new_id
        ported.append(align_ability_row(gl, jp_cols, new_id=new_id))
        remapped += 1

    merged = list(jp_rows) + ported
    return merged, old_to_new, len(ported), remapped, reused


# --------------------------------------------------------------------------- #
# JP Korean base loader (mst_ko + jp_mst_ko_patch.json) & GL text/KO overlay
# --------------------------------------------------------------------------- #
GL_FTEXT_FILES = (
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
    "F_TEXT_ITEM_NAME.ndjson",
    "F_TEXT_ITEM_EXPLAIN_SHORT.ndjson",
    "F_TEXT_ITEM_EXPLAIN_LONG.ndjson",
    "F_TEXT_FIELD_EFFECT_EXPLAIN_SHORT.ndjson",
    "F_TEXT_FIELD_EFFECT_EXPLAIN_LONG.ndjson",
    "F_TEXT_PROCESS_TYPE_EXPLAIN_LONG.ndjson",
    "F_TEXT_PROCESS_PASSIVE_TYPE_EXPLAIN_LONG.ndjson",
)


def clean_text_whitespace(text):
    if not isinstance(text, str):
        return ""
    s = text.replace("\xa0", " ").replace("\uf8f0", " ")
    s = EN_DASH_KATA_RE.sub("—", s)
    return s.strip()


def clean_internal_suffix(name):
    return INTERNAL_SUFFIX_RE.sub("", clean_text_whitespace(name)).strip()


def safe_master_text(text, is_param_msg=False):
    """Sanitize master string values to match apply_ko_names.safe() + native JSON reader.

    Replaces ASCII double quotes with curly quotes, backslashes with fullwidth
    reverse solidus, and raw line breaks with ``<br>``. When ``is_param_msg``
    is True, also escapes ``Ha9G5sCS`` delimiter characters (``, : @ &``).
    """
    if not isinstance(text, str):
        return ""
    s = text.replace("\xa0", " ").replace("\uf8f0", " ")
    s = EN_DASH_KATA_RE.sub("—", s)
    s = s.replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")
    out = []
    opening = True
    for ch in s:
        if ch == '"':
            out.append("“" if opening else "”")
            opening = not opening
        elif ch == "\\":
            out.append("＼")
        else:
            out.append(ch)
    res = "".join(out)
    if is_param_msg:
        res = res.replace(",", "‚").replace(":", "：").replace("@", "＠").replace("&", "＆")
    return res


def make_rid(category, source):
    h = hashlib.sha256(f"{category}\0{source}".encode("utf-8")).hexdigest()[:20]
    return f"gl_{h}"


def load_jp_base_tables(tables, masters, ko_mst_dir, patch_path, tokens):
    """Load JP base tables preferring Korean ``mst_ko/Ver*_<token>.dat`` + ``jp_mst_ko_patch.json``.

    Falls back to ``mst_decoded/<table >.ndjson`` only for non-text tables absent
    from ``mst_ko``.
    """
    ko_dats = {}
    if ko_mst_dir and ko_mst_dir.is_dir():
        for p in ko_mst_dir.glob("Ver*_*.dat"):
            tok = p.stem.split("_", 1)[1]
            ko_dats.setdefault(tok, p)

    patch_files = {}
    if patch_path and patch_path.is_file():
        patch_doc = json.loads(patch_path.read_text(encoding="utf-8"))
        patch_files = patch_doc.get("files") or {}

    jp = {}
    sources = {}
    for table in tables:
        tk = tokens.get(table)
        ko_path = ko_dats.get(tk[0]) if tk else None
        if ko_path is not None:
            _, key = tk
            raw = ko_path.read_bytes()
            src_tag = "mst_ko"
            spec = patch_files.get(ko_path.name)
            if spec:
                if sha256_bytes(raw) == spec["sha256"]:
                    src_tag = "mst_ko(patch_ok)"
                else:
                    lines = raw.decode("ascii").splitlines()
                    if len(lines) != spec["total_lines"]:
                        raise RuntimeError(
                            f"jp_mst_ko_patch line count mismatch for {ko_path.name}: "
                            f"{len(lines)} != {spec['total_lines']}"
                        )
                    for idx_str, new_line in spec["lines"].items():
                        lines[int(idx_str)] = new_line
                    eol = spec["eol"]
                    patched_raw = (eol.join(lines) + eol).encode("ascii")
                    if sha256_bytes(patched_raw) != spec["sha256"]:
                        raise RuntimeError(
                            f"jp_mst_ko_patch sha256 mismatch after apply for {ko_path.name}"
                        )
                    raw = patched_raw
                    src_tag = f"mst_ko+patch({len(spec['lines'])}L)"
            rows, _ = decode_dat(raw, key)
            jp[table] = rows
            sources[table] = src_tag
        else:
            jp[table] = masters.rows(table, gl=False)
            sources[table] = "mst_decoded"
    return jp, sources


def load_ftext_bundle(text_dir):
    """Load GL ``F_TEXT_*.ndjson`` files for official English normalization."""
    ft = {}
    if not text_dir or not text_dir.is_dir():
        raise SystemExit(f"GL F_TEXT directory not found: {text_dir}")
    for fn in GL_FTEXT_FILES:
        path = text_dir / fn
        if not path.is_file():
            raise SystemExit(f"GL F_TEXT file not found: {path}")
        bucket = {}
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                vals = obj.get("v") or []
                bucket[obj["key"]] = clean_text_whitespace(vals[0] if vals else "")
        ft[fn] = bucket
    return ft


def load_ko_overlay(ko_dir):
    """Load GL Korean translation overlay bundle from ``ko_dir``.

    Merges in order:
    1. ``glossary_ko.json`` (missing jobs, param msgs, VC conds, titles, categories)
    2. ``pretranslated_ko.json`` (tables, placeholder_clears, by_translation_id)
    3. ``names_shard*_ko.json`` (by_en / tables / by_translation_id)
    4. ``desc_shard*_ko.json`` (by_en / tables / by_translation_id; lore shard4 last)
    5. ``translated_ko.json`` (unified full merge; highest priority)
    """
    overlay = {
        "loaded_files": [],
        "glossary": {},
        "tables": defaultdict(lambda: defaultdict(dict)),
        "placeholder_clears": defaultdict(lambda: defaultdict(dict)),
        "by_rid": {},
        "by_en": {},
    }
    if not ko_dir or not ko_dir.is_dir():
        return overlay

    gloss_path = ko_dir / "glossary_ko.json"
    if gloss_path.is_file():
        overlay["glossary"] = json.loads(gloss_path.read_text(encoding="utf-8"))
        overlay["loaded_files"].append(gloss_path.name)

    def _merge_doc(path, allow_partial_skip=False):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            if allow_partial_skip:
                log(f"      WARN skipping unreadable {path.name}: {exc}")
                return
            raise
        if not isinstance(doc, dict):
            return
        overlay["loaded_files"].append(path.name)
        structured = False
        if isinstance(doc.get("tables"), dict):
            structured = True
            for tbl, rows in doc["tables"].items():
                if not isinstance(rows, dict):
                    continue
                for rk, fields in rows.items():
                    if isinstance(fields, dict):
                        for col, val in fields.items():
                            if isinstance(val, str):
                                overlay["tables"][tbl][str(rk)][col] = val
        if isinstance(doc.get("placeholder_clears"), dict):
            structured = True
            for tbl, rows in doc["placeholder_clears"].items():
                if not isinstance(rows, dict):
                    continue
                for rk, fields in rows.items():
                    if isinstance(fields, dict):
                        for col, val in fields.items():
                            overlay["placeholder_clears"][tbl][str(rk)][col] = ""
        if isinstance(doc.get("by_translation_id"), dict):
            structured = True
            for rid, val in doc["by_translation_id"].items():
                ko = val.get("ko") if isinstance(val, dict) else val
                if isinstance(ko, str) and ko.strip():
                    overlay["by_rid"][str(rid)] = ko
        if isinstance(doc.get("by_en"), dict):
            structured = True
            for en, ko in doc["by_en"].items():
                if isinstance(en, str) and isinstance(ko, str) and ko.strip():
                    norm = clean_text_whitespace(en)
                    overlay["by_en"][norm] = ko
                    norm_br = norm.replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")
                    if norm_br != norm:
                        overlay["by_en"][norm_br] = ko
        if not structured:
            for k, v in doc.items():
                if k == "_meta" or not isinstance(v, str) or not v.strip():
                    continue
                if k.startswith("gl_"):
                    overlay["by_rid"][k] = v
                else:
                    norm = clean_text_whitespace(k)
                    overlay["by_en"][norm] = v
                    norm_br = norm.replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")
                    if norm_br != norm:
                        overlay["by_en"][norm_br] = v

    pre_path = ko_dir / "pretranslated_ko.json"
    if pre_path.is_file():
        _merge_doc(pre_path, allow_partial_skip=False)

    for shard_path in sorted(ko_dir.glob("names_shard*_ko.json")):
        _merge_doc(shard_path, allow_partial_skip=True)

    for shard_path in sorted(ko_dir.glob("desc_shard*_ko.json")):
        _merge_doc(shard_path, allow_partial_skip=True)

    tr_path = ko_dir / "translated_ko.json"
    if tr_path.is_file():
        _merge_doc(tr_path, allow_partial_skip=True)

    return overlay


def localize_gl_tables(merged, jp, ability_old_to_new, ftext, ko_overlay, ko_enabled=True):
    """Normalize GL-origin rows via ``F_TEXT_*.ndjson`` and apply optional KO overlay.

    Never touches JP-origin rows. Returns ``(en_unit_names, stats)`` where
    ``en_unit_names[final_uid]`` is the clean official English unit name used
    for seasonal banner classification.
    """
    ab_new_to_old = {str(new): str(old) for old, new in ability_old_to_new.items()}
    glossary = ko_overlay.get("glossary") or {}
    table_ko = ko_overlay.get("tables") or {}
    placeholder_clears = ko_overlay.get("placeholder_clears") or {}
    by_rid = ko_overlay.get("by_rid") or {}
    by_en = ko_overlay.get("by_en") or {}
    param_msgs_gloss = glossary.get("ability_param_msgs") or {}
    vc_cond_gloss = glossary.get("vc_act_conds") or {}
    game_titles_gloss = glossary.get("game_titles") or {}
    sub_cats_gloss = glossary.get("unit_sub_categories") or {}
    missing_jobs_gloss = glossary.get("gl_jobs_missing_in_table") or {}

    en_unit_names = {}
    stats = {
        "ko_enabled": bool(ko_enabled),
        "loaded_files": list(ko_overlay.get("loaded_files") or []),
        "ko_fields_applied": 0,
        "en_fields_normalized": 0,
        "placeholders_cleared": 0,
        "param_msgs_resolved": 0,
        "by_table_ko": defaultdict(int),
    }

    def resolve_ftext(ft_file, key, raw, strip_suffix=False):
        bucket = ftext[ft_file]
        if key in bucket:
            val = bucket[key]
            if val in BLANK_TOKENS:
                return ""
            return clean_internal_suffix(val) if strip_suffix else val
        cleaned = clean_internal_suffix(raw) if strip_suffix else clean_text_whitespace(raw)
        if cleaned in BLANK_TOKENS or cleaned.lower() == "something" or cleaned.startswith("MST_"):
            return ""
        return cleaned

    def pick_value(table, final_rk, col, en_val, gt_group, is_param_msg=False):
        if col in placeholder_clears.get(table, {}).get(final_rk, {}):
            stats["placeholders_cleared"] += 1
            return ""
        if ko_enabled:
            ko = table_ko.get(table, {}).get(final_rk, {}).get(col)
            if not ko and en_val:
                ko = by_rid.get(make_rid(gt_group, en_val))
            if not ko and en_val:
                en_br = en_val.replace("\r\n", "<br>").replace("\n", "<br>").replace("\r", "<br>")
                ko = by_en.get(en_val) or by_en.get(en_br) or by_en.get(en_br.replace("<br>", "\n"))
            if ko:
                stats["ko_fields_applied"] += 1
                stats["by_table_ko"][table] += 1
                return safe_master_text(ko, is_param_msg=is_param_msg)
        if en_val:
            stats["en_fields_normalized"] += 1
            return safe_master_text(en_val, is_param_msg=is_param_msg)
        return ""

    def resolve_param_msgs(table, final_rk, ha_val):
        if not isinstance(ha_val, str) or "MST_ABILITY_PARAM_MSG_" not in ha_val:
            return ha_val
        row_ko_map = table_ko.get(table, {}).get(final_rk, {})

        def _repl(match):
            pm_key = match.group(0)
            pm_en = (
                ftext["F_TEXT_ABILITY_PARAM_MSG.ndjson"].get(pm_key)
                or param_msgs_gloss.get(pm_key, {}).get("en", "")
            )
            chosen = None
            if ko_enabled:
                chosen = (
                    row_ko_map.get(pm_key)
                    or param_msgs_gloss.get(pm_key, {}).get("ko")
                    or (by_rid.get(make_rid("mechanics", pm_en)) if pm_en else None)
                    or (by_en.get(pm_en) if pm_en else None)
                )
                if chosen:
                    stats["ko_fields_applied"] += 1
                    stats["by_table_ko"][table] += 1
            if not chosen:
                chosen = pm_en
                stats["en_fields_normalized"] += 1
            stats["param_msgs_resolved"] += 1
            return safe_master_text(chosen, is_param_msg=True)

        return PARAM_MSG_RE.sub(_repl, ha_val)

    def gl_rows_of(table):
        jp_keys = {row_key(table, r) for r in jp[table]}
        for row in merged.get(table, []):
            rk_tuple = row_key(table, row)
            if rk_tuple in jp_keys:
                continue
            yield row, ":".join(rk_tuple)

    # 1. F_UNIT_MST
    for row, final_rk in gl_rows_of("F_UNIT_MST"):
        final_uid = str(row["3HriTp6B"])
        orig_uid = unmap_prefix_value(final_uid)
        raw_base = re.sub(r"\s*\(GL\)$", "", str(row.get("G4L0YIB2", "")))
        en_name = resolve_ftext("F_TEXT_UNITS_NAME.ndjson", "MST_UNIT_NAME_" + orig_uid, raw_base, strip_suffix=True)
        en_unit_names[final_uid] = en_name
        val = pick_value("F_UNIT_MST", final_rk, "G4L0YIB2", en_name, "units")
        if val and not val.endswith(" (GL)"):
            val = val + " (GL)"
        row["G4L0YIB2"] = val
        if "cnLF6Cz1" in row:
            row["cnLF6Cz1"] = safe_master_text(re.sub(r"\s*\(GL\)$", "", val))

    # 2. F_UNIT_EXPLAIN_MST
    ue_specs = (
        ("fYhnz5N9", "F_TEXT_UNIT_DESCRIPTION.ndjson", "MST_UNIT_EXPLAIN_DESCRIPTION_"),
        ("J5QKLzW7", "F_TEXT_UNIT_FUSION.ndjson", "MST_UNIT_EXPLAIN_FUSION_"),
        ("SAh4cnW2", "F_TEXT_UNIT_EVO.ndjson", "MST_UNIT_EXPLAIN_EVOLUTION_"),
        ("BGWpF0i2", "F_TEXT_UNIT_SUMMON.ndjson", "MST_UNIT_EXPLAIN_SUMMON_"),
        ("Q1d8m7yt", "F_TEXT_UNIT_AFFINITY.ndjson", "MST_UNIT_EXPLAIN_AFFINITY_"),
        ("ShTbN3q9", "F_TEXT_UNIT_EXPLAIN_SHOP.ndjson", "MST_UNIT_EXPLAIN_SHOP_"),
    )
    for row, final_rk in gl_rows_of("F_UNIT_EXPLAIN_MST"):
        orig_uid = unmap_prefix_value(str(row["3HriTp6B"]))
        for col, ft_file, pref in ue_specs:
            if col not in row:
                continue
            en_val = resolve_ftext(ft_file, pref + orig_uid, row.get(col, ""))
            row[col] = pick_value("F_UNIT_EXPLAIN_MST", final_rk, col, en_val, "lore_quotes")

    # 3. F_JOB_MST
    for row, final_rk in gl_rows_of("F_JOB_MST"):
        jid = str(row["IWv3u1xX"])
        en_val = resolve_ftext("F_TEXT_JOB_NAME.ndjson", "MST_JOB_NAME_" + jid, row.get("G4L0YIB2", ""))
        if not en_val and jid in MISSING_GL_JOBS_EN_FALLBACK:
            en_val = MISSING_GL_JOBS_EN_FALLBACK[jid]
        if ko_enabled and jid in missing_jobs_gloss and not table_ko.get("F_JOB_MST", {}).get(final_rk, {}).get("G4L0YIB2"):
            ko_sug = missing_jobs_gloss[jid].get("ko_suggested")
            if ko_sug:
                row["G4L0YIB2"] = safe_master_text(ko_sug)
                stats["ko_fields_applied"] += 1
                stats["by_table_ko"]["F_JOB_MST"] += 1
                continue
        row["G4L0YIB2"] = pick_value("F_JOB_MST", final_rk, "G4L0YIB2", en_val, "jobs")

    # 4. F_EQUIP_ITEM_MST & F_EQUIP_ITEM_EXPLAIN_MST
    for row, final_rk in gl_rows_of("F_EQUIP_ITEM_MST"):
        eid = str(row["J1YX9kmM"])
        en_val = resolve_ftext("F_TEXT_ITEM_EQUIP_NAME.ndjson", "MST_EQUIP_ITEM_NAME_" + eid, row.get("G4L0YIB2", ""))
        val = pick_value("F_EQUIP_ITEM_MST", final_rk, "G4L0YIB2", en_val, "items_names")
        row["G4L0YIB2"] = val
        if "cnLF6Cz1" in row:
            row["cnLF6Cz1"] = val

    for row, final_rk in gl_rows_of("F_EQUIP_ITEM_EXPLAIN_MST"):
        eid = str(row["J1YX9kmM"])
        for col, ft_file, pref in (
            ("T7aEx3Mj", "F_TEXT_ITEM_EQUIP_SHORT.ndjson", "MST_EQUIP_ITEM_SHORTDESCRIPTION_"),
            ("VC9F3eJn", "F_TEXT_ITEM_EQUIP_LONG.ndjson", "MST_EQUIP_ITEM_LONGDESCRIPTION_"),
        ):
            if col not in row:
                continue
            en_val = resolve_ftext(ft_file, pref + eid, row.get(col, ""))
            row[col] = pick_value("F_EQUIP_ITEM_EXPLAIN_MST", final_rk, col, en_val, "items_vc")

    # 5. F_MATERIA_MST
    for row, final_rk in gl_rows_of("F_MATERIA_MST"):
        mid = str(row["H5jBL0Vf"])
        en_val = resolve_ftext("F_TEXT_MATERIA_NAME.ndjson", "MST_MATERIA_NAME_" + mid, row.get("G4L0YIB2", ""))
        val = pick_value("F_MATERIA_MST", final_rk, "G4L0YIB2", en_val, "items_names")
        row["G4L0YIB2"] = val
        if "cnLF6Cz1" in row:
            row["cnLF6Cz1"] = val

    # 6. F_MAGIC_MST & F_MAGIC_EXPLAIN_MST
    for row, final_rk in gl_rows_of("F_MAGIC_MST"):
        mid = str(row["QV1HE7Wq"])
        en_val = resolve_ftext("F_TEXT_MAGIC_NAME.ndjson", "MST_MAGIC_NAME_" + mid, row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = pick_value("F_MAGIC_MST", final_rk, "G4L0YIB2", en_val, "mechanics")

    for row, final_rk in gl_rows_of("F_MAGIC_EXPLAIN_MST"):
        mid = str(row["QV1HE7Wq"])
        en_val = resolve_ftext("F_TEXT_MAGIC_EXPLAIN_SHORT.ndjson", "MST_MAGIC_SHORTDESCRIPTION_" + mid, row.get("T7aEx3Mj", ""))
        row["T7aEx3Mj"] = pick_value("F_MAGIC_EXPLAIN_MST", final_rk, "T7aEx3Mj", en_val, "mechanics")

    # 7. F_ABILITY_MST & F_ABILITY_EXPLAIN_MST (lookup F_TEXT using pre-remap orig_aid!)
    for row, final_rk in gl_rows_of("F_ABILITY_MST"):
        final_aid = str(row["Ga5V42LZ"])
        orig_aid = ab_new_to_old.get(final_aid, final_aid)
        en_val = resolve_ftext("F_TEXT_ABILITY_NAME.ndjson", "MST_ABILITY_NAME_" + orig_aid, row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = pick_value("F_ABILITY_MST", final_rk, "G4L0YIB2", en_val, "mechanics")
        if "Ha9G5sCS" in row:
            row["Ha9G5sCS"] = resolve_param_msgs("F_ABILITY_MST", final_rk, row["Ha9G5sCS"])

    for row, final_rk in gl_rows_of("F_ABILITY_EXPLAIN_MST"):
        final_aid = str(row["Ga5V42LZ"])
        orig_aid = ab_new_to_old.get(final_aid, final_aid)
        en_val = resolve_ftext("F_TEXT_ABILITY_EXPLAIN_SHORT.ndjson", "MST_ABILITY_SHORTDESCRIPTION_" + orig_aid, row.get("T7aEx3Mj", ""))
        row["T7aEx3Mj"] = pick_value("F_ABILITY_EXPLAIN_MST", final_rk, "T7aEx3Mj", en_val, "mechanics")

    # 8. F_LIMITBURST_MST & F_LIMITBURST_LV_MST
    for row, final_rk in gl_rows_of("F_LIMITBURST_MST"):
        orig_lbid = unmap_prefix_value(str(row["PR2HIc71"]))
        en_name = resolve_ftext("F_TEXT_LIMIT_BURST_NAME.ndjson", "MST_LIMITBURST_NAME_" + orig_lbid, row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = pick_value("F_LIMITBURST_MST", final_rk, "G4L0YIB2", en_name, "mechanics")
        if "6uvHX2JG" in row:
            en_desc = resolve_ftext("F_TEXT_LIMIT_BURST_DES.ndjson", "MST_LIMITBURST_DESCRIPTION_" + orig_lbid, row.get("6uvHX2JG", ""))
            row["6uvHX2JG"] = pick_value("F_LIMITBURST_MST", final_rk, "6uvHX2JG", en_desc, "mechanics")
        if "Ha9G5sCS" in row:
            row["Ha9G5sCS"] = resolve_param_msgs("F_LIMITBURST_MST", final_rk, row["Ha9G5sCS"])

    for row, final_rk in gl_rows_of("F_LIMITBURST_LV_MST"):
        if "Ha9G5sCS" in row:
            row["Ha9G5sCS"] = resolve_param_msgs("F_LIMITBURST_LV_MST", final_rk, row["Ha9G5sCS"])

    # 9. F_NV_EX_CLASS_UP_MST
    for row, final_rk in gl_rows_of("F_NV_EX_CLASS_UP_MST"):
        orig_id = unmap_prefix_value(str(row["JPW8Vs40"]))
        lv = str(row["f8vk4JrD"])
        if "q4mpoKz2" in row:
            en_val = resolve_ftext("F_TEXT_NV_UNIT_CLASS_UP.ndjson", f"MST_NV_CLASS_UP_{orig_id}_{lv}", row.get("q4mpoKz2", ""))
            row["q4mpoKz2"] = pick_value("F_NV_EX_CLASS_UP_MST", final_rk, "q4mpoKz2", en_val, "lore_quotes")

    # 10. F_VISION_CARD_MST, F_VISION_CARD_EXPLAIN_MST, F_VISION_CARD_ABILITY_ACT_COND_MST
    gl_vc_final_names = {}
    for row, final_rk in gl_rows_of("F_VISION_CARD_MST"):
        final_vid = str(row["5giCMUd2"])
        orig_vid = unmap_prefix_value(final_vid)
        en_val = resolve_ftext("F_TEXT_VISION_CARD_NAME.ndjson", "MST_VISION_CARD_NAME_" + orig_vid, row.get("G4L0YIB2", ""))
        val = pick_value("F_VISION_CARD_MST", final_rk, "G4L0YIB2", en_val, "items_vc")
        val = format_gl_vc_name(val)
        row["G4L0YIB2"] = val
        if "cnLF6Cz1" in row:
            row["cnLF6Cz1"] = val
        gl_vc_final_names[final_vid] = val

    vce_specs = (
        ("T7aEx3Mj", "F_TEXT_VISION_CARD_EXPLAIN_SHORT.ndjson", "MST_VISION_CARD_EXPLAIN_SHORT_"),
        ("VC9F3eJn", "F_TEXT_VISION_CARD_EXPLAIN_LONG.ndjson", "MST_VISION_CARD_EXPLAIN_LONG_"),
        ("fYhnz5N9", "F_TEXT_VISION_CARD_DICTIONARY.ndjson", "MST_VISION_CARD_DICTIONARY_"),
        ("J5QKLzW7", "F_TEXT_VISION_CARD_MIX.ndjson", "MST_VISION_CARD_MIX_"),
        ("BGWpF0i2", "F_TEXT_VISION_CARD_SUMMON.ndjson", "MST_VISION_CARD_SUMMON_"),
        ("ShTbN3q9", "F_TEXT_VISION_CARD_SHOP.ndjson", "MST_VISION_CARD_SHOP_"),
        ("1ux5sP4L", "F_TEXT_VISION_CARD_BGM.ndjson", "MST_VISION_CARD_BGM_NAME_"),
    )
    for row, final_rk in gl_rows_of("F_VISION_CARD_EXPLAIN_MST"):
        final_vid = str(row["5giCMUd2"])
        orig_vid = unmap_prefix_value(final_vid)
        for col, ft_file, pref in vce_specs:
            if col not in row:
                continue
            en_val = resolve_ftext(ft_file, pref + orig_vid, row.get(col, ""))
            val = pick_value("F_VISION_CARD_EXPLAIN_MST", final_rk, col, en_val, "items_vc")
            if col in ("BGWpF0i2", "ShTbN3q9"):
                val = gl_vc_final_names.get(final_vid) or format_gl_vc_name(val)
            row[col] = val

    for row, final_rk in gl_rows_of("F_VISION_CARD_ABILITY_ACT_COND_MST"):
        cond_key = clean_text_whitespace(row.get("6uvHX2JG", ""))
        en_val = (
            ftext["F_TEXT_VISION_CARD_ABILITY_ACT_COND.ndjson"].get(cond_key)
            or vc_cond_gloss.get(cond_key, {}).get("en", "")
        )
        if not en_val and not cond_key.startswith("MST_"):
            en_val = cond_key
        val = pick_value("F_VISION_CARD_ABILITY_ACT_COND_MST", final_rk, "6uvHX2JG", en_val, "items_vc")
        if ko_enabled and val == safe_master_text(en_val) and cond_key in vc_cond_gloss:
            ko_c = vc_cond_gloss[cond_key].get("ko")
            if ko_c:
                val = safe_master_text(ko_c)
                stats["ko_fields_applied"] += 1
                stats["by_table_ko"]["F_VISION_CARD_ABILITY_ACT_COND_MST"] += 1
        if ko_enabled and isinstance(val, str):
            val = val.replace("의지의 격돌", "이계의 결전")
        row["6uvHX2JG"] = val

    for row, _ in gl_rows_of("F_RULE_MST"):
        rid = str(row.get("Nd1B6ioG", ""))
        if ko_enabled and rid in GL_RULE_KO_TEXT:
            n_ko, e_ko, s_ko = GL_RULE_KO_TEXT[rid]
            row["G4L0YIB2"] = safe_master_text(n_ko)
            row["6uvHX2JG"] = safe_master_text(e_ko)
            row["rmhN3X5F"] = safe_master_text(s_ko)

    # 11. F_SUBLIMATION_RECIPE_MST
    for row, final_rk in gl_rows_of("F_SUBLIMATION_RECIPE_MST"):
        orig_sid = unmap_prefix_value(str(row["SJ56uhz2"]))
        for col, pref in (
            ("oV3yjI6u", "MST_SUBLIMATION_BEFORE_EXPLAIN_"),
            ("47s39AqP", "MST_SUBLIMATION_AFTER_EXPLAIN_"),
        ):
            if col not in row:
                continue
            en_val = resolve_ftext("F_TEXT_SUBLIMATION_EXPLAIN.ndjson", pref + orig_sid, row.get(col, ""))
            row[col] = pick_value("F_SUBLIMATION_RECIPE_MST", final_rk, col, en_val, "mechanics")

    # 12. F_GAME_TITLE_MST & F_UNIT_SUB_CATEGORY_MST
    for row, final_rk in gl_rows_of("F_GAME_TITLE_MST"):
        tid = str(row["taQ69cIx"])
        en_val = resolve_ftext("F_TEXT_GAME_TITLE_NAME.ndjson", "MST_GAME_TITLE_NAME_" + tid, row.get("G4L0YIB2", ""))
        if not en_val and tid in game_titles_gloss:
            en_val = game_titles_gloss[tid].get("en", "")
        row["G4L0YIB2"] = pick_value("F_GAME_TITLE_MST", final_rk, "G4L0YIB2", en_val, "system")

    for row, final_rk in gl_rows_of("F_UNIT_SUB_CATEGORY_MST"):
        cid = str(row["SVT5aU9n"])
        en_val = resolve_ftext("F_TEXT_UNIT_SUB_CATEGORY_NAME.ndjson", "MST_UNIT_SUB_CATEGORY_NAME_" + cid, row.get("G4L0YIB2", ""))
        if not en_val and cid in sub_cats_gloss:
            en_val = sub_cats_gloss[cid].get("en", "")
        row["G4L0YIB2"] = pick_value("F_UNIT_SUB_CATEGORY_MST", final_rk, "G4L0YIB2", en_val, "system")

    # 13. F_ITEM_MST & F_ITEM_EXPLAIN_MST
    for row, final_rk in gl_rows_of("F_ITEM_MST"):
        iid = str(row["tL6G9egd"])
        en_val = resolve_ftext("F_TEXT_ITEM_NAME.ndjson", "MST_ITEM_NAME_" + iid, row.get("G4L0YIB2", ""))
        row["G4L0YIB2"] = pick_value("F_ITEM_MST", final_rk, "G4L0YIB2", en_val, "items_names")

    for row, final_rk in gl_rows_of("F_ITEM_EXPLAIN_MST"):
        iid = str(row["tL6G9egd"])
        for col, ft_file, pref in (
            ("T7aEx3Mj", "F_TEXT_ITEM_EXPLAIN_SHORT.ndjson", "MST_ITEM_SHORTDESCRIPTION_"),
            ("VC9F3eJn", "F_TEXT_ITEM_EXPLAIN_LONG.ndjson", "MST_ITEM_LONGDESCRIPTION_"),
        ):
            if col not in row:
                continue
            en_val = resolve_ftext(ft_file, pref + iid, row.get(col, ""))
            row[col] = pick_value("F_ITEM_EXPLAIN_MST", final_rk, col, en_val, "items_vc")

    # 14. F_FIELD_EFFECT_MST
    for row, final_rk in gl_rows_of("F_FIELD_EFFECT_MST"):
        fid = str(row["Kj4V1iGe"])
        for col, ft_file, pref in (
            ("T7aEx3Mj", "F_TEXT_FIELD_EFFECT_EXPLAIN_SHORT.ndjson", "FIELD_EFFECT_EXPLAIN_SHORT_"),
            ("VC9F3eJn", "F_TEXT_FIELD_EFFECT_EXPLAIN_LONG.ndjson", "FIELD_EFFECT_EXPLAIN_LONG_"),
        ):
            if col not in row:
                continue
            en_val = resolve_ftext(ft_file, pref + fid, row.get(col, ""))
            row[col] = pick_value("F_FIELD_EFFECT_MST", final_rk, col, en_val, "mechanics")

    # 15. F_PROCESS_TYPE_MST & F_PROCESS_PASSIVE_TYPE_MST
    for row, final_rk in gl_rows_of("F_PROCESS_TYPE_MST"):
        pid = str(row["apws18uk"])
        en_val = resolve_ftext("F_TEXT_PROCESS_TYPE_EXPLAIN_LONG.ndjson", "MST_PROCESS_TYPE_EXPLAIN_LONG_" + pid, row.get("VC9F3eJn", ""))
        row["VC9F3eJn"] = pick_value("F_PROCESS_TYPE_MST", final_rk, "VC9F3eJn", en_val, "mechanics")

    for row, final_rk in gl_rows_of("F_PROCESS_PASSIVE_TYPE_MST"):
        pid = str(row["NEG80AtH"])
        en_val = resolve_ftext("F_TEXT_PROCESS_PASSIVE_TYPE_EXPLAIN_LONG.ndjson", "MST_PROCESS_PASSIVE_TYPE_EXPLAIN_LONG_" + pid, row.get("VC9F3eJn", ""))
        row["VC9F3eJn"] = pick_value("F_PROCESS_PASSIVE_TYPE_MST", final_rk, "VC9F3eJn", en_val, "mechanics")

    stats["by_table_ko"] = dict(sorted(stats["by_table_ko"].items()))
    return en_unit_names, stats


def _check_updater_destination(name):
    """Mirror Android DataPack.destination() and iOS ios_updater.m exv_zip_destination()."""
    if not name or "\\" in name or name.startswith("/") or ":" in name:
        return False
    parts = name.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    if name == "metadata/registry.json":
        return True
    if name.startswith("static/") and len(parts) >= 2:
        return True
    if name.startswith("ui_ko/") and len(parts) >= 2:
        return True
    if name.startswith(("res/mst/", "res/flat/")) and len(parts) == 3:
        return True
    if name.startswith(("ffbe/mst_ko/", "ffbe/flat_ko/")) and len(parts) == 3:
        return True
    return False


def _updater_target_path(name):
    if name.startswith("static/"):
        return "exvius/data/" + name
    if name == "metadata/registry.json":
        return "exvius/data/registry.json"
    if name.startswith("ui_ko/"):
        return "exvius/" + name
    if name.startswith(("res/mst/", "res/flat/")):
        return name.rsplit("/", 1)[-1]
    if name.startswith(("ffbe/mst_ko/", "ffbe/flat_ko/")):
        return name
    return None


# --------------------------------------------------------------------------- #
# Banner / overlay updates
# --------------------------------------------------------------------------- #
def classify_banner(prefix, title, name):
    return GR.classify_gl_banner(prefix, title, name)


def update_gacha(base, banner_units, rarity_by_uid=None):
    """Append ported units to banner pools (79 banners preserved)."""
    import copy

    gacha = copy.deepcopy(base)
    banners = gacha["banners"]
    if len(banners) != 79:
        raise SystemExit(f"expected 79 authored banners, found {len(banners)}")
    by_id = {b["id"]: b for b in banners}

    def banner_rarity_rates(entry):
        sums = defaultdict(float)
        counts = defaultdict(int)
        for p in entry.get("pool") or []:
            r = int(p.get("rarity") or 0)
            rate = float(p.get("rate") or 0.0)
            if r > 0 and rate > 0:
                sums[r] += rate
                counts[r] += 1
        return {r: sums[r] / counts[r] for r in counts}

    def resolve_rarity(uid):
        if rarity_by_uid and uid in rarity_by_uid:
            rar = int(rarity_by_uid[uid])
            if rar > 0:
                return rar
        if uid and uid[-1].isdigit():
            rar = int(uid[-1])
            if 1 <= rar <= 7:
                return rar
        return 7

    def ensure(entry, uid, rar_rates):
        unit_id = str(uid)
        rarity = resolve_rarity(unit_id)
        rate = rar_rates.get(rarity, 0.025)
        pool = entry.setdefault("pool", [])
        if any(str(p.get("unit_id")) == unit_id for p in pool):
            return
        pool.append({"unit_id": unit_id, "rarity": rarity, "rate": rate})
        bp = entry.get("banner_pool")
        if isinstance(bp, list) and bp and isinstance(bp[0], dict) and "unit_id" in bp[0]:
            if not any(str(p.get("unit_id")) == unit_id for p in bp):
                bp.append({"unit_id": unit_id, "rarity": rarity, "rate": rate})

    for banner_id, units in banner_units.items():
        if banner_id not in by_id:
            raise SystemExit("banner not found: " + banner_id)
        entry = by_id[banner_id]
        rar_rates = banner_rarity_rates(entry)
        for uid in sorted(units):
            ensure(entry, uid, rar_rates)
    return gacha


def update_valid_ids(base, added_by_kind, new_conflict_units):
    import copy

    out = copy.deepcopy(base)
    kinds = out.setdefault("kinds", {})
    for kind, ids in added_by_kind.items():
        cur = kinds.setdefault(kind, [])
        have = set(map(str, cur))
        for i in sorted(set(map(str, ids))):
            if i not in have:
                cur.append(i)
                have.add(i)
    out["conflict_units"] = new_conflict_units
    return out


def update_nv_cards(base, mapping):
    import copy

    out = copy.deepcopy(base)
    units = out.setdefault("units", {})
    for uid, info in mapping.items():
        units[uid] = info
    return out


# --------------------------------------------------------------------------- #
# Main pipeline
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="Port GL 155 units into the JP offline client")
    ap.add_argument("--pilot", action="store_true", help="port only the 3 pilot units")
    ap.add_argument("--main-root", type=Path, default=_DEFAULT_MAIN)
    ap.add_argument("--out-dir", type=Path, default=_DEFAULT_OUT)
    ap.add_argument("--ko-mst-dir", type=Path, default=None,
                    help="JP Korean mst_ko directory (default: <main-root>/build/out/ko_names/mst_ko)")
    ap.add_argument("--text-dir", type=Path, default=None,
                    help="GL F_TEXT_*.ndjson directory (default: <main-root>/build/out/jp_offline/engine/static/text_decoded)")
    ap.add_argument("--ko-dir", type=Path, default=ROOT / "translations" / "gl-units-ko",
                    help="GL Korean translation directory (default: translations/gl-units-ko)")
    ap.add_argument("--no-ko", action="store_true",
                    help="disable GL Korean overlay (keep normalized official English from F_TEXT)")
    ap.add_argument("--no-zip", action="store_true", help="skip assembling the incremental zip")
    args = ap.parse_args()

    main_root = args.main_root
    out = args.out_dir
    decoded = main_root / "build" / "out" / "jp_offline" / "engine" / "static" / "mst_decoded"
    if not decoded.is_dir():
        raise SystemExit(f"decoded master dir not found: {decoded}")
    ko_mst_dir = args.ko_mst_dir or (main_root / "build" / "out" / "ko_names" / "mst_ko")
    text_dir = args.text_dir or (main_root / "build" / "out" / "jp_offline" / "engine" / "static" / "text_decoded")
    patch_path = ROOT / "build" / "engine_overlay" / "jp_mst_ko_patch.json"
    if not patch_path.is_file():
        patch_path = main_root / "build" / "engine_overlay" / "jp_mst_ko_patch.json"
    ko_enabled = (not args.no_ko) and bool(args.ko_dir) and args.ko_dir.is_dir()

    audit_path = main_root / "build" / "out" / "audit" / "gl_port_deps_audit.json"
    if not audit_path.exists():
        audit_path = ROOT / "build" / "out" / "audit" / "gl_port_deps_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))

    all_prefixes = set(audit["target_prefixes"])
    all_unit_ids = set(audit["target_unit_ids"])
    collision_prefixes = list(PREFIX_REMAP)

    if args.pilot:
        selected_prefixes = set(PILOT_PREFIXES)
        selected_unit_ids = {u for u in all_unit_ids if u[:7] in selected_prefixes}
    else:
        selected_prefixes = all_prefixes
        selected_unit_ids = all_unit_ids
    log(f"[info] {'pilot' if args.pilot else 'full'} mode: "
        f"{len(selected_prefixes)} prefixes, {len(selected_unit_ids)} unit ids, "
        f"ko_overlay={'ON (' + str(args.ko_dir) + ')' if ko_enabled else 'OFF'}")

    out.mkdir(parents=True, exist_ok=True)
    (out / "mst").mkdir(exist_ok=True)
    (out / "flat").mkdir(exist_ok=True)
    (out / "overlay").mkdir(exist_ok=True)
    (out / "static" / "mst_decoded").mkdir(parents=True, exist_ok=True)

    masters = Masters(decoded)
    tokens = token_manifest()

    # ---- load GL / JP tables (JP prefers Korean mst_ko + jp_mst_ko_patch.json)
    log("[1/9] loading GL + JP master tables (JP base: mst_ko + jp_mst_ko_patch.json)")
    gl = {table: masters.rows(table, gl=True) for table in PORT_TABLES}
    jp, jp_sources = load_jp_base_tables(PORT_TABLES, masters, ko_mst_dir, patch_path, tokens)
    ko_base_cnt = sum(1 for s in jp_sources.values() if s.startswith("mst_ko"))
    nd_base_cnt = sum(1 for s in jp_sources.values() if s == "mst_decoded")
    log(f"      JP bases: {ko_base_cnt} from mst_ko, {nd_base_cnt} from mst_decoded (total {len(PORT_TABLES)})")
    log("      " + ", ".join(f"{t}:{len(gl[t])}/{len(jp[t])}" for t in list(PORT_TABLES)[:6]) + " ...")

    # ---- GL-only Vision Card ids (all 108 in full mode; pilot units' official VCs in pilot mode)
    vc_gl = {str(r.get("5giCMUd2")) for r in gl["F_VISION_CARD_MST"]}
    vc_jp = {str(r.get("5giCMUd2")) for r in jp["F_VISION_CARD_MST"]}
    all_gl_only_vcs = vc_gl - vc_jp
    if args.pilot:
        pilot_vc_refs = set()
        for r in gl["F_NV_EX_CLASS_UP_MST"]:
            jpw = str(r.get("JPW8Vs40") or "")
            if jpw[:7] in selected_prefixes:
                pilot_vc_refs.update(extract_ex_non9000_vcs(r.get("dX6cor8j", "")))
        gl_only_vcs = pilot_vc_refs & all_gl_only_vcs
    else:
        gl_only_vcs = set(all_gl_only_vcs)
    log(f"[2/9] GL-only vision cards: {len(gl_only_vcs)} (all id-diff {len(all_gl_only_vcs)})")

    # ---- closure ------------------------------------------------------------
    log("[3/9] computing dependency closure")
    reached = compute_closure(gl, selected_prefixes, selected_unit_ids,
                              set(collision_prefixes), gl_only_vcs)
    for t in ("F_UNIT_MST", "F_UNIT_EXPLAIN_MST", "F_LIMITBURST_MST", "F_ABILITY_MST",
              "F_EQUIP_ITEM_MST", "F_MATERIA_MST", "F_LEADER_SKILL_MST", "F_EFFECT_MST",
              "F_VISION_CARD_MST"):
        log(f"      reached {t}: {len(reached.get(t, ()))}")

    # ---- ability remap ------------------------------------------------------
    log("[4/9] resolving ability PK collisions")
    jp_ability_cols = list(jp["F_ABILITY_MST"][0].keys())
    reached_ability_ids = set()
    for row in gl["F_ABILITY_MST"]:
        if row_key("F_ABILITY_MST", row) in reached["F_ABILITY_MST"]:
            reached_ability_ids.add(str(row.get("Ga5V42LZ")))
    merged_ability, ability_old_to_new, ability_ported, ability_remapped, ability_reused = \
        merge_abilities(gl["F_ABILITY_MST"], jp["F_ABILITY_MST"], reached_ability_ids, jp_ability_cols)
    ability_map = make_token_replacer(ability_old_to_new)
    # rewrite ability references inside the ported ability rows themselves
    jp_ability_keys = {row_key("F_ABILITY_MST", r) for r in jp["F_ABILITY_MST"]}
    merged_ability = [
        (dict(r) if row_key("F_ABILITY_MST", r) in jp_ability_keys
         else {k: (ability_map(v) if isinstance(v, str) and k != "0HUPxDf1" else v)
               for k, v in r.items()})
        for r in merged_ability
    ]
    log(f"      abilities reached={len(reached_ability_ids)} ported={ability_ported} "
        f"remapped={ability_remapped} reused={ability_reused}")

    # ---- merge non-ability tables ------------------------------------------
    log("[5/9] merging dependency tables")
    merged = {}
    merge_stats = {}
    for table in PORT_TABLES:
        if table in ("F_ABILITY_MST", "F_ABILITY_EXPLAIN_MST", "F_ICON_MST", "F_ITEM_MST", "F_ITEM_EXPLAIN_MST"):
            continue
        table_ability_map = ability_map if table in ABILITY_REF_TABLES else None
        rows, added, skipped = merge_table(
            table, gl, reached, jp[table], table_ability_map, jp_vc_ids=vc_jp
        )
        merged[table] = rows
        merge_stats[table] = {"added": added, "skipped": skipped, "rows": len(rows)}

    # ability explain table follows the ability remap; synthesize rows for any
    # ported GL ability absent from GL raw F_ABILITY_EXPLAIN_MST (e.g. 911768,
    # 911835) so localize_gl_tables populates them via F_TEXT_ABILITY_EXPLAIN_SHORT.
    explain_jp_cols = list(jp["F_ABILITY_EXPLAIN_MST"][0].keys()) if jp["F_ABILITY_EXPLAIN_MST"] else ["Ga5V42LZ", "T7aEx3Mj"]
    explain_by_id = {str(r.get("Ga5V42LZ")): r for r in gl["F_ABILITY_EXPLAIN_MST"]}
    ability_explain_new = []
    synth_ability_explains = 0
    jp_explain_ids = {str(r.get("Ga5V42LZ")) for r in jp["F_ABILITY_EXPLAIN_MST"]}
    ported_ability_final_ids = {
        str(r.get("Ga5V42LZ")) for r in merged_ability
        if row_key("F_ABILITY_MST", r) not in jp_ability_keys
    }
    for aid in sorted(reached_ability_ids, key=lambda x: (len(x), x)):
        new_id = ability_old_to_new.get(aid, aid)
        if new_id not in ported_ability_final_ids:
            continue
        if new_id in jp_explain_ids and aid == new_id:
            continue
        src = explain_by_id.get(aid)
        if src is None:
            src = {"Ga5V42LZ": aid, "T7aEx3Mj": ""}
            synth_ability_explains += 1
        row = {}
        for col in explain_jp_cols:
            val = remap_prefix_value(src.get(col, ""))
            if isinstance(val, str):
                val = ability_map(val)
            row[col] = val
        row["Ga5V42LZ"] = new_id
        ability_explain_new.append(row)
    merged["F_ABILITY_MST"] = merged_ability
    merge_stats["F_ABILITY_MST"] = {"added": ability_ported, "remapped": ability_remapped,
                                    "rows": len(merged_ability)}
    merged["F_ABILITY_EXPLAIN_MST"] = jp["F_ABILITY_EXPLAIN_MST"] + ability_explain_new
    merge_stats["F_ABILITY_EXPLAIN_MST"] = {"added": len(ability_explain_new),
                                            "synthesized": synth_ability_explains,
                                            "rows": len(merged["F_ABILITY_EXPLAIN_MST"])}

    # ---- schema alignment: F_UNIT_SUB_CATEGORY_MST / F_GAME_TITLE -------------
    log("[6/9] schema alignment (sub-category + game-title)")
    sub_jp_cols = list(jp["F_UNIT_SUB_CATEGORY_MST"][0].keys())
    sub_default = "0"
    if jp["F_UNIT_SUB_CATEGORY_MST"]:
        vals = [r.get("zF6QIY2r", "0") for r in jp["F_UNIT_SUB_CATEGORY_MST"]]
        sub_default = max(set(vals), key=vals.count) if vals else "0"
    sub_rows = list(jp["F_UNIT_SUB_CATEGORY_MST"])
    sub_existing = {str(r.get("SVT5aU9n")) for r in sub_rows}
    sub_added = 0
    for cid in [f"900000{i:02d}" for i in range(1, 11)]:
        if cid in sub_existing:
            continue
        src = next((r for r in gl["F_UNIT_SUB_CATEGORY_MST"] if str(r.get("SVT5aU9n")) == cid), None)
        if not src:
            continue
        row = {col: src.get(col, sub_default) for col in sub_jp_cols}
        row["zF6QIY2r"] = sub_default
        sub_rows.append(row)
        sub_added += 1
    merged["F_UNIT_SUB_CATEGORY_MST"] = sub_rows
    merge_stats["F_UNIT_SUB_CATEGORY_MST"] = {"added": sub_added, "rows": len(sub_rows)}

    # game titles: remap/merge + add referenced new titles
    title_jp_cols = list(jp["F_GAME_TITLE_MST"][0].keys()) if jp["F_GAME_TITLE_MST"] else ["taQ69cIx", "G4L0YIB2", "z2q6CaZt", "0HUPxDf1"]
    title_rows = list(jp["F_GAME_TITLE_MST"])
    title_have = {str(r.get("taQ69cIx")) for r in title_rows}
    title_added = 0
    gl_title_by_id = {str(r.get("taQ69cIx")): r for r in gl["F_GAME_TITLE_MST"]}
    referenced_titles = set()
    for row in merged["F_UNIT_MST"]:
        t = str(row.get("taQ69cIx"))
        if t:
            referenced_titles.add(t)
    for tid in sorted(referenced_titles):
        if tid in title_have:
            continue
        src = gl_title_by_id.get(tid)
        if not src:
            continue
        row = {col: src.get(col, "") for col in title_jp_cols}
        title_rows.append(row)
        title_have.add(tid)
        title_added += 1
    merged["F_GAME_TITLE_MST"] = title_rows
    merge_stats["F_GAME_TITLE_MST"] = {"added": title_added, "rows": len(title_rows)}

    # F_JOB_MST: synthesize rows for GL jobs missing even from GL F_JOB_MST (9079, 9080)
    job_jp_cols = list(jp["F_JOB_MST"][0].keys()) if jp["F_JOB_MST"] else ["IWv3u1xX", "G4L0YIB2"]
    job_rows = list(merged["F_JOB_MST"])
    job_have = {str(r.get("IWv3u1xX")) for r in job_rows}
    jp_unit_keys_pre = {row_key("F_UNIT_MST", r) for r in jp["F_UNIT_MST"]}
    ported_job_refs = {
        str(r.get("IWv3u1xX", "")).strip()
        for r in merged["F_UNIT_MST"]
        if row_key("F_UNIT_MST", r) not in jp_unit_keys_pre
        and str(r.get("IWv3u1xX", "")).strip()
        and str(r.get("IWv3u1xX", "")).strip() != "0"
    }
    synth_jobs = 0
    for jid in sorted(ported_job_refs - job_have):
        row = {col: "" for col in job_jp_cols}
        row["IWv3u1xX"] = jid
        row["G4L0YIB2"] = MISSING_GL_JOBS_EN_FALLBACK.get(jid, f"Job {jid}")
        job_rows.append(row)
        job_have.add(jid)
        synth_jobs += 1
    merged["F_JOB_MST"] = job_rows
    merge_stats["F_JOB_MST"]["added"] = merge_stats["F_JOB_MST"].get("added", 0) + synth_jobs
    merge_stats["F_JOB_MST"]["synthesized"] = synth_jobs
    merge_stats["F_JOB_MST"]["rows"] = len(job_rows)
    assert ported_job_refs <= job_have, f"unresolved F_JOB_MST refs: {sorted(ported_job_refs - job_have)}"

    # F_ITEM_MST & F_ITEM_EXPLAIN_MST: port GL-only items referenced by actual ported
    # (non-JP) rows in sacrifice/EX-class-up/class-up/sublimation/unit tables.
    item_jp_cols = list(jp["F_ITEM_MST"][0].keys())
    item_ex_jp_cols = list(jp["F_ITEM_EXPLAIN_MST"][0].keys())
    item_rows = list(jp["F_ITEM_MST"])
    item_ex_rows = list(jp["F_ITEM_EXPLAIN_MST"])
    item_have = {str(r.get("tL6G9egd")) for r in item_rows}
    item_ex_have = {str(r.get("tL6G9egd")) for r in item_ex_rows}
    gl_item_by_id = {str(r.get("tL6G9egd")): r for r in gl["F_ITEM_MST"]}
    gl_item_ex_by_id = {str(r.get("tL6G9egd")): r for r in gl["F_ITEM_EXPLAIN_MST"]}
    needed_item_ids = set()
    for tbl, cols in (
        ("F_SACRIFICE_MST", ("tL6G9egd", "1swM3H4T", "q1PJQ3eE")),
        ("F_NV_EX_CLASS_UP_MST", ("KCk8u0am", "dX6cor8j")),
        ("F_UNIT_CLASS_UP_MST", ("KCk8u0am", "dX6cor8j")),
        ("F_SUBLIMATION_RECIPE_MST", ("HS7V6Ww1",)),
        ("F_UNIT_MST", ("Ew8e6BAc", "9mu4boy7", "C74EmZ1I")),
    ):
        jp_tbl_k = {row_key(tbl, r) for r in jp[tbl]}
        for r in merged[tbl]:
            if row_key(tbl, r) in jp_tbl_k:
                continue
            for col in cols:
                val = str(r.get(col, "")).strip()
                if not val or val == "0":
                    continue
                if ":" in val:
                    for part in val.split(","):
                        segs = part.split(":")
                        if len(segs) >= 2 and segs[0] == "20" and segs[1]:
                            needed_item_ids.add(segs[1])
                else:
                    needed_item_ids.add(val)
    item_added = 0
    item_ex_added = 0
    unresolved_items = []
    for iid in sorted(needed_item_ids):
        if iid in item_have:
            continue
        src = gl_item_by_id.get(iid)
        if not src:
            unresolved_items.append(iid)
            continue
        item_rows.append({col: remap_prefix_value(src.get(col, "")) for col in item_jp_cols})
        item_have.add(iid)
        item_added += 1
        if iid not in item_ex_have:
            ex_src = gl_item_ex_by_id.get(iid) or {"tL6G9egd": iid, "T7aEx3Mj": "", "VC9F3eJn": ""}
            item_ex_rows.append({col: remap_prefix_value(ex_src.get(col, "")) for col in item_ex_jp_cols})
            item_ex_have.add(iid)
            item_ex_added += 1
    assert not unresolved_items, f"unresolved F_ITEM_MST refs: {unresolved_items[:10]}"
    merged["F_ITEM_MST"] = item_rows
    merged["F_ITEM_EXPLAIN_MST"] = item_ex_rows
    merge_stats["F_ITEM_MST"] = {"added": item_added, "rows": len(item_rows)}
    merge_stats["F_ITEM_EXPLAIN_MST"] = {"added": item_ex_added, "rows": len(item_ex_rows)}

    # F_ICON_MST: port every GL icon row referenced by 0HUPxDf1 across all ported tables
    icon_jp_cols = list(jp["F_ICON_MST"][0].keys()) if jp["F_ICON_MST"] else ["0HUPxDf1", "G4L0YIB2", "qtkvrS60"]
    icon_rows = list(jp["F_ICON_MST"])
    icon_have = {str(r.get("0HUPxDf1")) for r in icon_rows}
    gl_icon_by_id = {str(r.get("0HUPxDf1")): r for r in gl["F_ICON_MST"]}
    item_icon_ids = set()
    series_icon_ids = set()
    for tbl, rows in merged.items():
        if tbl == "F_ICON_MST" or not rows or "0HUPxDf1" not in rows[0]:
            continue
        jp_tbl_keys = {row_key(tbl, r) for r in jp[tbl]}
        target_bucket = series_icon_ids if tbl == "F_GAME_TITLE_MST" else item_icon_ids
        for r in rows:
            if row_key(tbl, r) in jp_tbl_keys:
                continue
            iid = str(r.get("0HUPxDf1", "")).strip()
            if iid and iid != "0":
                target_bucket.add(iid)
    needed_icon_ids = item_icon_ids | series_icon_ids
    icon_added = 0
    unresolved_icons = []
    for iid in sorted(needed_icon_ids, key=lambda x: (len(x), x)):
        if iid in icon_have:
            continue
        src = gl_icon_by_id.get(iid)
        if not src:
            unresolved_icons.append(iid)
            continue
        row = {col: src.get(col, "") for col in icon_jp_cols}
        if "G4L0YIB2" in row:
            row["G4L0YIB2"] = safe_master_text(row["G4L0YIB2"])
        icon_rows.append(row)
        icon_have.add(iid)
        icon_added += 1
    assert not unresolved_icons, f"unresolved F_ICON_MST refs: {unresolved_icons[:10]}"
    merged["F_ICON_MST"] = icon_rows
    merge_stats["F_ICON_MST"] = {"added": icon_added, "rows": len(icon_rows)}
    log(f"      F_JOB_MST: +{merge_stats['F_JOB_MST']['added']} (synth {synth_jobs}), "
        f"F_EQUIP_ITEM_EXPLAIN_MST: +{merge_stats['F_EQUIP_ITEM_EXPLAIN_MST']['added']}, "
        f"F_MAGIC_EXPLAIN_MST: +{merge_stats['F_MAGIC_EXPLAIN_MST']['added']}, "
        f"F_ICON_MST: +{icon_added} (refs={len(needed_icon_ids)})")

    # ---- GL official English normalization (F_TEXT) + KO translation overlay
    log("[6b/9] normalizing GL text (F_TEXT) + applying KO overlay")
    ftext = load_ftext_bundle(text_dir)
    ko_overlay = load_ko_overlay(args.ko_dir) if ko_enabled else load_ko_overlay(None)
    en_unit_names, loc_stats = localize_gl_tables(
        merged, jp, ability_old_to_new, ftext, ko_overlay, ko_enabled=ko_enabled
    )
    log(f"      loaded KO files: {loc_stats['loaded_files'] or '(none)'}")
    log(f"      ko_fields={loc_stats['ko_fields_applied']}, en_normalized={loc_stats['en_fields_normalized']}, "
        f"placeholders_cleared={loc_stats['placeholders_cleared']}, param_msgs={loc_stats['param_msgs_resolved']}")

    # ---- F_RESOURCE_MST: register new CPKs ---------------------------------
    log("[7/9] packing CPK assets and registering resources")
    unit_files = scan_unit_assets(selected_prefixes)
    unit_files.sort(key=lambda m: _cri_toc_key(m["dir"], remap_prefix_value(m["name"])))
    log(f"      unit members: {len(unit_files)} ({sum(len(m['body']) for m in unit_files)/1e6:.1f} MB)")

    def remap_filename(name):
        return remap_prefix_value(name)

    # Resolve duplicate target names.  The 32 collisions are all the 4010142
    # (Abigail GL) files shipped twice: an older `Ver2_*` bundle and a newer
    # `Ver51_*_sg_*` bundle.  Keep the newer/larger body so the CPK is unique
    # and carries the current art (never the stale stub).
    unit_source_files = len(unit_files)
    unit_by_name = {}
    unit_order = []
    for m in unit_files:
        name = remap_filename(m["name"])
        entry = (m["dir"], m["body"], m["extract_size"])
        if name not in unit_by_name:
            unit_by_name[name] = entry
            unit_order.append(name)
        elif len(m["body"]) > len(unit_by_name[name][1]):
            unit_by_name[name] = entry
    unit_pack = [(unit_by_name[name][0], name, unit_by_name[name][1],
                  unit_by_name[name][2]) for name in unit_order]
    if unit_source_files != len(unit_pack):
        log(f"      de-duplicated {unit_source_files - len(unit_pack)} conflicting "
            f"source entries ({unit_source_files} -> {len(unit_pack)} unique)")
    unit_cpk_bytes = build_cpk(unit_pack)
    (out / "flat" / "unit32.cpk").write_bytes(unit_cpk_bytes)
    unit_pack_names = {t[1] for t in unit_pack}
    jp_unit_keys_chk = {row_key("F_UNIT_MST", r) for r in jp["F_UNIT_MST"]}
    missing_unit_icons = [
        str(r.get("3HriTp6B")) for r in merged["F_UNIT_MST"]
        if row_key("F_UNIT_MST", r) not in jp_unit_keys_chk
        and (f"unit_icon_{r.get('3HriTp6B')}.png" not in unit_pack_names
             or f"unit_ills_{r.get('3HriTp6B')}.png" not in unit_pack_names)
    ]
    assert not missing_unit_icons, f"missing unit icon/ills in unit32.cpk: {missing_unit_icons[:5]}"

    # Vision cards: scan ALL ported F_VISION_CARD_MST rows' pre-remap art IDs and
    # rename collision prefixes (4010085/86/87 -> 4010201/02/03) so filenames
    # match the remapped efb6J8AZ values in F_VISION_CARD_MST.
    jp_vc_keys = {row_key("F_VISION_CARD_MST", r) for r in jp["F_VISION_CARD_MST"]}
    ported_vc_rows = [r for r in merged["F_VISION_CARD_MST"]
                      if row_key("F_VISION_CARD_MST", r) not in jp_vc_keys]
    vc_art_orig_ids = {
        unmap_prefix_value(str(r.get("efb6J8AZ", "")).strip())
        for r in ported_vc_rows
        if str(r.get("efb6J8AZ", "")).strip()
    }
    vc_files = scan_visioncard_assets(vc_art_orig_ids)
    vc_files.sort(key=lambda m: _cri_toc_key(m["dir"], remap_filename(m["name"])))
    vc_by_name = {}
    vc_order = []
    for m in vc_files:
        name = remap_filename(m["name"])
        entry = (m["dir"], m["body"], m["extract_size"])
        if name not in vc_by_name:
            vc_by_name[name] = entry
            vc_order.append(name)
        elif len(m["body"]) > len(vc_by_name[name][1]):
            vc_by_name[name] = entry
    vc_pack = [(vc_by_name[name][0], name, vc_by_name[name][1],
                vc_by_name[name][2]) for name in vc_order]
    vc_pack_names = {t[1] for t in vc_pack}
    vc_required_tpls = (
        "vc_cgg_{aid}.csv", "vc_cgs_{aid}.csv",
        "vc_vignette_anime_{aid}.png", "vc_vignette_icon_s_{aid}.png",
        "vc_vignette_item_icon_{aid}.png",
    )
    missing_vc_assets = [
        (str(r.get("5giCMUd2")), tpl.format(aid=str(r.get("efb6J8AZ"))))
        for r in ported_vc_rows
        for tpl in vc_required_tpls
        if tpl.format(aid=str(r.get("efb6J8AZ"))) not in vc_pack_names
    ]
    assert not missing_vc_assets, f"missing VC assets in visioncard_gl.cpk: {missing_vc_assets[:5]}"
    vc_cpk_bytes = build_cpk(vc_pack)
    (out / "flat" / "visioncard_gl.cpk").write_bytes(vc_cpk_bytes)
    log(f"      vision card members: {len(vc_pack)} "
        f"({sum(len(t[2]) for t in vc_pack)/1e6:.1f} MB)")

    # GL icon CPKs (item_gl.cpk for ability/equip/materia/magic, series_gl.cpk for game title logos)
    icon_fn_by_id = {str(r.get("0HUPxDf1")): str(r.get("qtkvrS60", ""))
                     for r in merged["F_ICON_MST"]}
    jp_icon_files = jp_existing_icon_files()
    wanted_item_pngs = {
        icon_fn_by_id[iid] for iid in item_icon_ids
        if icon_fn_by_id.get(iid) and icon_fn_by_id[iid] not in jp_icon_files
    }
    wanted_series_pngs = {
        icon_fn_by_id[iid] for iid in series_icon_ids
        if icon_fn_by_id.get(iid) and icon_fn_by_id[iid] not in jp_icon_files
    }
    item_icon_files, series_icon_files = scan_gl_icon_assets(wanted_item_pngs, wanted_series_pngs)
    item_pack = [(m["dir"], m["name"], m["body"], m["extract_size"]) for m in item_icon_files]
    series_pack = [(m["dir"], m["name"], m["body"], m["extract_size"]) for m in series_icon_files]
    if item_pack:
        (out / "flat" / "item_gl.cpk").write_bytes(build_cpk(item_pack))
        log(f"      item icon members: {len(item_pack)} "
            f"({sum(len(t[2]) for t in item_pack)/1e6:.2f} MB)")
    if series_pack:
        (out / "flat" / "series_gl.cpk").write_bytes(build_cpk(series_pack))
        log(f"      series icon members: {len(series_pack)} "
            f"({sum(len(t[2]) for t in series_pack)/1e3:.1f} KB)")

    lb_movies = scan_lb_movies(selected_prefixes)
    for m in lb_movies:
        (out / "flat" / m["name"]).write_bytes(m["body"])
    log(f"      CG LB movie cpks: {len(lb_movies)}")

    # GL 9.0.0 Morale Bar UI assets (ui_ko/morale/ + flat/ui_ko/morale/)
    morale_ui_assets = extract_morale_ui_assets()
    morale_ui_dir = out / "ui_ko" / "morale"
    morale_flat_dir = out / "flat" / "ui_ko" / "morale"
    morale_ui_dir.mkdir(parents=True, exist_ok=True)
    morale_flat_dir.mkdir(parents=True, exist_ok=True)
    for fname, body in sorted(morale_ui_assets.items()):
        (morale_ui_dir / fname).write_bytes(body)
        (morale_flat_dir / fname).write_bytes(body)
    log(f"      morale UI assets: {len(morale_ui_assets)} files "
        f"({sum(len(b) for b in morale_ui_assets.values()) / 1024:.1f} KB)")

    # register resources
    res_rows = list(merged.get("F_RESOURCE_MST", jp["F_RESOURCE_MST"]))
    res_have = {str(r.get("pJ56sAEo")) for r in res_rows}
    unit_ids_res = [int(r["9ZCEWn0z"]) for r in res_rows if str(r.get("9ZCEWn0z", "")).isdigit()]
    next_101 = max([i for i in unit_ids_res if 101000 <= i < 101500] or [101031]) + 1
    next_105 = max([i for i in unit_ids_res if 105000 <= i < 106000] or [105002]) + 1
    next_124 = max([i for i in unit_ids_res if 124000 <= i < 125000] or [124001]) + 1
    next_128 = max([i for i in unit_ids_res if 128000 <= i < 129000] or [128003]) + 1
    res_added = 0

    def add_resource(filename, prefix_id, category="unit", wp=""):
        nonlocal next_101, next_105, next_124, next_128, res_added
        if filename in res_have:
            return
        if category == "visioncard":
            rid = str(next_128)
            next_128 += 1
        elif category == "item":
            rid = str(next_105)
            next_105 += 1
        elif category == "series":
            rid = str(next_124)
            next_124 += 1
        else:
            rid = str(next_101)
            next_101 += 1
        res_rows.append({
            "9ZCEWn0z": rid, "dX0SkK3j": "100", "81fTkEDP": "", "3LHdc6Qa": category,
            "drE35YcF": category, "pJ56sAEo": filename, "WPToDg03": wp,
            "2RcsIh0V": "0", "vW8aJK2t": "0", "6uvHX2JG": "",
        })
        res_have.add(filename)
        res_added += 1

    add_resource("unit32.cpk", 101032, "unit")
    add_resource("visioncard_gl.cpk", 128004, "visioncard")
    if item_pack:
        add_resource("item_gl.cpk", 105003, "item")
    if series_pack:
        add_resource("series_gl.cpk", 124002, "series")
    for m in lb_movies:
        add_resource(m["name"], 101524, "unit")

    # BGM rows reached through the closure (e.g. 9000543 bgm_pe1_Kyrie.acb) must
    # ship their .acb or they become dangling resources.  Pull the GL release
    # copy; if a file is absent, drop the row and clear its VC explain ref.
    jp_res_ids = {str(r.get("9ZCEWn0z")) for r in jp["F_RESOURCE_MST"]}
    new_bgm_names = sorted({
        str(r.get("pJ56sAEo")) for r in res_rows
        if str(r.get("9ZCEWn0z")) not in jp_res_ids
        and str(r.get("3LHdc6Qa")) == "sound/bgm"
        and r.get("pJ56sAEo")
    })
    bgm_assets = scan_bgm_assets(new_bgm_names)
    found_bgm = {a["name"] for a in bgm_assets}
    missing_bgm = [n for n in new_bgm_names if n not in found_bgm]
    if missing_bgm:
        missing_ids = {str(r.get("9ZCEWn0z")) for r in res_rows
                       if str(r.get("pJ56sAEo")) in missing_bgm}
        res_rows[:] = [r for r in res_rows
                       if str(r.get("9ZCEWn0z")) not in missing_ids]
        for row in merged.get("F_VISION_CARD_EXPLAIN_MST", []):
            if str(row.get("Y4PER0gB")) in missing_ids:
                row["Y4PER0gB"] = ""
        log(f"      WARN missing BGM {missing_bgm}; dropped rows {sorted(missing_ids)}")
    for m in bgm_assets:
        (out / "flat" / m["name"]).write_bytes(m["body"])
    log(f"      BGM assets: {[m['name'] for m in bgm_assets]}")

    merged["F_RESOURCE_MST"] = res_rows
    res_stat = merge_stats.setdefault("F_RESOURCE_MST", {"added": 0})
    res_stat["added"] = res_stat.get("added", 0) + res_added
    res_stat["rows"] = len(res_rows)

    # ---- assertions: no residue -------------------------------------------
    log("[8/9] verifies (prefix / ability / text residue, JP preservation)")
    ported_tables = set(PORT_TABLES)
    old_prefix_residue = []
    old_ability_residue = []
    placeholder_residue = []
    mst_key_residue = []
    unsafe_char_residue = []
    ability_old_ids = set(ability_old_to_new)
    for table in ported_tables:
        jp_keys = {row_key(table, r) for r in jp[table]}
        check_ability = table in ABILITY_REF_TABLES
        for row in merged.get(table, []):
            if row_key(table, row) in jp_keys:
                continue  # untouched JP-origin row
            for col, value in row.items():
                if not isinstance(value, str) or not value:
                    continue
                toks = NUM_RE.findall(value)
                if table in ("F_NV_EX_CLASS_UP_MST", "F_MEDAL_EXCHANGE_MST") and col in _REWARD_COLS:
                    for part in value.split(","):
                        segs = part.split(":")
                        if len(segs) >= 2 and segs[0].strip() == "27" and segs[1].strip() in vc_jp:
                            continue  # JP official VC id (e.g. 27:401008701) must stay unremapped
                        ptoks = NUM_RE.findall(part)
                        if any(
                            (len(t) in (7, 8, 9) and t[:7] in PREFIX_REMAP)
                            or (len(t) == 10 and t[0] == "1" and t[1:8] in PREFIX_REMAP)
                            for t in ptoks
                        ):
                            old_prefix_residue.append((table, col, part))
                elif any(
                    (len(t) in (7, 8, 9) and t[:7] in PREFIX_REMAP)
                    or (len(t) == 10 and t[0] == "1" and t[1:8] in PREFIX_REMAP)
                    for t in toks
                ):
                    old_prefix_residue.append((table, col, value))
                if check_ability and ability_old_ids.intersection(toks):
                    old_ability_residue.append((table, col, value))
                if value.strip().lower() == "something":
                    placeholder_residue.append((table, col, value))
                if "MST_VISION_CARD_ABILITY_ACT_COND_" in value or "MST_ABILITY_PARAM_MSG_" in value:
                    mst_key_residue.append((table, col, value))
                if '"' in value or "\\" in value or "\n" in value or "\r" in value:
                    unsafe_char_residue.append((table, col, value[:60]))
    assert not old_prefix_residue, f"old prefix residue: {old_prefix_residue[:5]}"
    assert not old_ability_residue, f"old ability residue: {old_ability_residue[:5]}"
    assert not placeholder_residue, f"'something' placeholder residue: {placeholder_residue[:5]}"
    assert not mst_key_residue, f"MST_* key residue: {mst_key_residue[:5]}"
    assert not unsafe_char_residue, f"unsafe JSON char residue: {unsafe_char_residue[:5]}"
    log(f"      prefix residue=0, ability residue=0, placeholder=0, MST_key=0, "
        f"unsafe_chars=0, ability remaps={len(ability_old_to_new)}")

    # verify GL-only VCs: exact count, no ghost 401020301, [GL] suffix consistent across MST & EXPLAIN
    vc_ids_merged = {str(r.get("5giCMUd2")) for r in merged["F_VISION_CARD_MST"]}
    assert "401020301" not in vc_ids_merged, "ghost remapped JP VC 401020301 leaked into F_VISION_CARD_MST"
    assert len(ported_vc_rows) == len(gl_only_vcs), (
        f"ported VC rows {len(ported_vc_rows)} != gl_only_vcs {len(gl_only_vcs)}"
    )
    bad_vc_suffix = [
        (r.get("5giCMUd2"), r.get("G4L0YIB2"), r.get("cnLF6Cz1"))
        for r in ported_vc_rows
        if not str(r.get("G4L0YIB2", "")).endswith(" [GL]")
        or str(r.get("cnLF6Cz1", "")) != str(r.get("G4L0YIB2", ""))
        or str(r.get("G4L0YIB2", "")).endswith("[GL] [GL]")
        or "(GL) [GL]" in str(r.get("G4L0YIB2", ""))
    ]
    assert not bad_vc_suffix, f"bad GL VC [GL] suffix in F_VISION_CARD_MST: {bad_vc_suffix[:5]}"
    vce_by_id_chk = {str(r.get("5giCMUd2")): r for r in merged["F_VISION_CARD_EXPLAIN_MST"]}
    bad_vce_names = [
        (r.get("5giCMUd2"), r.get("G4L0YIB2"),
         vce_by_id_chk.get(str(r.get("5giCMUd2")), {}).get("BGWpF0i2"),
         vce_by_id_chk.get(str(r.get("5giCMUd2")), {}).get("ShTbN3q9"))
        for r in ported_vc_rows
        if vce_by_id_chk.get(str(r.get("5giCMUd2")), {}).get("BGWpF0i2") != r.get("G4L0YIB2")
        or vce_by_id_chk.get(str(r.get("5giCMUd2")), {}).get("ShTbN3q9") != r.get("G4L0YIB2")
    ]
    assert not bad_vce_names, f"GL VC name mismatch in F_VISION_CARD_EXPLAIN_MST: {bad_vce_names[:5]}"

    # every selected unit id present as a ported GL row with clean (GL) suffix
    jp_unit_keys = {row_key("F_UNIT_MST", r) for r in jp["F_UNIT_MST"]}
    ported_unit_rows = [r for r in merged["F_UNIT_MST"]
                        if row_key("F_UNIT_MST", r) not in jp_unit_keys]
    gl_names = [r.get("G4L0YIB2", "") for r in ported_unit_rows]
    assert len(ported_unit_rows) == len(selected_unit_ids), (
        f"ported unit rows {len(ported_unit_rows)} != selected {len(selected_unit_ids)}")
    assert all(n.endswith(" (GL)") for n in gl_names), "missing (GL) suffix"
    bad_unit_names = [
        n for n in gl_names
        if "NVX " in n or INTERNAL_SUFFIX_RE.search(re.sub(r"\s*\(GL\)$", "", n))
    ]
    assert not bad_unit_names, f"internal unit suffix residue: {bad_unit_names[:5]}"

    # verify 0 dangling refs for the 3 newly added tables
    merged_job_ids = {str(r.get("IWv3u1xX")) for r in merged["F_JOB_MST"]}
    dangling_jobs = {
        str(r.get("IWv3u1xX", "")).strip() for r in ported_unit_rows
        if str(r.get("IWv3u1xX", "")).strip() not in ("", "0")
    } - merged_job_ids
    assert not dangling_jobs, f"dangling F_JOB_MST refs: {sorted(dangling_jobs)}"
    jp_eq_ids_v = {str(r.get("J1YX9kmM")) for r in jp["F_EQUIP_ITEM_MST"]}
    ported_eq_ids_v = {str(r.get("J1YX9kmM")) for r in merged["F_EQUIP_ITEM_MST"]} - jp_eq_ids_v
    merged_eq_ex_ids = {str(r.get("J1YX9kmM")) for r in merged["F_EQUIP_ITEM_EXPLAIN_MST"]}
    assert ported_eq_ids_v <= merged_eq_ex_ids, (
        f"missing F_EQUIP_ITEM_EXPLAIN_MST rows: {sorted(ported_eq_ids_v - merged_eq_ex_ids)[:5]}"
    )
    jp_mg_ids_v = {str(r.get("QV1HE7Wq")) for r in jp["F_MAGIC_MST"]}
    ported_mg_ids_v = {str(r.get("QV1HE7Wq")) for r in merged["F_MAGIC_MST"]} - jp_mg_ids_v
    merged_mg_ex_ids = {str(r.get("QV1HE7Wq")) for r in merged["F_MAGIC_EXPLAIN_MST"]}
    assert ported_mg_ids_v <= merged_mg_ex_ids, (
        f"missing F_MAGIC_EXPLAIN_MST rows: {sorted(ported_mg_ids_v - merged_mg_ex_ids)[:5]}"
    )
    jp_item_ids_v = {str(r.get("tL6G9egd")) for r in jp["F_ITEM_MST"]}
    ported_item_ids_v = {str(r.get("tL6G9egd")) for r in merged["F_ITEM_MST"]} - jp_item_ids_v
    merged_item_ex_ids = {str(r.get("tL6G9egd")) for r in merged["F_ITEM_EXPLAIN_MST"]}
    assert ported_item_ids_v <= merged_item_ex_ids, (
        f"missing F_ITEM_EXPLAIN_MST rows: {sorted(ported_item_ids_v - merged_item_ex_ids)[:5]}"
    )
    merged_ab_ex_ids = {str(r.get("Ga5V42LZ")) for r in merged["F_ABILITY_EXPLAIN_MST"]}
    assert ported_ability_final_ids <= merged_ab_ex_ids, (
        f"missing F_ABILITY_EXPLAIN_MST rows: {sorted(ported_ability_final_ids - merged_ab_ex_ids)[:5]}"
    )
    vc_exp_pats = {str(r.get("0W7g6YXS")) for r in merged["F_VISION_CARD_EXP_PATTERN_MST"]}
    vc_grow_keys = {(str(r.get("aU3o2D4t")), str(r.get("uk6Wh8mw"))) for r in merged["F_VISION_CARD_GROW_MST"]}
    for r in ported_vc_rows:
        assert str(r.get("0W7g6YXS")) in vc_exp_pats, f"missing VC exp pattern {r.get('0W7g6YXS')} for {r.get('5giCMUd2')}"
        assert (str(r.get("aU3o2D4t")), str(r.get("uk6Wh8mw"))) in vc_grow_keys, (
            f"missing VC grow ({r.get('aU3o2D4t')}, {r.get('uk6Wh8mw')}) for {r.get('5giCMUd2')}"
        )

    # ---- write merged ndjson ----------------------------------------------
    static_out = out / "static" / "mst_decoded"
    written_tables = []
    for table in PORT_TABLES:
        rows = merged.get(table)
        if rows is None:
            continue
        dump_ndjson(static_out / (table + ".ndjson"), rows)
        written_tables.append(table)

    # ---- re-encode master .dat files --------------------------------------
    dat_files = jp_dat_files()
    mst_out = out / "mst"
    encoded = []
    encode_report = {}
    for table in written_tables:
        if table not in tokens:
            encode_report[table] = "no token in GL manifest"
            continue
        token, key = tokens[table]
        src = dat_files.get(token)
        if src is None:
            encode_report[table] = "no JP .dat file"
            continue
        _, double = decode_dat(src.read_bytes(), key)
        rows = merged[table]
        data = encode_dat(rows, key, double)
        dst = mst_out / src.name
        dst.write_bytes(data)
        check_rows, _ = decode_dat(dst.read_bytes(), key)
        assert len(check_rows) == len(rows), (table, len(check_rows), len(rows))
        assert check_rows == rows, table
        encoded.append(dst.name)
        encode_report[table] = {"file": dst.name, "rows": len(rows), "bytes": len(data),
                                "sha256": sha256_bytes(data)}
    log(f"      re-encoded {len(encoded)} .dat masters (all round-trip exact)")

    # ---- translation source ------------------------------------------------
    log("[9/9] writing overlays + translation source + pack")
    text_fields = {
        "F_UNIT_MST": ["G4L0YIB2"],
        "F_UNIT_EXPLAIN_MST": ["fYhnz5N9", "J5QKLzW7", "SAh4cnW2", "BGWpF0i2"],
        "F_ABILITY_MST": ["G4L0YIB2"],
        "F_ABILITY_EXPLAIN_MST": ["T7aEx3Mj"],
        "F_LIMITBURST_MST": ["G4L0YIB2"],
        "F_NV_EX_CLASS_UP_MST": ["q4mpoKz2"],
        "F_EQUIP_ITEM_MST": ["G4L0YIB2"],
        "F_MATERIA_MST": ["G4L0YIB2"],
        "F_ITEM_MST": ["G4L0YIB2"],
        "F_ITEM_EXPLAIN_MST": ["T7aEx3Mj", "VC9F3eJn"],
        "F_FIELD_EFFECT_MST": ["T7aEx3Mj", "VC9F3eJn"],
        "F_VISION_CARD_MST": ["G4L0YIB2"],
        "F_VISION_CARD_EXPLAIN_MST": ["T7aEx3Mj", "MkrpdP61"],
        "F_GAME_TITLE_MST": ["G4L0YIB2"],
    }
    items = []
    for table in written_tables:
        cols = text_fields.get(table)
        if not cols:
            continue
        jp_keys = {row_key(table, r) for r in jp[table]}
        for row in merged[table]:
            if row_key(table, row) in jp_keys:
                continue
            rid = row.get(PORT_TABLES[table], "")
            for col in cols:
                text = row.get(col, "")
                if isinstance(text, str) and text.strip():
                    items.append({"table": table, "id": str(rid), "field": col, "text": text})
    unique = sorted({it["text"] for it in items})
    tr = {
        "note": "GL English strings for the v0.2.0 unit port; feed to GalTransl, "
                "then scores into the JP inline master fields.",
        "total_items": len(items),
        "unique_strings": len(unique),
        "items": items,
        "strings": unique,
    }
    (out / "gl_ko_translation_source.json").write_text(
        json.dumps(tr, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- overlays -----------------------------------------------------------
    base_gacha = json.loads((_ENGINE_OVERLAY / "gacha_authored.json").read_text(encoding="utf-8"))
    base_banner_art_path = _ENGINE_OVERLAY / "jp_banner_art.json"
    if not base_banner_art_path.exists():
        base_banner_art_path = ROOT / "build" / "engine_overlay" / "jp_banner_art.json"
    base_banner_art = json.loads(base_banner_art_path.read_text(encoding="utf-8"))
    jp_gacha_art = json.loads((ROOT / "build" / "jp_gacha_art.json").read_text(encoding="utf-8"))
    base_valid = json.loads((_ENGINE_OVERLAY / "jp_valid_ids.json").read_text(encoding="utf-8"))
    nv_src = _IOS_APP / "nv_vision_cards.json"
    if not nv_src.exists():
        nv_src = _ENGINE_OVERLAY / "nv_vision_cards.json"
    base_nv = json.loads(nv_src.read_text(encoding="utf-8")) if nv_src.exists() else {"_meta": {}, "units": {}}

    # unit names map: base JP 3,512 (prefer worktree overlay for latest KO patches) + ported GL 427
    names_src = ROOT / "build" / "engine_overlay" / "jp_unit_names_ko.json"
    if not names_src.exists():
        names_src = _ENGINE_OVERLAY / "jp_unit_names_ko.json"
    base_unit_names = json.loads(names_src.read_text(encoding="utf-8"))
    jp_unit_ids = {str(r.get("3HriTp6B") or "").strip() for r in jp["F_UNIT_MST"]}
    merged_unit_names = {k: v for k, v in base_unit_names.items() if k in jp_unit_ids}
    for row in ported_unit_rows:
        uid = str(row.get("3HriTp6B") or "").strip()
        name = str(row.get("G4L0YIB2") or "").strip()
        if uid and name:
            merged_unit_names[uid] = name
    (out / "overlay" / "jp_unit_names_ko.json").write_text(
        json.dumps(merged_unit_names, ensure_ascii=False, indent=1), encoding="utf-8")

    # per-character classification (ported GL rows only; the JP rows already
    # sit in the authored banners and must not be re-added)
    orig_title_by_uid = {}
    for row in gl["F_UNIT_MST"]:
        uid = remap_prefix_value(str(row.get("3HriTp6B")))
        orig_title_by_uid.setdefault(uid, str(row.get("taQ69cIx")))
    unit_char = {}
    for row in ported_unit_rows:
        uid = str(row.get("3HriTp6B"))
        p = uid[:7]
        title = orig_title_by_uid.get(uid, str(row.get("taQ69cIx")))
        unit_char.setdefault(p, {
            "title": title,
            "name": row.get("G4L0YIB2", ""),
            "en_name": en_unit_names.get(uid, row.get("G4L0YIB2", "")),
            "ids": [],
        })
        unit_char[p]["ids"].append(uid)

    rarity_by_uid = {
        str(r.get("3HriTp6B")): int(r.get("9fW0TePj") or 0)
        for r in ported_unit_rows
    }
    banner_units = defaultdict(set)
    for p, info in unit_char.items():
        banner = classify_banner(p, info["title"], info["en_name"])
        # Base summonable unit id (lowest rarity / lowest id, matching JP gacha_authored.json)
        rep_id = min(info["ids"], key=lambda u: (rarity_by_uid.get(u, 99), u))
        banner_units[banner].add(rep_id)
        banner_units[BANNER_ALL].add(rep_id)
    gacha_out, banner_art_out, gacha_manifest = GR.restructure_gacha_and_art(
        base_gacha=base_gacha,
        base_banner_art=base_banner_art,
        jp_gacha_art=jp_gacha_art,
        merged_units=merged["F_UNIT_MST"],
        ported_unit_rows=ported_unit_rows,
        gl_banner_units=banner_units,
        unit_names_ko=merged_unit_names,
    )
    (out / "overlay" / "gacha_authored.json").write_text(
        json.dumps(gacha_out, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "overlay" / "jp_banner_art.json").write_text(
        json.dumps(banner_art_out, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "gacha_restructure_manifest.json").write_text(
        json.dumps(gacha_manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"      gacha restructure: {gacha_manifest['total_banners']} banners "
        f"({gacha_manifest['by_tab_group']}), rare_families={gacha_manifest['rare_families']}, "
        f"nva_removed={gacha_manifest['nva_removed_category_count']}, "
        f"season_art={gacha_manifest['season_art_entries']}")

    # Collect active ko/season_art/*.png files referenced by jp_banner_art.json (118 files = 59 pairs)
    # so jpkr-gl-units-r1.zip delivers every new/updated banner PNG directly to
    # files/exvius/data/static/client/files/ko/season_art/ via DataPack.destination().
    season_art_prefix = GR.DEVICE_SEASON_ART_REL + "/"
    season_art_files = sorted({
        str(v["path"])[len(season_art_prefix):]
        for v in (banner_art_out.get("art") or {}).values()
        if isinstance(v, dict) and str(v.get("path", "")).startswith(season_art_prefix)
    })
    season_art_dir = ROOT / "build" / "out" / "jp_offline" / "engine" / "static" / "client" / "files" / "ko" / "season_art"
    if not season_art_dir.is_dir():
        season_art_dir = args.main_root / "build" / "out" / "jp_offline" / "engine" / "static" / "client" / "files" / "ko" / "season_art"
    season_art_missing = [fn for fn in season_art_files if not (season_art_dir / fn).is_file()]
    if season_art_missing:
        raise SystemExit(
            f"missing {len(season_art_missing)} season_art PNG(s) in {season_art_dir}: {season_art_missing[:5]}"
        )
    for fn in season_art_files:
        head = (season_art_dir / fn).read_bytes()[:8]
        if head != b"\x89PNG\r\n\x1a\n":
            raise SystemExit(f"invalid PNG header in season_art/{fn}")
    log(f"      season_art PNGs: {len(season_art_files)} verified in {season_art_dir}")

    # Collect v0.2.0 ui_ko/*.png overrides (2 legacy 640x392 detail banners + 10 40x22 role plates +
    # 4 198x88 ticket summon popup gold buttons). Because gacha_button_{single,multi}_{1,2}.png are
    # newly added and absent from rev10 jpkr-data-018.zip's 1,135-line ui_ko/index.txt, generate a
    # strict superset ui_ko/index.txt (baseline 1,135 lines + morale/* 10 lines + new 4 lines = 1,149).
    legacy_dir = out / "legacy_640x392"
    if not legacy_dir.is_dir():
        legacy_dir = _DEFAULT_OUT / "legacy_640x392"
    role_plates_dir = out / "role_plates_40x22" / "ui_ko"
    if not role_plates_dir.is_dir():
        role_plates_dir = _DEFAULT_OUT / "role_plates_40x22" / "ui_ko"
    ticket_btn_dir = out / "ticket_btn_ko"
    if not ticket_btn_dir.is_dir():
        ticket_btn_dir = _DEFAULT_OUT / "ticket_btn_ko"
    ui_ko_specs = [
        (legacy_dir / "gacha_banner_normal.png", "gacha_banner_normal.png", (640, 392)),
        (legacy_dir / "gacha_20170515_banner_rare.png", "gacha_20170515_banner_rare.png", (640, 392)),
        *(
            (role_plates_dir / f"unit_type_{role}.png", f"unit_type_{role}.png", (40, 22))
            for role in (
                "all", "matk", "mdef", "obstruct", "patk",
                "pdef", "recovery", "sale", "support", "synthesis",
            )
        ),
        *(
            (ticket_btn_dir / f"gacha_button_{kind}_{idx}.png", f"gacha_button_{kind}_{idx}.png", (198, 88))
            for kind in ("single", "multi")
            for idx in (1, 2)
        ),
    ]
    ui_ko_override_files: list[tuple[Path, str]] = []
    for src, fname, exp_wh in ui_ko_specs:
        if not src.is_file():
            raise SystemExit(f"missing ui_ko override PNG: {src}")
        hdr = src.read_bytes()[:26]
        if len(hdr) < 26 or hdr[:8] != b"\x89PNG\r\n\x1a\n":
            raise SystemExit(f"invalid PNG header in ui_ko override: {src}")
        wh = struct.unpack(">II", hdr[16:24])
        if wh != exp_wh:
            raise SystemExit(f"unexpected dimensions for ui_ko/{fname}: {wh}, expected {exp_wh}")
        ui_ko_override_files.append((src, fname))

    # Build strict-superset ui_ko/index.txt matching jp_ui_override.c parser (bare/rel names, LF, <=2048).
    base_data018 = ROOT / "build" / "out" / "release" / "rev10" / "jpkr-data-018.zip"
    if not base_data018.is_file():
        base_data018 = args.main_root / "build" / "out" / "release" / "rev10" / "jpkr-data-018.zip"
    if not base_data018.is_file():
        raise SystemExit(f"missing baseline rev10 jpkr-data-018.zip for ui_ko/index.txt merge: {base_data018}")
    with zipfile.ZipFile(base_data018) as bz:
        if "ui_ko/index.txt" not in bz.namelist():
            raise SystemExit(f"ui_ko/index.txt missing in baseline zip: {base_data018}")
        base_uiko_lines = [
            ln.strip()
            for ln in bz.read("ui_ko/index.txt").decode("utf-8").splitlines()
            if ln.strip()
        ]
    if len(base_uiko_lines) < 1135:
        raise SystemExit(f"baseline ui_ko/index.txt too short: {len(base_uiko_lines)} (< 1135)")
    if len(base_uiko_lines) != len(set(base_uiko_lines)):
        raise SystemExit("baseline ui_ko/index.txt contains duplicate entries")
    merged_uiko_index: list[str] = list(base_uiko_lines)
    seen_uiko = set(merged_uiko_index)
    for rel_name in [f"morale/{fname}" for fname in sorted(morale_ui_assets)] + [
        fname for _, fname in ui_ko_override_files
    ]:
        if not rel_name or rel_name.startswith("/") or "\\" in rel_name or len(rel_name) >= 128:
            raise SystemExit(f"invalid ui_ko/index.txt entry: {rel_name!r}")
        if rel_name not in seen_uiko:
            merged_uiko_index.append(rel_name)
            seen_uiko.add(rel_name)
    if len(merged_uiko_index) > 2048:
        raise SystemExit(f"merged ui_ko/index.txt exceeds UK_NAMES_MAX (2048): {len(merged_uiko_index)}")
    assert set(base_uiko_lines) <= seen_uiko, "merged ui_ko/index.txt dropped baseline entries"
    uiko_index_path = out / "ui_ko" / "index.txt"
    uiko_index_path.parent.mkdir(parents=True, exist_ok=True)
    uiko_index_path.write_text("\n".join(merged_uiko_index) + "\n", encoding="utf-8", newline="\n")
    log(
        f"      ui_ko override PNGs: {len(ui_ko_override_files)} verified "
        f"(2 legacy 640x392 + 10 role 40x22 + 4 ticket_btn 198x88); "
        f"merged ui_ko/index.txt: {len(merged_uiko_index)} lines "
        f"(baseline {len(base_uiko_lines)} + {len(merged_uiko_index) - len(base_uiko_lines)} added)"
    )

    # valid ids: use the post-remap ids of every ported unit/item/equip/materia/VC row
    kind10 = sorted({str(r.get("3HriTp6B")) for r in ported_unit_rows})
    kind20 = []
    kind21 = []
    kind22 = []
    for table, kind in (("F_ITEM_MST", kind20), ("F_EQUIP_ITEM_MST", kind21), ("F_MATERIA_MST", kind22)):
        jp_ids = {str(r.get(PORT_TABLES[table])) for r in jp[table]}
        for row in merged[table]:
            rid = str(row.get(PORT_TABLES[table]))
            if rid not in jp_ids:
                kind.append(rid)
    # rebuild conflict list deterministically from the original ids
    new_conflict = []
    for uid in base_valid.get("conflict_units", []):
        v = uid
        for old7, new7 in PREFIX_REMAP.items():
            if v.startswith(old7):
                v = new7 + v[7:]
                break
        new_conflict.append(v)
    remapped_gl_vcs = sorted({remap_prefix_value(v) for v in gl_only_vcs})
    valid_out = update_valid_ids(
        base_valid,
        {"10": kind10, "20": kind20, "21": kind21, "22": kind22, "27": remapped_gl_vcs},
        new_conflict,
    )
    (out / "overlay" / "jp_valid_ids.json").write_text(
        json.dumps(valid_out, ensure_ascii=False, indent=1), encoding="utf-8")

    # nv vision cards: preserve all non-ported JP entries verbatim from base_nv,
    # and map ported GL rarity==7 (NV/NV+/NVA) units canonically from GL
    # F_NV_EX_CLASS_UP_MST.dX6cor8j (non-9000* 27:<vc>, EX+1 priority then EX+3),
    # falling back to base_nv for NVA units such as King Bradley (401009127).
    gl_ex_by_grp = defaultdict(dict)
    for r in gl["F_NV_EX_CLASS_UP_MST"]:
        grp = str(r.get("JPW8Vs40") or "").strip()
        lv = str(r.get("f8vk4JrD") or "").strip()
        if grp and lv:
            gl_ex_by_grp[grp][lv] = str(r.get("dX6cor8j") or "")

    gl_ex_official_vc = {}
    for grp, lv_map in gl_ex_by_grp.items():
        lv1_vcs = extract_ex_non9000_vcs(lv_map.get("1", ""))
        lv3_vcs = extract_ex_non9000_vcs(lv_map.get("3", ""))
        chosen = lv1_vcs[0] if lv1_vcs else (lv3_vcs[0] if lv3_vcs else "")
        if chosen:
            gl_ex_official_vc[grp] = chosen

    vc_merged_rows = {str(r.get("5giCMUd2")): r for r in merged["F_VISION_CARD_MST"]}
    base_nv_units = base_nv.get("units") or {}
    nv_map = {}
    for row in ported_unit_rows:
        if int(row.get("9fW0TePj") or 0) != 7:
            continue
        final_uid = str(row.get("3HriTp6B") or "").strip()
        orig_uid = unmap_prefix_value(final_uid)
        orig_jpw = unmap_prefix_value(str(row.get("JPW8Vs40") or "").strip())
        raw_vc = gl_ex_official_vc.get(orig_uid) or (
            gl_ex_official_vc.get(orig_jpw) if orig_jpw and orig_jpw != "0" else None
        )
        src_label = "v020 GL port (EX official)"
        if not raw_vc:
            base_info = base_nv_units.get(orig_uid)
            if isinstance(base_info, dict) and base_info.get("vision_card"):
                raw_vc = str(base_info["vision_card"]).strip()
                src_label = base_info.get("source") or "v020 GL port (base_nv)"
            else:
                continue
        final_vc = raw_vc if raw_vc in vc_jp else remap_prefix_value(raw_vc)
        assert final_vc in vc_merged_rows, (
            f"canonical NV VC {final_vc} (raw={raw_vc}) for ported unit {final_uid} "
            f"missing from merged F_VISION_CARD_MST"
        )
        vc_row = vc_merged_rows[final_vc]
        nv_map[final_uid] = {
            "vision_card": final_vc,
            "card_name": str(vc_row.get("G4L0YIB2") or ""),
            "unit_name": str(row.get("G4L0YIB2") or ""),
            "source": src_label,
        }
    nv_out = update_nv_cards(base_nv, nv_map)
    (out / "overlay" / "nv_vision_cards.json").write_text(
        json.dumps(nv_out, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- summary ------------------------------------------------------------
    summary = {
        "mode": "pilot" if args.pilot else "full",
        "prefixes": sorted(selected_prefixes),
        "prefix_count": len(selected_prefixes),
        "unit_ids": sorted(selected_unit_ids),
        "unit_id_count": len(selected_unit_ids),
        "prefix_remap": PREFIX_REMAP,
        "ability_remap_count": len(ability_old_to_new),
        "ability_remap": ability_old_to_new,
        "abilities_reached": len(reached_ability_ids),
        "abilities_ported": ability_ported,
        "vision_cards": sorted(gl_only_vcs),
        "vision_card_count": len(gl_only_vcs),
        "unit_cpk_members": len(unit_pack),
        "unit_source_files": unit_source_files,
        "visioncard_cpk_members": len(vc_pack),
        "item_cpk_members": len(item_pack),
        "series_cpk_members": len(series_pack),
        "lb_movies": [m["name"] for m in lb_movies],
        "bgm_assets": [m["name"] for m in bgm_assets],
        "morale_ui_assets": sorted(morale_ui_assets),
        "ui_ko_override_assets": [fname for _, fname in ui_ko_override_files],
        "ui_ko_index_count": len(merged_uiko_index),
        "season_art_assets": season_art_files,
        "jp_base_sources": jp_sources,
        "localization": loc_stats,
        "merge_stats": merge_stats,
        "encode_report": encode_report,
        "dat_files": sorted(encoded),
        "banner_assignment": {b: sorted(v) for b, v in banner_units.items()},
        "translation_items": len(items),
        "translation_unique": len(unique),
        "artifacts": {},
    }

    def note(path):
        summary["artifacts"][str(path.relative_to(out))] = {
            "bytes": path.stat().st_size, "sha256": sha256_file(path)}

    note(out / "flat" / "unit32.cpk")
    note(out / "flat" / "visioncard_gl.cpk")
    if item_pack:
        note(out / "flat" / "item_gl.cpk")
    if series_pack:
        note(out / "flat" / "series_gl.cpk")
    for m in lb_movies:
        note(out / "flat" / m["name"])
    for m in bgm_assets:
        note(out / "flat" / m["name"])
    for fname in sorted(morale_ui_assets):
        note(morale_ui_dir / fname)
    note(uiko_index_path)
    for name in encoded:
        note(out / "mst" / name)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                      encoding="utf-8")

    # ---- incremental pack ---------------------------------------------------
    if not args.no_zip:
        zpath = out / "jpkr-gl-units-r1.zip"
        text_ext = (".json", ".ndjson", ".xml", ".csv", ".txt", ".py", ".fnt")
        seen_zip_targets = {}

        def add_entry(z, src, arcname):
            if not _check_updater_destination(arcname):
                raise SystemExit(f"zip entry rejected by updater destination allowlist: {arcname}")
            target = _updater_target_path(arcname)
            if target in seen_zip_targets:
                raise SystemExit(
                    f"duplicate updater destination target {target}: {seen_zip_targets[target]} vs {arcname}"
                )
            seen_zip_targets[target] = arcname
            info = zipfile.ZipInfo(arcname, date_time=(2000, 1, 1, 0, 0, 0))
            info.compress_type = (zipfile.ZIP_DEFLATED
                                  if arcname.lower().endswith(text_ext)
                                  else zipfile.ZIP_STORED)
            info.external_attr = 0o100644 << 16
            with z.open(info, "w", force_zip64=True) as dst, open(src, "rb") as fh:
                for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
                    dst.write(block)

        with zipfile.ZipFile(zpath, "w", allowZip64=True) as z:
            for name in encoded:
                add_entry(z, out / "mst" / name, "res/mst/" + name)
            add_entry(z, out / "flat" / "unit32.cpk", "res/flat/unit32.cpk")
            add_entry(z, out / "flat" / "visioncard_gl.cpk", "res/flat/visioncard_gl.cpk")
            if item_pack:
                add_entry(z, out / "flat" / "item_gl.cpk", "res/flat/item_gl.cpk")
            if series_pack:
                add_entry(z, out / "flat" / "series_gl.cpk", "res/flat/series_gl.cpk")
            for m in lb_movies:
                add_entry(z, out / "flat" / m["name"], "res/flat/" + m["name"])
            for m in bgm_assets:
                add_entry(z, out / "flat" / m["name"], "res/flat/" + m["name"])
            for fname in sorted(morale_ui_assets):
                add_entry(z, morale_ui_dir / fname, "ui_ko/morale/" + fname)
            for src, fname in ui_ko_override_files:
                add_entry(z, src, "ui_ko/" + fname)
            add_entry(z, uiko_index_path, "ui_ko/index.txt")
            for fname in season_art_files:
                add_entry(z, season_art_dir / fname,
                          "static/client/files/ko/season_art/" + fname)
            for table in written_tables:
                add_entry(z, static_out / (table + ".ndjson"),
                          "static/mst_decoded/" + table + ".ndjson")
            # overlay/*.json and summary.json stay outside the pack: the device
            # DataPack.destination() allowlist does not accept them (they belong
            # to the engine bundle integration).
        # integrity check
        with zipfile.ZipFile(zpath) as z:
            bad = z.testzip()
            if bad is not None:
                raise SystemExit("zip CRC failure: " + bad)
        unit32 = (out / "flat" / "unit32.cpk").read_bytes()
        hdr, members, _ = read_cpk(unit32)
        assert len(members) == len(unit_pack)
        summary["artifacts"]["jpkr-gl-units-r1.zip"] = {
            "bytes": zpath.stat().st_size, "sha256": sha256_file(zpath)}
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
        log(f"      pack: {zpath.name} ({zpath.stat().st_size/1e6:.1f} MB)")

    log("")
    log("DONE")
    log(f"  unit32.cpk          : {len(unit_pack)} members, "
        f"{(out / 'flat' / 'unit32.cpk').stat().st_size/1e6:.1f} MB")
    log(f"  visioncard_gl.cpk   : {len(vc_pack)} members, "
        f"{(out / 'flat' / 'visioncard_gl.cpk').stat().st_size/1e6:.1f} MB")
    if item_pack:
        log(f"  item_gl.cpk         : {len(item_pack)} members, "
            f"{(out / 'flat' / 'item_gl.cpk').stat().st_size/1e6:.2f} MB")
    if series_pack:
        log(f"  series_gl.cpk       : {len(series_pack)} members, "
            f"{(out / 'flat' / 'series_gl.cpk').stat().st_size/1e3:.1f} KB")
    log(f"  LB movies           : {len(lb_movies)}")
    log(f"  BGM assets          : {len(bgm_assets)}")
    log(f"  .dat masters        : {len(encoded)}")
    log(f"  ability remaps      : {len(ability_old_to_new)}")
    log(f"  units with (GL)     : {len(gl_names)}")
    log(f"  output dir          : {out}")


if __name__ == "__main__":
    main()
