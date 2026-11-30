"""Tests ensuring remaining Global-wiki data holes are neutralized for JP."""

from __future__ import annotations

import json
import os
import site
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.append(site.getusersitepackages())

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / 'build/out/ios_engine_runtime/app'
OVERLAY_DIR = ROOT / 'build/engine_overlay'
JP_MST_DIR = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'

os.environ['MST_DIR'] = str(JP_MST_DIR)
sys.path.insert(0, str(APP_DIR))
sys.path.insert(0, str(OVERLAY_DIR))

import data_paths  # noqa: E402
data_paths.MST_DIR = str(JP_MST_DIR)
import jp_compat  # noqa: E402
import player_state  # noqa: E402


class JpGlobalCleanupTests(unittest.TestCase):
    def test_all_543_nv_vision_cards_resolve_in_jp_master(self):
        jp_compat.install_jp_nv_vision_card_guard()
        nv_units = json.loads((APP_DIR / 'nv_vision_cards.json').read_text(encoding='utf-8'))['units']
        self.assertEqual(len(nv_units), 543)
        for uid in nv_units:
            vc_id = player_state.nv_vision_card(uid)
            self.assertIsNotNone(
                player_state.vision_card_mst(vc_id),
                f'NV unit {uid} resolved to missing JP vision card {vc_id}',
            )
        # Specifically verify Dark Knight Dean (401014207) falls back to default 900020101
        self.assertEqual(player_state.nv_vision_card('401014207'), player_state.NV_DEFAULT_VISION_CARD)

        # Verify boot-time save sanitizer repairs existing invalid VC IDs in player.data['vision_cards']
        fake_player = SimpleNamespace(
            data={'vision_cards': [
                {'user_vc_id': '1', 'vc_id': '401005501', 'level': 1},
                {'user_vc_id': '2', 'vc_id': '900020101', 'level': 1},
            ]},
            dirty=False,
        )
        jp_compat.install_jp_nv_vision_card_guard(SimpleNamespace(State=SimpleNamespace(player=fake_player)))
        self.assertTrue(fake_player.dirty)
        self.assertEqual(fake_player.data['vision_cards'][0]['vc_id'], player_state.NV_DEFAULT_VISION_CARD)
        self.assertEqual(fake_player.data['vision_cards'][1]['vc_id'], '900020101')

    def test_trust_exchange_overlay_has_only_jp_valid_ids(self):
        valid = json.loads((OVERLAY_DIR / 'jp_valid_ids.json').read_text(encoding='utf-8'))
        kinds = {str(k): set(map(str, v)) for k, v in valid['kinds'].items()}
        data = json.loads((OVERLAY_DIR / 'content/trust_exchange.json').read_text(encoding='utf-8'))
        self.assertEqual(len(data['rows']), 7)
        for r in data['rows']:
            parts = str(r['7iJpH5zZ']).split(':')
            self.assertIn(parts[0], kinds)
            self.assertIn(parts[1], kinds[parts[0]])

    def test_field_treasures_catalogue_has_no_gl_only_rewards(self):
        import exvius_field_treasures as ft
        import ffbe_pipeline as pl

        # Dummy server with minimal attributes needed by install_field_treasures
        srv = SimpleNamespace()
        orig_serve = pl.serve_field_treasures
        orig_credit = ft._credit
        try:
            jp_compat.install_field_treasures(srv)
            valid = json.loads((OVERLAY_DIR / 'jp_valid_ids.json').read_text(encoding='utf-8'))
            kinds = {str(k): set(map(str, v)) for k, v in valid['kinds'].items()}
            cat = ft.catalogue()
            bad = []
            for iid, row in cat.items():
                rew = str(row.get('rewards') or row.get('reward') or '')
                for entry in rew.split(','):
                    parts = entry.strip().split(':')
                    if len(parts) >= 2 and parts[0] in kinds and parts[1] not in kinds[parts[0]]:
                        bad.append((iid, parts[0], parts[1]))
            self.assertEqual(bad, [])
        finally:
            pl.serve_field_treasures = orig_serve
            ft._credit = orig_credit

    def test_global_bundles_have_no_gl_only_items(self):
        import ffbe_player as fp

        valid = json.loads((OVERLAY_DIR / 'jp_valid_ids.json').read_text(encoding='utf-8'))
        kinds = {str(k): set(map(str, v)) for k, v in valid['kinds'].items()}
        conflicts = set(valid.get('conflict_units', []))
        jp_compat.install_jp_gl_reward_guards()
        bundles = fp._global_bundles()
        self.assertGreater(len(bundles), 0)
        early_bird = next((b for b in bundles if str(b.get('id')) == '990000101'), None)
        self.assertIsNotNone(early_bird)
        self.assertNotIn('20:1209001319:1', early_bird['contents'])
        for b in bundles:
            for entry in b.get('contents') or ():
                parts = str(entry).split(':')
                if len(parts) >= 2 and parts[0] in kinds:
                    self.assertIn(parts[1], kinds[parts[0]])
                    if parts[0] == '10':
                        self.assertNotIn(parts[1], conflicts)

    def test_raid_rewards_have_no_gl_only_items(self):
        import exvius_raid_progress as rp

        valid = json.loads((OVERLAY_DIR / 'jp_valid_ids.json').read_text(encoding='utf-8'))
        kinds = {str(k): set(map(str, v)) for k, v in valid['kinds'].items()}
        jp_compat.install_jp_gl_reward_guards()
        ev = rp.personal_event(dungeon_id='73401')
        self.assertIsInstance(ev, dict)
        milestones = ev.get('personal_milestones') or []
        self.assertGreater(len(milestones), 0)
        for row in milestones:
            r = row.get('reward') or {}
            k = str(r.get('kind'))
            iid = str(r.get('id'))
            if k in kinds:
                self.assertIn(iid, kinds[k])

    def test_parade_res_notice_sym_uses_android_key_for_ios_lookup(self):
        import re
        src = (ROOT / 'build/static_patch/src/jp_parade_res.c').read_text(encoding='utf-8')
        self.assertNotIn('changeNoticeSceneEiRKNSt3__1', src)
        notice_sym = '_ZN9GameScene17changeNoticeSceneEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEb'
        self.assertIn(notice_sym, src)
        addr_map = json.loads((ROOT / 'build/ios/ios_addr_map.json').read_text(encoding='utf-8'))
        syms = addr_map.get('symbols', {})
        entry = syms.get(notice_sym)
        self.assertIsInstance(entry, dict)
        self.assertTrue(entry.get('ios_va'))
        self.assertNotIn(entry.get('status'), ('skip_ios', 'android_only', 'missing_android_dynsym'))
        for m in re.finditer(r'exvkr_sym\(\s*"([^"]+)"\s*\)', src):
            sym = m.group(1)
            ent = syms.get(sym)
            self.assertIsInstance(ent, dict, f'Missing iOS map entry for {sym}')
            self.assertTrue(ent.get('ios_va'), f'Missing ios_va for {sym}')


if __name__ == '__main__':
    unittest.main()
