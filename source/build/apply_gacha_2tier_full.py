#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""가챠 2단 최종 통합 적용 (Track A 156개 배너 + Track B GL 7명 + GL 13장 배너).

실행: python -I -X utf8 build/apply_gacha_2tier_full.py

입력:
  build/engine_overlay/gacha_authored.json      기존 1단 61개(+샘플 자식 16개)
  build/gacha_2tier_splits.json                 최종 분할 설계(부모 27 + 직행 33, 자식 96)
  build/gacha_2tier_art_final.json              자식 96장 선택 이미지
  build/out/nongacha_80_audit.json              비가챠 80명
  build/out/v020_gl_port/overlay/*              Track B GL 7명(4010208-4010214) 산출물
  build/jp_gacha_art.json                       CPK stand-in 키 후보(size/dims)
  build/out/gl_official_composed/*.png          GL 공식 합성 배너 13장(신규 폴리싱)

출력:
  build/engine_overlay/gacha_authored.json      1단 60 + 2단 96 = 156개 배너
  build/engine_overlay/jp_banner_art.json       자식 96x(list+detail) season_art 매핑 추가
  build/engine_overlay/jp_art_dims.json         stand-in dims/by_size 등록
  build/engine_overlay/jp_unit_names_ko.json    GL 7명(+BS) 한글명 14건
  build/engine_overlay/jp_valid_ids.json        GL 7명 valid id 병합
  build/engine_overlay/nv_vision_cards.json     GL 7명 비전카드 병합
  build/out/jp_offline/engine/static/client/files/ko/season_art/<child>_{list,detail}.png
  translations/banners-ko/gacha_2tier/<child>_{list,detail}.png (보관본)
  build/gacha_2tier_art_final.json              GL 13장 selected_image + 99500903 제목 동기화
                                                + 96장 selected_detail_image (JP 공식 얇은 배너/GL 전용 합성)

배너 아트 메커니즘 (jp_ui_override_art.c 확인):
  art_load()는 jp_banner_art.json 의 "art" 엔트리를 동적 배열(calloc)로 로드한다.
  MAX 같은 상한은 없다. 매칭은 CPK 파일 바이트 크기(size)로만 이뤄지므로
  신규 키는 ① jp_gacha_art.json 에 실재하는 CPK 파일명이어야 하고(클라이언트가
  그 이름으로 로드를 요청하므로) ② size가 기존 path 엔트리와 충돌하면 안 되며
  ③ dims는 jp_art_dims.json 에 stand-in 의 실제 PX 크기(검증값 우선)로 등록한다.
  이름이 Find로 확인되면 dims가 어긋나도 name_ok 로 치환된다(기존 폴백).
"""
import collections
import copy
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build'
OVERLAY = BUILD / 'engine_overlay'
AUTHORED = OVERLAY / 'gacha_authored.json'
BANNER_ART = OVERLAY / 'jp_banner_art.json'
ART_DIMS = OVERLAY / 'jp_art_dims.json'
SPLITS = BUILD / 'gacha_2tier_splits.json'
ART_FINAL = BUILD / 'gacha_2tier_art_final.json'
JP_GACHA_ART = BUILD / 'jp_gacha_art.json'
GL_COMPOSED = BUILD / 'out' / 'gl_official_composed'
V020_OVERLAY = BUILD / 'out' / 'v020_gl_port' / 'overlay'
SEASON_ART_DIR = (BUILD / 'out' / 'jp_offline' / 'engine' / 'static'
                  / 'client' / 'files' / 'ko' / 'season_art')
ARCHIVE_DIR = ROOT / 'translations' / 'banners-ko' / 'gacha_2tier'
DEVICE_SEASON_REL = 'exvius/data/static/client/files/ko/season_art'

GL13_MAP = {
    '99500902': '99500902_ibara.png',
    '99500903': '99500903_karten.png',
    '99501002': '99501002_chow.png',
    '99501101': '99501101_noppy.png',
    '99501103': '99501103_wylk.png',
    '99501104': '99501104_sylvie.png',
    '99501105': '99501105_malphasie.png',
    '99501106': '99501106_bbesther.png',
    '99501107': '99501107_ssesther.png',
    '99501202': '99501202_elena.png',
    '99501204': '99501204_maeve.png',
    '99501207': '99501207_fforce.png',
    '99501208': '99501208_abigail.png',
}

GL7_PREFIXES = tuple(f'40102{i:02d}' for i in range(8, 15))  # 4010208..4010214
GL7_UNITS = ('401020807', '401020907', '401021007', '401021107',
             '401021207', '401021307', '401021407')

NONGACHA_BANNER_ID = '99100019'
NONGACHA_PREVIEW_UNITS = [
    '100047707', '100032907', '100041507', '100044007',
    '100040707', '100043507', '100037407', '206003807',
    '100000215', '100015005', '401003605', '401007505',
]

LIST_SIZE = (640, 320)
DETAIL_SIZE = (626, 184)

# ---- JP 공식 얇은 디테일 배너(626x186) 1:1 매칭 ----
# Discord 덤프 gacha 폴더: 리스트(_top/_1500_01 등 640x320)와 짝꿍 얇은 배너가 함께 있다.
# 접미사를 정규화해 같은 날짜+같은 stem의 626x186을 찾고, _01(11연 본편)을 _single보다 우선한다.
DISCORD_GACHA_DIR = next((ROOT / 'inputs' / 'discord').glob('*_Files/gacha'))
_GACHA_FILE_RE = re.compile(r'gacha_(\d{8})_(.+)-[0-9a-f]{16,}\.png$')
_DETAIL_EXCLUDE = ('step', 'ticket', 'exchange', '30percent', 'free', 'half',
                   '10percent', 'box', 'coin', '_btn', '_title', '_bg', '_icon')
_DETAIL_SUFFIXES = ('_1500_top', '_1500_01', '_11ren_top', '_single_top',
                    '_top_last', '_1500', '_11ren', '_single', '_top', '_01', '_02')
# 정규화 stem이 없는 same-date 4건: 육안으로 대표 캐릭터/시리즈를 확인해 선별했다.
# 99500203 FFBE4th_pickup: 리스트와 동일 3인(4시즌) / 99501201 FFBE_pickup: 동일 듀오(엘레나·요시키리)
# 99502302 WOTV_pickup1_reprint: 리스트와 동일 캐릭터 / 99500401: 같은 날짜 공식 얇은 배너 없음(아래 합성)
SAME_DATE_DETAIL = {
    '99500203': 'FFBE4th_pickup',
    '99501201': 'FFBE_pickup',
    '99502302': 'WOTV_pickup1_reprint',
}
COMPOSED_DETAIL_FROM_LIST = ('99500401',)  # 20201030 FFBE 5주년 픽업은 626x186 짝꿍이 덤프에 없음
JP_SAMPLE_IDS = ('99500203', '99500401', '99501201', '99502302',
                 '99500101', '99500201', '99500301', '99500501',
                 '99500901', '99501301', '99501601', '99502101')


def _load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _dump(path, data, indent=1, trailing_newline=False):
    text = json.dumps(data, ensure_ascii=False, indent=indent)
    if trailing_newline:
        text += '\n'
    path.write_bytes(text.encode('utf-8'))


def _is_core(row):
    return int(row.get('rarity') or 0) >= 5


def _renorm(rows):
    """NV가 있으면 NV 총 비중 0.15로 고정하고 나머지를 비-NV 상대 비율로 배분한다. core-only면 합 1.0."""
    rows = copy.deepcopy(rows)
    nv = [r for r in rows if int(r['rarity']) == 7]
    five = [r for r in rows if int(r['rarity']) == 5]
    low = [r for r in rows if int(r['rarity']) < 5]
    if not nv and not five:
        total = sum(float(r['rate']) for r in rows)
        if total > 0 and abs(total - 1.0) >= 1e-9:
            for r in rows:
                r['rate'] = float(r['rate']) / total
        return rows
    if low:
        if nv and five:
            nv_t, five_t = 0.15, 0.30
        elif nv:
            nv_t, five_t = 0.15, 0.0
        else:
            nv_t, five_t = 0.0, 0.45
    else:
        if nv and five:
            nv_t, five_t = 1.0 / 3.0, 2.0 / 3.0
        elif nv:
            nv_t, five_t = 1.0, 0.0
        else:
            nv_t, five_t = 0.0, 1.0
    for r in nv:
        r['rate'] = nv_t / len(nv) if nv_t else 0.0
    for r in five:
        r['rate'] = five_t / len(five) if five_t else 0.0
    rows = [r for r in rows if float(r['rate']) > 0]
    low_t = 1.0 - nv_t - five_t
    low_sum = sum(float(r.get('rate') or 0) for r in low)
    if low:
        if low_sum <= 0:
            for r in low:
                r['rate'] = low_t / len(low)
        elif abs(low_sum - low_t) >= 1e-9:
            for r in low:
                r['rate'] = float(r['rate']) * (low_t / low_sum)
    return rows


def _clean_pool(rows, nongacha80, add_units=()):
    """비가챠 80명 제거 + 신규 GL 유닛(NV) 추가 후 재정규화."""
    out = [copy.deepcopy(r) for r in rows
           if str(r.get('unit_id')) not in nongacha80]
    have = {str(r['unit_id']) for r in out}
    for uid in add_units:
        if uid not in have and uid not in nongacha80:
            out.append({'unit_id': str(uid), 'rarity': 7, 'rate': 0.0})
    return _renorm(out)


def _split_pool(parent_rows, unit_set):
    rows = [copy.deepcopy(r) for r in parent_rows
            if not _is_core(r) or str(r.get('unit_id')) in unit_set]
    return _renorm(rows)


def sync_trackb_overlay():
    """v020_gl_port/overlay 의 GL 7명분을 engine_overlay 3종에 병합 (기존 동기화 패턴)."""
    names = _load(OVERLAY / 'jp_unit_names_ko.json')
    names_src = _load(V020_OVERLAY / 'jp_unit_names_ko.json')
    added_names = 0
    for key, val in names_src.items():
        if key.startswith(GL7_PREFIXES) and names.get(key) != val:
            names[key] = val
            added_names += 1
    _dump(OVERLAY / 'jp_unit_names_ko.json', names, indent=1)

    valid = _load(OVERLAY / 'jp_valid_ids.json')
    valid_src = _load(V020_OVERLAY / 'jp_valid_ids.json')
    added_valid = 0
    for kind, ids in (valid_src.get('kinds') or {}).items():
        cur = valid.setdefault('kinds', {}).setdefault(kind, [])
        have = set(cur)
        for uid in ids:
            if uid.startswith(GL7_PREFIXES) and uid not in have:
                cur.append(uid)
                added_valid += 1
        cur.sort()
    _dump(OVERLAY / 'jp_valid_ids.json', valid, indent=1, trailing_newline=True)

    nv = _load(OVERLAY / 'nv_vision_cards.json')
    nv_src = _load(V020_OVERLAY / 'nv_vision_cards.json')
    units = nv.setdefault('units', {})
    src_units = nv_src.get('units') or {}
    added_nv = 0
    for uid in GL7_UNITS:
        if uid in src_units and units.get(uid) != src_units[uid]:
            units[uid] = copy.deepcopy(src_units[uid])
            added_nv += 1
    _dump(OVERLAY / 'nv_vision_cards.json', nv, indent=1)
    return added_names, added_valid, added_nv


def apply_gl13_and_titles(art_data, splits):
    """GL 공식 합성 13장을 selected_image로 반영하고 자식명을 splits와 동기화."""
    split_names = {}
    for _pid, spec in splits['parents'].items():
        for child in spec['children']:
            split_names[child['id']] = child['name']
    by_id = {b['child_id']: b for b in art_data['banners']}
    for cid, fname in GL13_MAP.items():
        banner = by_id[cid]
        path = GL_COMPOSED / fname
        if not path.is_file():
            raise FileNotFoundError(f'GL 합성 배너 없음: {path}')
        with Image.open(path) as im:
            w, h = im.size
        banner['selected_image'] = str(path)
        sel = banner.setdefault('selected', {})
        sel['path'] = str(path)
        sel['filename'] = fname
        sel['w'] = w
        sel['h'] = h
        banner['confirmed'] = True
    for cid, name in split_names.items():
        if cid in by_id:
            by_id[cid]['name'] = name
    _dump(ART_FINAL, art_data, indent=2)
    return by_id


def _detail_stem(middle):
    """리스트/얇은 배너 파일명 중간부를 공통 stem으로 정규화한다."""
    m = middle
    if m.endswith('_top_reprint'):
        m = m[:-len('_top_reprint')] + '_reprint'
    changed = True
    while changed:
        changed = False
        for suf in sorted(_DETAIL_SUFFIXES, key=len, reverse=True):
            if m.endswith(suf):
                m = m[:-len(suf)]
                if m.endswith('_'):
                    m = m[:-1]
                changed = True
                break
    return m


def _thin_detail_index():
    """(date, stem) -> [(middle, path, w, h)] 626x186 공식 얇은 배너 인덱스."""
    index = collections.defaultdict(list)
    for path in DISCORD_GACHA_DIR.glob('*.png'):
        m = _GACHA_FILE_RE.match(path.name)
        if not m:
            continue
        date, middle = m.group(1), m.group(2)
        if any(x in middle.lower() for x in _DETAIL_EXCLUDE):
            continue
        with Image.open(path) as im:
            w, h = im.size
        if (w, h) != (626, 186):
            continue
        index[(date, _detail_stem(middle))].append((middle, path, w, h))
    return index


def _fullfit_detail_png(src_path, dst_path):
    """공식 얇은 배너가 없는 1건: 리스트 원본 전체를 잘림 없이 축소해 미러 블러 배경에 얹는다."""
    with Image.open(src_path) as im:
        im = im.convert('RGBA')
        scaled = im.resize((300, DETAIL_SIZE[1]), Image.LANCZOS)
    bg = scaled.transpose(Image.FLIP_LEFT_RIGHT).filter(ImageFilter.GaussianBlur(18))
    bg = bg.resize(DETAIL_SIZE, Image.LANCZOS)
    canvas = Image.blend(bg.convert('RGB'), Image.new('RGB', DETAIL_SIZE, (12, 10, 16)), 0.35).convert('RGBA')
    canvas.paste(scaled, ((DETAIL_SIZE[0] - scaled.width) // 2, 0))
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dst_path, format='PNG')
    return dst_path


def match_detail_images(art_data, art_by_id):
    """96장 전원에 selected_detail_image를 기록한다 (JP 공식 얇은 배너 / GL 전용 합성)."""
    index = _thin_detail_index()
    stats = collections.Counter()
    same_date_hits = []
    for banner in art_data['banners']:
        cid = banner['child_id']
        if cid in GL13_MAP:
            path = GL_COMPOSED / (GL13_MAP[cid][:-4] + '_detail.png')
            if not path.is_file():
                raise FileNotFoundError(
                    f'GL 전용 디테일 배너 없음 {cid}: {path} (build/compose_gl_official_banners.py 먼저 실행)')
            with Image.open(path) as im:
                w, h = im.size
            banner['selected_detail_image'] = str(path)
            banner['selected_detail'] = {'path': str(path), 'filename': path.name,
                                         'w': w, 'h': h, 'match_type': 'gl_detail_composed'}
            stats['gl_composed'] += 1
            continue
        list_path = Path(banner['selected_image'])
        m = _GACHA_FILE_RE.match(list_path.name)
        if not m:
            raise ValueError(f'{cid}: 리스트 파일명 파싱 실패 {list_path.name}')
        date, middle = m.group(1), m.group(2)
        stem = _detail_stem(middle)
        cands = index.get((date, stem), [])

        def rank(cand):
            cm = cand[0]
            if cm == stem:
                return 0
            if cm == stem + '_01':
                return 1
            if cm.endswith('_single'):
                return 3
            return 2

        match_type = 'exact_stem'
        chosen = min(cands, key=rank) if cands else None
        if chosen is None and cid in SAME_DATE_DETAIL:
            want = SAME_DATE_DETAIL[cid]
            hits = [c for c in index.get((date, _detail_stem(want)), []) if c[0] == want]
            if not hits:
                hits = [c for lst in index.values() for c in lst
                        if c[0] == want and _GACHA_FILE_RE.match(c[1].name).group(1) == date]
            chosen = hits[0] if hits else None
            match_type = 'same_date'
        if chosen is None and cid in COMPOSED_DETAIL_FROM_LIST:
            dst = GL_COMPOSED / f'_{cid}_detail.png'
            if not dst.is_file():
                _fullfit_detail_png(list_path, dst)
            with Image.open(dst) as im:
                w, h = im.size
            banner['selected_detail_image'] = str(dst)
            banner['selected_detail'] = {'path': str(dst), 'filename': dst.name, 'w': w, 'h': h,
                                         'match_type': 'composed_fullfit_official_list',
                                         'list_filename': list_path.name}
            stats['composed_from_list'] += 1
            same_date_hits.append((cid, 'composed_fullfit', dst.name))
            continue
        if chosen is None:
            raise ValueError(f'{cid}: 공식 얇은 디테일 배너 매칭 실패 date={date} stem={stem} file={list_path.name}')
        _cm, path, w, h = chosen
        banner['selected_detail_image'] = str(path)
        banner['selected_detail'] = {'path': str(path), 'filename': path.name, 'w': w, 'h': h,
                                     'date': date, 'match_type': match_type,
                                     'list_filename': list_path.name}
        stats[match_type] += 1
        if match_type == 'same_date':
            same_date_hits.append((cid, path.name))
    _dump(ART_FINAL, art_data, indent=2)
    print(f"  detail match: exact_stem={stats['exact_stem']} same_date={stats['same_date']} "
          f"composed_from_list={stats['composed_from_list']} gl_composed={stats['gl_composed']}")
    for hit in same_date_hits:
        print(f'    same-date/composed: {hit}')
    return stats


def _normalize_detail_png(src_path, dst_path):
    """공식 얇은 배너(626x186)를 센터 크롭 없이 626x184 RGBA로 맞춘다 (투명 여백 유지)."""
    with Image.open(src_path) as im:
        im = im.convert('RGBA')
        if im.size != DETAIL_SIZE:
            im = im.resize(DETAIL_SIZE, Image.LANCZOS)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst_path, format='PNG')
    return dst_path


def make_preview_sheets():
    """검수 시트 2장: GL 13장 전체 + JP same-date 4건 포함 샘플 12장 (최종 season_art 기준)."""
    def sheet(ids, out_name, cols=3):
        rows = (len(ids) + cols - 1) // cols
        img = Image.new('RGB', (DETAIL_SIZE[0] * cols, DETAIL_SIZE[1] * rows), (0, 0, 0))
        for i, cid in enumerate(ids):
            p = SEASON_ART_DIR / f'{cid}_detail.png'
            with Image.open(p) as im:
                img.paste(im.convert('RGB'), ((i % cols) * DETAIL_SIZE[0], (i // cols) * DETAIL_SIZE[1]))
        out = BUILD / 'out' / out_name
        img.save(out, quality=90)
        print(f'  preview sheet: {out} ({len(ids)}장)')
    sheet(list(GL13_MAP), 'preview_detail_gl13.jpg')
    sheet(list(JP_SAMPLE_IDS), 'preview_detail_jp_sample.jpg')


def _normalize_png(src_path, dst_path, size):
    """투명 여백을 건드리지 않는다: 알파 트림/센터 크롭 없이 size로 단순 리사이즈해 RGBA 저장.

    640x320 원본은 크기 그대로 보존되고, 비규격 원본(640x286/640x392 등)도
    크롭하지 않으며 전체를 size에 맞춰 리사이즈한다(투명 여백은 비율대로 유지).
    """
    with Image.open(src_path) as im:
        im = im.convert('RGBA')
        if im.size != size:
            im = im.resize(size, Image.LANCZOS)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst_path, format='PNG')
    return dst_path


def _is_gacha_key(jp_gacha_art, k):
    cpk = str((jp_gacha_art.get(k) or {}).get('cpk') or '')
    return re.fullmatch(r'gacha\d*', cpk) is not None


def _standin_pools(jp_gacha_art, banner_art, verified):
    """미사용+유일 size+gacha CPK 소속+검증 dims 보유 stand-in 키를 정렬해 반환."""
    sys.path.insert(0, str(BUILD))
    import gacha_restructure as gr
    used_keys = set(banner_art.get('art') or {})
    used_keys |= {fn for pair in gr.NATIVE_CPK_BANNERS.values() for fn in pair}
    used_sizes = {int(v['size']) for v in (banner_art.get('art') or {}).values()
                  if isinstance(v, dict) and v.get('size')}
    sz_counts = collections.Counter(int(v['size']) for v in jp_gacha_art.values())

    def dims_of(k):
        v = verified.get(k)
        return (v[1], v[2]) if v else None

    def ok(k):
        if k in used_keys or not k.endswith('.png'):
            return False
        if not _is_gacha_key(jp_gacha_art, k) or dims_of(k) is None:
            return False
        sz = int(jp_gacha_art[k]['size'])
        return sz not in used_sizes and sz_counts[sz] == 1

    all_keys = sorted(k for k in jp_gacha_art if ok(k))
    list_pool = ([k for k in all_keys if dims_of(k) == (640, 320)]
                 + [k for k in all_keys if dims_of(k) != (640, 320)
                    and k.endswith('_top.png')]
                 + [k for k in all_keys if dims_of(k) != (640, 320)
                    and not k.endswith('_top.png')])
    detail_pool = ([k for k in all_keys
                    if dims_of(k) and dims_of(k)[0] == 626]
                   + [k for k in all_keys
                      if not (dims_of(k) and dims_of(k)[0] == 626)])
    return list_pool, detail_pool, dims_of


def register_child_art(children, art_by_id, splits):
    """96개 자식 배너 정규화 + jp_banner_art/jp_art_dims 등록. child dict 에 art 반영."""
    banner_art = _load(BANNER_ART)
    dims_data = _load(ART_DIMS)
    jp_gacha_art = _load(JP_GACHA_ART)
    sys.path.insert(0, str(BUILD))
    import gacha_restructure as gr
    verified = gr._discord_gacha_verified_dims(jp_gacha_art)
    list_pool, detail_pool, dims_of = _standin_pools(
        jp_gacha_art, banner_art, verified)
    dims_map = dims_data.setdefault('dims', {})
    by_size = dims_data.setdefault('by_size', {})
    art_map = banner_art.setdefault('art', {})

    # 재실행 시 기존 season_art 엔트리 중 gacha CPK 소속 키만 재사용한다(idempotent).
    # 비가챠(banner1/banner2 등) 키는 잘못 배정된 것이므로 등록을 제거하고 새로 배정한다.
    existing = {}
    for key, entry in list(art_map.items()):
        if not isinstance(entry, dict):
            continue
        p = str(entry.get('path') or '')
        if '/season_art/' not in p or not p.endswith('.png'):
            continue
        if _is_gacha_key(jp_gacha_art, key):
            existing[p.rsplit('/', 1)[-1][:-4]] = key
        else:
            sz = entry.get('size')
            del art_map[key]
            dims_map.pop(key, None)
            if sz is not None:
                by_size.pop(str(sz), None)

    def claim(pool, cid, kind):
        tag = f'{cid}_{kind}'
        if tag in existing:
            key = existing[tag]
            d = dims_of(key)
            if d is not None:
                sz = int(jp_gacha_art[key]['size'])
                dims_map[key] = {'w': d[0], 'h': d[1], 'src': 'gacha_2tier_full'}
                by_size[str(sz)] = {'w': d[0], 'h': d[1], 'name': key}
            return key
        if not pool:
            raise ValueError(f'{tag}: stand-in 풀 소진')
        key = pool.pop(0)
        for other in (list_pool, detail_pool):
            if key in other:
                other.remove(key)
        if not _is_gacha_key(jp_gacha_art, key):
            raise ValueError(f'{tag}: 비가챠 CPK 키 배정 차단 {key}')
        d = dims_of(key)
        if d is None:
            raise ValueError(f'{tag}: 검증 dims 없는 키 배정 차단 {key}')
        sz = int(jp_gacha_art[key]['size'])
        rel = f'{DEVICE_SEASON_REL}/{tag}.png'
        art_map[key] = {'path': rel, 'size': sz}
        dims_map[key] = {'w': d[0], 'h': d[1], 'src': 'gacha_2tier_full'}
        by_size[str(sz)] = {'w': d[0], 'h': d[1], 'name': key}
        return key

    for child in children:
        cid = str(child['id'])
        src = Path(art_by_id[cid]['selected_image'])
        src_detail = Path(art_by_id[cid].get('selected_detail_image') or src)
        if not src.is_file():
            raise FileNotFoundError(f'자식 배너 이미지 없음 {cid}: {src}')
        if not src_detail.is_file():
            raise FileNotFoundError(f'자식 디테일 배너 이미지 없음 {cid}: {src_detail}')
        list_key = claim(list_pool, cid, 'list')
        detail_key = claim(detail_pool, cid, 'detail')
        name = f'{cid}_list.png'
        _normalize_png(src, SEASON_ART_DIR / name, LIST_SIZE)
        _normalize_png(src, ARCHIVE_DIR / name, LIST_SIZE)
        # 디테일은 센터 크롭 금지: 전용 얇은 배너(selected_detail_image)를 그대로 맞춘다
        name = f'{cid}_detail.png'
        _normalize_detail_png(src_detail, SEASON_ART_DIR / name)
        _normalize_detail_png(src_detail, ARCHIVE_DIR / name)
        art = dict(child.get('art') or {})
        art['banner'] = list_key
        art['detail_banner'] = detail_key
        child['art'] = art

    # 배포·보상 전용 1단 배너(99100019) 시즌 아트 매핑
    nongacha_banner = next((b for b in splits.get('_nongacha_banner_ref') or ()), None)
    if nongacha_banner is not None:
        lk = claim(list_pool, NONGACHA_BANNER_ID, 'list')
        dk = claim(detail_pool, NONGACHA_BANNER_ID, 'detail')
        nongacha_banner['art'] = {'banner': lk, 'detail_banner': dk}
    _dump(BANNER_ART, banner_art, indent=1)
    _dump(ART_DIMS, dims_data, indent=0, trailing_newline=True)
    # dims 파일은 make_jp_art_dims 와 동일하게 sort_keys 로 써야 라운드트립이 맞는다.
    text = json.dumps(dims_data, ensure_ascii=False, indent=0, sort_keys=True) + '\n'
    ART_DIMS.write_bytes(text.encode('utf-8'))
    return len(children)


def _build_nongacha_banner(audit_units):
    """배포·보상 전용 유닛 80명 균등 확률 상시 배너(99100019) 생성."""
    n = len(audit_units)
    rate = 1.0 / n
    pool = [
        {
            'unit_id': str(u['unit_id']),
            'rarity': 7 if 7 in (u.get('rarity_pool') or []) else 5,
            'rate': rate,
        }
        for u in audit_units
    ]
    pool_ids = {r['unit_id'] for r in pool}
    preview = [uid for uid in NONGACHA_PREVIEW_UNITS if uid in pool_ids]
    return {
        'id': NONGACHA_BANNER_ID,
        'region': 'jp',
        'type': 'normal',
        'source': 'jp',
        'name': '배포·보상 유닛 모음 소환',
        'description': '이벤트·미션·교환소·캠페인 배포 및 보상 전용 유닛을 한곳에서 소환할 수 있는 상시 배너입니다.',
        'detail_id': NONGACHA_BANNER_ID,
        'exe_type': 'primary',
        'ticket_group_id': 10020,
        'cost': {'kind': 'lapis', 'amount': 50},
        'draws': 1,
        'secondary_offer': {
            'cost': {'kind': 'lapis', 'amount': 500},
            'draws': 11,
            'exe_count': 1,
            'img_btn': 'gacha_btns_gold_11',
        },
        'release': '2025-01-01',
        'season': 'ffbe',
        'tab_group': 'ffbe',
        'schedule': {
            'disp_order': 43,
            'banner_type': 0,
            'window': {'from': '2025-01-01 00:00:00', 'to': '2099-12-31 23:59:59'},
        },
        'art': {'banner': '', 'detail_banner': ''},
        'preview_units': preview,
        'pool': pool,
        'banner_pool': copy.deepcopy(pool),
        'special_slot': True,
        'tier': 1,
        'has_children': False,
    }


def build_banners(splits, nongacha80, audit_units=None):
    """gacha_authored 157개 배너(1단 61 + 자식 96)를 생성. art는 register_child_art 가 채운다."""
    data = _load(AUTHORED)
    gl_add = {k: [str(u) for u in v]
              for k, v in (splits['_meta'].get('gl_additions_by_parent') or {}).items()}
    tier1 = []
    for b in data['banners']:
        if b.get('tier') == 2 or 'parent_id' in b:
            continue  # 기존 샘플 자식 제거(재실행 idempotent)
        if str(b['id']) in ('99210014', NONGACHA_BANNER_ID):
            continue  # FF14 빈 배너 제외 + 배포·보상 전용 배너는 아래에서 재생성
        tier1.append(b)
    expected = set(splits['direct_ids']) | set(splits['parents'])
    got = {str(b['id']) for b in tier1}
    if got != expected:
        raise ValueError(f'1단 배너 집합 불일치 누락={sorted(expected - got)} 초과={sorted(got - expected)}')

    by_id = {}
    for b in tier1:
        bid = str(b['id'])
        adds = list(GL7_UNITS) if bid == '99200000' else gl_add.get(bid, [])
        b['pool'] = _clean_pool(b.get('pool') or [], nongacha80, adds)
        if isinstance(b.get('banner_pool'), list):
            b['banner_pool'] = _clean_pool(b['banner_pool'], nongacha80, adds)
        preview = [str(u) for u in (b.get('preview_units') or [])
                   if str(u) not in nongacha80]
        if preview:
            for uid in adds:
                if uid not in preview and str(uid) not in nongacha80:
                    preview.append(str(uid))
        b['preview_units'] = preview
        b.pop('parent_id', None)
        b['tier'] = 1
        b['has_children'] = bid in splits['parents']
        if bid in ('99200000', '99100014'):
            b['special_slot'] = True
        else:
            b.pop('special_slot', None)
        by_id[bid] = b

    children = []
    for pid, spec in splits['parents'].items():
        parent = by_id[pid]
        rarity_by_uid = {str(r['unit_id']): int(r['rarity']) for r in parent['pool']}
        seen_core = []
        for cspec in spec['children']:
            cid = str(cspec['id'])
            units = [str(u) for u in cspec['units']]
            missing = [u for u in units if u not in rarity_by_uid]
            if missing:
                raise ValueError(f'{cid}: 부모 풀에 없는 유닛 {missing}')
            child = copy.deepcopy(parent)
            child.pop('has_children', None)
            child.pop('special_slot', None)
            child['id'] = cid
            child['detail_id'] = cid
            child['name'] = cspec['name']
            unit_set = set(units)
            child['pool'] = _split_pool(parent['pool'], unit_set)
            if isinstance(parent.get('banner_pool'), list):
                child['banner_pool'] = _split_pool(parent['banner_pool'], unit_set)
            nv_units = [u for u in units if rarity_by_uid.get(u) == 7]
            child['preview_units'] = nv_units[:5]
            child['parent_id'] = str(pid)
            child['tier'] = 2
            seen_core.extend(u for u in units if rarity_by_uid.get(u, 0) >= 5)
            children.append(child)
        parent_core = {str(r['unit_id']) for r in parent['pool'] if _is_core(r)}
        if set(seen_core) != parent_core or len(seen_core) != len(set(seen_core)):
            raise ValueError(f'부모 {pid}: 자식 core 분할 불일치 '
                             f'누락={sorted(parent_core - set(seen_core))} '
                             f'초과={sorted(set(seen_core) - parent_core)}')

    nongacha_banner = None
    if audit_units:
        nongacha_banner = _build_nongacha_banner(audit_units)
        insert_idx = next(
            (i + 1 for i, b in enumerate(tier1) if str(b['id']) == '99100014'),
            len(tier1),
        )
        tier1.insert(insert_idx, nongacha_banner)
    data['banners'] = tier1 + children
    return data, tier1, children, nongacha_banner


def main():
    splits = _load(SPLITS)
    audit = _load(BUILD / 'out' / 'nongacha_80_audit.json')
    nongacha80 = frozenset(str(u['unit_id']) for u in audit['units'])
    assert len(nongacha80) == 80, len(nongacha80)

    art_data = _load(ART_FINAL)
    art_by_id = apply_gl13_and_titles(art_data, splits)
    match_detail_images(art_data, art_by_id)

    added = sync_trackb_overlay()
    data, tier1, children, nongacha_banner = build_banners(splits, nongacha80, audit['units'])
    if nongacha_banner is not None:
        splits['_nongacha_banner_ref'] = [nongacha_banner]
    n_art = register_child_art(children, art_by_id, splits)
    make_preview_sheets()
    _dump(AUTHORED, data, indent=1)
    print(f'done: tier1={len(tier1)} children={len(children)} total={len(data["banners"])}')
    print(f'  Track B overlay: names+{added[0]} valid_ids+{added[1]} nv_cards+{added[2]}')
    print(f'  banner art registered: {n_art} children (list+detail)')
    print(f'  season_art dir: {SEASON_ART_DIR}')


if __name__ == '__main__':
    main()

