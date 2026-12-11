from __future__ import annotations

import builtins
import collections
import json
import os
import site
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.append(site.getusersitepackages())

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / 'build/out/ios_engine_runtime/app'
OVERLAY_DIR = ROOT / 'build/engine_overlay'
JP_MST_DIR = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
GHOST_FILE = 'jp_field_treasure_ghosts.json'

os.environ['MST_DIR'] = str(JP_MST_DIR)
sys.path.insert(0, str(APP_DIR))
sys.path.insert(0, str(OVERLAY_DIR))

import data_paths
data_paths.MST_DIR = str(JP_MST_DIR)
import exvius_field_treasures as ft
import ffbe_pipeline as pl
import jp_compat

SW_KIND = {}
for line in (JP_MST_DIR / 'F_SWITCH_MST.ndjson').read_text(encoding='utf-8').splitlines():
    if line.strip():
        r = json.loads(line)
        SW_KIND[str(r['8vAYn3IX'])] = str(r['5opcUT9t'])


def serve_town(loc, hide_ghost_file=False):
    ft.catalogue.cache_clear()
    orig_serve, orig_credit, real_open = pl.serve_field_treasures, ft._credit, builtins.open

    def fake_open(path, *a, **k):
        if hide_ghost_file and str(path).endswith(GHOST_FILE):
            raise FileNotFoundError(path)
        return real_open(path, *a, **k)

    def fake_original(spec, plaintext, reply_id=None):
        return {jp_compat.TREASURE_GROUP: [
            {'4tNM5fGC': iid, 'juA0Z4m7': str(row['switch'])} for iid, row in ft.catalogue().items()]}

    try:
        pl.serve_field_treasures = fake_original
        with mock.patch.object(builtins, 'open', fake_open):
            jp_compat.install_field_treasures(SimpleNamespace())
        out = pl.serve_field_treasures(
            {}, json.dumps({'1zTjkp5B': [{'6uIYE15X': loc}]}), jp_compat.RESOURCE_LOAD)
        return collections.Counter(SW_KIND.get(r['juA0Z4m7'], '?') for r in out[jp_compat.TREASURE_GROUP]), \
            {r['4tNM5fGC'] for r in out[jp_compat.TREASURE_GROUP]}
    finally:
        pl.serve_field_treasures = orig_serve
        ft._credit = orig_credit
        ft.catalogue.cache_clear()


class GhostTreasureTests(unittest.TestCase):
    def test_ghost_file_has_29_ids_and_not_unjudged(self):
        ids = json.loads((OVERLAY_DIR / GHOST_FILE).read_text(encoding='utf-8'))['ghost_row_ids']
        self.assertEqual(len(ids), 29)
        self.assertEqual(len(set(ids)), 29)

    def test_mitra_1101_denominators(self):
        kinds, ids = serve_town('1101')
        self.assertEqual(kinds['401'], 8)
        self.assertEqual(kinds['411'], 2)
        self.assertEqual(kinds['501'], 1)
        self.assertNotIn('1101005', ids)
        self.assertNotIn('1101010', ids)

    def test_missing_file_keeps_old_behaviour(self):
        kinds, ids = serve_town('1101', hide_ghost_file=True)
        self.assertEqual(kinds['401'], 10)
        self.assertIn('1101005', ids)
        self.assertIn('1101010', ids)


if __name__ == '__main__':
    unittest.main()
