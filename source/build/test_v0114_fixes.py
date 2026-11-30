"""Regression tests for v0.1.14 Brave Shift deck persistence and CPK TOC/GTOC uppercase sort repair.

Run: PYTHONIOENCODING=utf-8 python -I -X utf8 build/test_v0114_fixes.py
"""
from __future__ import annotations

import json
import os
import pathlib
import site
import sys
import tempfile
import unittest
import zipfile

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

os.environ['MST_DIR'] = str(JP_MST)
sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER), str(REPO / 'tools'), str(REPO / 'tools' / 'vendor')]

import capture_server as cs  # noqa: E402
import cpk_inplace as ci  # noqa: E402
from cricodecs import cpk as cri_cpk, utf as cri_utf  # noqa: E402
import exvius_actions as ea  # noqa: E402
import ffbe_player as fp  # noqa: E402
import ffbe_state as fs  # noqa: E402
import jp_compat  # noqa: E402
import jp_story_patch as jsp  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)
jp_compat.install(cs)


def _fresh_player(mode: str = 'live') -> ps.PlayerState:
    p = ps.PlayerState(ps.default_state(), mode=mode)
    fs.State.player = p
    return p


class BraveShiftPersistenceTests(unittest.TestCase):
    def test_normal_party_brave_shift_persists_and_toggles_back(self):
        p = _fresh_player()
        deck = p.data['party']['decks'][0]
        iid = str(deck['members'][0]['instance_id'])
        members_csv = ','.join(f"{m['member_type']}:{m['disp_order']}:{m['instance_id']}" for m in deck['members'])

        req = json.dumps({
            'CN92arJK': [{'r21y0YzS': str(deck['id']), 'xBi3L6yR': '1'}],
            '5Eb0Rig6': [{'r21y0YzS': str(deck['id']), 'G4L0YIB2': deck['name'],
                          '2A6fYiEC': members_csv, 'w1JG7i9j': f'{iid}:1'}],
        })
        fp.apply_party_edit(req)

        self.assertEqual(deck.get('brave_shift', {}).get(iid), 1)
        reply = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='TS5Dx9aZ')
        row0 = next(r for r in reply['5Eb0Rig6'] if str(r['r21y0YzS']) == str(deck['id']))
        self.assertIn(f'{iid}:1', row0['w1JG7i9j'].split(','))

        login_reply = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='Daud71Hn')
        login_row0 = next(r for r in login_reply['5Eb0Rig6'] if str(r['r21y0YzS']) == str(deck['id']))
        self.assertIn(f'{iid}:1', login_row0['w1JG7i9j'].split(','))

        req_off = json.dumps({
            'CN92arJK': [{'r21y0YzS': str(deck['id']), 'xBi3L6yR': '1'}],
            '5Eb0Rig6': [{'r21y0YzS': str(deck['id']), 'G4L0YIB2': deck['name'],
                          '2A6fYiEC': members_csv, 'w1JG7i9j': f'{iid}:0'}],
        })
        fp.apply_party_edit(req_off)
        self.assertEqual(deck.get('brave_shift', {}).get(iid), 0)
        reply_off = p.apply_to_reply({'LhVz6aD2': [{}]}, reply_id='TS5Dx9aZ')
        row0_off = next(r for r in reply_off['5Eb0Rig6'] if str(r['r21y0YzS']) == str(deck['id']))
        self.assertIn(f'{iid}:0', row0_off['w1JG7i9j'].split(','))

    def test_per_deck_independence(self):
        p = _fresh_player()
        decks = p.data['party']['decks']
        self.assertGreaterEqual(len(decks), 2)
        d0, d1 = decks[0], decks[1]
        iid0 = str(d0['members'][0]['instance_id'])
        d1['members'] = [dict(d0['members'][0])]
        m0_csv = ','.join(f"{m['member_type']}:{m['disp_order']}:{m['instance_id']}" for m in d0['members'])
        m1_csv = f"{d1['members'][0]['member_type']}:{d1['members'][0]['disp_order']}:{iid0}"

        req = json.dumps({
            'CN92arJK': [{'r21y0YzS': str(d0['id']), 'xBi3L6yR': '1'}],
            '5Eb0Rig6': [
                {'r21y0YzS': str(d0['id']), 'G4L0YIB2': d0['name'], '2A6fYiEC': m0_csv, 'w1JG7i9j': f'{iid0}:1'},
                {'r21y0YzS': str(d1['id']), 'G4L0YIB2': d1['name'], '2A6fYiEC': m1_csv, 'w1JG7i9j': f'{iid0}:0'},
            ],
        })
        fp.apply_party_edit(req)

        rows = {str(r['r21y0YzS']): r for r in p._deck_rows()}
        self.assertIn(f'{iid0}:1', rows[str(d0['id'])]['w1JG7i9j'].split(','))
        self.assertIn(f'{iid0}:0', rows[str(d1['id'])]['w1JG7i9j'].split(','))

    def test_special_parties_preserve_brave_shift(self):
        p = _fresh_player()
        base_member = dict(p.data['party']['decks'][0]['members'][0])
        iid = str(base_member['instance_id'])
        for kind, tag in (('4', 'm9n5WfZC'), ('7', 'fqTUI1z6'), ('8', 'GV7Ej6n0'), ('11', 'zeucwm6H')):
            sp = p.special_party(kind)
            deck = sp['decks'][0]
            if not deck['members']:
                deck['members'] = [dict(base_member)]
            m_csv = ','.join(f"{m['member_type']}:{m['disp_order']}:{m['instance_id']}" for m in deck['members'])
            req = json.dumps({
                'CN92arJK': [{'r21y0YzS': str(deck['id']), 'xBi3L6yR': kind}],
                '5Eb0Rig6': [{'r21y0YzS': str(deck['id']), 'G4L0YIB2': deck['name'],
                              '2A6fYiEC': m_csv, 'w1JG7i9j': f'{iid}:1'}],
            })
            fp.apply_party_edit(req)
            groups = p.special_party_groups(kind)
            row = next(r for r in groups[tag] if str(r['r21y0YzS']) == str(deck['id']))
            self.assertIn(f'{iid}:1', row['w1JG7i9j'].split(','), f'failed for special kind {kind}')

    def test_malformed_w1JG7i9j_ignored_safely(self):
        p = _fresh_player()
        deck = p.data['party']['decks'][0]
        iid = str(deck['members'][0]['instance_id'])
        m_csv = ','.join(f"{m['member_type']}:{m['disp_order']}:{m['instance_id']}" for m in deck['members'])
        req = json.dumps({
            'CN92arJK': [{'r21y0YzS': str(deck['id']), 'xBi3L6yR': '1'}],
            '5Eb0Rig6': [{'r21y0YzS': str(deck['id']), 'G4L0YIB2': deck['name'],
                          '2A6fYiEC': m_csv, 'w1JG7i9j': f'999999999:1,{iid}:9,badentry'}],
        })
        fp.apply_party_edit(req)
        self.assertFalse(deck.get('brave_shift'))

    def test_party_load_clears_stale_deck_brave_shift(self):
        p = _fresh_player()
        deck = p.data['party']['decks'][0]
        iid = str(deck['members'][0]['instance_id'])
        m_csv = ','.join(f"{m['member_type']}:{m['disp_order']}:{m['instance_id']}" for m in deck['members'])
        fp.apply_party_edit(json.dumps({
            'CN92arJK': [{'r21y0YzS': str(deck['id']), 'xBi3L6yR': '1'}],
            '5Eb0Rig6': [{'r21y0YzS': str(deck['id']), 'G4L0YIB2': deck['name'],
                          '2A6fYiEC': m_csv, 'w1JG7i9j': f'{iid}:1'}],
        }))
        self.assertEqual(deck.get('brave_shift', {}).get(iid), 1)

        # Save slot 0 with brave_shift=0, then load it
        save_req = {
            'b7Ay4Ju8': [{
                'YLi31qam': '1', 'o0T4S52k': '0', 'G4L0YIB2': 'Saved',
                '2A6fYiEC': m_csv, 'w1JG7i9j': f'{iid}:0', 'xBi3L6yR': '1',
                'r21y0YzS': str(deck['id']), 'XZ4Kh7Ic': '',
            }]
        }
        ea.HANDLERS['CE98eghN']({}, save_req)
        load_req = {'b7Ay4Ju8': [{'YLi31qam': '1', 'o0T4S52k': '0', 'r21y0YzS': str(deck['id']), 'xBi3L6yR': '1'}]}
        ea.HANDLERS['Q7jV6pno']({'LhVz6aD2': [{}]}, load_req)
        self.assertNotIn('brave_shift', deck)
        row = next(r for r in p._deck_rows() if str(r['r21y0YzS']) == str(deck['id']))
        self.assertIn(f'{iid}:0', row['w1JG7i9j'].split(','))

    def test_party_load_refusal_keeps_brave_shift(self):
        p = _fresh_player()
        deck = p.data['party']['decks'][0]
        iid = str(deck['members'][0]['instance_id'])
        m_csv = ','.join(f"{m['member_type']}:{m['disp_order']}:{m['instance_id']}" for m in deck['members'])
        fp.apply_party_edit(json.dumps({
            'CN92arJK': [{'r21y0YzS': str(deck['id']), 'xBi3L6yR': '1'}],
            '5Eb0Rig6': [{'r21y0YzS': str(deck['id']), 'G4L0YIB2': deck['name'],
                          '2A6fYiEC': m_csv, 'w1JG7i9j': f'{iid}:1'}],
        }))
        spec = {'LhVz6aD2': [{}]}
        # Unsaved slot 99 -> refusal returns spec unchanged
        ea.HANDLERS['Q7jV6pno'](spec, {'b7Ay4Ju8': [{'YLi31qam': '1', 'o0T4S52k': '99', 'r21y0YzS': str(deck['id']), 'xBi3L6yR': '1'}]})
        self.assertEqual(deck.get('brave_shift', {}).get(iid), 1)


def _verify_cpk_sorted_and_intact(test_case: unittest.TestCase, old_bytes: bytes, new_bytes: bytes, label: str) -> None:
    test_case.assertEqual(len(old_bytes), len(new_bytes), f'{label}: size changed')
    co = cri_cpk.Cpk.load_bytes(old_bytes)
    cn = cri_cpk.Cpk.load_bytes(new_bytes)
    ohdr, _, _ = ci._table(old_bytes, 0)
    otoc, _, _ = ci._table(old_bytes, ohdr.value(0, 'TocOffset'))
    hdr, _, _ = ci._table(new_bytes, 0)
    toc, _, _ = ci._table(new_bytes, hdr.value(0, 'TocOffset'))
    n = toc.row_count
    test_case.assertEqual(otoc.row_count, n, f'{label}: row count changed')
    old_map = {(otoc.value(r, 'DirName'), otoc.value(r, 'FileName')): r for r in range(n)}
    new_map = {(toc.value(r, 'DirName'), toc.value(r, 'FileName')): r for r in range(n)}
    test_case.assertEqual(set(old_map), set(new_map), f'{label}: file set changed')
    for key in old_map:
        test_case.assertEqual(co.file_bytes(old_map[key]), cn.file_bytes(new_map[key]), f'{label}: {key!r} bytes changed')
    paths = ['/'.join(x for x in (toc.value(r, 'DirName'), toc.value(r, 'FileName')) if x) for r in range(n)]
    upper_keys = [p.upper().encode('cp932', errors='replace') for p in paths]
    test_case.assertTrue(all(upper_keys[i] <= upper_keys[i + 1] for i in range(n - 1)), f'{label}: TOC not uppercase sorted: {paths}')
    gtoc_off = hdr.value(0, 'GtocOffset')
    if gtoc_off:
        gt, _, _ = ci._table(new_bytes, gtoc_off)
        fd = cri_utf.Utf.load_bytes(gt.data(0, 'Fdata'))
        children = [fd.value(k, 'Child') for k in range(1, fd.row_count) if 0 <= fd.value(k, 'Child') < n]
        test_case.assertEqual(len(children), len(set(children)), f'{label}: duplicate GTOC Child')
        node_of_row = {fd.value(k, 'Child'): k for k in range(1, fd.row_count)}
        for k in range(1, fd.row_count):
            if k - 1 in node_of_row:
                test_case.assertEqual(fd.value(k, 'SortFlink'), node_of_row[k - 1], f'{label}: SortFlink mismatch at {k}')


class CpkTocSortTests(unittest.TestCase):
    def test_fix_554011202_and_all_32_release_targets(self):
        rel_dir = REPO / 'build' / 'out' / 'release' / 'v0.1.0'
        zips = [rel_dir / f'jpkr-data-00{n}.zip' for n in (2, 3, 4)]
        if not all(zp.is_file() for zp in zips):
            self.skipTest('release zips not present locally')

        target_set = set(jsp.TOC_SORT_TARGETS)
        self.assertIn('554011202', target_set)
        self.assertEqual(len(target_set), 32)

        checked = set()
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            for zp in zips:
                with zipfile.ZipFile(zp) as zf:
                    for name in zf.namelist():
                        stem = pathlib.Path(name).stem
                        if stem not in target_set or not name.endswith('.cpk'):
                            continue
                        old_bytes = zf.read(name)
                        cpk_path = td_p / f'{stem}.cpk'
                        cpk_path.write_bytes(old_bytes)
                        res1 = jsp.fix_cpk_toc_sort(cpk_path)
                        self.assertEqual(res1, 'sorted', f'{name} expected sorted, got {res1}')
                        new_bytes = cpk_path.read_bytes()
                        _verify_cpk_sorted_and_intact(self, old_bytes, new_bytes, name)
                        # Idempotent on second run
                        self.assertEqual(jsp.fix_cpk_toc_sort(cpk_path), 'ok', f'{name} not idempotent')
                        checked.add(stem)

        self.assertEqual(checked, target_set)


if __name__ == '__main__':
    unittest.main(verbosity=2)
