from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import archive_root  # noqa: E402

GACHA_PATH = ROOT / 'build/engine_overlay/gacha_authored.json'
KO_NAMES_PATH = ROOT / 'build/engine_overlay/jp_unit_names_ko.json'
V020_MST_DIR = ROOT / 'build/out/v020_gl_port/static/mst_decoded'
JP_MST_DIR = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
USE_V020_MST = V020_MST_DIR.is_dir()


def _mst_path(filename: str) -> Path:
    if USE_V020_MST:
        cand = V020_MST_DIR / filename
        if cand.is_file():
            return cand
    return JP_MST_DIR / filename


MST_DIR = V020_MST_DIR if USE_V020_MST else JP_MST_DIR
JP_UNIT_MST_PATH = JP_MST_DIR / 'F_UNIT_MST.ndjson'
GL_MANIFEST_PATH = ROOT / 'translations/gl-units-ko/manifest.json'
GL_UNIT_CPK_PATH = ROOT / 'build/out/v020_gl_port/flat/unit32.cpk'
GL_ITEM_CPK_PATH = ROOT / 'build/out/v020_gl_port/flat/item_gl.cpk'
GL_RELEASE_ITEM_ZIP = Path(
    os.environ.get('EXVKR_GL_ITEM_ZIP')
    or archive_root('release-2026.11.04.9/exvius-data-003.zip')
)
GL_RELEASE_ITEM_CPK_MEMBER = 'native/common_lang/sd/item/Ver167_item1_common.cpk'
REGIONAL_SPRITE_BASE = 'https://raw.githubusercontent.com/arandooku/ffbe-sprites/main/regional_units'

UNIT_MST_PATH = _mst_path('F_UNIT_MST.ndjson')
EQUIP_MST_PATH = _mst_path('F_EQUIP_ITEM_MST.ndjson')
EQUIP_EXPLAIN_PATH = _mst_path('F_EQUIP_ITEM_EXPLAIN_MST.ndjson')
MATERIA_MST_PATH = _mst_path('F_MATERIA_MST.ndjson')
ABILITY_MST_PATH = _mst_path('F_ABILITY_MST.ndjson')
ABILITY_EXPLAIN_PATH = _mst_path('F_ABILITY_EXPLAIN_MST.ndjson')
MAGIC_MST_PATH = _mst_path('F_MAGIC_MST.ndjson')
MAGIC_EXPLAIN_PATH = _mst_path('F_MAGIC_EXPLAIN_MST.ndjson')
ITEMS_KO_DIR = ROOT / 'translations/items-ko'
SKILLS_KO_DIR = ROOT / 'translations/skills-ko'
SERIES_ACQ_PATH = _mst_path('F_UNIT_SERIES_LV_ACQUIRE_MST.ndjson')
LB_MST_PATH = _mst_path('F_LIMITBURST_MST.ndjson')
LEADER_SKILL_MST_PATH = _mst_path('F_LEADER_SKILL_MST.ndjson')
HIDDEN_SKILL_LINK_PATH = _mst_path('F_UNIT_SERIES_HIDDEN_SKILL_MST.ndjson')
HIDDEN_SKILL_MST_PATH = _mst_path('F_HIDDEN_SKILL_MST.ndjson')
NV_EX_PATH = _mst_path('F_NV_EX_CLASS_UP_MST.ndjson')
NV_SHIFT_MST_PATH = _mst_path('F_NV_SHIFT_MST.ndjson')
UNIT_CLASS_UP_PATH = _mst_path('F_UNIT_CLASS_UP_MST.ndjson')
VC_MST_PATH = _mst_path('F_VISION_CARD_MST.ndjson')
VC_ACQ_PATH = _mst_path('F_VISION_CARD_LV_ACQUIRE_MST.ndjson')
SUBCAT_MST_PATH = _mst_path('F_UNIT_SUB_CATEGORY_MST.ndjson')
ICON_MST_PATH = _mst_path('F_ICON_MST.ndjson')
SEASON_ART_DIR = ROOT / 'build/out/jp_offline/gacha/season_art'
STATIC_SEASON_ART_DIR = ROOT / 'build/out/jp_offline/engine/static/client/files/ko/season_art'
DEFAULT_OUT = ROOT / 'docs/gacha-table.html'
DEFAULT_MOTIONS_DIR = Path(os.environ.get('EXVKR_MOTIONS_DIR') or r'D:\Release\ffbejpn-kor\docs\motions')
LOCAL_MOTION_RE = re.compile(r'^(\d+)_(1idle|standby|2move|3atk|magicatk|limitatk|win)\.webp$')

GL_PREFIX_REMAP = {
    '4010085': '4010201',
    '4010086': '4010202',
    '4010087': '4010203',
    '4010142': '4010204',
    '4010143': '4010205',
    '4010145': '4010206',
    '4010146': '4010207',
}
GL_REMAPPED_PREFIXES = set(GL_PREFIX_REMAP.values())
COLLIDING_JP_SPRITE_UIDS = {'401008507', '401008607', '401008707'}
GIF_REMAP = {
    '401020105': '401008505',
    '401020205': '401008605',
    '401020305': '401008705',
}
LOCAL_ONLY_ABILITY_ICONS = {'ability_5000006.png'}
ABILITY_ICON_FALLBACK = {'ability_6000500.png': 77}


def _season_art_dirs() -> list[Path]:
    dirs = [SEASON_ART_DIR, STATIC_SEASON_ART_DIR]
    try:
        common = subprocess.check_output(
            ['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        common_root = (ROOT / common).resolve().parent
        alt = common_root / 'build/out/jp_offline/gacha/season_art'
        if alt not in dirs:
            dirs.append(alt)
    except Exception:
        pass
    return [d for d in dirs if d.is_dir()]


def _find_season_art(bid: str, dirs: list[Path]) -> Path | None:
    for d in dirs:
        p = d / f'{bid}_detail.png'
        if p.is_file():
            return p
    for d in dirs:
        p = d / f'{bid}_list.png'
        if p.is_file():
            return p
    return None

TRIBE_KO = {
    1: '야수', 2: '조류', 3: '수서', 4: '악마', 5: '인간', 6: '기계',
    7: '드래곤', 8: '정령', 9: '곤충', 10: '암석', 11: '식물', 12: '사령',
}

GENDER_KO = {1: '남성', 2: '여성', 0: '불명'}

SUBCAT_KO = {
    '10000001': '화', '10000002': '빙', '10000003': '뇌', '10000004': '수',
    '10000005': '풍', '10000006': '토', '10000007': '광', '10000008': '암',
    '20000001': '물리공격', '20000002': '마법공격', '20000003': '물리방어',
    '20000004': '마법방어', '20000005': '회복', '20000006': '지원', '20000007': '방해',
    '30010001': 'FFI', '30010002': 'FFII', '30010003': 'FFIII', '30010004': 'FFIV',
    '30010005': 'FFV', '30010006': 'FFVI', '30010007': 'FFVII', '30010008': 'FFVIII',
    '30010009': 'FFIX', '30010010': 'FFX', '30010011': 'FFXI', '30010012': 'FFXII',
    '30010013': 'FFXIII', '30010014': 'FFXIV', '30010015': 'FFXV', '30010016': 'FFXVI',
    '30011001': 'FFBE', '30011002': 'FFT', '30011003': 'FF 영식',
    '30011012': '로토의 문장', '30011013': '다이의 대모험', '30011014': '강철의 연금술사',
    '30011015': '제노기어스', '30011016': '사가 시리즈', '30011017': 'STAR OCEAN',
    '30020001': '이세계의 강자',
    '40000001': 'FFBE 1st', '40000002': 'FFBE 2nd', '40000003': 'FFBE 3rd', '40000004': 'FFBE 4th',
    '40000011': '비전 해방', '40000012': 'Anniv.Story', '40000013': '마장의 계보',
    '40000014': '소환', '40000015': 'EX', '40000016': '마나의 가호',
    '40000017': '십이무구', '40000018': '크리스탈의 가호', '40000019': '반기를 든 자들',
    '40000020': '인연', '40000021': 'FFBE 환영상쟁', '40000022': '헤스의 혈맥',
    '40000023': '모여든 자들', '40000024': '왕가의 깃발', '40000025': '파멸의 환수',
    '40000026': '수호하는 자들', '40000027': '혼돈을 부르는 자들', '40000028': '희귀한 병사들',
    '40000029': 'ROAD TO GLORY', '40000030': '시리즈 보스', '40000031': '세계를 구한 자들',
    '40000032': '전장을 누비는 소녀', '40000033': '검의 길을 걷는 자', '40000034': '초월한 자',
    '40000035': 'FFBE 5th', '40000036': '시작의 동료들',
}

ROLE_KO = {
    1: '물리공격',
    2: '마법공격',
    3: '물리방어',
    4: '마법방어',
    5: '회복',
    6: '지원',
    7: '방해',
    8: '만능',
}

EQUIP_CAT_KO = {
    1: '단검',
    2: '검',
    3: '대검',
    4: '카타나',
    5: '지팡이',
    6: '로드',
    7: '활',
    8: '도끼',
    9: '해머',
    10: '창',
    11: '악기',
    12: '채찍',
    13: '투척',
    14: '총',
    15: '메이스',
    16: '너클',
    30: '경방패',
    31: '중방패',
    40: '모자',
    41: '투구',
    50: '의복',
    51: '경갑옷',
    52: '중갑옷',
    53: '로브',
    60: '액세서리',
}


def _parse_trust_key(raw: str | None) -> str:
    if not raw:
        return ''
    parts = str(raw).strip().split(':')
    if len(parts) >= 2 and parts[0] in ('21', '22') and parts[1] and parts[1] != '0':
        return f'{parts[0]}:{parts[1]}'
    return ''


def _clean_ws(s: str | None) -> str:
    if not s:
        return ''
    text = re.sub(r'<br\s*/?>', ' / ', str(s), flags=re.I)
    return ' '.join(text.split())


def _clean_multiline(s: str | None) -> str:
    if not s:
        return ''
    text = re.sub(r'<br\s*/?>', '\n', str(s), flags=re.I)
    lines = [' '.join(line.split()) for line in text.splitlines()]
    return '\n'.join(line for line in lines if line)


def _stat_max(val: str | None) -> int:
    if not val:
        return 0
    parts = str(val).split(',')
    idx = 1 if len(parts) > 1 else 0
    try:
        return int(float(parts[idx].strip() or 0))
    except ValueError:
        return 0


def _stat_pots(val: str | None) -> list[int]:
    if not val:
        return [0, 0]
    parts = str(val).split(',')
    out = []
    for idx in (2, 3):
        if idx < len(parts):
            try:
                out.append(int(float(parts[idx].strip() or 0)))
            except ValueError:
                out.append(0)
        else:
            out.append(0)
    return out


def _parse_int_list(val: str | None) -> list[int]:
    if not val:
        return []
    out = []
    for x in str(val).split(','):
        x = x.strip()
        if not x:
            continue
        try:
            out.append(int(float(x)))
        except ValueError:
            out.append(0)
    return out


def _pick_text(mst_val: str | None, ko_val: str | None) -> str | None:
    if USE_V020_MST:
        return mst_val or ko_val
    return ko_val or mst_val


def _load_jp_valid_unit_ids(path: Path | None = None) -> set[str]:
    src = path or JP_UNIT_MST_PATH
    if not src.is_file():
        raise RuntimeError(f'gacha-page: error: JP F_UNIT_MST not found: {src}')
    ids: set[str] = set()
    with src.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            uid = str(row.get('3HriTp6B') or '')
            if uid:
                ids.add(uid)
    if not ids:
        raise RuntimeError(f'gacha-page: error: JP F_UNIT_MST has no unit ids: {src}')
    return ids


def _load_orig_unit_names() -> dict[str, str]:
    orig: dict[str, str] = {}
    if JP_UNIT_MST_PATH.is_file():
        with JP_UNIT_MST_PATH.open(encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                uid = str(row.get('3HriTp6B') or '')
                nm = str(row.get('G4L0YIB2') or '')
                if uid and nm:
                    orig[uid] = nm
    if GL_MANIFEST_PATH.is_file():
        mf = json.loads(GL_MANIFEST_PATH.read_text(encoding='utf-8'))
        for loc in mf.get('locations') or []:
            if loc.get('table') == 'F_UNIT_MST' and loc.get('field') == 'G4L0YIB2':
                uid = str(loc.get('final_id') or '')
                en = str(loc.get('source_en') or '').strip()
                if uid and en and uid not in orig:
                    orig[uid] = en
    return orig


def _load_subcats() -> dict[str, str]:
    out = dict(SUBCAT_KO)
    if SUBCAT_MST_PATH.is_file():
        with SUBCAT_MST_PATH.open(encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                cid = str(row.get('SVT5aU9n') or '')
                name = _clean_ws(row.get('G4L0YIB2'))
                if cid and name and cid not in out:
                    out[cid] = name
    return out


def _load_icon_map() -> dict[str, str]:
    if not ICON_MST_PATH.is_file():
        return {}
    out: dict[str, str] = {}
    with ICON_MST_PATH.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            iid = str(row.get('0HUPxDf1') or '')
            fname = str(row.get('qtkvrS60') or '').strip()
            if iid and fname:
                out[iid] = fname
    return out


def _load_unit_meta() -> tuple[dict[str, dict], dict[str, str], dict[str, str]]:
    if not UNIT_MST_PATH.is_file():
        return {}, {}, {}
    orig_names = _load_orig_unit_names()
    meta: dict[str, dict] = {}
    series_best: dict[str, tuple[int, str]] = {}
    bs_map: dict[str, str] = {}
    with UNIT_MST_PATH.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            uid = str(row.get('3HriTp6B') or '')
            if not uid:
                continue
            stat_keys = ('em5hx4FX', 'L0MX7edB', 'o7Ynu1XP', '6tyb58Kc', 'Y9H6TWnv', 'sa8Ewx3H')
            stats = [_stat_max(row.get(k)) for k in stat_keys]
            pots = [_stat_pots(row.get(k)) for k in stat_keys]
            try:
                max_lv = int(row.get('aU3o2D4t') or 0)
            except ValueError:
                max_lv = 0
            try:
                rarity = int(row.get('9fW0TePj') or 0)
            except ValueError:
                rarity = 0
            series = str(row.get('woghJa61') or '')
            roles = []
            for r_raw in str(row.get('27GkYdEu') or '').split(','):
                r_raw = r_raw.strip()
                if r_raw.isdigit() and int(r_raw) in ROLE_KO:
                    roles.append(int(r_raw))
            lb_id = str(row.get('PR2HIc71') or '')
            if lb_id == '0':
                lb_id = ''
            ls_id = str(row.get('Uv6Rj1b0') or '')
            if ls_id == '0':
                ls_id = ''
            if series and lb_id:
                prev = series_best.get(series)
                if prev is None or rarity > prev[0]:
                    series_best[series] = (rarity, lb_id)

            equips = [x for x in _parse_int_list(row.get('yY7U9TsP')) if x in EQUIP_CAT_KO]
            elem_res = _parse_int_list(row.get('hn42BL3Q'))
            if not any(elem_res):
                elem_res = []
            ailm_res = _parse_int_list(row.get('D9Nb7jgd'))
            if not any(ailm_res):
                ailm_res = []
            magic_lv = _parse_int_list(row.get('5VtY0SIU'))[:4]
            if not any(magic_lv):
                magic_lv = []
            cats = [c.strip() for c in str(row.get('GPUkhv72') or '').split(',') if c.strip()]
            try:
                gender = int(row.get('UbSL8C7i') or 0)
            except ValueError:
                gender = 0
            try:
                tribe = int(row.get('a9qg8vnP') or 0)
            except ValueError:
                tribe = 0
            base_nv = str(row.get('JPW8Vs40') or '')
            if base_nv and base_nv != uid and base_nv != '0':
                bs_map[base_nv] = uid
            try:
                nv_flag = int(row.get('5Mgpv8hJ') or 0)
            except ValueError:
                nv_flag = 0
            shift_id = str(row.get('rZhG3M4b') or '0')

            mst_name = str(row.get('G4L0YIB2') or '')
            meta[uid] = {
                'ko_mst': mst_name if USE_V020_MST else '',
                'jp': orig_names.get(uid) or ('' if USE_V020_MST else mst_name),
                'rarity': rarity,
                'nv': nv_flag,
                'shift_id': shift_id,
                'max_lv': max_lv,
                'stats': stats,
                'pots': pots,
                'tmr': _parse_trust_key(row.get('9mu4boy7')),
                'stmr': _parse_trust_key(row.get('C74EmZ1I')),
                'series': series,
                'roles': roles,
                'lb_id': lb_id,
                'ls_id': ls_id,
                'equips': equips,
                'elem_res': elem_res,
                'ailm_res': ailm_res,
                'magic_lv': magic_lv,
                'cats': cats,
                'gender': gender,
                'tribe': tribe,
            }
    series_max_lb = {ser: lb for ser, (_, lb) in series_best.items()}
    return meta, series_max_lb, bs_map


def _load_nv_shifts() -> dict[str, str]:
    if not NV_SHIFT_MST_PATH.is_file():
        return {}
    out: dict[str, str] = {}
    with NV_SHIFT_MST_PATH.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            sid = str(row.get('rZhG3M4b') or '')
            if sid:
                out[sid] = str(row.get('4fbM3gWc') or '')
    return out


def _load_unit_class_up() -> dict[str, str]:
    if not UNIT_CLASS_UP_PATH.is_file():
        return {}
    out: dict[str, str] = {}
    with UNIT_CLASS_UP_PATH.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            src = str(row.get('3HriTp6B') or '')
            dst = str(row.get('t74crqAL') or '')
            if src and dst and dst != '0':
                out[src] = dst
    return out


def _build_bs_obj(
    base_uid: str,
    base_um: dict,
    bs_map: dict[str, str],
    unit_meta: dict[str, dict],
    shift_map: dict[str, str],
    needed_series: set[str],
) -> tuple[dict | None, str]:
    bs_uid = bs_map.get(base_uid)
    if not bs_uid or bs_uid not in unit_meta:
        return None, ''
    bm = unit_meta[bs_uid]
    b_ser = bm.get('series') or ''
    if b_ser:
        needed_series.add(b_ser)
    b_lb_id = bm.get('lb_id') or ''
    bs_obj: dict = {
        'id': bs_uid,
        'ser': b_ser,
        'st': bm.get('stats') or [0, 0, 0, 0, 0, 0],
        'p': bm.get('pots') or [[0, 0]] * 6,
        'r': bm.get('roles') or [],
        'eq': bm.get('equips') or [],
        'er': bm.get('elem_res') or [],
        'ar': bm.get('ailm_res') or [],
        'ml': bm.get('magic_lv') or [],
        'lb': None,
    }
    if shift_map.get(base_um.get('shift_id') or '', '') == '3':
        bs_obj['slb'] = 1
    return bs_obj, b_lb_id


def _load_ko_table_map(needed_tables: set[str]) -> dict[tuple[str, str, str], str]:
    ko_map: dict[tuple[str, str, str], str] = {}
    for tdir in (ITEMS_KO_DIR, SKILLS_KO_DIR):
        mf_path = tdir / 'manifest.json'
        tr_path = tdir / 'translated.json'
        if not mf_path.is_file() or not tr_path.is_file():
            continue
        mf = json.loads(mf_path.read_text(encoding='utf-8'))
        tr = json.loads(tr_path.read_text(encoding='utf-8'))
        for loc in mf.get('locations') or []:
            tbl = loc.get('table')
            if tbl not in needed_tables or loc.get('part') is not None:
                continue
            tid = loc.get('translation_id')
            ko = tr.get(tid) if tid else None
            if ko:
                ko_map[(tbl, str(loc.get('id') or ''), str(loc.get('field') or ''))] = str(ko)
    return ko_map


def _read_ndjson_subset(path: Path, key_field: str, wanted_ids: set[str]) -> dict[str, dict]:
    if not wanted_ids or not path.is_file():
        return {}
    out: dict[str, dict] = {}
    with path.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            rid = str(row.get(key_field) or '')
            if rid in wanted_ids:
                out[rid] = row
    return out


def _split_ids(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [x.strip() for x in str(raw).split(',') if x.strip() and x.strip() != '0']


def _build_rewards(needed_keys: set[str], ko_map: dict[tuple[str, str, str], str]) -> dict[str, list]:
    if not needed_keys:
        return {}
    needed_equip_ids = {k.split(':', 1)[1] for k in needed_keys if k.startswith('21:')}
    needed_mat_ids = {k.split(':', 1)[1] for k in needed_keys if k.startswith('22:')}

    equip_rows = _read_ndjson_subset(EQUIP_MST_PATH, 'J1YX9kmM', needed_equip_ids)
    equip_exp_rows = _read_ndjson_subset(EQUIP_EXPLAIN_PATH, 'J1YX9kmM', needed_equip_ids)
    mat_rows = _read_ndjson_subset(MATERIA_MST_PATH, 'H5jBL0Vf', needed_mat_ids)

    needed_ab_ids: set[str] = set()
    needed_mg_ids: set[str] = set()
    for r in equip_rows.values():
        needed_ab_ids.update(_split_ids(r.get('t42Xb3jV')))
        needed_mg_ids.update(_split_ids(r.get('GiBvPK84')))
    for r in mat_rows.values():
        needed_ab_ids.update(_split_ids(r.get('t42Xb3jV')))
        needed_mg_ids.update(_split_ids(r.get('GiBvPK84')))

    ab_rows = _read_ndjson_subset(ABILITY_MST_PATH, 'Ga5V42LZ', needed_ab_ids)
    ab_exp_rows = _read_ndjson_subset(ABILITY_EXPLAIN_PATH, 'Ga5V42LZ', needed_ab_ids)
    mg_rows = _read_ndjson_subset(MAGIC_MST_PATH, 'QV1HE7Wq', needed_mg_ids)
    mg_exp_rows = _read_ndjson_subset(MAGIC_EXPLAIN_PATH, 'QV1HE7Wq', needed_mg_ids)

    def _ab_text(aid: str) -> tuple[str, str]:
        name = _clean_ws(_pick_text((ab_rows.get(aid) or {}).get('G4L0YIB2'), ko_map.get(('F_ABILITY_MST', aid, 'G4L0YIB2'))))
        exp = _clean_ws(_pick_text((ab_exp_rows.get(aid) or {}).get('T7aEx3Mj'), ko_map.get(('F_ABILITY_EXPLAIN_MST', aid, 'T7aEx3Mj'))))
        return name, exp

    def _mg_text(mid: str) -> tuple[str, str]:
        name = _clean_ws(_pick_text((mg_rows.get(mid) or {}).get('G4L0YIB2'), ko_map.get(('F_MAGIC_MST', mid, 'G4L0YIB2'))))
        exp = _clean_ws(_pick_text((mg_exp_rows.get(mid) or {}).get('T7aEx3Mj'), ko_map.get(('F_MAGIC_EXPLAIN_MST', mid, 'T7aEx3Mj'))))
        return name, exp

    rewards: dict[str, list] = {}
    stat_fields = (
        ('HP', 'fh31sk7B'),
        ('MP', 'PC97pWQj'),
        ('공격', '9NBV1XCS'),
        ('방어', 'Pn5w9dfh'),
        ('마력', '84FJM3PD'),
        ('정신', 'T8xMDAZ4'),
    )

    for eid, row in equip_rows.items():
        rkey = f'21:{eid}'
        ko_name = _clean_ws(_pick_text(row.get('G4L0YIB2'), ko_map.get(('F_EQUIP_ITEM_MST', eid, 'G4L0YIB2')))) or eid
        try:
            cat = int(row.get('8DZGF4Nn') or 0)
        except ValueError:
            cat = 0
        kind_label = EQUIP_CAT_KO.get(cat, '장비')
        if 1 <= cat <= 16 and str(row.get('fUnkv59o') or '') == '1':
            kind_label += ' (양손)'

        stat_parts = []
        for s_label, s_field in stat_fields:
            try:
                val = int(float(row.get(s_field) or 0))
            except ValueError:
                val = 0
            if val != 0:
                stat_parts.append(f'{s_label}{val:+d}')
        stats_str = ' · '.join(stat_parts)

        effects: list[str] = []
        for aid in _split_ids(row.get('t42Xb3jV')):
            ab_name, ab_exp = _ab_text(aid)
            if ab_name and ab_exp and ab_name != ab_exp:
                effects.append(f'{ab_name}: {ab_exp}')
            elif ab_name or ab_exp:
                effects.append(ab_name or ab_exp)
        for mid in _split_ids(row.get('GiBvPK84')):
            mg_name, mg_exp = _mg_text(mid)
            if mg_name and mg_exp:
                effects.append(f'[마법] {mg_name}: {mg_exp}')
            elif mg_name or mg_exp:
                effects.append(f'[마법] {mg_name or mg_exp}')
        if not effects:
            eq_exp = _clean_ws(
                _pick_text(
                    (equip_exp_rows.get(eid) or {}).get('T7aEx3Mj'),
                    ko_map.get(('F_EQUIP_ITEM_EXPLAIN_MST', eid, 'T7aEx3Mj')),
                )
            )
            if eq_exp:
                effects.append(eq_exp)

        rewards[rkey] = [ko_name, kind_label, stats_str, effects]

    for mid, row in mat_rows.items():
        rkey = f'22:{mid}'
        ko_name = _clean_ws(_pick_text(row.get('G4L0YIB2'), ko_map.get(('F_MATERIA_MST', mid, 'G4L0YIB2')))) or mid
        ab_ids = _split_ids(row.get('t42Xb3jV'))
        mg_ids = _split_ids(row.get('GiBvPK84'))
        kind_label = '마법 어빌리티' if (mg_ids and not ab_ids) else '어빌리티'

        effects = []
        for aid in ab_ids:
            ab_name, ab_exp = _ab_text(aid)
            if len(ab_ids) == 1 and not mg_ids and ab_name == ko_name and ab_exp:
                effects.append(ab_exp)
            elif ab_name and ab_exp and ab_name != ab_exp:
                effects.append(f'{ab_name}: {ab_exp}')
            elif ab_name or ab_exp:
                effects.append(ab_name or ab_exp)
        for mgid in mg_ids:
            mg_name, mg_exp = _mg_text(mgid)
            if mg_name and mg_exp:
                effects.append(f'[마법] {mg_name}: {mg_exp}')
            elif mg_name or mg_exp:
                effects.append(f'[마법] {mg_name or mg_exp}')

        rewards[rkey] = [ko_name, kind_label, '', effects]

    return rewards


def _load_limit_bursts(lb_ids: set[str], ko_map: dict[tuple[str, str, str], str]) -> dict[str, list[str]]:
    if not lb_ids:
        return {}
    lb_rows = _read_ndjson_subset(LB_MST_PATH, 'PR2HIc71', lb_ids)
    out: dict[str, list[str]] = {}
    for lid, row in lb_rows.items():
        name = _clean_ws(_pick_text(row.get('G4L0YIB2'), ko_map.get(('F_LIMITBURST_MST', lid, 'G4L0YIB2'))))
        exp = _clean_multiline(_pick_text(row.get('6uvHX2JG'), ko_map.get(('F_LIMITBURST_MST', lid, '6uvHX2JG'))))
        if name or exp:
            out[lid] = [name, exp]
    return out


def _load_leader_skills(ls_ids: set[str], ko_map: dict[tuple[str, str, str], str]) -> dict[str, list[str]]:
    if not ls_ids or not LEADER_SKILL_MST_PATH.is_file():
        return {}
    ls_rows = _read_ndjson_subset(LEADER_SKILL_MST_PATH, 'Uv6Rj1b0', ls_ids)
    ab_ids = {str(r.get('Ga5V42LZ') or '') for r in ls_rows.values() if r.get('Ga5V42LZ')}
    ab_rows = _read_ndjson_subset(ABILITY_MST_PATH, 'Ga5V42LZ', ab_ids)
    ab_exp_rows = _read_ndjson_subset(ABILITY_EXPLAIN_PATH, 'Ga5V42LZ', ab_ids)
    out: dict[str, list[str]] = {}
    for lsid, row in ls_rows.items():
        aid = str(row.get('Ga5V42LZ') or '')
        if not aid:
            continue
        name = _clean_ws(_pick_text((ab_rows.get(aid) or {}).get('G4L0YIB2'), ko_map.get(('F_ABILITY_MST', aid, 'G4L0YIB2'))))
        exp = _clean_multiline(
            _pick_text((ab_exp_rows.get(aid) or {}).get('T7aEx3Mj'), ko_map.get(('F_ABILITY_EXPLAIN_MST', aid, 'T7aEx3Mj')))
        )
        if name or exp:
            out[lsid] = [name, exp]
    return out


def _load_vision_cards(gacha_uids: set[str], ko_map: dict[tuple[str, str, str], str]) -> tuple[dict[str, str], dict[str, list]]:
    if not gacha_uids or not NV_EX_PATH.is_file() or not VC_MST_PATH.is_file():
        return {}, {}
    unit_vc: dict[str, tuple[str, int]] = {}
    with NV_EX_PATH.open(encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            base_uid = str(row.get('JPW8Vs40') or '')
            if base_uid not in gacha_uids:
                continue
            dx = str(row.get('dX6cor8j') or '')
            if not dx:
                continue
            try:
                ex_lv = int(row.get('f8vk4JrD') or 0)
            except ValueError:
                ex_lv = 0
            for part in dx.split('&'):
                toks = part.strip().split(':')
                if len(toks) >= 2 and toks[0] == '27' and toks[1] and toks[1] != '0':
                    vc_id = toks[1]
                    prev = unit_vc.get(base_uid)
                    if prev is None or ex_lv > prev[1]:
                        unit_vc[base_uid] = (vc_id, ex_lv)

    needed_vc_ids = {vc_id for vc_id, _ in unit_vc.values()}
    if not needed_vc_ids:
        return {}, {}

    vc_rows = _read_ndjson_subset(VC_MST_PATH, '5giCMUd2', needed_vc_ids)
    vc_acq: dict[str, list[tuple[int, str]]] = {}
    needed_ab_ids: set[str] = set()
    if VC_ACQ_PATH.is_file():
        with VC_ACQ_PATH.open(encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                vc_id = str(row.get('5giCMUd2') or '')
                if vc_id not in needed_vc_ids:
                    continue
                try:
                    lv = int(row.get('7wV3QZ80') or 0)
                except ValueError:
                    lv = 0
                for aid in _split_ids(row.get('1Zsh27mS')):
                    needed_ab_ids.add(aid)
                    vc_acq.setdefault(vc_id, []).append((lv, aid))

    ab_rows = _read_ndjson_subset(ABILITY_MST_PATH, 'Ga5V42LZ', needed_ab_ids)
    ab_exp_rows = _read_ndjson_subset(ABILITY_EXPLAIN_PATH, 'Ga5V42LZ', needed_ab_ids)
    vc_stat_fields = (
        ('HP', 'em5hx4FX'), ('MP', 'L0MX7edB'), ('공격', 'o7Ynu1XP'),
        ('방어', '6tyb58Kc'), ('마력', 'Y9H6TWnv'), ('정신', 'sa8Ewx3H'),
    )
    vcs: dict[str, list] = {}
    for vc_id, row in vc_rows.items():
        name = _clean_ws(_pick_text(row.get('G4L0YIB2'), ko_map.get(('F_VISION_CARD_MST', vc_id, 'G4L0YIB2')))) or vc_id
        stat_parts = []
        for s_lbl, s_fld in vc_stat_fields:
            val = _stat_max(row.get(s_fld))
            if val > 0:
                stat_parts.append(f'{s_lbl}+{val}')
        stats_str = ' · '.join(stat_parts)
        effects: list[str] = []
        for lv, aid in sorted(vc_acq.get(vc_id, []), key=lambda x: x[0]):
            ab_name = _clean_ws(_pick_text((ab_rows.get(aid) or {}).get('G4L0YIB2'), ko_map.get(('F_ABILITY_MST', aid, 'G4L0YIB2'))))
            ab_exp = _clean_ws(_pick_text((ab_exp_rows.get(aid) or {}).get('T7aEx3Mj'), ko_map.get(('F_ABILITY_EXPLAIN_MST', aid, 'T7aEx3Mj'))))
            lv_prefix = f'[Lv.{lv}] ' if lv > 0 else ''
            if ab_name and ab_exp and ab_name != ab_exp:
                effects.append(f'{lv_prefix}{ab_name}: {ab_exp}')
            elif ab_name or ab_exp:
                effects.append(f'{lv_prefix}{ab_name or ab_exp}')
        vcs[vc_id] = [name, stats_str, effects]

    unit_vc_out = {uid: f'{vc_id}:{ex_lv}' for uid, (vc_id, ex_lv) in unit_vc.items() if vc_id in vcs}
    return unit_vc_out, vcs


def build_skills_payload(needed_series: set[str], ko_map: dict[tuple[str, str, str], str]) -> dict:
    us_raw: dict[str, list[list]] = {}
    needed_ab_ids: set[str] = set()
    needed_mg_ids: set[str] = set()
    if needed_series and SERIES_ACQ_PATH.is_file():
        with SERIES_ACQ_PATH.open(encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                ser = str(row.get('woghJa61') or '')
                if ser not in needed_series:
                    continue
                try:
                    rar = int(row.get('2EusAP6T') or 0)
                    lv = int(row.get('7wV3QZ80') or 0)
                    nv = int(row.get('5Mgpv8hJ') or 0)
                    ex = int(row.get('f8vk4JrD') or 0)
                except ValueError:
                    rar, lv, nv, ex = 0, 0, 0, 0
                bucket = us_raw.setdefault(ser, [])
                for aid in _split_ids(row.get('1Zsh27mS')):
                    needed_ab_ids.add(aid)
                    bucket.append([0, aid, rar, lv, nv, ex])
                for mid in _split_ids(row.get('i6kc1jN0')):
                    needed_mg_ids.add(mid)
                    bucket.append([1, mid, rar, lv, nv, ex])

    if needed_series and HIDDEN_SKILL_LINK_PATH.is_file() and HIDDEN_SKILL_MST_PATH.is_file():
        hs_table: dict[str, dict] = {}
        with HIDDEN_SKILL_MST_PATH.open(encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                hid = str(row.get('uNQgv5QM') or '')
                if hid:
                    hs_table[hid] = row
        with HIDDEN_SKILL_LINK_PATH.open(encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                ser = str(row.get('woghJa61') or '')
                if ser not in needed_series:
                    continue
                for hid in _split_ids(row.get('uNQgv5QM')):
                    cur = hid
                    visited: set[str] = set()
                    while cur in hs_table and cur not in visited:
                        visited.add(cur)
                        nxt = str(hs_table[cur].get('kjK5eW55') or '')
                        if not nxt or nxt == '0' or nxt not in hs_table:
                            break
                        cur = nxt
                    ab_id = str((hs_table.get(cur) or {}).get('ULAYukCb') or '')
                    if ab_id and ab_id != '0':
                        needed_ab_ids.add(ab_id)
                        us_raw.setdefault(ser, []).append([2, ab_id, 0, 0, 0, 0])

    us: dict[str, list[list]] = {}
    for ser, items in us_raw.items():
        items.sort(key=lambda x: (x[4], x[5], x[2], x[3], x[0], x[1]))
        seen: set[tuple[int, str]] = set()
        deduped: list[list] = []
        for item in items:
            key = (item[0], item[1])
            if key in seen:
                continue
            seen.add(key)
            deduped.append(item)
        us[ser] = deduped

    ab_rows = _read_ndjson_subset(ABILITY_MST_PATH, 'Ga5V42LZ', needed_ab_ids)
    ab_exp_rows = _read_ndjson_subset(ABILITY_EXPLAIN_PATH, 'Ga5V42LZ', needed_ab_ids)
    mg_rows = _read_ndjson_subset(MAGIC_MST_PATH, 'QV1HE7Wq', needed_mg_ids)
    mg_exp_rows = _read_ndjson_subset(MAGIC_EXPLAIN_PATH, 'QV1HE7Wq', needed_mg_ids)
    icon_map = _load_icon_map()

    def _resolve_icon(raw: str | None) -> int | str:
        iid = str(raw or '').strip()
        if not iid or iid == '0':
            return 0
        fname = icon_map.get(iid, '')
        if fname:
            if fname in LOCAL_ONLY_ABILITY_ICONS:
                return f'icons/{Path(fname).stem}.webp'
            if fname in ABILITY_ICON_FALLBACK:
                return ABILITY_ICON_FALLBACK[fname]
            m = re.fullmatch(r'ability_(\d+)\.png', fname)
            if m:
                num = int(m.group(1))
                if 1 <= num <= 127:
                    return num
            return fname
        try:
            n = int(iid)
        except ValueError:
            return 0
        return n - 700000000 if 700000001 <= n <= 700000127 else 0

    ab: dict[str, list] = {}
    for aid in needed_ab_ids:
        row = ab_rows.get(aid) or {}
        name = _clean_ws(_pick_text(row.get('G4L0YIB2'), ko_map.get(('F_ABILITY_MST', aid, 'G4L0YIB2')))) or aid
        exp = _clean_multiline(
            _pick_text((ab_exp_rows.get(aid) or {}).get('T7aEx3Mj'), ko_map.get(('F_ABILITY_EXPLAIN_MST', aid, 'T7aEx3Mj')))
        )
        try:
            mp = int(row.get('8cY9hejo') or 0)
        except ValueError:
            mp = 0
        is_passive = 1 if (
            mp == 0 and (str(row.get('5w1o9DPV') or '') == '3' or str(row.get('yjY4GK3X') or '') in ('4', '5'))
        ) else 0
        icon_val = _resolve_icon(row.get('0HUPxDf1'))
        ab[aid] = [name, exp, mp, is_passive, icon_val]

    mg: dict[str, list] = {}
    for mid in needed_mg_ids:
        row = mg_rows.get(mid) or {}
        name = _clean_ws(_pick_text(row.get('G4L0YIB2'), ko_map.get(('F_MAGIC_MST', mid, 'G4L0YIB2')))) or mid
        exp = _clean_multiline(
            _pick_text((mg_exp_rows.get(mid) or {}).get('T7aEx3Mj'), ko_map.get(('F_MAGIC_EXPLAIN_MST', mid, 'T7aEx3Mj')))
        )
        try:
            mp = int(row.get('8cY9hejo') or 0)
        except ValueError:
            mp = 0
        try:
            mtype = int(row.get('6X0fxsdw') or 1)
        except ValueError:
            mtype = 1
        icon_val = _resolve_icon(row.get('0HUPxDf1'))
        mg[mid] = [name, exp, mp, mtype, icon_val]

    return {'ab': ab, 'mg': mg, 'us': us}


def _tier_pcts(pool: list[dict], total: float | None = None) -> dict[str, float]:
    if total is None or total <= 0:
        total = sum(max(0.0, float(p.get('rate') or 0.0)) for p in pool) or 1.0
    sums = Counter()
    for p in pool:
        r = int(p.get('rarity', 0))
        rate = max(0.0, float(p.get('rate') or 0.0))
        if r >= 7:
            sums['nv'] += rate
        elif r >= 5:
            sums['r5'] += rate
        elif r >= 3:
            sums['r34'] += rate
        else:
            sums['r12'] += rate
    return {k: round(v * 100.0 / total, 2) for k, v in sums.items() if v > 0}


def _cost_label(b: dict) -> str:
    cost = b.get('cost') or {}
    kind = cost.get('kind', '')
    amt = int(cost.get('amount') or 0)
    draws = int(b.get('draws') or 1)
    sec = b.get('secondary_offer') or {}
    if kind in ('friend_pt', 'friend_point'):
        base = f'우정 포인트 {amt:,} ({draws}회)'
    elif kind == 'lapis':
        base = f'라피스 {amt:,} ({draws}회)'
    else:
        base = f'{kind} {amt:,}'
    if sec:
        sc = sec.get('cost') or {}
        base += f' / {int(sc.get("amount") or 0):,} ({int(sec.get("draws") or 1)}회)'
    return base


def _resolve_motions_dir(out_dir: Path | None = None, explicit: Path | None = None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.is_dir() else None
    candidates: list[Path] = []
    if out_dir is not None:
        candidates.append(out_dir / 'motions')
    candidates.append(DEFAULT_MOTIONS_DIR)
    for cand in candidates:
        if cand.is_dir() and any(cand.glob('*.webp')):
            return cand
    return None


def _scan_local_motions(all_form_uids: set[str], motions_dir: Path | None) -> tuple[list[str], list[str]]:
    if motions_dir is None or not motions_dir.is_dir():
        return [], []
    uid_motions: dict[str, set[str]] = {}
    with os.scandir(motions_dir) as it:
        for entry in it:
            if not entry.is_file():
                continue
            m = LOCAL_MOTION_RE.match(entry.name)
            if not m:
                continue
            uid = m.group(1)
            if uid not in all_form_uids:
                continue
            if entry.stat().st_size > 0:
                uid_motions.setdefault(uid, set()).add(m.group(2))
    local_motions = sorted(u for u, ms in uid_motions.items() if '1idle' in ms)
    no_win_motion = sorted(u for u in local_motions if 'win' not in uid_motions[u])
    return local_motions, no_win_motion


def build_payload(motions_dir: Path | None = None) -> tuple[dict, dict]:
    raw_bytes = GACHA_PATH.read_bytes()
    doc = json.loads(raw_bytes.decode('utf-8'))
    ko_names: dict[str, str] = json.loads(KO_NAMES_PATH.read_text(encoding='utf-8'))
    unit_meta, series_max_lb, bs_map = _load_unit_meta()
    shift_map = _load_nv_shifts()
    class_up = _load_unit_class_up()

    ko_map = _load_ko_table_map({
        'F_EQUIP_ITEM_MST',
        'F_EQUIP_ITEM_EXPLAIN_MST',
        'F_MATERIA_MST',
        'F_ABILITY_MST',
        'F_ABILITY_EXPLAIN_MST',
        'F_MAGIC_MST',
        'F_MAGIC_EXPLAIN_MST',
        'F_LIMITBURST_MST',
        'F_VISION_CARD_MST',
    })

    jp_valid_unit_ids = _load_jp_valid_unit_ids()
    banners_raw = doc.get('banners') or []
    art_dirs = _season_art_dirs()
    units_dict: dict[str, list] = {}
    unit_lb_ref: dict[str, str] = {}
    bs_lb_ref: dict[str, str] = {}
    max_lb_ref: dict[str, str] = {}
    max_bs_lb_ref: dict[str, str] = {}
    unit_ls_ref: dict[str, str] = {}
    max_ls_ref: dict[str, str] = {}
    max_uid_to_bases: dict[str, list[str]] = {}
    needed_series: set[str] = set()
    banners_out: list[dict] = []

    for b in banners_raw:
        raw_pool = b.get('pool') or []
        pool = [p for p in raw_pool if str(p.get('unit_id', '')) in jp_valid_unit_ids]
        if raw_pool and not pool:
            raise RuntimeError(
                f'gacha-page: error: banner {b.get("id")} pool is empty after JP F_UNIT_MST filter'
            )
        rate_sum = sum(max(0.0, float(p.get('rate') or 0.0)) for p in pool)
        if raw_pool and rate_sum <= 0:
            raise RuntimeError(
                f'gacha-page: error: banner {b.get("id")} has non-positive total rate ({rate_sum}) after filter'
            )
        native_src = b.get('banner_pool')
        native_ids = (
            {str(p['unit_id']) for p in native_src if str(p.get('unit_id', '')) in jp_valid_unit_ids}
            if native_src is not None
            else {str(p['unit_id']) for p in pool}
        )
        total_rate = rate_sum or 1.0

        native_entries = []
        filler_entries = []
        for p in pool:
            uid = str(p['unit_id'])
            r = int(p['rarity'])
            rate = max(0.0, float(p.get('rate') or 0.0))
            if uid not in units_dict:
                um = unit_meta.get(uid) or {}
                ko = ko_names.get(uid) or um.get('ko_mst') or um.get('jp') or uid
                jp = um.get('jp') or ''
                rarity_val = um.get('rarity') or r
                nv_val = um.get('nv') or 0
                series = um.get('series') or ''
                if series:
                    needed_series.add(series)
                lb_id = um.get('lb_id') or ''
                if not lb_id and rarity_val < 7 and series and series in series_max_lb:
                    lb_id = series_max_lb[series]
                ls_id = um.get('ls_id') or ''
                if lb_id:
                    unit_lb_ref[uid] = lb_id
                if ls_id:
                    unit_ls_ref[uid] = ls_id

                bs_obj = None
                max_obj = None
                tmr_key = um.get('tmr') or ''
                stmr_key = um.get('stmr') or ''

                if nv_val >= 1:
                    bs_obj, b_lb_id = _build_bs_obj(uid, um, bs_map, unit_meta, shift_map, needed_series)
                    if b_lb_id:
                        bs_lb_ref[uid] = b_lb_id
                else:
                    cur = uid
                    visited = {cur}
                    while cur in class_up:
                        nxt = class_up[cur]
                        if nxt in visited or nxt not in unit_meta:
                            break
                        cur = nxt
                        visited.add(cur)
                    if cur != uid:
                        mm = unit_meta[cur]
                        m_ser = mm.get('series') or ''
                        if m_ser:
                            needed_series.add(m_ser)
                        if not tmr_key:
                            tmr_key = mm.get('tmr') or ''
                        if not stmr_key:
                            stmr_key = mm.get('stmr') or ''
                        m_lb_id = mm.get('lb_id') or ''
                        if m_lb_id:
                            max_lb_ref[uid] = m_lb_id
                        m_ls_id = mm.get('ls_id') or ''
                        if m_ls_id:
                            max_ls_ref[uid] = m_ls_id
                        m_bs_obj, m_bs_lb_id = _build_bs_obj(cur, mm, bs_map, unit_meta, shift_map, needed_series)
                        if m_bs_lb_id:
                            max_bs_lb_ref[uid] = m_bs_lb_id
                        max_uid_to_bases.setdefault(cur, []).append(uid)
                        max_obj = {
                            'id': cur,
                            'r': mm.get('rarity') or rarity_val,
                            'nv': 1 if (mm.get('nv') or 0) >= 1 else 0,
                            'lv': mm.get('max_lv') or 0,
                            'st': mm.get('stats') or [0, 0, 0, 0, 0, 0],
                            'p': mm.get('pots') or [[0, 0]] * 6,
                            'rls': mm.get('roles') or [],
                            'eq': mm.get('equips') or [],
                            'er': mm.get('elem_res') or [],
                            'ar': mm.get('ailm_res') or [],
                            'ml': mm.get('magic_lv') or [],
                            'ct': mm.get('cats') or [],
                            'lb': None,
                            'ls': None,
                            'bs': m_bs_obj,
                        }

                ext = {
                    'p': um.get('pots') or [[0, 0]] * 6,
                    'eq': um.get('equips') or [],
                    'er': um.get('elem_res') or [],
                    'ar': um.get('ailm_res') or [],
                    'ml': um.get('magic_lv') or [],
                    'ct': um.get('cats') or [],
                    'g': um.get('gender', 0),
                    'tr': um.get('tribe', 0),
                    'vc': '',
                    'bs': bs_obj,
                }
                if max_obj is not None:
                    ext['max'] = max_obj
                units_dict[uid] = [
                    ko,
                    '' if jp == ko else jp,
                    rarity_val,
                    um.get('max_lv') or 0,
                    um.get('stats') or [0, 0, 0, 0, 0, 0],
                    tmr_key,
                    stmr_key,
                    series,
                    um.get('roles') or [],
                    None,
                    None,
                    ext,
                ]
            entry = [uid, r, round(rate * 100.0 / total_rate, 6)]
            if uid in native_ids:
                native_entries.append(entry)
            else:
                filler_entries.append(entry)

        bid_str = str(b['id'])
        has_img = _find_season_art(bid_str, art_dirs) is not None
        banners_out.append({
            'id': bid_str,
            'name': str(b.get('name') or ''),
            'tab': str(b.get('tab_group') or b.get('season') or 'ffbe'),
            'cost': _cost_label(b),
            'tiers': _tier_pcts(pool, total_rate),
            'native': native_entries,
            'filler': filler_entries,
            'img': f'banners/{bid_str}.webp' if has_img else '',
            'tier': int(b.get('tier') or (2 if b.get('parent_id') else 1)),
            'parent_id': str(b['parent_id']) if b.get('parent_id') else None,
            'has_children': bool(b.get('has_children')),
            'special_slot': bool(b.get('special_slot')),
            'description': str(b.get('description') or ''),
            'ticket_group_id': (
                int(b['ticket_group_id'])
                if b.get('ticket_group_id') is not None and not isinstance(b.get('ticket_group_id'), bool)
                else None
            ),
        })

    needed_reward_keys: set[str] = set()
    for u in units_dict.values():
        if u[5]:
            needed_reward_keys.add(u[5])
        if u[6]:
            needed_reward_keys.add(u[6])
    rewards_dict = _build_rewards(needed_reward_keys, ko_map)

    all_lb_ids = (
        set(unit_lb_ref.values())
        | set(bs_lb_ref.values())
        | set(max_lb_ref.values())
        | set(max_bs_lb_ref.values())
    )
    lb_dict = _load_limit_bursts(all_lb_ids, ko_map)
    ls_dict = _load_leader_skills(set(unit_ls_ref.values()) | set(max_ls_ref.values()), ko_map)
    for uid, lid in unit_lb_ref.items():
        if lid in lb_dict:
            units_dict[uid][9] = lb_dict[lid]
    for uid, lid in bs_lb_ref.items():
        if lid in lb_dict and units_dict[uid][11].get('bs'):
            units_dict[uid][11]['bs']['lb'] = lb_dict[lid]
    for uid, lid in max_lb_ref.items():
        if lid in lb_dict and units_dict[uid][11].get('max'):
            units_dict[uid][11]['max']['lb'] = lb_dict[lid]
    for uid, lid in max_bs_lb_ref.items():
        mx = units_dict[uid][11].get('max')
        if lid in lb_dict and mx and mx.get('bs'):
            mx['bs']['lb'] = lb_dict[lid]
    for uid, lsid in unit_ls_ref.items():
        if lsid in ls_dict:
            units_dict[uid][10] = ls_dict[lsid]
    for uid, lsid in max_ls_ref.items():
        if lsid in ls_dict and units_dict[uid][11].get('max'):
            units_dict[uid][11]['max']['ls'] = ls_dict[lsid]

    vc_query_uids = set(units_dict.keys()) | set(max_uid_to_bases.keys())
    unit_vc_map, vc_dict = _load_vision_cards(vc_query_uids, ko_map)
    for uid, vc_ref in unit_vc_map.items():
        if uid in units_dict:
            units_dict[uid][11]['vc'] = vc_ref
        for base_uid in max_uid_to_bases.get(uid, []):
            if base_uid in units_dict and not units_dict[base_uid][11]['vc']:
                units_dict[base_uid][11]['vc'] = vc_ref

    skills_payload = build_skills_payload(needed_series, ko_map)
    subcats = _load_subcats()

    all_form_uids: set[str] = set(units_dict.keys())
    for u in units_dict.values():
        ext = u[11] or {}
        bs = ext.get('bs')
        if bs and bs.get('id'):
            all_form_uids.add(str(bs['id']))
        mx = ext.get('max')
        if mx and mx.get('id'):
            all_form_uids.add(str(mx['id']))
            mbs = mx.get('bs')
            if mbs and mbs.get('id'):
                all_form_uids.add(str(mbs['id']))

    local_sprite_uids = sorted(
        u for u in all_form_uids
        if u[:7] in GL_REMAPPED_PREFIXES or u in COLLIDING_JP_SPRITE_UIDS
    )
    local_motion_uids, no_win_motion_uids = _scan_local_motions(all_form_uids, motions_dir)
    local_motions_set = set(local_motion_uids)
    gif_remap_out = {k: v for k, v in GIF_REMAP.items() if k in all_form_uids}
    no_gif_uids = sorted(
        u for u in local_sprite_uids
        if u not in gif_remap_out and u not in local_motions_set
    )

    kst = timezone(timedelta(hours=9))
    now_kst = datetime.now(kst)
    built_at = now_kst.strftime('%Y-%m-%d %H:%M KST')
    build_ver = now_kst.strftime('%Y%m%d%H%M%S')
    payload = {
        'built_at': built_at,
        'build_ver': build_ver,
        'authored_sha256': hashlib.sha256(raw_bytes.replace(b'\r\n', b'\n')).hexdigest(),
        'banner_count': len(banners_out),
        'unit_count': len(units_dict),
        'units': units_dict,
        'rewards': rewards_dict,
        'vcs': vc_dict,
        'subcats': subcats,
        'equip_cats': EQUIP_CAT_KO,
        'local_sprites': local_sprite_uids,
        'local_motions': local_motion_uids,
        'no_win_motion': no_win_motion_uids,
        'gif_remap': gif_remap_out,
        'no_gif': no_gif_uids,
        'banners': banners_out,
    }
    return payload, skills_payload


_HTML_TEMPLATE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FFBE 오프라인 한글판 — 소환(가챠) 테이블</title>
<style>
:root {
  color-scheme: dark;
  --bg: #0b101b;
  --panel: #131c2e;
  --panel2: #19253d;
  --border: #273859;
  --text: #eef3ff;
  --muted: #8ea2c8;
  --accent: #4c9aff;
  --nv: #ff6b9d;
  --nv-bg: rgba(255, 107, 157, 0.14);
  --r5: #f5c451;
  --r5-bg: rgba(245, 196, 81, 0.14);
  --r4: #c8a2ff;
  --r4-bg: rgba(200, 162, 255, 0.14);
  --r3: #5ec8ff;
  --r3-bg: rgba(94, 200, 255, 0.14);
  --r12: #9ab0d6;
  --r12-bg: rgba(154, 176, 214, 0.14);
  --hi: rgba(245, 196, 81, 0.25);
}
* { box-sizing: border-box; }
html, .modal {
  scrollbar-width: thin;
  scrollbar-color: #2f456e #0a101d;
}
::-webkit-scrollbar { width: 9px; height: 9px; }
::-webkit-scrollbar-track { background: #0a101d; }
::-webkit-scrollbar-thumb {
  background: #273b61;
  border-radius: 999px;
  border: 2px solid #0a101d;
}
::-webkit-scrollbar-thumb:hover { background: #3c5c94; }
::-webkit-scrollbar-corner { background: #0a101d; }
.modal::-webkit-scrollbar-track { background: #101829; }
.modal::-webkit-scrollbar-thumb { border-color: #101829; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Malgun Gothic", "Apple SD Gothic Neo", sans-serif;
  font-size: 14px;
  line-height: 1.45;
}
header {
  padding: 18px 16px 12px;
  border-bottom: 1px solid var(--border);
  background: linear-gradient(180deg, #121b2e 0%, #0b101b 100%);
}
.container { max-width: 1020px; margin: 0 auto; padding: 0 12px; }
h1 { margin: 0 0 6px; font-size: 20px; font-weight: 800; }
.meta { color: var(--muted); font-size: 12px; display: flex; flex-wrap: wrap; gap: 8px 16px; }
.notice {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(76, 154, 255, 0.1);
  border: 1px solid rgba(76, 154, 255, 0.35);
  font-size: 12.5px;
  color: #cfe3ff;
}
.controls {
  position: sticky;
  top: 0;
  z-index: 30;
  background: rgba(11, 16, 27, 0.96);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border);
  padding: 10px 0;
}
.search-row { display: flex; gap: 8px; margin-bottom: 8px; }
.search-row input {
  flex: 1;
  padding: 9px 12px;
  border-radius: 9px;
  border: 1px solid var(--border);
  background: #070b13;
  color: var(--text);
  font-size: 14px;
  outline: none;
}
.search-row input:focus { border-color: var(--accent); }
.btn {
  padding: 8px 12px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--panel2);
  color: var(--text);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.btn:hover { border-color: var(--accent); }
.filter-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; justify-content: space-between; }
.pills { display: flex; flex-wrap: wrap; gap: 6px; }
.pill {
  padding: 5px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: var(--muted);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.pill.active { background: #1e4280; border-color: var(--accent); color: #fff; }
.summary-bar {
  padding: 10px 0 4px;
  font-size: 12.5px;
  color: var(--muted);
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.banner-list { padding: 6px 0 48px; }
.card {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 12px;
  margin-bottom: 10px;
  overflow: hidden;
}
.card-head {
  padding: 12px 14px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.card-banner-thumb {
  width: 148px;
  height: 44px;
  object-fit: cover;
  border-radius: 6px;
  border: 1px solid var(--border);
  flex-shrink: 0;
  background: #090e1a;
}
@media (max-width: 560px) {
  .card-banner-thumb { width: 96px; height: 32px; }
}
.card-head:hover { background: rgba(255,255,255,0.02); }
.card.is-special {
  border-color: rgba(245, 196, 81, 0.65);
  box-shadow: inset 0 0 0 1px rgba(245, 196, 81, 0.22);
}
.card.is-special .card-head { background: linear-gradient(90deg, rgba(245, 196, 81, 0.10), transparent 65%); }
.badge-special, .badge-children, .badge-tier2, .ticket-tag {
  font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 6px;
  border: 1px solid var(--border); white-space: nowrap;
}
.badge-special { color: #f5c451; background: rgba(245,196,81,0.14); border-color: rgba(245,196,81,0.45); }
.badge-children { color: #5eb1ff; background: rgba(94,177,255,0.12); border-color: rgba(94,177,255,0.4); }
.badge-tier2 { color: #b79cff; background: rgba(183,156,255,0.12); border-color: rgba(183,156,255,0.4); }
.ticket-tag { color: var(--muted); background: var(--panel2); }
.banner-desc {
  padding: 0 14px 10px 14px;
  margin-top: -2px;
  font-size: 12.5px;
  color: #cfe3ff;
  line-height: 1.45;
}
.filler-note { font-size: 12px; color: var(--muted); padding: 2px 0 4px; }
.sub-banners {
  margin: 0 12px 12px 22px;
  padding: 8px 0 0 12px;
  border-left: 2px solid rgba(94, 177, 255, 0.35);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.card.sub-card { margin-bottom: 0; background: #101a2c; }
.card.sub-card .card-head { padding: 10px 12px; }
.card.sub-card .card-title { font-size: 14px; }
@media (max-width: 560px) {
  .sub-banners { margin: 0 8px 10px 12px; padding-left: 8px; }
}
.card-title-wrap { min-width: 0; flex: 1; }
.card-title { font-size: 15px; font-weight: 700; display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.bid { font-family: monospace; font-size: 11.5px; color: var(--muted); font-weight: 500; }
.tab-tag {
  font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 6px;
  background: var(--panel2); border: 1px solid var(--border); color: var(--muted);
}
.card-sub { margin-top: 5px; display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; font-size: 12px; color: var(--muted); }
.badges { display: flex; flex-wrap: wrap; gap: 5px; }
.rbadge { font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 6px; }
.rb-nv { color: var(--nv); background: var(--nv-bg); border: 1px solid rgba(255,107,157,0.35); }
.rb-r7 { color: #ffcf5c; background: rgba(255,207,92,0.16); border: 1px solid rgba(255,207,92,0.45); }
.rb-r6 { color: #ffad66; background: rgba(255,173,102,0.14); border: 1px solid rgba(255,173,102,0.38); }
.rb-r5 { color: var(--r5); background: var(--r5-bg); border: 1px solid rgba(245,196,81,0.35); }
.rb-r4 { color: var(--r4); background: var(--r4-bg); border: 1px solid rgba(200,162,255,0.35); }
.rb-r3 { color: var(--r3); background: var(--r3-bg); border: 1px solid rgba(94,200,255,0.35); }
.rb-r12 { color: var(--r12); background: var(--r12-bg); border: 1px solid rgba(154,176,214,0.35); }
.fbadge {
  display: inline-block;
  font-size: 10px;
  font-weight: 800;
  padding: 1px 5px;
  border-radius: 5px;
  letter-spacing: 0.02em;
  vertical-align: middle;
}
.fb-bs { color: #d8b4fe; background: rgba(123, 44, 191, 0.28); border: 1px solid rgba(192, 132, 252, 0.5); }
.fb-slb { color: #ffb085; background: rgba(234, 88, 12, 0.24); border: 1px solid rgba(251, 146, 60, 0.5); }
.u-top { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
.u-name-txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; }
.u-stats { display: block; font-family: monospace; font-size: 10.5px; color: #9ec5ff; font-weight: 600; margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.preview-toggle-wrap { display: inline-flex; align-items: center; gap: 6px; font-size: 11.5px; color: var(--muted); }
.preview-lbl { font-weight: 700; color: #cfe0ff; }
.chev { font-size: 12px; color: var(--muted); flex-shrink: 0; }
.card-body { border-top: 1px solid var(--border); padding: 12px 14px; background: #0f1727; }
.r-group { margin-bottom: 14px; }
.r-group:last-child { margin-bottom: 0; }
.r-group-head { font-size: 12.5px; font-weight: 700; margin-bottom: 8px; display: flex; align-items: center; gap: 8px; }
.unit-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 8px;
}
.u-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 7px 10px;
  border-radius: 9px;
  background: var(--panel);
  border: 1px solid rgba(39, 56, 89, 0.75);
  font-size: 12.5px;
  cursor: pointer;
  transition: border-color 0.15s, transform 0.1s;
}
.u-item:hover { border-color: var(--accent); transform: translateY(-1px); }
.u-item.matched {
  background: var(--hi);
  border-color: var(--r5);
}
.u-sprite {
  width: 64px;
  height: 64px;
  object-fit: contain;
  image-rendering: pixelated;
  flex-shrink: 0;
  background: rgba(0, 0, 0, 0.25);
  border-radius: 8px;
  padding: 3px;
}
.u-name { flex: 1; min-width: 0; font-weight: 700; }
.u-jp { display: block; font-size: 11px; color: var(--muted); font-weight: 400; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; margin-top: 2px; }
.u-right { text-align: right; flex-shrink: 0; font-family: monospace; font-size: 11.5px; color: var(--muted); }
.u-rate { color: var(--text); font-weight: 700; display: block; font-size: 12.5px; }
details.filler-box {
  margin-top: 12px;
  border-top: 1px dashed var(--border);
  padding-top: 10px;
}
details.filler-box summary {
  cursor: pointer;
  font-size: 12.5px;
  font-weight: 700;
  color: var(--muted);
}
.empty { text-align: center; padding: 36px 12px; color: var(--muted); }

/* Character Detail Modal — Fixed-Shell Layout (0px shift across form/motion tabs) */
.modal-bg {
  position: fixed;
  inset: 0;
  z-index: 100;
  background: rgba(5, 8, 16, 0.82);
  backdrop-filter: blur(4px);
  display: none;
  align-items: center;
  justify-content: center;
  padding: 14px;
}
.modal-bg.open { display: flex; }
.modal {
  width: 100%;
  max-width: 920px;
  height: min(88vh, 880px);
  max-height: min(88vh, 880px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.65);
}
.m-head {
  flex-shrink: 0;
  z-index: 5;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 16px;
  background: var(--panel);
  border-bottom: 1px solid var(--border);
}
.m-head-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-width: 0;
}
.m-head-info {
  flex: 1;
  min-width: 0;
}
.m-title {
  font-size: 16.5px;
  font-weight: 800;
  display: flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: 6px;
  height: 26px;
  line-height: 26px;
  overflow: hidden;
  white-space: nowrap;
}
.m-title > * { flex-shrink: 0; }
.m-title .m-title-name {
  flex-shrink: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.m-sub {
  font-size: 12px;
  color: var(--muted);
  margin-top: 3px;
  height: 18px;
  line-height: 18px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.m-head-actions { display: flex; gap: 6px; flex-shrink: 0; align-items: center; }
.m-form-bar {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
  min-height: 32px;
  height: 32px;
  overflow-x: auto;
  scrollbar-width: none;
}
.m-form-bar::-webkit-scrollbar { display: none; }
.m-form-bar.hidden { display: none; }
.m-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  scrollbar-gutter: stable;
  padding: 14px 16px 18px;
}
@media (max-width: 699px) {
  .modal-bg { padding: 8px; }
  .modal { height: 92dvh; max-height: 92dvh; }
  .m-head { padding: 10px 12px; gap: 6px; }
  .m-body { padding: 10px 12px 14px; }
}
.stage {
  position: relative;
  height: 220px;
  min-height: 220px;
  max-height: 220px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background:
    linear-gradient(rgba(76, 154, 255, 0.06) 1px, transparent 1px) 0 0 / 24px 24px,
    linear-gradient(90deg, rgba(76, 154, 255, 0.06) 1px, transparent 1px) 0 0 / 24px 24px,
    radial-gradient(circle at 50% 60%, #1a2847 0%, #0a101d 75%);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 10px 8px 34px;
  overflow: hidden;
}
.stage img {
  image-rendering: pixelated;
  max-width: 100%;
  max-height: 156px;
  object-fit: contain;
  transition: transform 0.15s ease;
}
.stage-note {
  position: absolute;
  bottom: 6px;
  left: 8px;
  right: 8px;
  margin: 0;
  height: 18px;
  line-height: 18px;
  font-size: 11px;
  color: var(--muted);
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.zoom-bar {
  position: absolute;
  top: 8px;
  right: 8px;
  display: flex;
  gap: 4px;
}
.zoom-btn {
  padding: 3px 8px;
  font-size: 11px;
  font-weight: 700;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: rgba(11, 16, 27, 0.85);
  color: var(--muted);
  cursor: pointer;
}
.zoom-btn.active { border-color: var(--accent); color: #fff; background: #1e4280; }
.motion-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 8px;
}
.motion-bar .pill { padding: 3px 8px; font-size: 11px; }
.m-hero {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
  align-items: start;
}
@media (min-width: 700px) {
  .m-hero { grid-template-columns: 260px 1fr; }
}
.spec-col { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.spec-block {
  background: #0d1424;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 8px 10px;
}
.spec-label { font-size: 11px; font-weight: 700; color: var(--muted); margin-bottom: 5px; height: 15px; line-height: 15px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.stat-pot { font-size: 10px; color: #7ee2b8; font-family: monospace; margin-top: 2px; height: 14px; line-height: 14px; white-space: nowrap; overflow: hidden; }
.chip-row { display: flex; flex-wrap: wrap; gap: 4px; }
.s-chip {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 5px;
  background: var(--panel2);
  border: 1px solid var(--border);
  color: #cfe0ff;
}
.s-chip.pos { color: #7ee2b8; background: rgba(126, 226, 184, 0.12); border-color: rgba(126, 226, 184, 0.35); }
.s-chip.neg { color: #ff8095; background: rgba(255, 107, 130, 0.12); border-color: rgba(255, 107, 130, 0.35); }
.s-chip.mag { color: #c8a2ff; background: rgba(200, 162, 255, 0.12); border-color: rgba(200, 162, 255, 0.35); }
.s-chip.cat { color: #ffd166; background: rgba(255, 209, 102, 0.1); border-color: rgba(255, 209, 102, 0.3); cursor: pointer; }
.s-chip.cat:hover { border-color: #ffd166; background: rgba(255, 209, 102, 0.22); }
.s-chip.eq-chip { display: inline-flex; align-items: center; gap: 4px; }
.eq-ico { width: 16px; height: 16px; object-fit: contain; flex-shrink: 0; }
.bs-toggle { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; height: 32px; flex-shrink: 0; }
.bs-toggle button {
  border: 0;
  background: var(--panel2);
  color: var(--muted);
  padding: 0 12px;
  height: 100%;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
  flex-shrink: 0;
  transition: background 0.12s, color 0.12s;
}
.bs-toggle button + button { border-left: 1px solid var(--border); }
.bs-toggle button.active { background: #7b2cbf; color: #fff; }
.bs-toggle button.active-max { background: #1e4280; color: #fff; }
.bs-toggle button.active-slb { background: #c2410c; color: #fff; }
.m-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--border);
}
.m-tab-btn {
  padding: 6px 12px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--panel2);
  color: var(--muted);
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
}
.m-tab-btn.active { background: #1e4280; border-color: var(--accent); color: #fff; }
.appear-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 7px;
}
@media (min-width: 600px) {
  .appear-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.m-section { margin-top: 16px; }
.m-sec-title { font-size: 13px; font-weight: 700; color: var(--muted); margin-bottom: 8px; }
.stat-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
}
@media (min-width: 520px) {
  .stat-grid { grid-template-columns: repeat(6, 1fr); }
}
.stat-box {
  background: #0d1424;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 6px 8px;
  text-align: center;
  min-height: 60px;
  display: flex;
  flex-direction: column;
  justify-content: center;
}
.stat-k { font-size: 11px; color: var(--muted); height: 15px; line-height: 15px; }
.stat-v { font-size: 13.5px; font-weight: 800; font-family: monospace; margin-top: 2px; height: 18px; line-height: 18px; }
.appear-list { display: flex; flex-direction: column; gap: 6px; }
.appear-row {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
  padding: 8px;
  border-radius: 9px;
  background: #0d1424;
  border: 1px solid var(--border);
  cursor: pointer;
}
.appear-row:hover { border-color: var(--accent); }
.appear-banner-img {
  width: 100%;
  aspect-ratio: 626 / 184;
  object-fit: cover;
  border-radius: 6px;
  border: 1px solid rgba(39, 56, 89, 0.7);
  background: #090e1a;
}
.appear-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.appear-left { min-width: 0; }
.appear-name { font-weight: 700; font-size: 13px; }
.appear-meta { font-size: 11.5px; color: var(--muted); }
.appear-rate { font-family: monospace; font-weight: 800; font-size: 13px; color: var(--r5); flex-shrink: 0; }
.trust-list { display: flex; flex-direction: column; gap: 8px; }
.trust-card {
  background: #0d1424;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
}
.trust-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.tbadge { font-size: 11px; font-weight: 800; padding: 2px 7px; border-radius: 6px; }
.tb-tmr { color: #5ec8ff; background: rgba(94, 200, 255, 0.14); border: 1px solid rgba(94, 200, 255, 0.35); }
.tb-stmr { color: #f5c451; background: rgba(245, 196, 81, 0.14); border: 1px solid rgba(245, 196, 81, 0.35); }
.trust-name { font-weight: 800; font-size: 13.5px; color: var(--text); }
.trust-kind {
  font-size: 11.5px;
  color: var(--muted);
  padding: 1px 6px;
  border-radius: 5px;
  background: var(--panel2);
  border: 1px solid var(--border);
}
.trust-stats { margin-top: 6px; font-family: monospace; font-size: 12px; font-weight: 700; color: #9ad1ff; }
.trust-effects { margin: 6px 0 0; padding-left: 16px; font-size: 12px; color: #d5e2fb; }
.trust-effects li { margin: 2px 0; }

/* Search Enhancements & Role Badges */
.search-meta-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 10px;
  margin-bottom: 8px;
}
.quick-examples { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; font-size: 11.5px; color: var(--muted); }
.ex-chip {
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--panel);
  color: #b7c8eb;
  font-size: 11px;
  cursor: pointer;
}
.ex-chip:hover { border-color: var(--accent); color: #fff; }
.skills-status { font-size: 11.5px; color: var(--muted); }
.skills-status.ready { color: #7ee2b8; }
.filter-stack { display: flex; flex-direction: column; gap: 6px; }
.filter-subrow { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; justify-content: space-between; }
.pill-sm { padding: 3px 9px; font-size: 11.5px; }
.role-tag {
  display: inline-block;
  font-size: 10.5px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 5px;
  background: rgba(76, 154, 255, 0.14);
  border: 1px solid rgba(76, 154, 255, 0.3);
  color: #a9ceff;
}
.view-toggle { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
.view-toggle button {
  border: 0;
  background: var(--panel);
  color: var(--muted);
  padding: 5px 10px;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.view-toggle button.active { background: #1e4280; color: #fff; }

/* Quick Unit Results / Dex */
.quick-units-wrap {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 14px;
  margin: 6px 0 12px;
}
.quick-units-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  font-size: 13px;
  font-weight: 800;
}
.qu-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 8px;
}
.qu-card {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 9px;
  background: #0d1424;
  border: 1px solid rgba(39, 56, 89, 0.85);
  cursor: pointer;
  transition: border-color 0.15s, transform 0.1s;
}
.qu-card:hover { border-color: var(--accent); transform: translateY(-1px); }
.qu-info { flex: 1; min-width: 0; }
.qu-top { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }
.qu-name { font-weight: 800; font-size: 13px; }
.qu-sub { font-size: 11px; color: var(--muted); margin-top: 2px; }
.qu-reason {
  margin-top: 4px;
  font-size: 11.5px;
  color: #f5d887;
  line-height: 1.35;
  word-break: break-word;
}
.more-btn-wrap { text-align: center; margin-top: 10px; }

/* Skills Section in Modal */
.skill-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.skill-filter-input {
  width: 100%;
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: #070b13;
  color: var(--text);
  font-size: 12.5px;
  margin-bottom: 8px;
  outline: none;
}
.skill-filter-input:focus { border-color: var(--accent); }
.skill-list { display: flex; flex-direction: column; gap: 7px; }
.skill-grid { display: grid; grid-template-columns: 1fr; gap: 7px; }
@media (min-width: 600px) {
  .skill-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; align-items: stretch; }
}
.skill-grid .empty { grid-column: 1 / -1; }
.skill-card {
  background: #0d1424;
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 9px 11px;
}
.skill-card.matched { background: rgba(245, 196, 81, 0.12); border-color: var(--r5); }
.skill-row { display: flex; align-items: flex-start; gap: 9px; }
.sk-ico {
  width: 32px;
  height: 32px;
  object-fit: contain;
  flex-shrink: 0;
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.28);
  padding: 2px;
}
.skill-main { flex: 1; min-width: 0; }
.skill-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.sbadge { font-size: 10.5px; font-weight: 800; padding: 1px 6px; border-radius: 5px; }
.sb-ls { color: #ffd166; background: rgba(255, 209, 102, 0.16); border: 1px solid rgba(255, 209, 102, 0.4); }
.sb-lb { color: #ff6b9d; background: rgba(255, 107, 157, 0.16); border: 1px solid rgba(255, 107, 157, 0.4); }
.sb-act { color: #ff9f6e; background: rgba(255, 159, 110, 0.14); border: 1px solid rgba(255, 159, 110, 0.35); }
.sb-pas { color: #7ee2b8; background: rgba(126, 226, 184, 0.14); border: 1px solid rgba(126, 226, 184, 0.35); }
.sb-mw { color: #f0f6ff; background: rgba(240, 246, 255, 0.14); border: 1px solid rgba(240, 246, 255, 0.35); }
.sb-mb { color: #c8a2ff; background: rgba(200, 162, 255, 0.14); border: 1px solid rgba(200, 162, 255, 0.35); }
.sb-mg { color: #6ee7b7; background: rgba(110, 231, 183, 0.14); border: 1px solid rgba(110, 231, 183, 0.35); }
.sb-ml { color: #5ec8ff; background: rgba(94, 200, 255, 0.14); border: 1px solid rgba(94, 200, 255, 0.35); }
.sb-pot { color: #f5c451; background: rgba(245, 196, 81, 0.16); border: 1px solid rgba(245, 196, 81, 0.4); }
.tb-vc { color: #c8a2ff; background: rgba(200, 162, 255, 0.16); border: 1px solid rgba(200, 162, 255, 0.4); }
.skill-name { font-weight: 800; font-size: 13px; color: var(--text); }
.skill-mp { font-family: monospace; font-size: 11px; font-weight: 700; color: #72c4ff; }
.skill-cond { font-size: 11px; color: var(--muted); margin-left: auto; }
.skill-desc { margin-top: 5px; font-size: 12px; color: #d5e2fb; white-space: pre-line; line-height: 1.45; }
</style>
</head>
<body>
<header>
  <div class="container">
    <h1>FFBE 오프라인 한글판 — 소환(가챠) 테이블</h1>
    <div class="meta" id="meta-line"></div>
    <div class="notice">
      유닛을 클릭하면 SD 애니메이션(대기·공격·마법·리미트·승리), 능력치, 트마/슈트마 보상, <b>리더 스킬·LB·습득 스킬</b>, 출현 배너를 확인할 수 있습니다.
      초성 검색(예: <code>ㅁㅇㅍㄴ</code>), 다중 키워드(예: <code>화속성 내성</code>), 역할/스킬 효과 검색을 지원합니다.
    </div>
  </div>
</header>

<div class="controls">
  <div class="container">
    <div class="search-row">
      <input id="q" type="search" placeholder="유닛명(초성 가능), 스킬명·효과, 트마/슈트마, 역할, 배너명 검색... (예: 전체 감싸기, 화속성 내성, ㅁㅇㅍㄴ)">
      <button class="btn" id="btn-clear" onclick="clearSearch()">초기화</button>
    </div>
    <div class="search-meta-row">
      <div class="quick-examples">
        <span>추천 검색:</span>
        <button class="ex-chip" onclick="applyExample('전체 감싸기')">전체 감싸기</button>
        <button class="ex-chip" onclick="applyExample('화속성 내성')">화속성 내성</button>
        <button class="ex-chip" onclick="applyExample('3회 행동')">3회 행동</button>
        <button class="ex-chip" onclick="applyExample('리본')">리본</button>
        <button class="ex-chip" onclick="applyExample('전체 부활')">전체 부활</button>
        <button class="ex-chip" onclick="applyExample('ㅁㅇㅍㄴ')">ㅁㅇㅍㄴ</button>
      </div>
      <span style="display:inline-flex;align-items:center;gap:10px;flex-wrap:wrap;">
        <span class="preview-toggle-wrap">
          <span class="preview-lbl">미리보기:</span>
          <span class="view-toggle" id="preview-toggle">
            <button class="active" data-pm="max" onclick="setPreviewMode('max')">최종 진화형</button>
            <button data-pm="base" onclick="setPreviewMode('base')">소환 태생형</button>
          </span>
        </span>
        <span class="skills-status" id="skills-status">스킬 데이터 불러오는 중...</span>
      </span>
    </div>
    <div class="filter-stack">
      <div class="filter-row">
        <div class="pills" id="tab-pills">
          <button class="pill active" data-tab="all" onclick="setTab('all')">전체</button>
          <button class="pill" data-tab="ffbe" onclick="setTab('ffbe')">FFBE</button>
          <button class="pill" data-tab="ff_series" onclick="setTab('ff_series')">FF 시리즈</button>
          <button class="pill" data-tab="collaborations" onclick="setTab('collaborations')">콜라보</button>
        </div>
        <div class="pills" id="rar-pills">
          <button class="pill active" data-rar="all" onclick="setRar('all')">전체 등급</button>
          <button class="pill" data-rar="7" onclick="setRar('7')">NV</button>
          <button class="pill" data-rar="5" onclick="setRar('5')">★5</button>
          <button class="pill" data-rar="4" onclick="setRar('4')">★4</button>
          <button class="pill" data-rar="3" onclick="setRar('3')">★3</button>
        </div>
      </div>
      <div class="filter-subrow">
        <div class="pills" id="scope-pills">
          <button class="pill pill-sm active" data-scope="all" onclick="setScope('all')">검색범위: 전체</button>
          <button class="pill pill-sm" data-scope="name" onclick="setScope('name')">이름·배너</button>
          <button class="pill pill-sm" data-scope="skill" onclick="setScope('skill')">스킬·LB</button>
          <button class="pill pill-sm" data-scope="trust" onclick="setScope('trust')">트마·슈트마</button>
        </div>
        <div class="pills" id="role-pills">
          <button class="pill pill-sm active" data-role="all" onclick="setRole('all')">전체 역할</button>
          <button class="pill pill-sm" data-role="1" onclick="setRole('1')">물리공격</button>
          <button class="pill pill-sm" data-role="2" onclick="setRole('2')">마법공격</button>
          <button class="pill pill-sm" data-role="3" onclick="setRole('3')">물리방어</button>
          <button class="pill pill-sm" data-role="4" onclick="setRole('4')">마법방어</button>
          <button class="pill pill-sm" data-role="5" onclick="setRole('5')">회복</button>
          <button class="pill pill-sm" data-role="6" onclick="setRole('6')">지원</button>
          <button class="pill pill-sm" data-role="7" onclick="setRole('7')">방해</button>
          <button class="pill pill-sm" data-role="8" onclick="setRole('8')">만능</button>
        </div>
      </div>
    </div>
  </div>
</div>

<div class="container">
  <div class="summary-bar">
    <span id="result-count"></span>
    <span style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
      <span class="view-toggle" id="view-toggle">
        <button class="active" data-view="banners" onclick="setView('banners')">배너별 보기</button>
        <button data-view="units" onclick="setView('units')">유닛 도감</button>
      </span>
      <span id="banner-expand-btns" style="display:flex;gap:6px;">
        <button class="btn" onclick="toggleAll(true)">모두 펼치기</button>
        <button class="btn" onclick="toggleAll(false)">모두 접기</button>
      </span>
    </span>
  </div>
  <div id="quick-units"></div>
  <div class="banner-list" id="banner-list"></div>
</div>

<div class="modal-bg" id="unit-modal" onclick="onModalBackdrop(event)">
  <div class="modal" role="dialog" aria-modal="true">
    <div class="m-head">
      <div class="m-head-top">
        <div class="m-head-info">
          <div class="m-title" id="m-title"></div>
          <div class="m-sub" id="m-sub"></div>
        </div>
        <div class="m-head-actions">
          <button class="btn" id="btn-copy-link" onclick="copyUnitLink()">링크 복사</button>
          <button class="btn" onclick="closeUnit()">✕ 닫기</button>
        </div>
      </div>
      <div class="m-form-bar hidden" id="m-form-bar">
        <span id="m-bs-toggle"></span>
      </div>
    </div>
    <div class="m-body" id="m-body">
      <div class="m-hero">
        <div class="stage-col">
          <div class="stage">
            <div class="zoom-bar" id="zoom-bar">
              <button class="zoom-btn" data-z="1" onclick="setZoom(1)">1x</button>
              <button class="zoom-btn active" data-z="2" onclick="setZoom(2)">2x</button>
              <button class="zoom-btn" data-z="3" onclick="setZoom(3)">3x</button>
            </div>
            <img id="m-img" alt="">
            <div class="stage-note" id="m-stage-note"></div>
          </div>
          <div class="motion-bar" id="motion-bar"></div>
        </div>
        <div class="spec-col" id="m-specs-col"></div>
      </div>
      <div class="m-tabs" id="m-tabs"></div>
      <div class="m-section" id="m-tab-body" style="margin-top:12px;"></div>
    </div>
  </div>
</div>

<script id="gacha-data" type="application/json">__DATA_JSON__</script>
<script>
const DATA = JSON.parse(document.getElementById('gacha-data').textContent);
const TAB_LABELS = { ffbe: 'FFBE', ff_series: 'FF 시리즈', collaborations: '콜라보' };
const RAR_META = {
  7: { label: 'NV', cls: 'rb-nv' },
  6: { label: '★6', cls: 'rb-r6' },
  5: { label: '★5', cls: 'rb-r5' },
  4: { label: '★4', cls: 'rb-r4' },
  3: { label: '★3', cls: 'rb-r3' },
  2: { label: '★2', cls: 'rb-r12' },
  1: { label: '★1', cls: 'rb-r12' },
};
function rarityMeta(r, isNv) {
  if (isNv) return { label: 'NV', cls: 'rb-nv' };
  if (r === 7) return { label: '★7', cls: 'rb-r7' };
  return RAR_META[r] || { label: `★${r || '?'}`, cls: 'rb-r12' };
}
const ROLE_KO = {
  1: '물리공격', 2: '마법공격', 3: '물리방어', 4: '마법방어',
  5: '회복', 6: '지원', 7: '방해', 8: '만능',
};
const ROLE_ALIASES = {
  1: '물딜 물리딜러 어태커',
  2: '마딜 마법딜러 메이지',
  3: '물탱 물리탱커 탱커',
  4: '마탱 마법탱커 탱커',
  5: '힐러 회복러',
  6: '버퍼 서포터',
  7: '디버퍼 디버프',
  8: '하이브리드 올라운더',
};
const MAGIC_TYPE_META = {
  1: { label: '백마법', cls: 'sb-mw' },
  2: { label: '흑마법', cls: 'sb-mb' },
  3: { label: '녹마법', cls: 'sb-mg' },
  4: { label: '청마법', cls: 'sb-ml' },
};
const MOTIONS = [
  ['1idle', '대기'],
  ['standby', '전투대기'],
  ['2move', '이동'],
  ['3atk', '공격'],
  ['magicatk', '마법'],
  ['limitatk', '리미트'],
  ['win', '승리'],
];
const SPRITE_BASE = 'https://raw.githubusercontent.com/arandooku/ffbe-sprites/main';
const EQUIP_ICON_BASE = 'https://raw.githubusercontent.com/lyrgard/ffbeEquip/master/static/img/icons/equipments';
const ABILITY_ICON_BASE = 'https://raw.githubusercontent.com/lyrgard/ffbeEquip/master/static/img/items';
const ICON_BASE = 'https://raw.githubusercontent.com/lyrgard/ffbeEquip/master/static/img/icons';
const LOCAL_SPRITES = new Set(DATA.local_sprites || []);
const LOCAL_MOTIONS = new Set(DATA.local_motions || []);
const NO_WIN_MOTION = new Set(DATA.no_win_motion || []);
const GIF_REMAP = DATA.gif_remap || {};
const NO_GIF = new Set(DATA.no_gif || []);
const EQUIP_ICON_FILES = {
  1:'dagger',2:'sword',3:'greatSword',4:'katana',5:'staff',6:'rod',7:'bow',8:'axe',
  9:'hammer',10:'spear',11:'harp',12:'whip',13:'throwing',14:'gun',15:'mace',16:'fist',
  30:'lightShield',31:'heavyShield',40:'hat',41:'helm',50:'clothes',51:'lightArmor',
  52:'heavyArmor',53:'robe',60:'accessory',
};
const CHO = ['ㄱ','ㄲ','ㄴ','ㄷ','ㄸ','ㄹ','ㅁ','ㅂ','ㅃ','ㅅ','ㅆ','ㅇ','ㅈ','ㅉ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ'];
const TRIBE_KO = {1:'야수',2:'조류',3:'수서',4:'악마',5:'인간',6:'기계',7:'드래곤',8:'정령',9:'곤충',10:'암석',11:'식물',12:'사령'};
const GENDER_KO = {1:'남성',2:'여성',0:'불명'};
const ELEM_NAMES = ['화','빙','뇌','수','풍','토','광','암'];
const AILM_NAMES = ['독','암흑','수면','침묵','마비','혼란','질병','석화'];

let activeTab = 'all';
let activeRar = 'all';
let activeRole = 'all';
let searchScope = 'all';
let viewMode = 'banners';
let previewMode = 'max';
let query = '';
let quickLimit = 48;
const expanded = new Set();
let collapsed = new Set();
let lastAutoOpenIds = new Set();

let currentUid = null;
let currentForm = 'base';
let currentMotion = '1idle';
let autoSlbMotion = false;
let currentZoom = 2;
let stageReqSeq = 0;
let modalMainTab = 'skills';
let modalSkillTab = 'all';
let modalSkillQuery = '';

{
  const t1 = DATA.banners.filter(b => (b.tier || 1) === 1).length;
  const t2 = DATA.banners.filter(b => (b.tier || 1) === 2).length;
  document.getElementById('meta-line').innerHTML =
    `<span>총 배너: <b>${DATA.banner_count}개</b> (대표 ${t1} · 세부 ${t2})</span>` +
    `<span>수록 유닛: <b>${DATA.unit_count.toLocaleString()}종</b></span>` +
    `<span>갱신: <b>${DATA.built_at}</b></span>`;
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function norm(s) {
  return String(s || '').toLowerCase().replace(/\\s+/g, '');
}

function chosung(s) {
  let out = '';
  for (const ch of String(s || '')) {
    const code = ch.charCodeAt(0);
    if (code >= 0xAC00 && code <= 0xD7A3) {
      out += CHO[Math.floor((code - 0xAC00) / 588)];
    } else if (code >= 0x3131 && code <= 0x314E) {
      out += ch;
    }
  }
  return out;
}

function isChosungToken(tok) {
  return /^[ㄱ-ㅎ]+$/.test(tok);
}

function unitInfo(uid) {
  return DATA.units[uid] || [uid, '', 0, 0, [0, 0, 0, 0, 0, 0], '', '', '', [], null, null, {}];
}

function tokenize(q) {
  return String(q || '').trim().toLowerCase().split(/\\s+/).filter(Boolean);
}

function tokenMatchesField(tok, normStr, choStr) {
  if (!tok) return true;
  if (isChosungToken(tok)) return !!choStr && choStr.includes(tok);
  return !!normStr && normStr.includes(tok);
}

const UNIT_IDX = Object.create(null);
const UNIT_META = Object.create(null);

function buildBaseIndex() {
  const rewards = DATA.rewards || {};
  const vcs = DATA.vcs || {};
  const subcats = DATA.subcats || {};
  for (const uid of Object.keys(DATA.units)) {
    const [ko, jp, rar, , , tmrKey, stmrKey, series, roles, lb, ls, ext] = unitInfo(uid);
    const e = ext || {};
    const mx = e.max || null;
    const bs = (mx && mx.bs) ? mx.bs : (e.bs || null);
    const allRoles = new Set(roles || []);
    if (mx && Array.isArray(mx.rls)) mx.rls.forEach(r => allRoles.add(r));
    if (bs && Array.isArray(bs.r)) bs.r.forEach(r => allRoles.add(r));
    const roleStr = [...allRoles].map(r => (ROLE_KO[r] || '') + ' ' + (ROLE_ALIASES[r] || '')).join(' ');
    const catIdSet = new Set(e.ct || []);
    if (mx && Array.isArray(mx.ct)) mx.ct.forEach(cid => catIdSet.add(cid));
    const catList = [...catIdSet].map(cid => subcats[cid] || cid);
    const catStr = catList.join(' ');
    const tribeStr = TRIBE_KO[e.tr] || '';

    const tmr = tmrKey ? rewards[tmrKey] : null;
    const stmr = stmrKey ? rewards[stmrKey] : null;
    const vcId = e.vc ? String(e.vc).split(':')[0] : '';
    const vc = vcId ? vcs[vcId] : null;

    const trustParts = [];
    if (tmr) trustParts.push(tmr[0], tmr[1] || '', tmr[2] || '', ...(tmr[3] || []));
    if (stmr) trustParts.push(stmr[0], stmr[1] || '', stmr[2] || '', ...(stmr[3] || []));
    if (vc) trustParts.push(vc[0], vc[1] || '', ...(vc[2] || []));
    const trustText = trustParts.join(' ');

    const lbList = [lb, mx ? mx.lb : null, bs ? bs.lb : null].filter(Boolean);
    const lbName = lbList.map(x => x[0] || '').filter(Boolean).join(' ');
    const lbExp = lbList.map(x => x[1] || '').filter(Boolean).join(' ');
    const lsList = [ls, mx ? mx.ls : null].filter(Boolean);
    const lsName = lsList.map(x => x[0] || '').filter(Boolean).join(' ');
    const lsExp = lsList.map(x => x[1] || '').filter(Boolean).join(' ');
    const allIds = [uid, mx ? mx.id : '', bs ? bs.id : ''].filter(Boolean).join(' ').toLowerCase();

    UNIT_IDX[uid] = {
      uid: allIds,
      koNorm: norm(ko),
      koCho: chosung(ko),
      jpNorm: norm(jp),
      roleNorm: norm(roleStr + ' ' + tribeStr),
      allRoles,
      catNorm: norm(catStr),
      catCho: chosung(catStr),
      catList,
      tmrNameNorm: norm(tmr ? tmr[0] : ''),
      tmrNameCho: chosung(tmr ? tmr[0] : ''),
      stmrNameNorm: norm(stmr ? stmr[0] : ''),
      stmrNameCho: chosung(stmr ? stmr[0] : ''),
      vcNameNorm: norm(vc ? vc[0] : ''),
      vcNameCho: chosung(vc ? vc[0] : ''),
      trustNorm: norm(trustText),
      trustCho: chosung(trustText),
      lbNameNorm: norm(lbName),
      lbNameCho: chosung(lbName),
      lbExpNorm: norm(lbExp),
      lsNameNorm: norm(lsName),
      lsNameCho: chosung(lsName),
      lsExpNorm: norm(lsExp),
      skNameNorm: '',
      skNameCho: '',
      skExpNorm: '',
      skEntries: null,
      series: series || '',
      bsSeries: bs ? (bs.ser || '') : '',
      bsIsSlb: !!(bs && bs.slb),
    };
    UNIT_META[uid] = { tabs: new Set(), rarities: new Set(), bannerCount: 0, maxRarity: rar || 0 };
  }

  for (const b of DATA.banners) {
    for (const [uid, r] of b.native) {
      const m = UNIT_META[uid];
      if (m) {
        m.tabs.add(b.tab);
        m.rarities.add(String(r));
        m.bannerCount++;
        if (r > m.maxRarity) m.maxRarity = r;
      }
    }
    for (const [uid, r] of b.filler) {
      const m = UNIT_META[uid];
      if (m) {
        m.tabs.add(b.tab);
        m.rarities.add(String(r));
        m.bannerCount++;
        if (r > m.maxRarity) m.maxRarity = r;
      }
    }
  }
}

function buildSkillIndex() {
  const sk = window.GACHA_SKILLS;
  if (!sk) return;
  const ab = sk.ab || {};
  const mg = sk.mg || {};
  const us = sk.us || {};
  for (const uid of Object.keys(UNIT_IDX)) {
    const idx = UNIT_IDX[uid];
    const names = [];
    const exps = [];
    const entries = [];
    const collect = (ser, isBs) => {
      if (!ser) return;
      const list = us[ser] || [];
      for (const [kind, sid] of list) {
        const row = kind === 1 ? mg[sid] : ab[sid];
        if (!row) continue;
        const sName = row[0] || '';
        const sExp = row[1] || '';
        names.push(sName);
        if (sExp) exps.push(sExp);
        entries.push([sName, sExp, norm(sName), chosung(sName), norm(sExp), isBs]);
      }
    };
    collect(idx.series, false);
    if (idx.bsSeries && idx.bsSeries !== idx.series) collect(idx.bsSeries, true);
    const nameStr = names.join(' ');
    idx.skNameNorm = norm(nameStr);
    idx.skNameCho = chosung(nameStr);
    idx.skExpNorm = norm(exps.join(' '));
    idx.skEntries = entries;
  }
  const stEl = document.getElementById('skills-status');
  if (stEl) {
    const total = Object.keys(ab).length + Object.keys(mg).length;
    stEl.textContent = `스킬 ${total.toLocaleString()}종 검색 준비됨`;
    stEl.classList.add('ready');
  }
}

window.__onSkillsLoaded = function() {
  buildSkillIndex();
  if (query.trim()) render();
  if (currentUid) {
    renderModalTabs(currentUid);
    if (modalMainTab === 'skills') renderModalTabBody(currentUid);
  }
};

buildBaseIndex();
if (window.GACHA_SKILLS) buildSkillIndex();

function snip(s, maxLen = 58) {
  const t = String(s || '').replace(/\\s+/g, ' ').trim();
  return t.length > maxLen ? t.slice(0, maxLen) + '...' : t;
}

function searchUnit(uid, tokens, scope) {
  if (!tokens.length) return { matched: true, score: 0, reason: '' };
  const idx = UNIT_IDX[uid];
  if (!idx) return { matched: false, score: 0, reason: '' };
  const [ko, , , , , tmrKey, stmrKey, , , lb, ls] = unitInfo(uid);
  const rewards = DATA.rewards || {};
  const allowName = scope === 'all' || scope === 'name';
  const allowSkill = scope === 'all' || scope === 'skill';
  const allowTrust = scope === 'all' || scope === 'trust';

  let totalScore = 0;
  let bestReason = '';
  let bestReasonScore = -1;

  for (const rawTok of tokens) {
    const tok = rawTok.replace(/\\s+/g, '');
    let tokScore = 0;
    let tokReason = '';

    if (allowName) {
      if (idx.uid.includes(tok)) {
        tokScore = Math.max(tokScore, 95);
        tokReason = `ID: ${uid}`;
      }
      if (tokenMatchesField(tok, idx.koNorm, idx.koCho)) {
        const sc = idx.koNorm === tok ? 120 : (idx.koNorm.startsWith(tok) ? 105 : 90);
        if (sc > tokScore) { tokScore = sc; tokReason = ''; }
      }
      if (!isChosungToken(tok) && idx.jpNorm.includes(tok)) {
        if (85 > tokScore) { tokScore = 85; tokReason = ''; }
      }
      if (!isChosungToken(tok) && idx.roleNorm.includes(tok)) {
        if (70 > tokScore) { tokScore = 70; tokReason = '역할/종족 일치'; }
      }
      if (tokenMatchesField(tok, idx.catNorm, idx.catCho)) {
        if (65 > tokScore) {
          tokScore = 65;
          const cHit = idx.catList.find(c => tokenMatchesField(tok, norm(c), chosung(c)));
          tokReason = cHit ? `카테고리: ${cHit}` : '카테고리 일치';
        }
      }
    }

    if (allowTrust) {
      if (tokenMatchesField(tok, idx.tmrNameNorm, idx.tmrNameCho)) {
        if (75 > tokScore) {
          tokScore = 75;
          const t = rewards[tmrKey];
          tokReason = t ? `TMR: ${t[0]}` : 'TMR 일치';
        }
      } else if (tokenMatchesField(tok, idx.stmrNameNorm, idx.stmrNameCho)) {
        if (75 > tokScore) {
          tokScore = 75;
          const s = rewards[stmrKey];
          tokReason = s ? `STMR: ${s[0]}` : 'STMR 일치';
        }
      } else if (tokenMatchesField(tok, idx.vcNameNorm, idx.vcNameCho)) {
        if (72 > tokScore) {
          const ext = unitInfo(uid)[11] || {};
          const vcId = ext.vc ? String(ext.vc).split(':')[0] : '';
          const vc = vcId ? (DATA.vcs || {})[vcId] : null;
          tokScore = 72;
          tokReason = vc ? `비전 카드: ${vc[0]}` : '비전 카드 일치';
        }
      } else if (tokenMatchesField(tok, idx.trustNorm, idx.trustCho)) {
        if (52 > tokScore) {
          tokScore = 52;
          const t = rewards[tmrKey];
          const s = rewards[stmrKey];
          const ext = unitInfo(uid)[11] || {};
          const vcId = ext.vc ? String(ext.vc).split(':')[0] : '';
          const vc = vcId ? (DATA.vcs || {})[vcId] : null;
          if (t && norm([t[0], t[1], t[2], ...(t[3]||[])].join(' ')).includes(tok)) {
            tokReason = `TMR 효과: ${t[0]}`;
          } else if (s && norm([s[0], s[1], s[2], ...(s[3]||[])].join(' ')).includes(tok)) {
            tokReason = `STMR 효과: ${s[0]}`;
          } else if (vc) {
            tokReason = `비전 카드 효과: ${vc[0]}`;
          } else {
            tokReason = '트마/슈트마/VC 효과';
          }
        }
      }
    }

    if (allowSkill) {
      if (tokenMatchesField(tok, idx.lsNameNorm, idx.lsNameCho)) {
        const lsObj = (unitInfo(uid)[11] && unitInfo(uid)[11].max && unitInfo(uid)[11].max.ls) || ls;
        if (68 > tokScore) { tokScore = 68; tokReason = lsObj ? `리더 스킬: ${lsObj[0]}` : '리더 스킬'; }
      } else if (!isChosungToken(tok) && idx.lsExpNorm.includes(tok)) {
        const lsObj = (unitInfo(uid)[11] && unitInfo(uid)[11].max && unitInfo(uid)[11].max.ls) || ls;
        if (56 > tokScore) { tokScore = 56; tokReason = lsObj ? `리더 스킬: ${lsObj[0]} — ${snip(lsObj[1], 42)}` : '리더 스킬 효과'; }
      }

      if (tokenMatchesField(tok, idx.lbNameNorm, idx.lbNameCho)) {
        const lbObj = (unitInfo(uid)[11] && unitInfo(uid)[11].max && unitInfo(uid)[11].max.lb) || lb;
        if (66 > tokScore) { tokScore = 66; tokReason = lbObj ? `LB: ${lbObj[0]}` : 'LB'; }
      } else if (!isChosungToken(tok) && idx.lbExpNorm.includes(tok)) {
        const lbObj = (unitInfo(uid)[11] && unitInfo(uid)[11].max && unitInfo(uid)[11].max.lb) || lb;
        if (54 > tokScore) { tokScore = 54; tokReason = lbObj ? `LB: ${lbObj[0]} — ${snip(lbObj[1], 42)}` : 'LB 효과'; }
      }

      if (idx.skEntries) {
        const bsTag = idx.bsIsSlb ? '[SLB] ' : '[BS] ';
        if (tokenMatchesField(tok, idx.skNameNorm, idx.skNameCho)) {
          if (64 > tokScore) {
            tokScore = 64;
            const hit = idx.skEntries.find(e => tokenMatchesField(tok, e[2], e[3]));
            tokReason = hit ? `${hit[5] ? bsTag : ''}스킬: ${hit[0]}` : '습득 스킬';
          }
        } else if (!isChosungToken(tok) && idx.skExpNorm.includes(tok)) {
          if (50 > tokScore) {
            tokScore = 50;
            const hit = idx.skEntries.find(e => e[4].includes(tok));
            tokReason = hit ? `${hit[5] ? bsTag : ''}스킬: ${hit[0]} — ${snip(hit[1], 44)}` : '스킬 효과';
          }
        }
      }
    }

    if (tokScore === 0) return { matched: false, score: 0, reason: '' };
    totalScore += tokScore;
    if (tokReason && tokScore > bestReasonScore) {
      bestReasonScore = tokScore;
      bestReason = tokReason;
    }
  }
  return { matched: true, score: totalScore, reason: bestReason };
}

function unitMatchesRole(uid, roleFilter) {
  if (roleFilter === 'all') return true;
  const idx = UNIT_IDX[uid];
  if (idx && idx.allRoles) return idx.allRoles.has(Number(roleFilter));
  const roles = unitInfo(uid)[8] || [];
  return roles.includes(Number(roleFilter));
}

function bannerMatchesTokens(b, tokens) {
  if (!tokens.length) return false;
  const bNorm = norm(b.name) + ' ' + norm(b.id) + ' ' + norm(b.description || '');
  const bCho = chosung(b.name) + ' ' + chosung(b.description || '');
  return tokens.every(t => tokenMatchesField(t, bNorm, bCho));
}

function fmtRate(pct) {
  if (pct >= 1) return pct.toFixed(2) + '%';
  if (pct >= 0.01) return pct.toFixed(3) + '%';
  return pct.toFixed(4) + '%';
}

function spriteUrl(uid) {
  if (LOCAL_SPRITES.has(uid)) return `sprites/${uid}.webp`;
  return `${SPRITE_BASE}/unit_illustrations/unit_ills_${uid}.png`;
}

function motionGifUrl(uid, motion) {
  if (LOCAL_MOTIONS.has(uid)) return `motions/${uid}_${motion}.webp`;
  const gid = GIF_REMAP[uid] || uid;
  return `${SPRITE_BASE}/animated_gifs/unit_${gid}_${motion}_opac.gif`;
}

function abilityIconUrl(ico) {
  if (!ico) return '';
  if (typeof ico === 'number') return `${ABILITY_ICON_BASE}/ability_${ico}.png`;
  if (typeof ico === 'string') return ico.startsWith('icons/') ? ico : `${ABILITY_ICON_BASE}/${ico}`;
  return '';
}

function onSpriteError(img, uid) {
  if (!img.dataset.fb) {
    img.dataset.fb = '1';
    const gid = GIF_REMAP[uid] || uid;
    img.src = `${SPRITE_BASE}/unit_icons/unit_icon_${gid}.png`;
  } else {
    img.style.display = 'none';
  }
}

function tierBadges(tiers) {
  const out = [];
  if (tiers.nv) out.push(`<span class="rbadge rb-nv">NV ${tiers.nv}%</span>`);
  if (tiers.r5) out.push(`<span class="rbadge rb-r5">★5 ${tiers.r5}%</span>`);
  if (tiers.r34) out.push(`<span class="rbadge rb-r34">★3~4 ${tiers.r34}%</span>`);
  if (tiers.r12) out.push(`<span class="rbadge rb-r12">★1~2 ${tiers.r12}%</span>`);
  return out.join('');
}

function roleBadgesHtml(roles) {
  if (!Array.isArray(roles) || !roles.length) return '';
  return roles.map(r => `<span class="role-tag">${esc(ROLE_KO[r] || r)}</span>`).join('');
}

function formBadgeHtml(bsObj) {
  if (!bsObj || !bsObj.id) return '';
  return bsObj.slb
    ? '<span class="fbadge fb-slb" title="슈퍼 리미트 버스트 (기본 외형 동일 · LB 강화)">SLB</span>'
    : '<span class="fbadge fb-bs" title="브레이브 시프트 (변신)">BS</span>';
}

function getDisplayForm(uid) {
  const info = unitInfo(uid);
  const ext = info[11] || {};
  const mx = ext.max || null;
  const isMax = previewMode === 'max' && !!mx;
  return {
    dispUid: isMax ? mx.id : uid,
    dispRar: isMax ? mx.r : (info[2] || 0),
    dispNv: isMax ? !!mx.nv : (info[2] >= 7 && !mx),
    dispMaxLv: isMax ? (mx.lv || 0) : (info[3] || 0),
    dispStats: isMax ? (mx.st || info[4]) : (info[4] || [0, 0, 0, 0, 0, 0]),
    dispRoles: isMax ? (mx.rls && mx.rls.length ? mx.rls : (info[8] || [])) : (info[8] || []),
    activeBs: isMax ? (mx.bs || null) : (mx ? null : (ext.bs || null)),
    hasMax: !!mx,
    isMax,
    mx,
  };
}

function cardRarityBadgeHtml(uid, dropRar, includeSingle) {
  const info = unitInfo(uid);
  const ext = info[11] || {};
  const mx = ext.max || null;
  const r0 = dropRar || info[2] || 0;
  if (previewMode === 'max' && mx) {
    const baseLbl = `★${r0}`;
    const maxMeta = rarityMeta(mx.r, !!mx.nv);
    return `<span class="rbadge ${maxMeta.cls}">${baseLbl} → ${maxMeta.label}</span>`;
  }
  if (!includeSingle) return '';
  const m = rarityMeta(r0, r0 >= 7 && !mx);
  return `<span class="rbadge ${m.cls}">${m.label}</span>`;
}

function fmtCardStats(stats, maxLv) {
  if (!Array.isArray(stats) || !stats.some(v => v > 0)) return '';
  const sub = [
    ['공', Number(stats[2] || 0)],
    ['방', Number(stats[3] || 0)],
    ['마', Number(stats[4] || 0)],
    ['정', Number(stats[5] || 0)],
  ].sort((a, b) => b[1] - a[1]).slice(0, 2);
  const lvPart = maxLv ? `Lv.${maxLv} · ` : '';
  return `${lvPart}HP ${Number(stats[0] || 0).toLocaleString()} · ${sub[0][0]} ${sub[0][1]} · ${sub[1][0]} ${sub[1][1]}`;
}

function renderUnitGroup(entries, tokens, rarFilter) {
  const byRar = new Map();
  for (const [uid, r, pct] of entries) {
    if (rarFilter !== 'all' && String(r) !== rarFilter) continue;
    if (!unitMatchesRole(uid, activeRole)) continue;
    if (!byRar.has(r)) byRar.set(r, []);
    byRar.get(r).push([uid, pct]);
  }
  const rars = [...byRar.keys()].sort((a, b) => b - a);
  if (!rars.length) return '';
  return rars.map(r => {
    const meta = RAR_META[r] || { label: `★${r}`, cls: 'rb-r12' };
    const list = byRar.get(r);
    const sumPct = list.reduce((acc, x) => acc + x[1], 0);
    const itemsHtml = list.map(([uid, pct]) => {
      const [ko, jp] = unitInfo(uid);
      const df = getDisplayForm(uid);
      const hit = tokens.length > 0 && searchUnit(uid, tokens, searchScope).matched;
      const evoBadge = cardRarityBadgeHtml(uid, r, false);
      const bsBadge = formBadgeHtml(df.activeBs);
      const stLine = fmtCardStats(df.dispStats, df.dispMaxLv);
      return `<div class="u-item${hit ? ' matched' : ''}" onclick="openUnit('${esc(uid)}')">
        <img class="u-sprite" loading="lazy" decoding="async" src="${spriteUrl(df.dispUid)}" alt="" onerror="onSpriteError(this,'${esc(df.dispUid)}')">
        <div class="u-name" title="${esc(ko)}">
          <div class="u-top">${evoBadge}${bsBadge}<span class="u-name-txt">${esc(ko)}</span></div>
          ${jp ? `<span class="u-jp">${esc(jp)}</span>` : ''}
          ${stLine ? `<span class="u-stats">${esc(stLine)}</span>` : ''}
        </div>
        <div class="u-right"><span class="u-rate">${fmtRate(pct)}</span><span>${esc(df.dispUid)}</span></div>
      </div>`;
    }).join('');
    return `<div class="r-group">
      <div class="r-group-head"><span class="rbadge ${meta.cls}">${meta.label}</span><span>${list.length}명 (합계 ${sumPct.toFixed(2)}%)</span></div>
      <div class="unit-grid">${itemsHtml}</div>
    </div>`;
  }).join('');
}

function renderBody(b, tokens, rarFilter) {
  const nativeHtml = renderUnitGroup(b.native, tokens, rarFilter);
  const noNativeStructural = b.native.length === 0;
  const nativeHidden = !noNativeStructural && !nativeHtml;
  let fillerHtml = '';
  if (b.filler.length) {
    const fSum = b.filler.reduce((acc, x) => acc + x[2], 0);
    const fInner = renderUnitGroup(b.filler, tokens, rarFilter);
    if (fInner) {
      const openAttr = (noNativeStructural || nativeHidden || (tokens.length && b.filler.some(([uid]) => unitMatchesRole(uid, activeRole) && searchUnit(uid, tokens, searchScope).matched))) ? ' open' : '';
      fillerHtml = `<details class="filler-box"${openAttr}>
        <summary>공용 ★3~4 베이스 풀 ${b.filler.length}종 (합계 ${fSum.toFixed(2)}%)</summary>
        <div style="margin-top:8px;">${fInner}</div>
      </details>`;
    }
  }
  const fillerNote = noNativeStructural ? '<div class="filler-note">자체 유닛 없이 공용 풀만 제공하는 배너입니다.</div>' : '';
  const filteredNote = nativeHidden ? '<div class="empty" style="padding:12px;">선택한 조건에 해당하는 자체 유닛이 없습니다.</div>' : '';
  return (nativeHtml || fillerNote || filteredNote) + fillerHtml;
}

function collectMatchingUnits(tokens) {
  const results = [];
  for (const uid of Object.keys(DATA.units)) {
    const m = UNIT_META[uid];
    if (!m) continue;
    if (activeTab !== 'all' && !m.tabs.has(activeTab)) continue;
    if (activeRar !== 'all' && !m.rarities.has(activeRar)) continue;
    if (!unitMatchesRole(uid, activeRole)) continue;
    const res = searchUnit(uid, tokens, searchScope);
    if (!res.matched) continue;
    results.push({ uid, score: res.score, reason: res.reason, maxRarity: m.maxRarity, bannerCount: m.bannerCount });
  }
  results.sort((a, b) => (b.score - a.score) || (b.maxRarity - a.maxRarity) || (b.bannerCount - a.bannerCount) || a.uid.localeCompare(b.uid));
  return results;
}

function renderQuickUnits(results, isDexMode) {
  const wrap = document.getElementById('quick-units');
  if (!isDexMode && !query.trim() && activeRole === 'all') {
    wrap.innerHTML = '';
    return;
  }
  if (!results.length) {
    wrap.innerHTML = isDexMode
      ? '<div class="empty">조건에 맞는 유닛이 없습니다.</div>'
      : '';
    return;
  }
  const shown = results.slice(0, quickLimit);
  const title = isDexMode
    ? `유닛 도감 (${results.length.toLocaleString()}명)`
    : `유닛 바로보기 (${results.length.toLocaleString()}명 일치 — 클릭하여 상세·스킬 확인)`;

  const cardsHtml = shown.map(({ uid, reason }) => {
    const [ko, jp, rarity] = unitInfo(uid);
    const df = getDisplayForm(uid);
    const rBadge = cardRarityBadgeHtml(uid, rarity, true);
    const bsBadge = formBadgeHtml(df.activeBs);
    const stLine = fmtCardStats(df.dispStats, df.dispMaxLv);
    return `<div class="qu-card" onclick="openUnit('${esc(uid)}')">
      <img class="u-sprite" loading="lazy" decoding="async" src="${spriteUrl(df.dispUid)}" alt="" onerror="onSpriteError(this,'${esc(df.dispUid)}')">
      <div class="qu-info">
        <div class="qu-top">
          ${rBadge}
          ${bsBadge}
          <span class="qu-name">${esc(ko)}</span>
          ${roleBadgesHtml(df.dispRoles)}
        </div>
        <div class="qu-sub">${jp ? esc(jp) + ' · ' : ''}ID: ${esc(df.dispUid)}</div>
        ${stLine ? `<div class="u-stats">${esc(stLine)}</div>` : ''}
        ${reason ? `<div class="qu-reason">${esc(reason)}</div>` : ''}
      </div>
    </div>`;
  }).join('');

  const moreBtn = results.length > shown.length
    ? `<div class="more-btn-wrap"><button class="btn" onclick="showMoreUnits()">더 보기 (${shown.length} / ${results.length})</button></div>`
    : '';

  wrap.innerHTML = `<div class="quick-units-wrap">
    <div class="quick-units-head"><span>${title}</span></div>
    <div class="qu-grid">${cardsHtml}</div>
    ${moreBtn}
  </div>`;
}

function showMoreUnits() {
  quickLimit += 60;
  render();
}

const BANNER_BY_ID = Object.create(null);
const CHILDREN_BY_PARENT = Object.create(null);
for (const b of DATA.banners) {
  BANNER_BY_ID[b.id] = b;
  if (b.parent_id && (b.tier || 1) === 2) {
    if (!CHILDREN_BY_PARENT[b.parent_id]) CHILDREN_BY_PARENT[b.parent_id] = [];
    CHILDREN_BY_PARENT[b.parent_id].push(b);
  }
}
const TIER1_COUNT = DATA.banners.filter(b => (b.tier || 1) === 1).length;
const TIER2_COUNT = DATA.banners.filter(b => (b.tier || 1) === 2).length;
let lastVisibleIds = new Set();

function bannerChildren(b) {
  return CHILDREN_BY_PARENT[b.id] || [];
}

function topLevelBanners() {
  return DATA.banners.filter(b => {
    if ((b.tier || 1) === 1) return true;
    return !b.parent_id || !BANNER_BY_ID[b.parent_id];
  });
}

function bannerCardHtml(b, opts) {
  const isSub = !!opts.isSub;
  const isOpen = !!opts.isOpen;
  const showBody = isOpen && opts.allowBody !== false;
  const tabName = TAB_LABELS[b.tab] || b.tab;
  const kids = CHILDREN_BY_PARENT[b.id] || [];
  const hasKids = !isSub && (b.has_children || kids.length > 0);
  const thumbHtml = b.img
    ? `<img class="card-banner-thumb" loading="lazy" src="${esc(b.img)}" alt="" onerror="this.style.display='none'">`
    : '';
  const specialBadge = b.special_slot ? '<span class="badge-special">특수 상시</span>' : '';
  const childCount = opts.childCount != null ? opts.childCount : kids.length;
  let childrenBadge = '';
  if (hasKids && childCount > 0) {
    childrenBadge = childCount < kids.length
      ? `<span class="badge-children">세부 배너 ${childCount}/${kids.length}개</span>`
      : `<span class="badge-children">세부 배너 ${childCount}개</span>`;
  }
  const tierBadge = (isSub || (b.tier || 1) === 2) ? '<span class="badge-tier2">세부</span>' : '';
  const ticketHtml = b.ticket_group_id != null
    ? `<span class="ticket-tag" title="티켓 그룹 #${esc(b.ticket_group_id)}">티켓 #${esc(b.ticket_group_id)}</span>`
    : '';
  const descHtml = b.description ? `<div class="banner-desc">${esc(b.description)}</div>` : '';
  const bodyHtml = showBody ? `<div class="card-body">${renderBody(b, opts.tokens, opts.rarFilter)}</div>` : '';
  const subHtml = opts.subHtml ? `<div class="sub-banners">${opts.subHtml}</div>` : '';
  return `<div class="card${isSub ? ' sub-card' : ''}${b.special_slot ? ' is-special' : ''}" id="card-${esc(b.id)}">
    <div class="card-head" onclick="toggleCard('${esc(b.id)}')">
      ${thumbHtml}
      <div class="card-title-wrap">
        <div class="card-title">
          <span class="tab-tag">${esc(tabName)}</span>
          ${tierBadge}
          <span>${esc(b.name)}</span>
          <span class="bid">#${esc(b.id)}</span>
          ${specialBadge}${childrenBadge}
        </div>
        <div class="card-sub">
          <span class="badges">${tierBadges(b.tiers)}</span>
          <span>자체 ${b.native.length}명${b.filler.length ? ` + 공용 ${b.filler.length}명` : ''}</span>
          <span>${esc(b.cost)}</span>
          ${ticketHtml}
        </div>
      </div>
      <span class="chev">${isOpen ? '▲ 접기' : '▼ 펼치기'}</span>
    </div>
    ${descHtml}
    ${bodyHtml}
    ${subHtml}
  </div>`;
}

function render() {
  const tokens = tokenize(query);
  const isDexMode = viewMode === 'units';
  document.getElementById('banner-expand-btns').style.display = isDexMode ? 'none' : 'flex';

  const unitResults = (isDexMode || tokens.length || activeRole !== 'all')
    ? collectMatchingUnits(tokens)
    : [];
  renderQuickUnits(unitResults, isDexMode);

  const listEl = document.getElementById('banner-list');
  if (isDexMode) {
    document.getElementById('result-count').textContent =
      `유닛 도감: ${unitResults.length.toLocaleString()} / ${DATA.unit_count.toLocaleString()}종`;
    listEl.innerHTML = '';
    return;
  }

  const allowBannerName = searchScope === 'all' || searchScope === 'name';
  const entryMatch = (e) => (activeRar === 'all' || String(e[1]) === activeRar) && unitMatchesRole(e[0], activeRole);
  const matchesBanner = b => {
    if (activeTab !== 'all' && b.tab !== activeTab) return false;
    if (!b.native.some(entryMatch) && !b.filler.some(entryMatch)) return false;
    if (!tokens.length) return true;
    if (allowBannerName && bannerMatchesTokens(b, tokens)) return true;
    return b.native.some(e => entryMatch(e) && searchUnit(e[0], tokens, searchScope).matched) ||
           b.filler.some(e => entryMatch(e) && searchUnit(e[0], tokens, searchScope).matched);
  };
  const matchedIds = new Set(DATA.banners.filter(matchesBanner).map(b => b.id));
  const hasFilter = tokens.length > 0 || activeRar !== 'all' || activeRole !== 'all' || activeTab !== 'all';
  const unitHit = b => tokens.length > 0 && (
    b.native.some(e => entryMatch(e) && searchUnit(e[0], tokens, searchScope).matched) ||
    b.filler.some(e => entryMatch(e) && searchUnit(e[0], tokens, searchScope).matched)
  );

  const htmlParts = [];
  const toggleIds = new Set();
  const autoOpenIds = new Set();
  let matchedTopCount = 0;
  let matchedSubCount = 0;
  for (const top of topLevelBanners()) {
    const kidsAll = bannerChildren(top);
    const kidsMatched = kidsAll.filter(c => matchedIds.has(c.id));
    const topMatched = matchedIds.has(top.id);
    if (!topMatched && !kidsMatched.length) continue;
    const kidsToRender = hasFilter ? kidsMatched : kidsAll;
    const parentAutoOpen = unitHit(top) || (tokens.length > 0 && kidsMatched.length > 0) || (!topMatched && kidsMatched.length > 0);
    if (parentAutoOpen) autoOpenIds.add(top.id);
    const parentOpen = !collapsed.has(top.id) && (expanded.has(top.id) || parentAutoOpen);
    toggleIds.add(top.id);
    matchedTopCount += 1;
    matchedSubCount += kidsToRender.length;
    for (const c of kidsToRender) {
      toggleIds.add(c.id);
      if (unitHit(c)) autoOpenIds.add(c.id);
    }
    let subHtml = '';
    if (parentOpen && kidsToRender.length) {
      subHtml = kidsToRender.map(c => {
        const cAutoOpen = autoOpenIds.has(c.id);
        const cOpen = !collapsed.has(c.id) && (expanded.has(c.id) || cAutoOpen);
        return bannerCardHtml(c, { isSub: true, isOpen: cOpen, tokens, rarFilter: activeRar });
      }).join('');
    }
    htmlParts.push(bannerCardHtml(top, {
      isSub: false,
      isOpen: parentOpen,
      allowBody: topMatched,
      tokens,
      rarFilter: activeRar,
      childCount: kidsToRender.length,
      subHtml,
    }));
  }
  lastVisibleIds = toggleIds;
  lastAutoOpenIds = autoOpenIds;

  const unitSummary = tokens.length ? ` · 유닛 ${unitResults.length}명 일치` : '';
  document.getElementById('result-count').textContent =
    `표시 중: ${toggleIds.size} / ${DATA.banner_count}개 배너 (대표 ${matchedTopCount} · 세부 ${matchedSubCount})${unitSummary}`;

  if (!htmlParts.length) {
    listEl.innerHTML = '<div class="empty">조건에 맞는 배너나 유닛이 없습니다.</div>';
    return;
  }
  listEl.innerHTML = htmlParts.join('');
}

function getUnitBs(uid) {
  const ext = unitInfo(uid)[11] || {};
  if (ext.max && ext.max.bs && ext.max.bs.id) return ext.max.bs;
  if (ext.bs && ext.bs.id) return ext.bs;
  return null;
}

function activeFormUid() {
  if (!currentUid) return null;
  const ext = unitInfo(currentUid)[11] || {};
  if (currentForm === 'bs') {
    const bs = getUnitBs(currentUid);
    if (bs && bs.id) return bs.id;
  }
  if (currentForm === 'max' && ext.max && ext.max.id) {
    return ext.max.id;
  }
  return currentUid;
}

function resolveWinFallbackUid(uid) {
  if (!currentUid || currentForm !== 'bs') return null;
  const ext = unitInfo(currentUid)[11] || {};
  const fb = (ext.max && ext.max.id) ? ext.max.id : currentUid;
  if (!fb || fb === uid || NO_GIF.has(fb) || NO_WIN_MOTION.has(fb)) return null;
  return fb;
}

function stageNoteText(mode, motion) {
  const bs = currentUid ? getUnitBs(currentUid) : null;
  const isSlbForm = currentForm === 'bs' && !!(bs && bs.slb);
  const slbPrefix = isSlbForm ? '슈퍼 LB 폼 (기본 외형 동일 · LB 모션/배율 강화) · ' : '';
  if (mode === 'base_win') {
    return isSlbForm
      ? `${slbPrefix}해당 폼 승리 모션 미수록 · 기본 폼 승리 모션 (${currentZoom}x)`
      : `승리 시 변신 해제 · 기본 폼 승리 모션 (${currentZoom}x)`;
  }
  if (mode === 'no_win') {
    return `${slbPrefix}해당 폼은 승리 모션 없음 · 정지 SD 표시 (${currentZoom}x)`;
  }
  if (mode === 'static') {
    return `${slbPrefix}정지 SD 스프라이트 표시 중 (${currentZoom}x · 해당 모션 미지원)`;
  }
  const mObj = MOTIONS.find(x => x[0] === motion);
  return `${slbPrefix}${mObj ? mObj[1] : motion} 모션 (${currentZoom}x)`;
}

function loadStageImage() {
  const img = document.getElementById('m-img');
  const note = document.getElementById('m-stage-note');
  const uid = activeFormUid();
  const motion = currentMotion;
  if (!uid) return;
  const bs = currentUid ? getUnitBs(currentUid) : null;
  const isNonSlbBs = currentForm === 'bs' && !!(bs && !bs.slb);
  const winFallbackUid = motion === 'win' ? resolveWinFallbackUid(uid) : null;
  const reqId = ++stageReqSeq;
  note.textContent = '모션 불러오는 중...';
  note.title = note.textContent;
  img.style.display = '';
  img.onload = () => {
    if (reqId !== stageReqSeq) return;
    note.textContent = stageNoteText(img.dataset.mode, motion);
    note.title = note.textContent;
    applyZoomStyle();
  };
  img.onerror = () => {
    if (reqId !== stageReqSeq) return;
    if (img.dataset.mode === 'gif') {
      if (motion === 'win' && winFallbackUid) {
        img.dataset.mode = 'base_win';
        img.src = motionGifUrl(winFallbackUid, 'win');
        return;
      }
      img.dataset.mode = 'static';
      img.src = spriteUrl(uid);
      note.textContent = stageNoteText('static', motion);
      note.title = note.textContent;
    } else if (img.dataset.mode === 'base_win') {
      img.dataset.mode = 'no_win';
      img.src = spriteUrl(uid);
      note.textContent = stageNoteText('no_win', motion);
      note.title = note.textContent;
    } else {
      img.style.display = 'none';
      note.textContent = '이미지를 불러올 수 없습니다.';
      note.title = note.textContent;
    }
  };
  let nextMode = 'gif';
  let nextSrc = motionGifUrl(uid, motion);
  if (motion === 'win' && (NO_WIN_MOTION.has(uid) || isNonSlbBs)) {
    if (winFallbackUid) {
      nextMode = 'base_win';
      nextSrc = motionGifUrl(winFallbackUid, 'win');
    } else {
      nextMode = 'no_win';
      nextSrc = spriteUrl(uid);
    }
  } else if (!LOCAL_MOTIONS.has(uid) && NO_GIF.has(uid)) {
    nextMode = 'static';
    nextSrc = spriteUrl(uid);
  }
  img.dataset.mode = nextMode;
  if (img.getAttribute('src') === nextSrc && img.complete && img.naturalWidth > 0) {
    note.textContent = stageNoteText(nextMode, motion);
    note.title = note.textContent;
    applyZoomStyle();
    return;
  }
  img.src = nextSrc;
}

function applyZoomStyle() {
  const img = document.getElementById('m-img');
  img.style.transform = `scale(${currentZoom})`;
  img.style.margin = '0';
}

function setZoom(z) {
  currentZoom = z;
  document.querySelectorAll('#zoom-bar .zoom-btn').forEach(el => {
    el.classList.toggle('active', Number(el.dataset.z) === z);
  });
  applyZoomStyle();
  const img = document.getElementById('m-img');
  const note = document.getElementById('m-stage-note');
  if (img.dataset.mode) {
    note.textContent = stageNoteText(img.dataset.mode, currentMotion);
    note.title = note.textContent;
  }
}

function syncMotionBarActive() {
  document.querySelectorAll('#motion-bar .pill').forEach(el => {
    el.classList.toggle('active', el.dataset.m === currentMotion);
  });
}

function setMotion(motion) {
  currentMotion = motion;
  autoSlbMotion = false;
  syncMotionBarActive();
  loadStageImage();
}

function renderTrustCard(badgeLabel, badgeCls, rKey) {
  if (!rKey) return '';
  const rw = (DATA.rewards || {})[rKey];
  if (!rw) return '';
  const [rName, rKind, rStats, rEffects] = rw;
  const effHtml = Array.isArray(rEffects) && rEffects.length
    ? `<ul class="trust-effects">${rEffects.map(e => `<li>${esc(e)}</li>`).join('')}</ul>`
    : '';
  return `<div class="trust-card">
    <div class="trust-head">
      <span class="tbadge ${badgeCls}">${badgeLabel}</span>
      <span class="trust-name">${esc(rName)}</span>
      ${rKind ? `<span class="trust-kind">${esc(rKind)}</span>` : ''}
    </div>
    ${rStats ? `<div class="trust-stats">${esc(rStats)}</div>` : ''}
    ${effHtml}
  </div>`;
}

function renderVisionCard(vcRef) {
  if (!vcRef) return '';
  const [vcId, exLv] = String(vcRef).split(':');
  const vc = (DATA.vcs || {})[vcId];
  if (!vc) return '';
  const [vcName, vcStats, vcEffects] = vc;
  const effHtml = Array.isArray(vcEffects) && vcEffects.length
    ? `<ul class="trust-effects">${vcEffects.map(e => `<li>${esc(e)}</li>`).join('')}</ul>`
    : '';
  return `<div class="trust-card">
    <div class="trust-head">
      <span class="tbadge tb-vc">비전 카드</span>
      <span class="trust-name">${esc(vcName)}</span>
      ${exLv ? `<span class="trust-kind">EX+${esc(exLv)} 획득</span>` : ''}
    </div>
    ${vcStats ? `<div class="trust-stats">${esc(vcStats)}</div>` : ''}
    ${effHtml}
  </div>`;
}

function formatAcquireCond(kind, rar, lv, nv, ex) {
  if (kind === 2) return '잠재 해방';
  const parts = [];
  if (nv) parts.push('NV');
  else if (rar > 0) parts.push(`★${rar}`);
  if (ex > 0) parts.push(`EX+${ex}`);
  if (lv > 1) parts.push(`Lv.${lv}`);
  else if (!parts.length) parts.push('기본 Lv.1');
  else parts.push('Lv.1');
  return parts.join(' ');
}

function setForm(form) {
  const bs = currentUid ? getUnitBs(currentUid) : null;
  const enteringSlb = form === 'bs' && !!(bs && bs.slb);
  currentForm = form;
  if (enteringSlb && currentMotion === '1idle') {
    currentMotion = 'limitatk';
    autoSlbMotion = true;
    syncMotionBarActive();
  } else if (!enteringSlb && autoSlbMotion) {
    currentMotion = '1idle';
    autoSlbMotion = false;
    syncMotionBarActive();
  }
  if (currentUid) {
    renderModalHeaderAndHero(currentUid);
    renderModalTabs(currentUid);
    renderModalTabBody(currentUid);
    loadStageImage();
  }
}

function setModalMainTab(tab) {
  modalMainTab = tab;
  if (currentUid) {
    renderModalTabs(currentUid);
    renderModalTabBody(currentUid);
  }
}

function setModalSkillTab(tab) {
  modalSkillTab = tab;
  if (currentUid && modalMainTab === 'skills') renderModalTabBody(currentUid);
}

function onModalSkillInput(val) {
  modalSkillQuery = val;
  if (currentUid && modalMainTab === 'skills') renderModalTabBody(currentUid, true);
}

function searchByCat(catName) {
  closeUnit();
  query = catName;
  quickLimit = 48;
  document.getElementById('q').value = catName;
  render();
}

function getActiveFormData(uid) {
  const info = unitInfo(uid);
  const ext = info[11] || {};
  const mx = ext.max || null;
  const bs = getUnitBs(uid);
  if (currentForm === 'bs' && bs) {
    const parentMaxLv = mx ? (mx.lv || info[3] || 0) : (info[3] || 0);
    const parentCats = (mx && mx.ct && mx.ct.length) ? mx.ct : (ext.ct || []);
    return {
      formUid: bs.id,
      rarity: 7,
      isNv: true,
      maxLv: parentMaxLv,
      series: bs.ser || info[7] || '',
      stats: bs.st || (mx ? mx.st : info[4]),
      pots: bs.p || (mx ? mx.p : ext.p) || [],
      roles: bs.r && bs.r.length ? bs.r : ((mx && mx.rls && mx.rls.length) ? mx.rls : (info[8] || [])),
      equips: bs.eq || (mx ? mx.eq : ext.eq) || [],
      elemRes: bs.er || [],
      ailmRes: bs.ar || [],
      magicLv: bs.ml || [],
      cats: parentCats,
      lb: bs.lb || (mx ? mx.lb : info[9]),
      ls: (mx && mx.ls) || info[10],
      isSlb: !!bs.slb,
      isBaseOfEvo: false,
    };
  }
  if (currentForm === 'max' && mx) {
    return {
      formUid: mx.id,
      rarity: mx.r || info[2] || 0,
      isNv: !!mx.nv,
      maxLv: mx.lv || info[3] || 0,
      series: info[7] || '',
      stats: mx.st || info[4] || [0, 0, 0, 0, 0, 0],
      pots: mx.p || ext.p || [],
      roles: mx.rls && mx.rls.length ? mx.rls : (info[8] || []),
      equips: mx.eq && mx.eq.length ? mx.eq : (ext.eq || []),
      elemRes: mx.er || [],
      ailmRes: mx.ar || [],
      magicLv: mx.ml || [],
      cats: mx.ct && mx.ct.length ? mx.ct : (ext.ct || []),
      lb: mx.lb || info[9],
      ls: mx.ls || info[10],
      isSlb: false,
      isBaseOfEvo: false,
    };
  }
  return {
    formUid: uid,
    rarity: info[2] || 0,
    isNv: (info[2] >= 7 && !mx),
    maxLv: info[3] || 0,
    series: info[7] || '',
    stats: info[4] || [0, 0, 0, 0, 0, 0],
    pots: ext.p || [],
    roles: info[8] || [],
    equips: ext.eq || [],
    elemRes: ext.er || [],
    ailmRes: ext.ar || [],
    magicLv: ext.ml || [],
    cats: ext.ct || [],
    lb: info[9],
    ls: info[10],
    isSlb: false,
    isBaseOfEvo: !!mx,
  };
}

function getFormSkillList(uid, fd) {
  const sk = window.GACHA_SKILLS;
  if (!sk) return null;
  const rawList = (sk.us || {})[fd.series] || [];
  if (fd.isBaseOfEvo) {
    const baseRar = unitInfo(uid)[2] || 0;
    return rawList.filter(([, , rar, , nv]) => nv === 0 && rar <= baseRar).filter(([kind]) => kind !== 2);
  }
  return rawList;
}

function renderFormToggle(uid) {
  const info = unitInfo(uid);
  const rarity = info[2] || 0;
  const ext = info[11] || {};
  const mx = ext.max || null;
  const bs = getUnitBs(uid);
  const hasMax = !!(mx && mx.id);
  const hasBs = !!(bs && bs.id);
  const formBar = document.getElementById('m-form-bar');
  const toggleWrap = document.getElementById('m-bs-toggle');

  let toggleHtml = '';
  if (hasMax) {
    const maxLbl = mx.nv ? 'NV' : `★${mx.r}`;
    const bsBtn = hasBs
      ? `<button data-form="bs" data-slb="${bs.slb ? '1' : '0'}" onclick="setForm('bs')">${bs.slb ? '슈퍼 LB (SLB)' : '브레이브 시프트'}</button>`
      : '';
    toggleHtml = `<span class="bs-toggle">
      <button data-form="max" onclick="setForm('max')">최종 각성 (${maxLbl})</button>
      ${bsBtn}
      <button data-form="base" onclick="setForm('base')">소환 태생 (★${rarity})</button>
    </span>`;
  } else if (hasBs) {
    toggleHtml = `<span class="bs-toggle">
      <button data-form="base" onclick="setForm('base')">일반 폼</button>
      <button data-form="bs" data-slb="${bs.slb ? '1' : '0'}" onclick="setForm('bs')">${bs.slb ? '슈퍼 LB (SLB)' : '브레이브 시프트'}</button>
    </span>`;
  }
  toggleWrap.innerHTML = toggleHtml;
  formBar.classList.toggle('hidden', !toggleHtml);
  syncFormToggleActive();
}

function syncFormToggleActive() {
  document.querySelectorAll('#m-bs-toggle button[data-form]').forEach(btn => {
    const f = btn.dataset.form;
    if (f !== currentForm) {
      btn.className = '';
    } else if (f === 'bs') {
      btn.className = btn.dataset.slb === '1' ? 'active-slb' : 'active';
    } else {
      btn.className = 'active-max';
    }
  });
}

function renderModalHeaderAndHero(uid) {
  const info = unitInfo(uid);
  const [ko, jp, rarity] = info;
  const ext = info[11] || {};
  const mx = ext.max || null;
  const bs = getUnitBs(uid);
  const hasMax = !!(mx && mx.id);
  const hasBs = !!(bs && bs.id);
  const fd = getActiveFormData(uid);
  const rMeta = rarityMeta(fd.rarity, fd.isNv);
  const rBadgeHtml = (hasMax && currentForm === 'max')
    ? `<span class="rbadge ${rMeta.cls}">★${rarity} → ${rMeta.label}</span>`
    : `<span class="rbadge ${rMeta.cls}">${rMeta.label}</span>`;
  const bsBadgeHtml = (hasBs && (!hasMax || currentForm !== 'base')) ? formBadgeHtml(bs) : '';

  const tribeStr = TRIBE_KO[ext.tr] || '';
  const genderStr = ext.g ? (GENDER_KO[ext.g] || '') : '';
  const tgStr = [tribeStr, genderStr].filter(Boolean).join(' · ');

  document.getElementById('m-title').innerHTML =
    rBadgeHtml +
    bsBadgeHtml +
    `<span class="m-title-name" title="${esc(ko)}">${esc(ko)}</span>` +
    roleBadgesHtml(fd.roles) +
    (tgStr ? `<span class="s-chip">${esc(tgStr)}</span>` : '');

  let formSuffix = '';
  if (currentForm === 'bs') {
    formSuffix = fd.isSlb ? ' (슈퍼 LB)' : ' (브레이브 시프트)';
  } else if (currentForm === 'max' && hasMax) {
    formSuffix = mx.nv ? ' (최종 NV 각성)' : ' (최종 각성)';
  } else if (currentForm === 'base' && hasMax) {
    formSuffix = ' (소환 태생)';
  }
  const subText = `${jp ? jp + ' · ' : ''}ID: ${fd.formUid}${formSuffix}${fd.maxLv ? ' · 최대 Lv.' + fd.maxLv : ''}`;
  const subEl = document.getElementById('m-sub');
  subEl.textContent = subText;
  subEl.title = subText;

  syncFormToggleActive();

  const specCol = document.getElementById('m-specs-col');
  const blocks = [];

  const statNames = ['HP', 'MP', '공격', '방어', '마력', '정신'];
  if (Array.isArray(fd.stats) && fd.stats.some(v => v > 0)) {
    const statBoxes = statNames.map((k, i) => {
      const pot = fd.pots[i] || [0, 0];
      const potTxt = (pot[0] || pot[1]) ? `+${pot[0]}${pot[1] ? '/+' + pot[1] : ''}` : '&nbsp;';
      return `<div class="stat-box"><div class="stat-k">${k}</div><div class="stat-v">${Number(fd.stats[i] || 0).toLocaleString()}</div><div class="stat-pot">${potTxt}</div></div>`;
    }).join('');
    blocks.push(`<div class="spec-block"><div class="spec-label">기본 최대 능력치 (하단: 포트 / 도어 상한)</div><div class="stat-grid">${statBoxes}</div></div>`);
  }

  const resChips = [];
  const magLabels = ['백마법', '흑마법', '녹마법', '청마법'];
  (fd.magicLv || []).forEach((lv, i) => {
    if (lv > 0) resChips.push(`<span class="s-chip mag">${magLabels[i]} Lv.${lv}</span>`);
  });
  (fd.elemRes || []).forEach((v, i) => {
    if (v !== 0) resChips.push(`<span class="s-chip ${v > 0 ? 'pos' : 'neg'}">${ELEM_NAMES[i]} ${v > 0 ? '+' : ''}${v}%</span>`);
  });
  (fd.ailmRes || []).forEach((v, i) => {
    if (v !== 0) resChips.push(`<span class="s-chip ${v > 0 ? 'pos' : 'neg'}">${AILM_NAMES[i]} ${v > 0 ? '+' : ''}${v}%</span>`);
  });
  if (resChips.length) {
    blocks.push(`<div class="spec-block"><div class="spec-label">마법 적성 · 속성/상태이상 내성</div><div class="chip-row">${resChips.join('')}</div></div>`);
  }

  const subcats = DATA.subcats || {};
  const cats = (fd.cats || []).map(cid => subcats[cid] || cid).filter(Boolean);
  if (cats.length) {
    blocks.push(`<div class="spec-block"><div class="spec-label">카테고리 (클릭 시 검색)</div><div class="chip-row">${cats.map(c => `<button class="s-chip cat" onclick="searchByCat('${esc(c)}')">${esc(c)}</button>`).join('')}</div></div>`);
  }

  const eqMap = DATA.equip_cats || {};
  const eqChips = (fd.equips || []).map(eid => {
    const lbl = eqMap[eid] || eid;
    if (!lbl) return '';
    const iconFile = EQUIP_ICON_FILES[eid];
    const icoHtml = iconFile
      ? `<img class="eq-ico" loading="lazy" src="${EQUIP_ICON_BASE}/${iconFile}.png" alt="" onerror="this.style.display='none'">`
      : '';
    return `<span class="s-chip eq-chip">${icoHtml}<span>${esc(lbl)}</span></span>`;
  }).filter(Boolean);
  if (eqChips.length) {
    blocks.push(`<div class="spec-block"><div class="spec-label">장비 가능 (${eqChips.length}종)</div><div class="chip-row">${eqChips.join('')}</div></div>`);
  }

  specCol.innerHTML = blocks.join('');
}

function getBannerAppearances(uid) {
  const appears = [];
  for (const b of DATA.banners) {
    const nHit = b.native.find(e => e[0] === uid);
    if (nHit) appears.push({ b, pct: nHit[2], kind: '자체 풀' });
    else {
      const fHit = b.filler.find(e => e[0] === uid);
      if (fHit) appears.push({ b, pct: fHit[2], kind: '공용 ★3~4 풀' });
    }
  }
  return appears;
}

function renderModalTabs(uid) {
  const info = unitInfo(uid);
  const ext = info[11] || {};
  const fd = getActiveFormData(uid);
  const skList = getFormSkillList(uid, fd);
  const skCount = skList ? skList.length : '?';
  const rewardCount = (info[5] ? 1 : 0) + (info[6] ? 1 : 0) + (ext.vc ? 1 : 0);
  const appearCount = getBannerAppearances(uid).length;

  const tabs = [
    ['skills', `스킬 · LB (${skCount})`],
    ['rewards', `보상 · VC (${rewardCount})`],
    ['banners', `출현 배너 (${appearCount})`],
  ];
  document.getElementById('m-tabs').innerHTML = tabs.map(([k, lbl]) =>
    `<button class="m-tab-btn${modalMainTab === k ? ' active' : ''}" onclick="setModalMainTab('${k}')">${lbl}</button>`
  ).join('');
}

function renderModalTabBody(uid, keepInputFocus = false) {
  const sec = document.getElementById('m-tab-body');
  const info = unitInfo(uid);
  const ext = info[11] || {};
  const fd = getActiveFormData(uid);

  if (modalMainTab === 'rewards') {
    const cards = [
      renderTrustCard('TMR', 'tb-tmr', info[5]),
      renderTrustCard('STMR', 'tb-stmr', info[6]),
      renderVisionCard(ext.vc),
    ].filter(Boolean);
    sec.innerHTML = cards.length
      ? `<div class="skill-grid">${cards.join('')}</div>`
      : '<div class="empty" style="padding:18px;">등록된 TMR / STMR / 비전 카드 정보가 없습니다.</div>';
    return;
  }

  if (modalMainTab === 'banners') {
    const appears = getBannerAppearances(uid);
    sec.innerHTML = `<div class="appear-grid">${appears.map(({ b, pct, kind }) => {
      const parent = b.parent_id ? BANNER_BY_ID[b.parent_id] : null;
      const ctx = parent ? ` · 세부 · ${esc(parent.name)}` : '';
      return `<div class="appear-row" onclick="jumpToBanner('${esc(b.id)}')">
        ${b.img ? `<img class="appear-banner-img" loading="lazy" src="${esc(b.img)}" alt="" onerror="this.style.display='none'">` : ''}
        <div class="appear-foot">
          <div class="appear-left">
            <div class="appear-name">${esc(b.name)} <span class="bid">#${esc(b.id)}</span></div>
            <div class="appear-meta">${esc(TAB_LABELS[b.tab] || b.tab)} · ${kind}${ctx}</div>
          </div>
          <div class="appear-rate">${fmtRate(pct)}</div>
        </div>
      </div>`;
    }).join('')}</div>`;
    return;
  }

  const mainTokens = tokenize(query);
  const localTokens = tokenize(modalSkillQuery);
  const highlightTokens = localTokens.length ? localTokens : mainTokens;

  let html = '';
  const topCards = [];
  if (fd.ls && (fd.ls[0] || fd.ls[1])) {
    const isHit = highlightTokens.length > 0 && highlightTokens.every(t =>
      tokenMatchesField(t, norm((fd.ls[0] || '') + ' ' + (fd.ls[1] || '')), chosung(fd.ls[0] || ''))
    );
    topCards.push(`<div class="skill-card${isHit ? ' matched' : ''}">
      <div class="skill-row">
        <img class="sk-ico" loading="lazy" src="${ICON_BASE}/star_icon_filled.png" alt="" onerror="this.style.display='none'">
        <div class="skill-main">
          <div class="skill-head">
            <span class="sbadge sb-ls">리더 스킬</span>
            <span class="skill-name">${esc(fd.ls[0] || '리더 스킬')}</span>
          </div>
          ${fd.ls[1] ? `<div class="skill-desc">${esc(fd.ls[1])}</div>` : ''}
        </div>
      </div>
    </div>`);
  }
  if (fd.lb && (fd.lb[0] || fd.lb[1])) {
    const isHit = highlightTokens.length > 0 && highlightTokens.every(t =>
      tokenMatchesField(t, norm((fd.lb[0] || '') + ' ' + (fd.lb[1] || '')), chosung(fd.lb[0] || ''))
    );
    const lbBadgeLbl = (currentForm === 'bs' && fd.isSlb) ? 'SLB' : 'LB';
    topCards.push(`<div class="skill-card${isHit ? ' matched' : ''}">
      <div class="skill-row">
        <img class="sk-ico" loading="lazy" src="${ICON_BASE}/lb.png" alt="" onerror="this.style.display='none'">
        <div class="skill-main">
          <div class="skill-head">
            <span class="sbadge sb-lb">${lbBadgeLbl}</span>
            <span class="skill-name">${esc(fd.lb[0] || '리미트 버스트')}</span>
          </div>
          ${fd.lb[1] ? `<div class="skill-desc">${esc(fd.lb[1])}</div>` : ''}
        </div>
      </div>
    </div>`);
  }
  if (topCards.length && !keepInputFocus) {
    const gridCls = topCards.length > 1 ? 'skill-grid' : 'skill-list';
    html += `<div class="${gridCls}" style="margin-bottom:12px;">${topCards.join('')}</div>`;
  }

  const sk = window.GACHA_SKILLS;
  if (!sk) {
    html += `<div class="empty" style="padding:14px;">스킬 데이터 불러오는 중...</div>`;
    sec.innerHTML = html;
    return;
  }

  const rawList = getFormSkillList(uid, fd) || [];
  const items = [];
  for (const [kind, sid, rar, lv, nv, ex] of rawList) {
    const row = kind === 1 ? (sk.mg || {})[sid] : (sk.ab || {})[sid];
    if (!row) continue;
    let cat = 'act';
    let badgeLabel = '액티브';
    let badgeCls = 'sb-act';
    if (kind === 2) {
      cat = 'pot';
      badgeLabel = '잠재';
      badgeCls = 'sb-pot';
    } else if (kind === 1) {
      cat = 'mag';
      const mt = MAGIC_TYPE_META[row[3]] || MAGIC_TYPE_META[1];
      badgeLabel = mt.label;
      badgeCls = mt.cls;
    } else if (row[3] === 1) {
      cat = 'pas';
      badgeLabel = '패시브';
      badgeCls = 'sb-pas';
    }
    items.push({
      name: row[0] || sid,
      exp: row[1] || '',
      mp: row[2] || 0,
      icon: row[4] || 0,
      cat,
      badgeLabel,
      badgeCls,
      cond: formatAcquireCond(kind, rar, lv, nv, ex),
    });
  }

  const counts = { all: items.length, act: 0, pas: 0, mag: 0, pot: 0 };
  for (const it of items) counts[it.cat]++;

  const filtered = items.filter(it => {
    if (modalSkillTab !== 'all' && it.cat !== modalSkillTab) return false;
    if (!localTokens.length) return true;
    const nAll = norm(it.name + ' ' + it.exp);
    const cName = chosung(it.name);
    return localTokens.every(t => tokenMatchesField(t, nAll, cName));
  });

  const tabDefs = [
    ['all', `전체 (${counts.all})`],
    ['act', `액티브 (${counts.act})`],
    ['pas', `패시브 (${counts.pas})`],
    ['mag', `마법 (${counts.mag})`],
  ];
  if (counts.pot > 0) tabDefs.push(['pot', `잠재 (${counts.pot})`]);
  const tabsHtml = tabDefs.map(([k, lbl]) =>
    `<button class="pill pill-sm${modalSkillTab === k ? ' active' : ''}" onclick="setModalSkillTab('${k}')">${lbl}</button>`
  ).join('');

  const cardsHtml = filtered.length
    ? filtered.map(it => {
        const isHit = highlightTokens.length > 0 && highlightTokens.every(t =>
          tokenMatchesField(t, norm(it.name + ' ' + it.exp), chosung(it.name))
        );
        const icoUrl = abilityIconUrl(it.icon);
        const icoHtml = icoUrl
          ? `<img class="sk-ico" loading="lazy" src="${esc(icoUrl)}" alt="" onerror="this.style.display='none'">`
          : '';
        return `<div class="skill-card${isHit ? ' matched' : ''}">
          <div class="skill-row">
            ${icoHtml}
            <div class="skill-main">
              <div class="skill-head">
                <span class="sbadge ${it.badgeCls}">${it.badgeLabel}</span>
                <span class="skill-name">${esc(it.name)}</span>
                ${it.mp > 0 ? `<span class="skill-mp">MP ${it.mp}</span>` : ''}
                <span class="skill-cond">${esc(it.cond)}</span>
              </div>
              ${it.exp ? `<div class="skill-desc">${esc(it.exp)}</div>` : ''}
            </div>
          </div>
        </div>`;
      }).join('')
    : '<div class="empty" style="padding:14px;">해당 조건의 스킬이 없습니다.</div>';

  html += `<div class="skill-tabs">${tabsHtml}</div>
    <input id="m-skill-q" class="skill-filter-input" type="search" placeholder="이 유닛의 스킬명·효과 검색..." value="${esc(modalSkillQuery)}" oninput="onModalSkillInput(this.value)">
    <div class="skill-grid" id="m-skill-list">${cardsHtml}</div>`;

  if (keepInputFocus && document.getElementById('m-skill-list')) {
    document.getElementById('m-skill-list').innerHTML = cardsHtml;
  } else {
    sec.innerHTML = html;
  }
}

function openUnit(uid) {
  currentUid = uid;
  const ext = unitInfo(uid)[11] || {};
  currentForm = (previewMode === 'max' && ext.max && ext.max.id) ? 'max' : 'base';
  currentMotion = '1idle';
  autoSlbMotion = false;
  modalMainTab = searchScope === 'trust' ? 'rewards' : 'skills';
  modalSkillTab = 'all';
  modalSkillQuery = '';

  document.getElementById('motion-bar').innerHTML = MOTIONS.map(([m, label]) =>
    `<button class="pill${m === currentMotion ? ' active' : ''}" data-m="${m}" onclick="setMotion('${m}')">${label}</button>`
  ).join('');

  renderFormToggle(uid);
  renderModalHeaderAndHero(uid);
  renderModalTabs(uid);
  renderModalTabBody(uid);

  const mBody = document.getElementById('m-body');
  if (mBody) mBody.scrollTop = 0;

  document.getElementById('unit-modal').classList.add('open');
  document.body.style.overflow = 'hidden';
  loadStageImage();
  if (location.hash !== '#unit=' + uid) {
    history.replaceState(null, '', '#unit=' + uid);
  }
}

function closeUnit() {
  document.getElementById('unit-modal').classList.remove('open');
  document.body.style.overflow = '';
  currentUid = null;
  autoSlbMotion = false;
  if (location.hash.startsWith('#unit=')) {
    history.replaceState(null, '', location.pathname + location.search);
  }
}

function onModalBackdrop(e) {
  if (e.target.id === 'unit-modal') closeUnit();
}

function copyUnitLink() {
  if (!currentUid) return;
  const url = location.href.split('#')[0] + '#unit=' + currentUid;
  const btn = document.getElementById('btn-copy-link');
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(url).then(() => {
      btn.textContent = '복사됨!';
      setTimeout(() => { btn.textContent = '링크 복사'; }, 1500);
    });
  } else {
    prompt('유닛 상세 링크:', url);
  }
}

function jumpToBanner(bid) {
  closeUnit();
  viewMode = 'banners';
  collapsed.clear();
  document.querySelectorAll('#view-toggle button').forEach(el => el.classList.toggle('active', el.dataset.view === 'banners'));
  activeTab = 'all';
  activeRar = 'all';
  activeRole = 'all';
  document.querySelectorAll('#tab-pills .pill').forEach(el => el.classList.toggle('active', el.dataset.tab === 'all'));
  document.querySelectorAll('#rar-pills .pill').forEach(el => el.classList.toggle('active', el.dataset.rar === 'all'));
  document.querySelectorAll('#role-pills .pill').forEach(el => el.classList.toggle('active', el.dataset.role === 'all'));
  query = '';
  const qEl = document.getElementById('q');
  if (qEl) qEl.value = '';
  expanded.add(bid);
  const target = BANNER_BY_ID[bid];
  if (target && target.parent_id) expanded.add(target.parent_id);
  render();
  const el = document.getElementById('card-' + bid);
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function toggleCard(bid) {
  const wasOpen = !collapsed.has(bid) && (expanded.has(bid) || lastAutoOpenIds.has(bid));
  if (wasOpen) {
    expanded.delete(bid);
    collapsed.add(bid);
  } else {
    collapsed.delete(bid);
    expanded.add(bid);
  }
  render();
}

function toggleAll(open) {
  expanded.clear();
  if (open) {
    collapsed.clear();
    const target = lastVisibleIds.size ? lastVisibleIds : new Set(DATA.banners.map(b => b.id));
    for (const id of target) expanded.add(id);
  } else {
    collapsed.clear();
    for (const id of lastAutoOpenIds) collapsed.add(id);
  }
  render();
}

function setTab(tab) {
  activeTab = tab;
  quickLimit = 48;
  collapsed.clear();
  document.querySelectorAll('#tab-pills .pill').forEach(el => {
    el.classList.toggle('active', el.dataset.tab === tab);
  });
  render();
}

function setRar(rar) {
  activeRar = rar;
  quickLimit = 48;
  collapsed.clear();
  document.querySelectorAll('#rar-pills .pill').forEach(el => {
    el.classList.toggle('active', el.dataset.rar === rar);
  });
  render();
}

function setRole(role) {
  activeRole = role;
  quickLimit = 48;
  collapsed.clear();
  document.querySelectorAll('#role-pills .pill').forEach(el => {
    el.classList.toggle('active', el.dataset.role === role);
  });
  render();
}

function setScope(scope) {
  searchScope = scope;
  quickLimit = 48;
  collapsed.clear();
  document.querySelectorAll('#scope-pills .pill').forEach(el => {
    el.classList.toggle('active', el.dataset.scope === scope);
  });
  render();
}

function setView(mode) {
  viewMode = mode;
  quickLimit = 48;
  document.querySelectorAll('#view-toggle button').forEach(el => {
    el.classList.toggle('active', el.dataset.view === mode);
  });
  render();
}

function setPreviewMode(mode) {
  previewMode = mode;
  document.querySelectorAll('#preview-toggle button').forEach(el => {
    el.classList.toggle('active', el.dataset.pm === mode);
  });
  render();
}

function applyExample(text) {
  query = text;
  quickLimit = 48;
  collapsed.clear();
  document.getElementById('q').value = text;
  render();
}

function clearSearch() {
  query = '';
  quickLimit = 48;
  collapsed.clear();
  document.getElementById('q').value = '';
  render();
}

let timer = null;
document.getElementById('q').addEventListener('input', (e) => {
  clearTimeout(timer);
  timer = setTimeout(() => {
    query = e.target.value;
    quickLimit = 48;
    collapsed.clear();
    render();
  }, 120);
});

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && currentUid) closeUnit();
});

render();
if (location.hash.startsWith('#unit=')) {
  const uid = location.hash.slice(6).trim();
  if (DATA.units[uid]) openUnit(uid);
}
</script>
<script defer src="gacha-skills.js?v=__BUILD_VER__"></script>
</body>
</html>
"""


def _unmask_cpk_utf(buf: bytearray, off: int) -> None:
    size = struct.unpack_from('<Q', buf, off + 8)[0]
    if buf[off + 16:off + 20] == b'@UTF':
        return
    m, t = 0x655F, 0x4115
    for i in range(off + 16, off + 16 + size):
        buf[i] ^= m & 0xFF
        m = (m * t) & 0xFFFF


def _crilayla_decompress(src: bytes) -> bytes:
    if src[:8] != b'CRILAYLA':
        return src
    usize, csize = struct.unpack_from('<II', src, 8)
    out = bytearray(0x100 + usize)
    out[:0x100] = src[0x10 + csize:0x10 + csize + 0x100]
    pos = 0x10 + csize - 1
    pool = 0
    left = 0
    done = 0
    end = 0x100 + usize - 1

    def bits(count: int) -> int:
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
                val = bits(level)
                length += val
                if val != (1 << level) - 1:
                    break
            else:
                while True:
                    val = bits(8)
                    length += val
                    if val != 0xFF:
                        break
            for _ in range(length):
                out[end - done] = out[ref]
                ref -= 1
                done += 1
        else:
            out[end - done] = bits(8)
            done += 1
    return bytes(out)


def _extract_cpk_files(cpk_path: Path, wanted: set[str]) -> dict[str, bytes]:
    if not wanted or not cpk_path.is_file():
        return {}
    tools_dir = str(ROOT / 'tools')
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    from inspect_cpk import utf_table

    with cpk_path.open('rb') as fh:
        hdr_raw = bytearray(fh.read(4096))
        _unmask_cpk_utf(hdr_raw, 0)
        hdr = utf_table(hdr_raw, 16)[0]
        toc_off = hdr['TocOffset']
        toc_size = hdr['TocSize']
        base_off = min(toc_off, hdr['ContentOffset'])
        fh.seek(toc_off)
        toc_raw = bytearray(fh.read(toc_size))
        _unmask_cpk_utf(toc_raw, 0)
        rows = utf_table(toc_raw, 16)
        found: dict[str, bytes] = {}
        for r in rows:
            fn = r['FileName']
            if fn not in wanted:
                continue
            fh.seek(base_off + r['FileOffset'])
            raw = fh.read(r['FileSize'])
            found[fn] = _crilayla_decompress(raw)
            if len(found) == len(wanted):
                break
    return found


def _extract_cpk_bytes_from_raw(raw_cpk: bytes, wanted: set[str]) -> dict[str, bytes]:
    if not wanted:
        return {}
    tools_dir = str(ROOT / 'tools')
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    from inspect_cpk import utf_table

    data = bytearray(raw_cpk)
    _unmask_cpk_utf(data, 0)
    hdr = utf_table(data, 16)[0]
    toc_off = hdr['TocOffset']
    base_off = min(toc_off, hdr['ContentOffset'])
    _unmask_cpk_utf(data, toc_off)
    rows = utf_table(data, toc_off + 16)
    found: dict[str, bytes] = {}
    for r in rows:
        fn = r['FileName']
        if fn not in wanted:
            continue
        raw = bytes(data[base_off + r['FileOffset']:base_off + r['FileOffset'] + r['FileSize']])
        found[fn] = _crilayla_decompress(raw)
        if len(found) == len(wanted):
            break
    return found


def _export_local_sprites(uids: list[str], out_dir: Path) -> list[str]:
    if not uids:
        return []

    sprites_dir = out_dir / 'sprites'
    sprites_dir.mkdir(parents=True, exist_ok=True)
    need_gl: set[str] = set()
    need_jp: list[str] = []
    for uid in uids:
        dst = sprites_dir / f'{uid}.webp'
        if dst.is_file() and dst.stat().st_size > 0:
            continue
        if uid[:7] in GL_REMAPPED_PREFIXES:
            need_gl.add(f'unit_ills_{uid}.png')
        else:
            need_jp.append(uid)

    extracted: dict[str, bytes] = {}
    if need_gl and GL_UNIT_CPK_PATH.is_file():
        extracted.update(_extract_cpk_files(GL_UNIT_CPK_PATH, need_gl))
    for uid in need_jp:
        url = f'{REGIONAL_SPRITE_BASE}/jp/{uid}/unit_illustrations/unit_ills_{uid}.png'
        req = urllib.request.Request(url, headers={'User-Agent': 'exvius-ko-gacha-page'})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                extracted[f'unit_ills_{uid}.png'] = resp.read()
        except (urllib.error.URLError, OSError) as exc:
            print(f'gacha-page: warning: failed to fetch sprite {uid} ({exc})', file=sys.stderr)

    if extracted:
        from PIL import Image
        for fn, png_bytes in extracted.items():
            uid = fn[len('unit_ills_'):-len('.png')]
            dst = sprites_dir / f'{uid}.webp'
            with Image.open(io.BytesIO(png_bytes)) as im:
                im.save(dst, format='WEBP', lossless=True, quality=100, method=6)

    exported = sorted(
        u for u in uids
        if (sprites_dir / f'{u}.webp').is_file() and (sprites_dir / f'{u}.webp').stat().st_size > 0
    )
    missing = sorted(set(uids) - set(exported))
    if missing:
        print(f'gacha-page: warning: missing local sprites: {", ".join(missing)}', file=sys.stderr)
    return exported


def _export_local_icons(out_dir: Path) -> set[str]:
    icons_dir = out_dir / 'icons'
    icons_dir.mkdir(parents=True, exist_ok=True)
    need = {
        fn for fn in LOCAL_ONLY_ABILITY_ICONS
        if not ((icons_dir / f'{Path(fn).stem}.webp').is_file() and (icons_dir / f'{Path(fn).stem}.webp').stat().st_size > 0)
    }
    if need and GL_RELEASE_ITEM_ZIP.is_file():
        try:
            with zipfile.ZipFile(GL_RELEASE_ITEM_ZIP) as zf:
                if GL_RELEASE_ITEM_CPK_MEMBER in zf.namelist():
                    got = _extract_cpk_bytes_from_raw(zf.read(GL_RELEASE_ITEM_CPK_MEMBER), need)
                    if got:
                        from PIL import Image
                        for fn, png_bytes in got.items():
                            dst = icons_dir / f'{Path(fn).stem}.webp'
                            with Image.open(io.BytesIO(png_bytes)) as im:
                                im.save(dst, format='WEBP', lossless=True, quality=100, method=6)
        except (OSError, zipfile.BadZipFile) as exc:
            print(f'gacha-page: warning: failed to extract local icons from {GL_RELEASE_ITEM_ZIP} ({exc})', file=sys.stderr)

    available = {
        f'icons/{Path(fn).stem}.webp'
        for fn in LOCAL_ONLY_ABILITY_ICONS
        if (icons_dir / f'{Path(fn).stem}.webp').is_file() and (icons_dir / f'{Path(fn).stem}.webp').stat().st_size > 0
    }
    missing = sorted(
        f'icons/{Path(fn).stem}.webp' for fn in LOCAL_ONLY_ABILITY_ICONS
        if f'icons/{Path(fn).stem}.webp' not in available
    )
    if missing:
        print(f'gacha-page: warning: missing local icons: {", ".join(missing)}', file=sys.stderr)
    return available


def _export_banner_webps(banners: list[dict], out_dir: Path) -> int:
    if not banners:
        return 0
    art_dirs = _season_art_dirs()
    if not art_dirs:
        raise RuntimeError(
            'gacha-page: error: no season art directories found for banners (100% .webp contract broken)'
        )
    resolved: list[tuple[dict, Path]] = []
    missing_art: list[str] = []
    for b in banners:
        bid = str(b['id'])
        src = _find_season_art(bid, art_dirs)
        if not b.get('img') or src is None:
            missing_art.append(bid)
            continue
        resolved.append((b, src))
    if missing_art:
        raise RuntimeError(
            'gacha-page: error: missing season art for banners (100% .webp contract broken): '
            + ', '.join(missing_art)
        )

    banners_dir = out_dir / 'banners'
    banners_dir.mkdir(parents=True, exist_ok=True)
    active_ids = {str(b['id']) for b in banners}
    stale_removed = 0
    for old in banners_dir.glob('*.webp'):
        if old.stem not in active_ids:
            try:
                old.unlink()
                stale_removed += 1
            except OSError as exc:
                print(f'gacha-page: warning: failed to remove stale banner {old} ({exc})', file=sys.stderr)
    if stale_removed:
        print(f'gacha-page: removed {stale_removed} stale banner webp(s)', file=sys.stderr)

    from PIL import Image
    exported = 0
    for b, src in resolved:
        bid = str(b['id'])
        dst = banners_dir / f'{bid}.webp'
        if dst.is_file() and dst.stat().st_size > 0 and dst.stat().st_mtime >= src.stat().st_mtime:
            exported += 1
            continue
        with Image.open(src) as im:
            im_copy = im.copy()
            im_copy.thumbnail((420, 140))
            im_copy.save(dst, format='WEBP', quality=82, method=4)
        exported += 1
    return exported


def _serialize_skills_js(skills_payload: dict) -> str:
    skills_json = json.dumps(skills_payload, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    return f'window.GACHA_SKILLS={skills_json};window.__onSkillsLoaded&&window.__onSkillsLoaded();'


def _existing_has_local_motions(html_path: Path) -> bool:
    if not html_path.is_file():
        return False
    try:
        text = html_path.read_text(encoding='utf-8')
    except OSError:
        return False
    m = re.search(r'"local_motions"\s*:\s*\[([^\]]*)\]', text)
    return bool(m and m.group(1).strip())


def main():
    ap = argparse.ArgumentParser(description='Generate interactive GitHub Pages gacha table HTML.')
    ap.add_argument('--out', type=Path, default=DEFAULT_OUT, help='Output HTML path (default: docs/gacha-table.html)')
    ap.add_argument('--motions-dir', type=Path, default=None, help='Directory containing local <uid>_<motion>.webp files')
    ap.add_argument(
        '--allow-empty-motions',
        action='store_true',
        help='Allow overwriting an existing HTML with empty local_motions when motions_dir is missing or empty',
    )
    args = ap.parse_args()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    motions_dir = _resolve_motions_dir(args.out.parent, args.motions_dir)
    if motions_dir is None:
        if not args.allow_empty_motions and _existing_has_local_motions(args.out):
            raise SystemExit(
                f'gacha-page: error: local motions dir not found and {args.out} already has local_motions; '
                'pass --motions-dir PATH or --allow-empty-motions to overwrite'
            )
        print('gacha-page: warning: local motions dir not found; local_motions will be empty', file=sys.stderr)
    payload, skills_payload = build_payload(motions_dir=motions_dir)
    if not payload['local_motions'] and not args.allow_empty_motions and _existing_has_local_motions(args.out):
        raise SystemExit(
            f'gacha-page: error: 0 local_motions found in {motions_dir} and {args.out} already has local_motions; '
            'pass --allow-empty-motions to overwrite'
        )

    banner_cnt = _export_banner_webps(payload['banners'], args.out.parent)
    exported_sprites = _export_local_sprites(payload['local_sprites'], args.out.parent)
    payload['local_sprites'] = exported_sprites
    available_local_icons = _export_local_icons(args.out.parent)
    icon_cnt = len(available_local_icons)
    for bucket in (skills_payload.get('ab') or {}, skills_payload.get('mg') or {}):
        for entry in bucket.values():
            if isinstance(entry, list) and len(entry) >= 5 and isinstance(entry[4], str) and entry[4].startswith('icons/'):
                if entry[4] not in available_local_icons:
                    entry[4] = 0

    raw_json = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    out_html = (
        _HTML_TEMPLATE
        .replace('__DATA_JSON__', raw_json)
        .replace('__BUILD_VER__', payload['build_ver'])
    )

    skills_js = _serialize_skills_js(skills_payload)

    args.out.write_text(out_html, encoding='utf-8')
    skills_out = args.out.parent / 'gacha-skills.js'
    skills_out.write_text(skills_js, encoding='utf-8')
    print(
        f'gacha-page: wrote {args.out} ({len(out_html.encode("utf-8")):,} bytes) & '
        f'{skills_out} ({len(skills_js.encode("utf-8")):,} bytes, '
        f'{payload["banner_count"]} banners, {banner_cnt} banner webps, '
        f'{len(exported_sprites)} local sprites, {len(payload["local_motions"])} local motions '
        f'({len(payload["no_win_motion"])} no-win), {icon_cnt} local icons, '
        f'{payload["unit_count"]} units, '
        f'{len(skills_payload["ab"])} abilities, {len(skills_payload["mg"])} magics)'
    )


if __name__ == '__main__':
    main()
