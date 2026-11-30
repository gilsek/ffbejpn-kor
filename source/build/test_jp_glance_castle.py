"""End-to-end tests for the グランス城・探索 (7640101 / 7640102) monster reconstruction.

Covers the overlay module `build/engine_overlay/jp_glance_castle.py`, its generated data
`jp_glance_castle_monsters.json`, and the real request path (encrypted
DungeonResourceLoadMstListRequest through LocalGame/capture_server).

Run:  python -I -X utf8 build/test_jp_glance_castle.py
"""
from __future__ import annotations

import json
import os
import site
import subprocess
import sys
import tempfile
import unittest

sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
MST = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
INDEX = os.path.join(ROOT, 'build', 'out', 'ios_engine_runtime', 'app', 'content', 'battle')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')
DATA = os.path.join(OVERLAY, 'jp_glance_castle_monsters.json')
GENERATOR = os.path.join(ROOT, 'build', 'make_jp_glance_castle.py')

os.environ['MST_DIR'] = MST
os.environ['STATE'] = '0'                       # never persist a test save
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

if not os.path.isdir(MST) or not os.path.isdir(INDEX):
    print('SKIP: JP masters / battle index not found')
    raise SystemExit(2)

import battle_content as bc                    # noqa: E402
import capture_server as cs                    # noqa: E402
import ffbe_crypto as crypto                   # noqa: E402
import ffbe_player as fp                       # noqa: E402
import ffbe_state                               # noqa: E402
import jp_compat                               # noqa: E402
import local_game                              # noqa: E402
import player_state as ps                      # noqa: E402

ps.MST_DIR = fp.MST_DIR = MST
fp.DATA_ROOT = os.path.dirname(os.path.dirname(MST))

MISSIONS = {'7640101': 10, '7640102': 5}
BOSS_HP = {'301141000': 3600000, '301141001': 3600000,
           '305241000': 4000000, '305241001': 4000000}
ENDPOINTS = json.load(open(os.path.join(ENGINE, 'endpoints.json'), encoding='utf8'))['by_class']
REPLIES = os.path.join(ENGINE, 'responses.json')

_INSTALLED = False


def _fresh_player():
    return ps.PlayerState(ps.default_state(), mode='ephemeral')


def _ensure_installed():
    global _INSTALLED
    if _INSTALLED:
        return
    fp.State.player = _fresh_player()
    jp_compat.install(cs)
    cs.State.by_reqid, cs.State.by_token = ffbe_state.load_endpoints(
        os.path.join(ENGINE, 'endpoints.json'))
    cs.State.replies = {k: v for k, v in json.load(open(REPLIES, encoding='utf8')).items()
                        if not k.startswith('_')}
    cs.State.replies_path = REPLIES
    cs.State.replies_mtime = os.path.getmtime(REPLIES)
    cs.State.outdir = tempfile.mkdtemp(prefix='glance-test-')
    _INSTALLED = True


def _read_tsv(table):
    with open(os.path.join(INDEX, table + '.tsv'), encoding='utf8') as fh:
        fields = json.loads(fh.readline()[1:])['fields']
        return [dict(zip(fields, line.rstrip('\n').split('\t'))) for line in fh if line.strip()]


class GlanceCastleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _ensure_installed()
        cls.doc = json.load(open(DATA, encoding='utf8'))
        cls.actors = set(cls.doc['actors'])

    def setUp(self):
        fp.State.player = _fresh_player()

    # --- helpers -------------------------------------------------------------------------------
    def field_bundle(self, mid):
        return bc.field_mission_bundle(cs.State.replies['jnw49dUq'], ps.mission_row(mid))

    def exchange(self, name, plaintext, expected_status=200):
        ep = ENDPOINTS[name]
        envelope = {
            'TEAYk6R1': {'z5hB3P01': ep['request_id'], 'ytHoz4E2': '1', '9K0Pzcpd': '1166'},
            't7n6cVWf': {'qrVcDe48': crypto.cbc_encrypt(
                crypto.key16(ep['encode_key']), json.dumps(plaintext).encode(), double_pad=True)},
        }
        game = local_game.LocalGame.__new__(local_game.LocalGame)
        game.server = cs
        response = game.request('POST', '/lapisProd/app/php/gme/actionSymbol/'
                                + ep['url_token'] + '.php', json.dumps(envelope))
        self.assertEqual(response.status, expected_status)
        if expected_status != 200:
            return response
        key = (ep['request_id'] if cs.State.reply_key == 'reqid'
               else ep['request_id'][:8] if cs.State.reply_key == 'reqid8'
               else ep['encode_key'])
        raw = crypto.cbc_decrypt(crypto.key16(key),
                                 json.loads(response.body)['t7n6cVWf']['qrVcDe48'])
        padding = raw[-1] if raw else 0
        if 1 <= padding <= 16 and raw[-padding:] == bytes([padding]) * padding:
            raw = raw[:-padding]
        return json.loads(raw)

    def load_mission(self, mid):
        return self.exchange('DungeonResourceLoadMstListRequest',
                             {'1zTjkp5B': [{'6uIYE15X': mid}]})

    # --- data / generator ----------------------------------------------------------------------
    def test_01_data_covers_the_fifteen_actors_only(self):
        self.assertEqual(len(self.doc['monsters']), 15)
        self.assertEqual(len(self.doc['parts']), 15)
        self.assertEqual(self.actors, {
            '104061000', '104061001', '108231006', '108231007', '205711006', '205711007',
            '205731000', '212101000', '301141000', '301141001', '302031003', '303041005',
            '305241000', '305241001', '310001004'})
        base_monsters = {row['xqartN26'] for row in _read_tsv('F_MONSTER_MST')}
        base_parts = {row['xqartN26'] for row in _read_tsv('F_MONSTER_PARTS_MST')}
        for pid in self.actors:  # the whole premise: every id was absent from the JP index
            self.assertNotIn(pid, base_monsters)
            self.assertNotIn(pid, base_parts)
        for mid, info in self.doc['missions'].items():
            self.assertEqual(len(info['actors']), MISSIONS[mid])
            self.assertEqual(info['group_rows'], 31 if mid == '7640101' else 15)
            self.assertEqual(sorted(info['actors']), sorted(
                {row['xqartN26'] for row in _read_tsv('F_BATTLE_GROUP_MST')
                 if row['2fY1IomW'].startswith(mid) and len(row['2fY1IomW']) == len(mid) + 2}))

    def test_02_parts_have_complete_engine_contract_and_provenance(self):
        parts = {row['xqartN26']: row for row in self.doc['parts']}
        monsters = {row['xqartN26']: row for row in self.doc['monsters']}
        for pid, info in self.doc['actors'].items():
            with self.subTest(part=pid):
                row = parts[pid]
                for token in bc.PARTS_TOKENS:
                    self.assertIn(token, row, 'parts row lacks engine token ' + token)
                self.assertEqual(row['G4L0YIB2'], info['name'])
                self.assertEqual(row['a9qg8vnP'], info['race'])
                self.assertEqual(row['7wV3QZ80'], str(info['level']))
                self.assertEqual(row['e56NZY42'], '0')
                self.assertGreater(int(row['fh31sk7B']), 0)
                for token in ('9NBV1XCS', 'Pn5w9dfh', '84FJM3PD', 'T8xMDAZ4'):
                    self.assertGreater(int(row[token]), 0)
                self.assertGreaterEqual(info['calibration']['source_rows'], 1)
                self.assertTrue(info['calibration']['source_ids'])
                self.assertTrue(info['calibration']['scaled_medians'])
                self.assertTrue(info['hp_basis'])
                self.assertTrue(info['combat_basis'])
                self.assertEqual(monsters[pid]['G4L0YIB2'], info['name'])
                self.assertEqual(monsters[pid]['V9j8wJcC'], str(int(pid) // 100))
        for pid, hp in BOSS_HP.items():
            if pid.endswith('001'):
                with self.subTest(boss=pid):
                    self.assertEqual(int(parts[pid]['fh31sk7B']), hp)
        self.assertLess(int(parts['301141000']['fh31sk7B']), BOSS_HP['301141001'])
        self.assertLess(int(parts['305241000']['fh31sk7B']), BOSS_HP['305241001'])
        # Five-body Imp formations keep their aggregate inside the tier's Chimera budget.
        self.assertEqual(int(parts['104061001']['fh31sk7B']) * 5, BOSS_HP['301141001'])
        easy_budget = int(parts['301141000']['fh31sk7B'])
        self.assertLessEqual(abs(int(parts['104061000']['fh31sk7B']) * 5 - easy_budget), 4)
        self.assertLess(int(parts['104061000']['fh31sk7B']), int(parts['104061001']['fh31sk7B']))

    def test_03_generator_is_reproducible(self):
        result = subprocess.run([sys.executable, '-I', '-X', 'utf8', GENERATOR, '--check'],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    # --- derivation and the real request -------------------------------------------------------
    def test_04_field_bundle_contains_every_actor_and_original_groups(self):
        for mid, count in MISSIONS.items():
            with self.subTest(mission=mid):
                bundle = self.field_bundle(mid)
                monsters = {row['xqartN26'] for row in bundle['wbet57nF']}
                parts = {row['xqartN26'] for row in bundle['bV34YIJQ']}
                self.assertEqual(monsters, set(self.doc['missions'][mid]['actors']))
                self.assertEqual(parts, monsters)
                self.assertEqual(len(bundle['Bi6hVv34']), 31 if mid == '7640101' else 15)
                self.assertNotIn('an6TB4WS', bundle)  # field missions open no combat phase
                self.assertTrue(bundle.get('1IfDqR4n'))
                # the skill rows the borrowed sets reference are all served
                served = {row['6E5u1xrs'] for row in bundle.get('Wp39QX52', [])}
                for row in bundle['bV34YIJQ']:
                    set_id = row['A5x02C6a']
                    if set_id in ('', '0'):
                        continue
                    entry = next(r for r in _read_tsv('F_MONSTER_SKILL_SET_MST')
                                 if r['A5x02C6a'] == set_id)
                    wanted = {s for s in entry['7qxLC5hP'].split(',') if s}
                    self.assertTrue(wanted <= served)

    def test_05_battle_start_request_serves_the_reconstructed_rows(self):
        seen = set()
        for mid, count in MISSIONS.items():
            with self.subTest(mission=mid):
                reply = self.load_mission(mid)
                self.assertIsInstance(reply, dict)
                monsters = {row['xqartN26']: row for row in reply['wbet57nF']}
                parts = {row['xqartN26']: row for row in reply['bV34YIJQ']}
                self.assertEqual(len(monsters), count)
                self.assertEqual(len(parts), count)
                self.assertEqual(set(monsters), set(self.doc['missions'][mid]['actors']))
                self.assertEqual(len(reply['Bi6hVv34']), 31 if mid == '7640101' else 15)
                self.assertEqual(len(reply['1IfDqR4n']), 1)
                self.assertEqual(reply['1IfDqR4n'][0]['qo3PECw6'], mid)
                self.assertNotIn('an6TB4WS', reply)
                seen.update(monsters)
                for pid, row in parts.items():
                    self.assertEqual(row['7wV3QZ80'], str(self.doc['actors'][pid]['level']))
        self.assertEqual(seen, self.actors)

    def test_06_other_missions_do_not_gain_the_repaired_ids(self):
        source = bc._default_index_source()
        loaded = source.load('F_MONSTER_MST')
        self.assertEqual(len(loaded), len(_read_tsv('F_MONSTER_MST')) + 15)
        ids = [row['xqartN26'] for row in loaded]
        self.assertEqual(len(ids), len(set(ids)))  # nothing appended twice
        for mid in ('1110100', '1110101', '10050101'):
            with self.subTest(mission=mid):
                if ps.mission_row(mid) is None:
                    continue
                bundle = self.field_bundle(mid)
                self.assertFalse({row['xqartN26'] for row in bundle.get('wbet57nF', [])}
                                 & self.actors)


if __name__ == '__main__':
    unittest.main(verbosity=2)
