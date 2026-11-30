"""Build build/engine_overlay/jp_event_groups.json: the JP 次元の狭間 (Vortex) season and tab map.

JP-only evidence. The Global (English) event_archive.json is NOT read: the English Offline build is a
different game with a different release calendar, so its `group`/`kind`/`release` cannot classify JP content.

Where the dates come from (no JP master carries an event period: F_AREA_MST has no date column and the tile
period is server-side in SpDungeonCondMst, which the offline client does not ship):

  1. `banner` - the area's own icon row (F_AREA_MST.0HUPxDf1 -> F_ICON_MST.qtkvrS60) names a banner file
     such as `spd_20161121_bn_list_FFBE.png`. JP banner files carry the event's date in the name. Only a
     banner that exactly one served area uses is treated as that area's date (shared banners such as
     `spd_20190729_bn_list_FF10.png` are fallbacks for 176 areas and are ignored).
     `banner-link` - F_BANNER_MST rows whose link column is `2,21,<area>,<dungeon>,<mission>` advertise a
     specific JP gate area; their banner filename date is the JP event date (earliest row = original run).
     That covers 287 served areas and never disagrees with the icon banner at month level.
  2. `altema` - the Japanese wiki event list (build/out/vortex_season/altema/eventlist.tsv, source
     https://altema.jp/ffbe/eventlist-48657) matches the area's JP name against an event name or one of its
     sub-quest names (2015-12..2025-05). The earliest occurrence is used (a name that only appears as a
     reprint keeps the reprint date; when a banner exists too both are recorded).
  3. `id-neighbor` - areas with neither: the median date of the three nearest dated areas sharing the same
     F_MISSION_MST id prefix (mission ids are issued in chronological blocks; prefix 72 = 2016-08..10,
     80 = 2018-01..02, 88 = 2019-03..05, ...). Median error against the dated areas is about 3.6 months.

Season boundaries are the JP main-story part start dates (this is the JP calendar, not the Global one):
  season1 2015-10-22 第1部 ラピス編 (JP service start)
  season2 2017-02-01 第2部 パラデイア編 (Ver.2.6.0, gameranbu.jp; day not published - month only)
  season3 2019-05-30 3rdシーズン (F_BANNER_MST bnr_20190530_3rdset_gacha_rotation.png
                     「3rdシーズン開始記念」; bnr_20190823_story_rotation.png is already 3rd 2章後編)
  season4 2021-05-10 4thシーズン開幕 (F_BANNER_MST bnr_20210510_rotation_4th_season.png
                     「4thシーズン開幕！（新ストーリー追加）」, F_WORLD_MST world 5 start 2021-05-10)
  season5 2024-12-27 第5部/5thシーズン カオス編 (altema; otakuhatanosii.com/ffbe-175 confirms 2024/12/27)
JP therefore has FIVE story seasons, not the Global archive's four; GROUP_ORDER in jp_event_archive.py was
extended to season5 (the Frida menu labels are served from this JSON, so no JS change is needed).

Group rules (first match wins, recorded in `rule`/`season_rule`):
  1. collaboration: MANUAL_COLLAB_AREAS, external-IP token in the JP name, or altema category contains コラボ (except area 786).
  2. season: the area's date picks season1..5 (fallback DEFAULT_GROUP if undated).

Tab rules (GateScene main tab id; display order in the 4-tab client is 이벤트/육성/강적/스페셜 via GATE_TAB_INFO):
  1. 734 -> 1 (pinned: the one-year anniversary raid must keep working on 이벤트).
  2. 心技の試練 (JP name or altema category) -> 5 (육성, sub=1 브레이브).
  3. JP name token / altema category -> special (4), training (5), strong (3; includes ^エクストラバトル).
  4. Awakening Pearl drops (20:360xxxxxx in F_DUNGEON_MST) and former 복각 획득/각성 (7/8) -> 5 (육성, sub=0);
     former 복각 무기/강화 (9/10) -> 3 (강적).
  5. otherwise -> 1 (이벤트), filtered by the selected season in jp_event_archive.

Universe = every area the JP gate can serve (world 2 / subtype 21, with a dungeon that has a mission), the
same test jp_compat._jp_open_event_areas uses, minus jp_seal_room.SEAL_AREAS (the 182 JP 封印の間 areas: an
area must appear in exactly one of the two menus, and the seal room owns its areas' rows).

Usage: python -I -X utf8 build/make_jp_event_groups.py [--out build/engine_overlay/jp_event_groups.json]
"""
import argparse
import collections
import csv
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MASTERS = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
DEFAULT_ALTEMA = ROOT / 'build/out/vortex_season/altema/eventlist.tsv'
DEFAULT_OUT = ROOT / 'build/engine_overlay/jp_event_groups.json'
# Former 복각 sub-tab proposal (6..10 = イベント/獲得/覚醒/武器/強化); 7/8 route to 육성(5), 9/10 route to 강적(3).
DEFAULT_REPRINT_SUB = ROOT / 'build/out/vortex_season/reprint_subtab_proposal.tsv'
TRAIN_SUB_NAMES = ('육성', '브레이브')
STRONG_SUB_NAMES = ('강림·보스', '무기', '강화')
SPECIAL_SUB_NAMES = ('다크 비전즈', '크로니클', '캐릭터·기타')

# JP main-story part starts (see the docstring for the evidence of each date).
SEASON_BOUNDARIES = (
    ('2015-10-22', 'season1'),
    ('2017-02-01', 'season2'),
    ('2019-05-30', 'season3'),
    ('2021-05-10', 'season4'),
    ('2024-12-27', 'season5'),
)
LATEST_SEASON = SEASON_BOUNDARIES[-1][1]
GROUP_KEYS = tuple(key for _date, key in SEASON_BOUNDARIES) + ('collaborations',)
GROUP_LABELS = {'collaborations': '콜라보'}
for _i, (_date, _key) in enumerate(SEASON_BOUNDARIES, 1):
    GROUP_LABELS[_key] = '시즌 %d' % _i
GROUPS = tuple((key, GROUP_LABELS[key]) for key in GROUP_KEYS)
DEFAULT_GROUP = 'season1'
AREA_FILTER = {'9Pb24aSy': '2', 'Esxe71j3': '21'}   # F_AREA_MST world 2 / sp-dungeon subtype 21

# GateScene 4 main tabs (`qnUhs32P`): display order is 이벤트(1), 육성(5), 강적(3), 스페셜(4).
TABS = {'1': '이벤트', '3': '강적', '4': '스페셜', '5': '육성'}
TAB_EVENT, TAB_STRONG, TAB_SPECIAL, TAB_TRAIN = '1', '3', '4', '5'
TAB_PINNED = {'734': TAB_EVENT}

# Identical clone/reprint areas and stub/transition/banner placeholders:
# keep one canonical representative area per identical set and omit the redundant duplicates.
DUPLICATE_CLONE_AREAS = frozenset({
    # 晶石の洞窟 (permanent training, keep 3047)
    '3066', '3073', '3089', '3101', '3115', '3138', '3157', '3166', '3185', '3214',
    # モーグリ王の秘密特訓 (keep 305)
    '307',
    # 非情は七色 (keep 796)
    '866',
    # 全ての始まりにして終わりなる者 (keep 824)
    '874',
    # 真紅のゼノギアス (keep 825)
    '875',
    # ダークビジョンズ identical clones (keep 920)
    '922', '924',
    # ドラゴンクエスト ダイの大冒険 (keep 957)
    '975',
    # 英雄の塔NORMAL 1~4層+天頂 identical clone (keep 1000)
    '1002',
    # season4/5 identical reprints (keep original 4270, 4460, 4510, 4530, 4600, 4670, 4690, 6280, 6420, 6520)
    '4790', '4791', '4800', '4801', '4810', '4811', '4820', '4821', '6600', '6610',
    # 挑戦の間 subsets (115 missions each; strict subsets of 902..905)
    '930', '931', '932', '933',
    # 復刻ストイベ (empty/redundant wrappers)
    '403', '404',
    # ROAD TO GLORY / story banner / transition stubs
    '2202', '2203', '2204', '2205', '2206',
    '5112', '5121', '5131', '5141', '5151',
    '901', '3292', '3293', '3294',
    # identical reprint areas (keep original exploration/quest)
    '6304', '4472', '4292', '4312', '6275', '6263',
    # 武具強化イベント duplicates (jp_equip_grow.py exposes only 786)
    '3032', '3055', '3076', '3094', '3110', '3127',
    # reward- and enemy-identical reprints
    '843',                           # 超大型機械生命体破壊指令 (keep 757)
    '4334',                          # みんなdeチョイス (keep 4283)
    '4723', '6505', '6573',          # 9/9.5周年 1日1回 (keep 4613)
    '3092', '3093',                  # 鳴らせ！除夜の鐘！2019 (keep 3081)
    '3256', '3257',                  # 鳴らせ！除夜の鐘！2020 (keep 3255)
    '3285',                          # 鳴らせ！除夜の鐘！2022/2023 (keep 3280)
    # 0-enemy / 0-reward transition and exchange stubs
    '919', '1201', '2201', '3062',
    # 欠片の試練 category-locked duplicates (keep 950 universal hall)
    '3288', '3298', '3300',
    # system / world-map transition / playback dummy areas (not real events)
    '211', '600', '700', '1391', '1397', '1398', '1399', '1400',
})

# External IPs. `FFBE` and numbered FF titles are NOT collaborations; external-IP collaborations without a
# token in their JP area title are pinned in MANUAL_COLLAB_AREAS.
COLLAB_TOKENS = (
    'コラボ', 'SINoALICE', 'シノアリス', 'ファミリーマート', 'ファミマ', 'ドラゴンクエスト', 'DQMSL', 'ロトの紋章',
    'LoM', '聖剣', 'ゼノギアス', 'クロノ', 'サガ', 'マナ', 'NieR', 'ニーア', 'ペルソナ', 'バイオハザード',
    'トゥームレイダー', 'ララクロフト', 'KINGDOM HEARTS', 'キングダムハーツ', 'スターオーシャン', 'SOA',
    'ダイの大冒険', 'ハガレン', '鋼の錬金術師', 'テラバトル', 'ブレイブフロンティア', 'アリアナ',
    'ケイティ・ペリー', 'オクトパストラベル', 'パプワ', 'グルグル', 'アクトレイザー', 'パラサイト・イヴ',
    'ヴァルキリープロファイル', 'VP', '幻影戦争', 'FFRK', 'キングスグレイブ', 'モンハン', 'BD',
)
MANUAL_COLLAB_AREAS = {
    '943': 'collab-manual:聖剣伝説3',
    '952': 'collab-manual:聖剣伝説LoM',
    **{aid: 'collab-manual:external-ip' for aid in (
        '958', '981', '4082', '4190', '4210',
        '4370', '4371', '4372', '4373', '4375',
        '4440', '4441', '4450', '4451', '4590',
        '6290', '6291', '6292', '6293', '6390', '6391', '6392',
    )},
}
MANUAL_DATES = {
    '308': '2019-09-30',
    '309': '2019-11-26',
    '786': '2017-10-20',
    '790': '2017-11-08',
    '940': '2020-12-15',
    '943': '2021-02-19',
    '951': '2021-08-20',
    '952': '2021-08-20',
    '957': '2022-01-31',
    '995': '2024-07-31',
    '1104': '2023-03-29',
    '1106': '2024-04-11',
    '1107': '2024-03-29',
    '1199': '2022-11-30',
    '2504': '2024-12-27',
    '5001': '2021-01-12',
    '5091': '2022-03-18',
    '5092': '2022-03-18',
    '5111': '2022-05-20',
    '5112': '2022-05-20',
    '7190': '2021-10-07',
    '7191': '2021-10-07',
    '7201': '2022-01-11',
}

TAB_SPECIAL_TOKENS = (
    'ダークビジョンズ', 'クロニクルバトル', 'キャラバトル', 'ROAD TO GLORY', '英雄の塔', '門松の塔',
    'みんなdeチョイス', 'お試しバトル', 'ストーリーダイジェスト', 'playback', 'イベント予告',
    '次元の狭間', '欲望の狭間', '4thワールド', '5thシーズン', '継承の旅路', 'に遷移', 'に移動',
    'モンスターカーニバル', '（バナー）', 'シリーズボスバトル', 'エクストラルールバトル',
)
TAB_STRONG_TOKENS = (
    '降臨の間', '終・降臨連戦', '煉獄', '十二武具', '十二種族', '挑戦の間', '討滅戦',
    '幻影討伐戦', '極まりし強敵たち', '星を巡る者たちの死闘',
)
TAB_TRAIN_TOKENS = (
    '経験の間', '富豪の間', '魔石の間', '創造の間', '覚醒の間', '晶石の間', '輝石の間', '青魔法の間',
    'ボーナスの間', '強き心の修練', '欠片の試練', '叡智の殿堂', '宝物庫', '武具強化',
    'ドリームチャンス', '晶石の洞窟', 'メタルダンジョン', 'メタルの間', '特訓',
    'ジャボテン砂漠', 'ギルガメ洞窟', '夢幻の間', '強化クエスト', '欠片のアニバーサリー',
    'モーグリ王の失われた地図',
)
# altema category -> (GateScene tab, sub_tab_index, sub_rule)
ALTEMA_TAB = (
    ('真クラウンクエスト', TAB_STRONG, 2, 'strong-sub:강화'),
    ('武具強化', TAB_TRAIN, 0, ''),
    ('ダークビジョンズ', TAB_SPECIAL, 0, ''),
    ('英雄の塔', TAB_SPECIAL, 2, 'special-sub:캐릭터·기타'),
    ('門松の塔', TAB_SPECIAL, 2, 'special-sub:캐릭터·기타'),
    ('ビジョンズワールド', TAB_SPECIAL, 0, ''),
)


def load_ndjson(path, key):
    rows = {}
    with path.open(encoding='utf-8') as handle:
        for line in handle:
            line = line.strip()
            if line:
                row = json.loads(line)
                rows[str(row.get(key, ''))] = row
    return rows


def servable_areas(masters):
    """The gate's universe: world-2 subtype-21 areas with a dungeon that holds a mission."""
    areas = load_ndjson(masters / 'F_AREA_MST.ndjson', 'uv60hgDW')
    dungeons = load_ndjson(masters / 'F_DUNGEON_MST.ndjson', 'U9iHsau3')
    missions = load_ndjson(masters / 'F_MISSION_MST.ndjson', 'qo3PECw6')
    with_mission = {str(row.get('U9iHsau3') or '') for mid, row in missions.items()
                    if mid and str(row.get('U9iHsau3') or '')}
    servable = {str(row.get('uv60hgDW') or '') for did, row in dungeons.items()
                if str(did) in with_mission and str(row.get('uv60hgDW') or '')}
    out = {}
    for area_id, row in areas.items():
        area_id = str(area_id)
        if any(str(row.get(key)) != value for key, value in AREA_FILTER.items()):
            continue
        if area_id in servable:
            out[area_id] = row
    return out


def seal_area_ids():
    import sys
    sys.path.insert(0, str(ROOT / 'build/engine_overlay'))
    import jp_seal_room
    return {str(area) for area in jp_seal_room.SEAL_AREAS}


def mission_prefixes(masters):
    """{area: (first mission id as str)}; mission ids are issued in chronological blocks."""
    out = collections.defaultdict(list)
    with (masters / 'F_MISSION_MST.ndjson').open(encoding='utf-8') as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            area = str(row.get('uv60hgDW') or '')
            mission = str(row.get('qo3PECw6') or '')
            if area and mission.isdigit():
                out[area].append(int(mission))
    return {area: str(sorted(ids)[0]) for area, ids in out.items() if ids}


def banner_names(masters):
    """{area: JP banner file} from F_AREA_MST icon -> F_ICON_MST, falling back to the dungeon icon."""
    icons = load_ndjson(masters / 'F_ICON_MST.ndjson', '0HUPxDf1')
    areas = load_ndjson(masters / 'F_AREA_MST.ndjson', 'uv60hgDW')
    dungeons = load_ndjson(masters / 'F_DUNGEON_MST.ndjson', 'U9iHsau3')
    by_area = collections.defaultdict(list)
    for _did, row in dungeons.items():
        area = str(row.get('uv60hgDW') or '')
        icon = str(row.get('0HUPxDf1') or '')
        if area and icon:
            by_area[area].append(icon)
    out = {}
    for area, row in areas.items():
        names = []
        icon = str(row.get('0HUPxDf1') or '')
        if icon and (icons.get(icon) or {}).get('qtkvrS60'):
            names.append(str(icons[icon]['qtkvrS60']))
        for dungeon_icon in by_area.get(str(area), []):
            name = (icons.get(dungeon_icon) or {}).get('qtkvrS60')
            if name:
                names.append(str(name))
        if names:
            out[str(area)] = names[0]
    return out


def norm(text):
    text = unicodedata.normalize('NFKC', text or '')
    return re.sub(r'[\s　・:：\-—―~〜!！?？「」『』（）()\[\]【】,，.。]', '', text)


def parse_altema(path):
    """Parse the altema event list (tab separated: period, 【cat】|name|sub-quests|・units, banner~alt).

    A few rows have the period and a ※ note split across two lines; those are joined here. Returns
    [(start 'YYYY-MM-DD', category, event name)] ordered by start.
    """
    if not path.is_file():
        return []
    lines = path.read_text(encoding='utf-8').split('\n')
    rows = []
    buffered = None
    for line in lines:
        if not line.strip():
            continue
        tabs = line.count('\t')
        if tabs == 0:
            buffered = line
            continue
        if tabs != 2:
            continue
        if buffered:
            line = buffered + '\n' + line
            buffered = None
        period, middle, _banner = line.split('\t')
        match = re.match(r'(\d{4})/+(\d{1,2})/+(\d{1,2})', period)
        if not match:
            continue
        start = '%04d-%02d-%02d' % (int(match.group(1)), int(match.group(2)), int(match.group(3)))
        parts = [part.strip() for part in middle.split('|')]
        category = parts[0]
        names = [parts[1]] if len(parts) > 1 else []
        names += [part for part in parts[2:] if not part.startswith('・')]
        rows.append((start, category, names))
    rows.sort(key=lambda row: row[0])
    return rows


class Altema(object):
    """JP name -> (start, category, event name); earliest occurrence wins."""

    def __init__(self, rows):
        self.by_name = collections.defaultdict(list)
        self.keys = []
        for start, category, names in rows:
            for name in names:
                key = norm(name)
                if len(key) < 3:
                    continue
                self.by_name[key].append((start, category))
                self.keys.append((key, start, category))

    def match(self, name):
        key = norm(name)
        if key in self.by_name:
            start, category = sorted(self.by_name[key])[0]
            return {'date': start, 'cat': category, 'how': 'exact'}
        if len(key) >= 5:
            hits = [(start, category) for other, start, category in self.keys
                    if len(other) >= 5 and key in other]
            if hits:
                start, category = sorted(hits)[0]
                return {'date': start, 'cat': category, 'how': 'sub'}
        return None


DATE_RE = re.compile(r'spd_(\d{8})')
DATE8_RE = re.compile(r'(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])')


def banner_dates(names, served):
    """{area: 'YYYY-MM-DD'} for banner files that exactly one served area uses."""
    counts = collections.Counter(names.get(area) for area in served)
    out = {}
    for area in served:
        match = DATE_RE.search(names.get(area) or '')
        if match and counts[names[area]] == 1:
            value = match.group(1)
            out[area] = '%s-%s-%s' % (value[:4], value[4:6], value[6:])
    return out


def banner_link_dates(masters):
    """{area: earliest 'YYYY-MM-DD'} from F_BANNER_MST links written as `2,21,<area>,<dungeon>,<mission>`.

    Those banner rows are the JP master's own area advertisement list, so the date in the banner filename is
    the JP event date. The earliest row is the original run (the same area can be re-advertised on a reprint).
    """
    out = collections.defaultdict(list)
    with (masters / 'F_BANNER_MST.ndjson').open(encoding='utf-8') as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            parts = str(row.get('1X65WPLU') or '').split(',')
            if len(parts) < 3 or not all(part.strip().isdigit() for part in parts):
                continue
            ids = [int(part) for part in parts]
            if ids[0] != 2 or ids[1] != 21:
                continue
            match = DATE8_RE.search(str(row.get('6Dgaqir0') or ''))
            if match:
                out[str(ids[2])].append('%s-%s-%s' % (match.group(1), match.group(2), match.group(3)))
    return {area: min(dates) for area, dates in out.items() if dates}


def month_gap(a, b):
    return abs((int(a[:4]) - int(b[:4])) * 12 + int(a[5:7]) - int(b[5:7]))


def nearest_dates(area, prefixes, direct, same_prefix=True):
    """Dates of the three nearest dated areas (same mission prefix when asked), sorted."""
    area_no = int(area)
    prefix = str(prefixes.get(area) or '')[:2]
    if same_prefix:
        same = sorted((abs(int(other) - area_no), other) for other in direct
                      if other != area and str(prefixes.get(other) or '')[:2] == prefix)
        pool = same if same else sorted((abs(int(other) - area_no), other)
                                        for other in direct if other != area)
    else:
        pool = sorted((abs(int(other) - area_no), other) for other in direct if other != area)
    return sorted(direct[other] for _gap, other in pool[:3])


def nearest_date(area, prefixes, direct):
    """Median date of the three nearest dated areas sharing the mission prefix (else globally)."""
    near = nearest_dates(area, prefixes, direct)
    return near[len(near) // 2] if near else ''


def season_for(date):
    chosen = SEASON_BOUNDARIES[0][1]
    for boundary, key in SEASON_BOUNDARIES:
        if date >= boundary:
            chosen = key
    return chosen


def pearl_area_ids(masters):
    """Area ids whose F_DUNGEON_MST drop field (4TMf2Kjy) drops Awakening Pearls (20:360xxxxxx)."""
    out = set()
    with (masters / 'F_DUNGEON_MST.ndjson').open(encoding='utf-8') as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            drops = str(row.get('4TMf2Kjy') or '')
            if '360' not in drops:
                continue
            for token in drops.split(','):
                parts = token.split(':')
                if len(parts) >= 2 and parts[0] == '20' and parts[1].isdigit():
                    iid = int(parts[1])
                    if 360_000_000 <= iid < 361_000_000:
                        aid = str(row.get('uv60hgDW') or '')
                        if aid:
                            out.add(aid)
                        break
    return out


def group_for(area_id, name, date, altema):
    area_id = str(area_id)
    if area_id in MANUAL_COLLAB_AREAS:
        return 'collaborations', MANUAL_COLLAB_AREAS[area_id]
    for token in sorted(COLLAB_TOKENS, key=len, reverse=True):
        if token in name:
            return 'collaborations', 'collab-name:' + token
    if area_id != '786' and altema and 'コラボ' in str(altema.get('cat') or ''):
        return 'collaborations', 'collab-cat:' + altema['cat']
    if date:
        return season_for(date), 'season:' + date
    return DEFAULT_GROUP, 'no-date'


def tab_for(area_id, name, group, altema, reprint_sub=None, pearls=None):
    area_id = str(area_id)
    pinned = TAB_PINNED.get(area_id)
    if pinned:
        return pinned, 'pinned', 0, ''
    category = str((altema or {}).get('cat') or '')
    if '心技の試練' in name or '心技の試練' in category:
        return TAB_TRAIN, 'tab-brave:心技の試練', 1, 'train-sub:브레이브'
    if 'ダークビジョンズ' in name:
        return TAB_SPECIAL, 'tab-special:ダークビジョンズ', 0, ''
    if 'クロニクルバトル' in name:
        return TAB_SPECIAL, 'tab-special:クロニクルバトル', 1, 'special-sub:크로니클'
    for token in TAB_SPECIAL_TOKENS:
        if token in name:
            return TAB_SPECIAL, 'tab-special:' + token, 2, 'special-sub:캐릭터·기타'
    for token in TAB_TRAIN_TOKENS:
        if token in name:
            return TAB_TRAIN, 'tab-train:' + token, 0, ''
    for token in TAB_STRONG_TOKENS:
        if token in name:
            return TAB_STRONG, 'tab-strong:' + token, 0, ''
    for token, tab, sub, sub_rule in ALTEMA_TAB:
        if token in category:
            return tab, 'tab-cat:' + category, sub, sub_rule
    if pearls and area_id in pearls:
        return TAB_TRAIN, 'tab-pearl:覚醒', 0, ''
    sub_val = (reprint_sub or {}).get(area_id, 0)
    if sub_val in (7, 8):
        label = '획득' if sub_val == 7 else '각성'
        return TAB_TRAIN, 'tab-reprint:' + label, 0, ''
    if sub_val == 9:
        return TAB_STRONG, 'tab-reprint:무기', 1, 'strong-sub:무기'
    if sub_val == 10:
        return TAB_STRONG, 'tab-reprint:강화', 2, 'strong-sub:강화'
    return TAB_EVENT, 'tab-era:event', 0, ''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--masters', type=Path, default=DEFAULT_MASTERS)
    parser.add_argument('--altema', type=Path, default=DEFAULT_ALTEMA)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--reprint-sub', type=Path, default=DEFAULT_REPRINT_SUB)
    args = parser.parse_args()
    masters = args.masters.resolve()
    altema_path = args.altema.resolve()
    if not (masters / 'F_AREA_MST.ndjson').is_file():
        parser.error('JP masters not found: %s' % masters)

    areas = servable_areas(masters)
    chambers = seal_area_ids()
    prefixes = mission_prefixes(masters)
    names = banner_names(masters)
    altema = Altema(parse_altema(altema_path))
    banners = banner_dates(names, areas)
    links = banner_link_dates(masters)

    altema_hits = {}
    for area_id in areas:
        name = str(areas[area_id].get('G4L0YIB2') or '')
        hit = altema.match(name)
        if hit:
            altema_hits[area_id] = hit

    # Evidence per area: the JP master date wins (the area's own banner, then F_BANNER_MST's area link); the
    # altema event date is the fallback. Disagreements are kept on the record.
    direct = {}
    evidence = {}
    for area_id in areas:
        name = str(areas[area_id].get('G4L0YIB2') or '')
        banner = banners.get(area_id) or links.get(area_id) or ''
        hit = altema_hits.get(area_id)
        if banner:
            direct[area_id] = banner
            info = {'date': banner, 'date_rule': 'banner' if area_id in banners else 'banner-link'}
            if hit:
                info['altema_date'] = hit['date']
                info['altema_cat'] = hit['cat']
                if banner != hit['date']:
                    info['date_conflict'] = True
            evidence[area_id] = info
        elif hit:
            direct[area_id] = hit['date']
            evidence[area_id] = {'date': hit['date'], 'date_rule': 'altema-' + hit['how'],
                                 'altema_cat': hit['cat']}

    # JP-master anchored dates only (banner/banner-link) are used to sanity-check an altema-only date; the
    # altema dates are not allowed to vouch for each other.
    anchors = {area: info['date'] for area, info in evidence.items()
               if info.get('date') and info.get('date_rule') in ('banner', 'banner-link')}
    pearls = pearl_area_ids(masters)
    reprint_sub = {}
    if args.reprint_sub.is_file():
        with args.reprint_sub.open(encoding='utf-8', newline='') as handle:
            for row in csv.DictReader(handle, delimiter='\t'):
                value = int(row['proposed_value'])
                if not 6 <= value <= 10:
                    raise SystemExit('bad reprint sub value %r for area %s' % (value, row['area']))
                reprint_sub[str(row['area'])] = value

    rows = {}
    skipped_chambers = 0
    skipped_clones = 0
    for area_id in sorted(areas, key=int):
        if area_id in chambers:
            skipped_chambers += 1
            continue
        if area_id in DUPLICATE_CLONE_AREAS:
            skipped_clones += 1
            continue
        name = str(areas[area_id].get('G4L0YIB2') or '')
        hit = altema_hits.get(area_id)
        info = dict(evidence.get(area_id) or {})
        neighbor = nearest_date(area_id, prefixes, direct)
        block = nearest_dates(area_id, prefixes, anchors, same_prefix=False)
        older = month_gap(info.get('date'), block[1]) if ('date' in info and len(block) == 3
                                                          and month_gap(block[0], block[2]) <= 3) else 0
        if 'date' in info and info['date_rule'].startswith('altema') and older >= 18 \
                and (info['date'][:7] < block[1][:7]):
            # The wiki lists reprints too, so a name can resolve to its original run while the JP area sits in
            # a much later id/mission block (area ids are issued in chronological batches). Only an altema
            # date OLDER than the block is overridden (a newer one is a Vision World/event that reused an old
            # id range); both values are kept.
            info['altema_date'] = info['date']
            info['altema_cat'] = info.get('altema_cat') or (hit or {}).get('cat') or ''
            info['date'] = block[1]
            info['date_rule'] = 'id-neighbor:altema-conflict'
            info['date_conflict'] = True
        if 'date' not in info:
            info = {'date': neighbor, 'date_rule': 'id-neighbor'} if neighbor else {'date': '', 'date_rule': 'none'}
            if hit:
                info['altema_date'] = hit['date']
                info['altema_cat'] = hit['cat']
        if area_id in MANUAL_DATES:
            info['date'] = MANUAL_DATES[area_id]
            info['date_rule'] = 'manual'
        group, rule = group_for(area_id, name, info.get('date') or '', hit)
        tab, tab_rule, sub, sub_rule = tab_for(area_id, name, group, hit, reprint_sub, pearls)
        record = {'group': group, 'rule': rule, 'season_rule': rule,
                  'tab': tab, 'tab_rule': tab_rule,
                  'date': info.get('date') or '', 'date_rule': info.get('date_rule') or 'none',
                  'name': name}
        if sub:
            record['sub'] = sub
            record['sub_rule'] = sub_rule
        for key in ('altema_date', 'altema_cat', 'date_conflict'):
            if key in info:
                record[key] = info[key]
        rows[area_id] = record

    if '734' not in rows:
        raise SystemExit('734 (One Year Anniversary, Kupo!) is not in the served universe')
    if rows['734']['group'] != DEFAULT_GROUP:
        raise SystemExit('734 must be in %s, got %s (%s)'
                         % (DEFAULT_GROUP, rows['734']['group'], rows['734']['rule']))
    if rows['734']['tab'] != TAB_PINNED['734']:
        raise SystemExit('734 must stay on tab %s, got %s' % (TAB_PINNED['734'], rows['734']['tab']))
    reprint_rows = [aid for aid, row in rows.items() if row['tab'] == '2']
    if reprint_rows:
        raise SystemExit('retired reprint tab 2 must be empty, got %s' % (reprint_rows[:5],))
    bad_event_groups = [aid for aid, row in rows.items() if row['tab'] == TAB_EVENT and row['group'] not in GROUP_KEYS]
    if bad_event_groups:
        raise SystemExit('event tab areas outside 6 groups: %s' % (bad_event_groups[:5],))
    brave_rows = [aid for aid, row in rows.items() if row['tab'] == TAB_TRAIN and row.get('sub') == 1]
    if len(brave_rows) != 30:
        raise SystemExit('expected 30 Brave (tab 5, sub 1) areas, got %d' % len(brave_rows))
    for tab, expect_subs in ((TAB_STRONG, (0, 1, 2)), (TAB_SPECIAL, (0, 1, 2))):
        seen_subs = {row.get('sub', 0) for row in rows.values() if row['tab'] == tab}
        if seen_subs != set(expect_subs):
            raise SystemExit('tab %s missing sub-tabs: got %s' % (tab, sorted(seen_subs)))
    counts = collections.Counter(row['group'] for row in rows.values())
    missing = [key for key, _label in GROUPS if not counts[key]]
    if missing:
        raise SystemExit('empty group(s): ' + ','.join(missing))

    document = {
        'version': 1,
        'generated_by': 'build/make_jp_event_groups.py',
        'source': {'masters': str(masters),
                   'altema': str(altema_path) if altema_path.is_file() else '',
                   'altema_url': 'https://altema.jp/ffbe/eventlist-48657',
                   'servable': len(areas), 'chambers_skipped': skipped_chambers,
                   'duplicate_clones_skipped': skipped_clones},
        'season_boundaries': [{'season': key, 'start': date} for date, key in SEASON_BOUNDARIES],
        'default': DEFAULT_GROUP,
        'groups': {key: label for key, label in GROUPS},
        'tabs': dict(TABS),
        'areas': rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')

    print('servable %d, chambers skipped %d, clones skipped %d, mapped %d' % (
        len(areas), skipped_chambers, skipped_clones, len(rows)))
    for key, label in GROUPS:
        rules = collections.Counter(row['rule'] for row in rows.values() if row['group'] == key)
        print('  %-15s %-8s %3d areas  %s' % (key, label, counts[key],
                                               ', '.join('%s=%d' % pair for pair in sorted(rules.items()))))
    print('date rules: ' + ', '.join('%s=%d' % pair for pair in
                                     sorted(collections.Counter(row['date_rule'] for row in rows.values()).items())))
    print('tab rules:  ' + ', '.join('%s=%d' % pair for pair in
                                     sorted(collections.Counter(row['tab_rule'].split(':')[0]
                                                                for row in rows.values()).items())))
    tab_counts = collections.Counter(row['tab'] for row in rows.values())
    print('tabs:       ' + ', '.join('%s(%s)=%d' % (k, TABS[k], tab_counts[k]) for k in TABS))
    for tab_id, label, sub_names in (
        (TAB_TRAIN, 'train sub', TRAIN_SUB_NAMES),
        (TAB_STRONG, 'strong sub', STRONG_SUB_NAMES),
        (TAB_SPECIAL, 'special sub', SPECIAL_SUB_NAMES),
    ):
        sub_c = collections.Counter(row.get('sub', 0) for row in rows.values() if row['tab'] == tab_id)
        print('%-12s' % (label + ':') + ', '.join('%s=%d' % (sub_names[k], sub_c.get(k, 0)) for k in range(len(sub_names))))
    print('wrote %s (%d bytes)' % (args.out, args.out.stat().st_size))


if __name__ == '__main__':
    main()
