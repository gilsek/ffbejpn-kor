#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""가챠 2단 구조 최종 통합 단위 테스트 (1단 60 + 2단 96 = 156개 배너).

실행: python -X utf8 build/test_gacha_2tier.py
검증: jp_gacha.extract_hierarchy / parent_id_of, EXTRA_TICKETS 부모→자식 상속,
전 부모 core 분할 무결성, 확률 재정규화(NV 총합 0.15), 비가챠 80명 제외,
Track B GL 7명 편입, GL 13장 selected_image, 96개 배너 아트 jp_banner_art 매핑.
"""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

from PIL import Image

BUILD = Path(__file__).resolve().parent
ROOT = BUILD.parent
ENGINE = BUILD / 'engine_overlay'
sys.path.insert(0, str(ENGINE))

import jp_gacha  # noqa: E402

AUTHORED = ENGINE / 'gacha_authored.json'
SPLITS = BUILD / 'gacha_2tier_splits.json'
ART_FINAL = BUILD / 'gacha_2tier_art_final.json'
SEASON_ART = (BUILD / 'out' / 'jp_offline' / 'engine' / 'static'
              / 'client' / 'files' / 'ko' / 'season_art')
ARCHIVE_ART = ROOT / 'translations' / 'banners-ko' / 'gacha_2tier'

SPECIAL_IDS = (99200000, 99100014, 99100019)
NATIVE_CPK_SPECIAL_IDS = ('99200000', '99100014')
NONGACHA_DEDICATED_ID = 99100019
EXCLUDED_BANNERS = ('99210014',)
GL7_UNITS = ('401020807', '401020907', '401021007', '401021107',
             '401021207', '401021307', '401021407')
GL7_DESIGNATED = {
    '401020807': '99100018',
    '401020907': '99100016',
    '401021007': '99100017',
    '401021107': '99100017',
    '401021207': '99100017',
    '401021307': '99100017',
    '401021407': '99100018',
}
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
DEVICE_SEASON_REL = 'exvius/data/static/client/files/ko/season_art'


def _core(rows):
    return [r for r in rows if int(r.get('rarity') or 0) >= 5]


def _common(rows):
    return [r for r in rows if int(r.get('rarity') or 0) < 5]


def _by_id(banners):
    return {str(b['id']): b for b in banners}


def _load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


class Gacha2TierTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw_text = AUTHORED.read_text(encoding='utf-8')
        cls.data = json.loads(cls.raw_text)
        cls.banners = cls.data['banners']
        cls.by_id = _by_id(cls.banners)
        cls.hierarchy = jp_gacha.extract_hierarchy(cls.banners)
        cls.splits = _load(SPLITS)
        cls.tier1 = [b for b in cls.banners if b.get('tier') == 1]
        cls.children = [b for b in cls.banners if b.get('tier') == 2]
        cls.parents = [b for b in cls.tier1 if b.get('has_children')]
        cls.direct = [b for b in cls.tier1 if not b.get('has_children')]
        cls.nongacha80 = frozenset(
            str(u['unit_id'])
            for u in _load(BUILD / 'out' / 'nongacha_80_audit.json')['units'])

    def test_counts(self):
        self.assertEqual(len(self.banners), 157)
        self.assertEqual(len(self.tier1), 61)
        self.assertEqual(len(self.children), 96)
        self.assertEqual(len(self.parents), 27)
        self.assertEqual(len(self.direct), 34)
        self.assertEqual({str(b['id']) for b in self.tier1},
                         set(self.splits['direct_ids'])
                         | set(self.splits['parents'])
                         | {str(NONGACHA_DEDICATED_ID)})
        for bid in EXCLUDED_BANNERS:
            self.assertNotIn(bid, self.by_id)

    def test_hierarchy(self):
        expected_parents = {}
        for pid, spec in self.splits['parents'].items():
            for cspec in spec['children']:
                expected_parents[cspec['id']] = int(pid)
        self.assertEqual(self.hierarchy['parents'], expected_parents)
        self.assertEqual(self.hierarchy['has_children'],
                         sorted(int(p) for p in self.splits['parents']))
        for sid in SPECIAL_IDS:
            self.assertIn(sid, self.hierarchy['special_ids'])

    def test_parent_id_of(self):
        child = self.by_id['99500703'] if '99500703' in self.by_id else self.children[0]
        cid = str(child['id'])
        pid = int(child['parent_id'])
        self.assertEqual(jp_gacha.parent_id_of(child), pid)
        self.assertEqual(jp_gacha.parent_id_of(int(cid)), pid)
        self.assertEqual(jp_gacha.parent_id_of(cid), pid)
        self.assertEqual(jp_gacha.parent_id_of({'id': cid}), pid)
        self.assertEqual(jp_gacha.parent_id_of(self.by_id[str(pid)]), 0)
        self.assertEqual(jp_gacha.parent_id_of(12345678), 0)
        self.assertEqual(jp_gacha.parent_id_of(None), 0)

    @staticmethod
    def _ticket_allowed(itid, banner):
        allowed = jp_gacha.EXTRA_TICKETS[itid][3]
        if allowed is None:
            return None
        bid = int(banner.get('id') or 0)
        pid = jp_gacha.parent_id_of(banner)
        return bid in allowed or (pid > 0 and pid in allowed)

    def test_extra_tickets_inheritance(self):
        children_by_parent = {}
        for child in self.children:
            children_by_parent.setdefault(int(child['parent_id']), []).append(child)
        checked = 0
        for itid, spec in jp_gacha.EXTRA_TICKETS.items():
            allowed = spec[3]
            if not allowed:
                continue
            for pid in allowed:
                if str(pid) not in self.by_id:
                    continue
                self.assertTrue(self._ticket_allowed(itid, self.by_id[str(pid)]),
                                f'{itid} parent {pid}')
                for child in children_by_parent.get(pid, []):
                    self.assertTrue(self._ticket_allowed(itid, child),
                                    f'{itid} -> {child["id"]}')
                    checked += 1
                other = next((c for c in self.children
                              if int(c['parent_id']) != pid), None)
                if other is not None:
                    self.assertFalse(self._ticket_allowed(itid, other),
                                     f'{itid} 다른 자식 {other["id"]}')
        self.assertGreater(checked, 0)

    def test_partition_all_parents(self):
        for pid, spec in self.splits['parents'].items():
            parent = self.by_id[pid]
            parent_core = {str(r['unit_id']) for r in _core(parent['pool'])}
            seen = []
            for cspec in spec['children']:
                cid = cspec['id']
                child = self.by_id[cid]
                self.assertEqual(child.get('tier'), 2)
                self.assertEqual(str(child.get('parent_id')), pid)
                core = _core(child['pool'])
                nv = [r for r in core if int(r['rarity']) == 7]
                self.assertGreaterEqual(len(nv), 2, f'{cid} NV {len(nv)}종')
                self.assertLessEqual(len(child['preview_units']), 5)
                self.assertEqual({str(u) for u in child['preview_units']},
                                 {str(r['unit_id']) for r in nv})
                seen.extend(str(r['unit_id']) for r in core)
                child_low = _common(child['pool'])
                parent_low = _common(parent['pool'])
                self.assertEqual([str(r['unit_id']) for r in child_low],
                                 [str(r['unit_id']) for r in parent_low],
                                 f'{cid} 공용 풀 유닛')
                child_low_total = sum(float(r['rate']) for r in child_low)
                parent_low_total = sum(float(r['rate']) for r in parent_low)
                for crow, prow in zip(child_low, parent_low):
                    self.assertAlmostEqual(float(crow['rate']) / child_low_total,
                                           float(prow['rate']) / parent_low_total,
                                           places=12, msg=f'{cid} 공용 풀 상대 확률')
            self.assertEqual(len(seen), len(set(seen)), f'{pid} 중복')
            self.assertEqual(set(seen), parent_core, f'{pid} 누락/초과')
            self.assertEqual(parent.get('tier'), 1)
            self.assertTrue(parent.get('has_children'))
        for b in self.direct:
            self.assertEqual(b.get('tier'), 1)
            self.assertFalse(b.get('has_children'), b['id'])
            self.assertNotIn('parent_id', b, b['id'])

    def test_rate_renormalization(self):
        def parts(rows):
            total = sum(float(r['rate']) for r in rows)
            nv = sum(float(r['rate']) for r in rows if int(r['rarity']) == 7)
            five = sum(float(r['rate']) for r in rows if int(r['rarity']) == 5)
            return total, nv, five

        for b in self.banners:
            bid = str(b['id'])
            if bid in ('99100014', str(NONGACHA_DEDICATED_ID)):
                continue  # 우정 포인트 소환 및 배포·보상 균등 소환 제외
            for key in ('pool', 'banner_pool'):
                total, nv, five = parts(b[key])
                self.assertLess(abs(total - 1.0), 1e-6, f'{bid}.{key} sum {total}')
                has_low = any(int(r['rarity']) < 5 for r in b[key])
                if key == 'pool' or has_low:
                    if nv > 0:
                        self.assertLess(abs(nv - 0.15), 1e-6, f'{bid}.{key} NV {nv}')
                        if five > 0:
                            self.assertLess(abs(five - 0.30), 1e-6,
                                            f'{bid}.{key} ★5 {five}')
                    elif five > 0:
                        self.assertLess(abs(five - 0.45), 1e-6, f'{bid}.{key} ★5전용 {five}')
                else:
                    # banner_pool core-only: 합 1.0에서 NV:★5 = 0.15:0.30 비율 보존
                    if nv > 0 and five > 0:
                        self.assertLess(abs(nv - 1.0 / 3.0), 1e-6, f'{bid}.{key} NV비율 {nv}')
                        self.assertLess(abs(five - 2.0 / 3.0), 1e-6, f'{bid}.{key} ★5비율 {five}')
                    else:
                        self.assertLess(abs(nv + five - 1.0), 1e-6, f'{bid}.{key} coreonly')

    def test_nv_total_is_15_percent(self):
        checked = 0
        for b in self.banners:
            rows = b['pool']
            nv_rows = [r for r in rows if int(r['rarity']) == 7]
            if not nv_rows:
                continue
            self.assertTrue(any(int(r['rarity']) != 7 for r in rows),
                            f"{b['id']} 비-NV 없음")
            total = sum(float(r['rate']) for r in rows)
            nv_share = sum(float(r['rate']) for r in nv_rows) / total
            if str(b['id']) == str(NONGACHA_DEDICATED_ID):
                self.assertGreaterEqual(nv_share, 0.15,
                                        f"{b['id']} NV 총합 {nv_share}")
            else:
                self.assertLessEqual(abs(nv_share - 0.15), 0.0001,
                                     f"{b['id']} NV 총합 {nv_share}")
            checked += 1
        self.assertEqual(checked, 150)

    def test_nongacha80_excluded_everywhere(self):
        self.assertEqual(len(self.nongacha80), 80)
        for b in self.banners:
            if str(b['id']) == str(NONGACHA_DEDICATED_ID):
                continue
            for key in ('pool', 'banner_pool', 'preview_units'):
                units = {str(r['unit_id']) if isinstance(r, dict) else str(r)
                         for r in b.get(key) or []}
                self.assertFalse(units & self.nongacha80,
                                 f'{b["id"]}.{key}: {sorted(units & self.nongacha80)[:3]}')

    def test_nongacha80_dedicated_banner(self):
        bid = str(NONGACHA_DEDICATED_ID)
        self.assertIn(bid, self.by_id)
        b = self.by_id[bid]
        self.assertEqual(b.get('tier'), 1)
        self.assertFalse(b.get('has_children'))
        self.assertTrue(b.get('special_slot'))
        self.assertEqual(b.get('tab_group'), 'ffbe')
        self.assertEqual(b.get('season'), 'ffbe')
        for key in ('pool', 'banner_pool'):
            rows = b.get(key) or []
            ids = {str(r['unit_id']) for r in rows}
            self.assertEqual(ids, self.nongacha80, f'{bid}.{key} 유닛 집합 불일치')
            self.assertEqual(len(rows), len(self.nongacha80))
            total = sum(float(r['rate']) for r in rows)
            self.assertAlmostEqual(total, 1.0, places=9, msg=f'{bid}.{key} 합계')
            expected_rate = 1.0 / len(self.nongacha80)
            for r in rows:
                self.assertAlmostEqual(float(r['rate']), expected_rate, places=9)
        preview = [str(u) for u in (b.get('preview_units') or [])]
        self.assertEqual(len(preview), 12)
        self.assertTrue(set(preview) <= self.nongacha80)
        banner_art = _load(ENGINE / 'jp_banner_art.json')['art']
        dims = _load(ENGINE / 'jp_art_dims.json')
        art = b.get('art') or {}
        for kind, field, size in (('list', 'banner', (640, 320)),
                                  ('detail', 'detail_banner', (626, 184))):
            key = art.get(field)
            self.assertTrue(key, f'{bid}.{field} 없음')
            entry = banner_art.get(key)
            self.assertIsNotNone(entry, f'{bid}.{field} jp_banner_art 미등록')
            self.assertEqual(entry.get('path'), f'{DEVICE_SEASON_REL}/{bid}_{kind}.png')
            self.assertIsNotNone((dims.get('dims') or {}).get(key))
            for art_dir in (
                SEASON_ART,
                ROOT / 'translations' / 'banners-ko' / 'gacha_ko',
                BUILD / 'out' / 'v026_dataset_reset' / 'extra_season_art',
            ):
                img_path = art_dir / f'{bid}_{kind}.png'
                self.assertTrue(img_path.is_file(), f'{img_path} 없음')
                with Image.open(img_path) as im:
                    self.assertEqual(im.size, size, f'{img_path} {im.size}')
                    self.assertEqual(im.mode, 'RGBA', f'{img_path} {im.mode}')

    def test_gl7_in_pools_and_overlay(self):
        names = _load(ENGINE / 'jp_unit_names_ko.json')
        nv_cards = _load(ENGINE / 'nv_vision_cards.json').get('units') or {}
        valid = _load(ENGINE / 'jp_valid_ids.json')
        valid_ids = set()
        for ids in (valid.get('kinds') or {}).values():
            valid_ids.update(ids)
        for uid in GL7_UNITS:
            self.assertIn(uid, names, f'{uid} 이름 없음')
            self.assertIn(uid, nv_cards, f'{uid} 비전카드 없음')
            self.assertIn(uid, valid_ids, f'{uid} valid_ids 없음')
            for key in ('pool', 'banner_pool'):
                self.assertTrue(
                    any(str(r['unit_id']) == uid for r in self.by_id['99200000'][key]),
                    f'99200000.{key} {uid}')
                self.assertTrue(
                    any(str(r['unit_id']) == uid
                        for r in self.by_id[GL7_DESIGNATED[uid]][key]),
                    f'{GL7_DESIGNATED[uid]}.{key} {uid}')

    def test_gl13_art_final(self):
        art = _load(ART_FINAL)['banners']
        self.assertEqual(len(art), 96)
        self.assertTrue(all(b.get('confirmed') for b in art))
        self.assertEqual(len({b['selected_image'] for b in art}), 96, '선택 이미지 중복')
        for b in art:
            with Image.open(b['selected_image']) as im:
                self.assertGreaterEqual(im.size[1], 280, b['child_id'])
        # 디테일 전용 얇은 배너: 96장 전원 selected_detail_image 존재 + 실제 파일 존재
        self.assertTrue(all(b.get('selected_detail_image') for b in art),
                        'selected_detail_image 누락')
        self.assertEqual(len({b['selected_detail_image'] for b in art}), 96, '디테일 이미지 중복')
        for b in art:
            cid = b['child_id']
            path = Path(b['selected_detail_image'])
            self.assertTrue(path.is_file(), f'{cid} 디테일 원본 없음: {path}')
            with Image.open(path) as im:
                if cid in GL13_MAP or cid == '99500401':
                    self.assertEqual(im.size, (626, 184), f'{cid} GL/합성 디테일 {im.size}')
                else:
                    self.assertEqual(im.size, (626, 186), f'{cid} JP 공식 디테일 {im.size}')
                self.assertIn(im.mode, ('RGBA', 'RGB', 'P'), f'{cid} 디테일 모드 {im.mode}')
            mt = (b.get('selected_detail') or {}).get('match_type')
            self.assertTrue(mt, f'{cid} selected_detail.match_type 없음')
        by_child = {b['child_id']: b for b in art}
        for cid, fname in GL13_MAP.items():
            self.assertTrue(by_child[cid]['selected_image'].endswith(fname), cid)
            self.assertEqual(by_child[cid]['selected'].get('filename'), fname, cid)
        self.assertEqual(by_child['99500903']['name'],
                         '할로윈 스페셜 II - 우아한 유혹자 릴리스')
        split_names = {c['id']: c['name']
                       for spec in self.splits['parents'].values()
                       for c in spec['children']}
        for cid, name in split_names.items():
            self.assertEqual(by_child[cid]['name'], name, cid)

    def test_child_banner_art_mapping(self):
        banner_art = _load(ENGINE / 'jp_banner_art.json')['art']
        dims = _load(ENGINE / 'jp_art_dims.json')
        path_sizes = [v['size'] for v in banner_art.values()
                      if isinstance(v, dict) and v.get('path')]
        self.assertEqual(len(path_sizes), len(set(path_sizes)),
                         'jp_banner_art path size 중복')
        used_keys = []
        for child in self.children:
            cid = str(child['id'])
            art = child.get('art') or {}
            for kind, field, size in (('list', 'banner', (640, 320)),
                                      ('detail', 'detail_banner', (626, 184))):
                key = art.get(field)
                self.assertTrue(key, f'{cid}.{field} 없음')
                used_keys.append(key)
                entry = banner_art.get(key)
                self.assertIsNotNone(entry, f'{cid}.{field} jp_banner_art 미등록: {key}')
                self.assertEqual(entry.get('path'),
                                 f'{DEVICE_SEASON_REL}/{cid}_{kind}.png')
                self.assertGreater(int(entry.get('size') or 0), 0)
                d = (dims.get('dims') or {}).get(key)
                self.assertIsNotNone(d, f'{cid}.{field} dims 미등록: {key}')
                local = SEASON_ART / f'{cid}_{kind}.png'
                self.assertTrue(local.is_file(), f'{local} 없음')
                with Image.open(local) as im:
                    self.assertEqual(im.size, size, f'{local} {im.size}')
                    self.assertEqual(im.mode, 'RGBA', f'{local} {im.mode}')
                arch = ARCHIVE_ART / f'{cid}_{kind}.png'
                self.assertTrue(arch.is_file(), f'{arch} 없음')
        self.assertEqual(len(used_keys), len(set(used_keys)), '자식 art 키 중복')
        # 기존 1단 배너 매핑 보존 (네이티브 CPK 2종 제외)
        for b in self.tier1:
            if str(b['id']) in ('99200000', '99100014'):
                continue
            key = (b.get('art') or {}).get('banner')
            self.assertIn(key, banner_art, f'1단 {b["id"]} art 키 유실')

    def test_all_art_keys_are_gacha_cpk(self):
        import re
        jp_gacha_art = _load(BUILD / 'jp_gacha_art.json')
        banner_art = _load(ENGINE / 'jp_banner_art.json')['art']
        dims = _load(ENGINE / 'jp_art_dims.json')
        dims_map = dims.get('dims') or {}
        by_size = dims.get('by_size') or {}
        checked = 0
        for b in self.banners:
            bid = str(b['id'])
            for field in ('banner', 'detail_banner'):
                key = (b.get('art') or {}).get(field)
                self.assertTrue(key, f'{bid}.{field} 없음')
                self.assertFalse(key.startswith('bn_'), f'{bid}.{field} bn_ 키: {key}')
                info = jp_gacha_art.get(key)
                self.assertIsNotNone(info, f'{bid}.{field} jp_gacha_art 미등록: {key}')
                cpk = str(info.get('cpk') or '')
                self.assertTrue(re.fullmatch(r'gacha\d*', cpk),
                                f'{bid}.{field} 비가챠 CPK {cpk}: {key}')
                entry = banner_art.get(key)
                if bid in NATIVE_CPK_SPECIAL_IDS:
                    checked += 1
                    continue
                self.assertIsNotNone(entry, f'{bid}.{field} jp_banner_art 미등록: {key}')
                if b.get('tier') == 1 and bid != str(NONGACHA_DEDICATED_ID):
                    checked += 1
                    continue
                self.assertEqual(int(entry.get('size') or 0),
                                 int(info['size']), f'{bid}.{field} size 불일치: {key}')
                d = dims_map.get(key)
                self.assertIsNotNone(d, f'{bid}.{field} dims 미등록: {key}')
                self.assertGreater(int(d.get('w') or 0), 0, f'{bid}.{field} dims w: {key}')
                self.assertGreater(int(d.get('h') or 0), 0, f'{bid}.{field} dims h: {key}')
                bs = by_size.get(str(int(info['size'])))
                self.assertIsNotNone(bs, f'{bid}.{field} by_size 미등록: {key}')
                self.assertEqual(bs.get('name'), key, f'{bid}.{field} by_size 이름: {key}')
                self.assertEqual((int(bs.get('w') or 0), int(bs.get('h') or 0)),
                                 (int(d['w']), int(d['h'])), f'{bid}.{field} by_size 치수: {key}')
                checked += 1
        self.assertEqual(checked, 314)

    def test_direct_banners_not_folded(self):
        for sid in SPECIAL_IDS:
            self.assertTrue(self.by_id[str(sid)].get('special_slot'))

    def test_schema_integrity(self):
        ids = [str(b['id']) for b in self.banners]
        self.assertEqual(len(ids), len(set(ids)), '배너 id 중복')
        required = {'id', 'name', 'cost', 'schedule', 'pool', 'preview_units'}
        for b in self.banners:
            self.assertTrue(required <= set(b), b.get('id'))
            self.assertEqual(str(b.get('detail_id')), str(b['id']))
            for row in b['pool']:
                self.assertIn('unit_id', row)
                self.assertIn('rarity', row)
                self.assertGreater(float(row['rate']), 0)
        inherited = ('cost', 'secondary_offer', 'ticket_group_id',
                     'tab_group', 'season', 'schedule')
        for child in self.children:
            parent = self.by_id[str(child['parent_id'])]
            for key in inherited:
                self.assertEqual(child.get(key), parent.get(key),
                                 f'{child["id"]}.{key}')
        self.assertEqual(
            json.dumps(self.data, ensure_ascii=False, indent=1),
            self.raw_text)


if __name__ == '__main__':
    unittest.main()

