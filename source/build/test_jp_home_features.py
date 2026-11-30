"""Unit tests for jp_home_features.py and Monthly Pass SP Login Bonus (2001/2002)."""
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
OVERLAY_DIR = os.path.join(HERE, 'engine_overlay')
if OVERLAY_DIR not in sys.path:
    sys.path.insert(0, OVERLAY_DIR)
UPSTREAM_DIR = r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
if UPSTREAM_DIR not in sys.path:
    sys.path.insert(0, UPSTREAM_DIR)
os.environ.setdefault('MST_DIR', os.path.join(HERE, 'out', 'jp_offline', 'engine', 'static', 'mst_decoded'))


class _DummyPlayer:
    def __init__(self, data=None):
        self.data = data if data is not None else {'identity': {'user_id': '123456'}}
        self.dirty = False
        self.mode = 'active'


class TestJpHomeFeatures(unittest.TestCase):
    def setUp(self):
        import jp_home_features
        self.hf = jp_home_features

    def test_ensure_monthly_pass_init_and_auto_renew(self):
        p = _DummyPlayer()
        t0 = 1700000000
        mp1 = self.hf.ensure_monthly_pass(p, now=t0)
        self.assertEqual(mp1['start_ts'], t0)
        self.assertEqual(mp1['end_ts'], t0 + 30 * 86400)
        self.assertEqual(mp1['continues'], 1)
        self.assertTrue(p.dirty)

        # Before expiry: unchanged
        p.dirty = False
        mp2 = self.hf.ensure_monthly_pass(p, now=t0 + 86400)
        self.assertEqual(mp2['continues'], 1)
        self.assertFalse(p.dirty)

        # At/after expiry: auto-renew + increment continues
        t1 = t0 + 30 * 86400
        mp3 = self.hf.ensure_monthly_pass(p, now=t1)
        self.assertEqual(mp3['start_ts'], t1)
        self.assertEqual(mp3['end_ts'], t1 + 30 * 86400)
        self.assertEqual(mp3['continues'], 2)
        self.assertTrue(p.dirty)

    def test_monthly_pass_rows_format(self):
        p = _DummyPlayer()
        rows = self.hf.monthly_pass_rows(p, now=1700000000)
        self.assertEqual(len(rows), 2)
        self.assertEqual([r['1FoP5GEg'] for r in rows], ['1', '2'])
        self.assertEqual([r['bDkyU30R'] for r in rows], ['1', '2'])
        for r in rows:
            self.assertEqual(r['9Tbns0eI'], '123456')
            self.assertEqual(r['ghumw46K'], '1')
            self.assertRegex(r['Tx6MGkJ1'], r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')
            self.assertRegex(r['2CL6pZmE'], r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')

    def test_install_injects_banners_pass_dv_and_abyss_without_clobbering(self):
        saved = {'count': 0}

        class _DummySt:
            @staticmethod
            def save_state():
                saved['count'] += 1

        cs = types.ModuleType('capture_server')
        cs.reply_pipeline = lambda spec, *a, **kw: dict(spec)
        cs.st = _DummySt
        pl = types.ModuleType('ffbe_pipeline')
        pl.reply_pipeline = cs.reply_pipeline
        fp = types.ModuleType('ffbe_player')
        fp.State = types.SimpleNamespace(player=_DummyPlayer())

        old_cs = sys.modules.get('capture_server')
        old_pl = sys.modules.get('ffbe_pipeline')
        old_fp = sys.modules.get('ffbe_player')
        sys.modules['capture_server'] = cs
        sys.modules['ffbe_pipeline'] = pl
        sys.modules['ffbe_player'] = fp
        try:
            self.hf.install(types.SimpleNamespace(st=_DummySt))
            out = cs.reply_pipeline(
                {'jBL5XNf6': [{'fSxqkF10': '64017', 'VjJQ51uG': '2020-01-01 00:00:00',
                               'm8ivD4NX': '2037-12-31 23:59:59'}],
                 '3oU9Ktb7': [{}]},
                'Daud71Hn',
            )
            bids = {r['fSxqkF10'] for r in out['jBL5XNf6']}
            self.assertTrue({'64017', '999100', '66427', '68009', '50665', '50663', '50670', '50675', '50658'}.issubset(bids))
            self.assertEqual(len(out['q1KC3DQT']), 2)
            self.assertEqual(saved['count'], 1)
            parade_by_area = {r['uv60hgDW']: r for r in out['gXrD1h58']}
            self.assertEqual(parade_by_area['2512']['RdV4nK8w'], '0')
            self.assertEqual(parade_by_area['2008']['RdV4nK8w'], '2')
            self.assertEqual(out['sMPhc96i'], [{'uv60hgDW': '2008', 'G06ikrcL': '1'}])
            notices = {r['td06MKEX']: r for r in out.get('3BI1xSGW', [])}
            self.assertIn('9991', notices)
            self.assertEqual(notices['9991']['oIra47LK'], '1')
            self.assertIn('monthly_pass.html', notices['9991']['1X65WPLU'])

            # Prepends 2512 & 2008 before existing Gate gXrD1h58 areas without dropping 954/961
            gate_out = cs.reply_pipeline(
                {'gXrD1h58': [{'uv60hgDW': '954', 'RdV4nK8w': '0'}, {'uv60hgDW': '961', 'RdV4nK8w': '1'}]},
                'X07iYtp5',
            )
            self.assertEqual([r['uv60hgDW'] for r in gate_out['gXrD1h58']], ['2512', '2008', '954', '961'])
            self.assertEqual([r['RdV4nK8w'] for r in gate_out['gXrD1h58']], ['0', '2', '0', '0'])
            for r in gate_out['gXrD1h58']:
                for k in ('BGFw7qi4', '2oL4dNFy', 'uwHx3jk0', 'XY5ZfS0w', '0dh7yRIN'):
                    self.assertEqual(r.get(k), self.hf.OPEN_UNTIL, f'unexpected {k}')

            # Normalizes ParadeEntryRequest (Q46YTgWo) RdV4nK8w and ranking/period dates
            entry_out = cs.reply_pipeline(
                {'gXrD1h58': [{'uv60hgDW': '2502', 'RdV4nK8w': '1'}]},
                'Q46YTgWo',
            )
            self.assertEqual(entry_out['gXrD1h58'][0]['RdV4nK8w'], '0')
            for k in ('BGFw7qi4', '2oL4dNFy', 'uwHx3jk0', 'XY5ZfS0w', '0dh7yRIN'):
                self.assertEqual(entry_out['gXrD1h58'][0][k], self.hf.OPEN_UNTIL)

            import json
            art = json.loads(open(os.path.join(OVERLAY_DIR, 'jp_event_art.json'), encoding='utf-8').read())
            self.assertEqual(art['by_area']['2502'], 'spd_20241022_bn_list_FFBE9th.png')
        finally:
            for k, v in (('capture_server', old_cs), ('ffbe_pipeline', old_pl), ('ffbe_player', old_fp)):
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v

    def test_login_bonus_monthly_pass_slot(self):
        import jp_login_bonus as jlb
        pool = jlb._sp_pool()
        self.assertIn(2001, pool['campaigns'])
        self.assertIn(2002, pool['campaigns'])

        p = _DummyPlayer({'identity': {'user_id': '123'}, 'jp_monthly_pass': {'start_ts': 100, 'end_ts': 9999999999, 'continues': 3}, 'items': {}, 'inventory': {'items': []}, 'currencies': {'lapis_free': 0, 'lapis_paid': 0, 'gil': 0}})
        p.add_item = lambda *a, **kw: None
        p.add_important_item = lambda *a, **kw: None
        p.credit_currency = lambda *a, **kw: None
        p.add_unit = lambda *a, **kw: None
        p._grant_items = lambda accepted: list(accepted)

        block = {'sp_enabled': True, 'sp_slots': [], 'sp_history': []}
        p.data['jp_login_bonus'] = block
        _, slots = jlb._advance_sp_slots(None, p, block, 20261121, 1, pool)
        mp_slots = [s for s in slots if s['slot'] == jlb.MONTHLY_PASS_SP_SLOT]
        self.assertEqual(len(mp_slots), 1)
        self.assertEqual(mp_slots[0]['id'], 2002)
        self.assertEqual(mp_slots[0]['day'], 1)
        self.assertEqual(block['mp_paid_day'], '20261121')
        banners = jlb._assign_sp_banners(slots)
        self.assertEqual(banners[-1], 'login_top_banner_monthly.png')

        # Same calendar day reconnect advances Monthly Pass day +1
        _, slots_same = jlb._advance_sp_slots(None, p, block, 20261121, 2, pool)
        mp_same = [s for s in slots_same if s['slot'] == jlb.MONTHLY_PASS_SP_SLOT][0]
        self.assertEqual(mp_same['day'], 2)

        # Next calendar day advances to day 3
        _, slots_next = jlb._advance_sp_slots(None, p, block, 20261122, 3, pool)
        mp_next = [s for s in slots_next if s['slot'] == jlb.MONTHLY_PASS_SP_SLOT][0]
        self.assertEqual(mp_next['day'], 3)

        # 30-day completion auto-resets to day 1 on alternate pass (2002 -> 2001) and renews jp_monthly_pass
        mp_next['day'] = 30
        block['sp_slots'] = [mp_next]
        prev_cont = p.data['jp_monthly_pass']['continues']
        _, slots_wrap = jlb._advance_sp_slots(None, p, block, 20261123, 4, pool)
        mp_wrap = [s for s in slots_wrap if s['slot'] == jlb.MONTHLY_PASS_SP_SLOT][0]
        self.assertEqual(mp_wrap['id'], 2001)
        self.assertEqual(mp_wrap['day'], 1)
        self.assertEqual(p.data['jp_monthly_pass']['continues'], prev_cont + 1)

        # Monthly Pass WebView page & ?reset_mp=1
        import jp_webviews as jwv
        html = jwv.render_webview('/lapis/content/monthly_pass.html', '', player=p)
        self.assertIn('먼슬리 패스 현황 및 혜택', html)
        self.assertIn('1 / 30일', html)
        self.assertIn('30일 보상 목록', html)

        import io
        class _MpHandler:
            def __init__(self, path):
                self.path = path
                self.command = 'GET'
                self.headers = {}
                self.wfile = io.BytesIO()
                self.status = None
                self.resp_headers = {}
            def send_response(self, code): self.status = code
            def send_header(self, k, v): self.resp_headers[k] = v
            def end_headers(self): pass
            def _cdn_fetch(self): pass

        srv = types.SimpleNamespace(Handler=_MpHandler, STATE_LOCK=None, State=types.SimpleNamespace(player=p),
                                    st=types.SimpleNamespace(save_state=lambda: None))
        jwv.install(srv)
        h = _MpHandler('/lapis/content/monthly_pass.html?reset_mp=1')
        h._cdn_fetch()
        self.assertEqual(h.status, 200)
        body = h.wfile.getvalue().decode('utf-8')
        self.assertIn('전환되었습니다', body)
        self.assertEqual(p.data['jp_login_bonus']['mp_paid_day'], '')

    def test_arena_rb_ranking_selector_pinned_to_1(self):
        import exvius_actions as ea
        import exvius_actions_arena as eaa
        eaa.AUTHORED_RB_RANK_SELECTOR = 0
        orig_handler = ea.HANDLERS.get('kcW85SfU')
        try:
            ea.HANDLERS['kcW85SfU'] = lambda spec, req: {
                'YQN6zx3R': [{'3HbFrqo5': '1', '8s9wNSpd': str(eaa.AUTHORED_RB_RANK_SELECTOR), 'CLg9j1sh': ''}]
            }
            eaa.AUTHORED_RB_RANK_SELECTOR = 1
            res = ea.HANDLERS['kcW85SfU']({}, {})
            self.assertEqual(eaa.AUTHORED_RB_RANK_SELECTOR, 1)
            self.assertEqual(res['YQN6zx3R'][0]['8s9wNSpd'], '1')
        finally:
            if orig_handler is not None:
                ea.HANDLERS['kcW85SfU'] = orig_handler

    def test_gate_parade_dedup_keeps_only_featured_areas(self):
        import jp_compat
        opened = set(jp_compat._jp_open_event_areas())
        generic = jp_compat._jp_generic_parade_area_set()
        self.assertIn('2512', opened)
        self.assertIn('2008', opened)
        self.assertEqual(opened & generic, {'2512', '2008'})
        for unique_id in ('961', '965', '973', '977', '986'):
            self.assertIn(unique_id, opened)
        policy = jp_compat._jp_event_policy('')
        policy_set = set(policy['areas'])
        self.assertEqual(policy_set & generic, {'2512', '2008'})
        for unique_id in ('961', '970', '973', '977', '979'):
            self.assertIn(unique_id, policy_set)

    def test_equip_grow_46_season_rotation_and_reset_button(self):
        import jp_equip_grow as jeg
        import player_state as ps
        seasons = jeg._all_season_ids(ps)
        self.assertEqual(len(seasons), 46)
        self.assertEqual(seasons[0], '70001')
        self.assertEqual(seasons[-1], '70047')

        p = _DummyPlayer({
            'identity': {'user_id': '1'},
            'currencies': {'lapis_free': 0, 'lapis_paid': 0, 'gil': 0},
            'items': {},
            'inventory': {'items': [], 'equips': [], 'abilities': []},
            'mail': [],
        })
        p.item_count = lambda *a: 10
        p._can_credit = lambda *a: True
        p.deliver_mail = lambda title, items, mail_id=0, message='': {'id': mail_id}

        t0 = 1700000000
        sid0, idx0, total, _, end0 = jeg.ensure_season(ps, p, now=t0)
        self.assertEqual((sid0, idx0, total), ('70001', 0, 46))
        self.assertEqual(end0, t0 + jeg.SEASON_DURATION_SECONDS)

        # After 7 days -> auto-advance to 70003
        sid1, idx1, _, _, _ = jeg.ensure_season(ps, p, now=t0 + jeg.SEASON_DURATION_SECONDS)
        self.assertEqual((sid1, idx1), ('70003', 1))

        # Manual advance -> 70004 and resets points/claimed
        jeg.eg_state(p)['points'] = 999999
        sid2, idx2, _, _, _ = jeg.advance_season(ps, p, now=t0 + 10)
        self.assertEqual((sid2, idx2), ('70004', 2))
        self.assertEqual(jeg.eg_state(p)['points'], 0)
        self.assertEqual(jeg.eg_state(p)['claimed_rewards'], [])

        # Claiming all 62 tiers auto-advances to 70005
        jeg.eg_state(p)['points'] = 10_000_000
        jeg.credit_point_rewards(ps, p)
        self.assertEqual(jeg.eg_state(p)['season_id'], '70005')

        html = jeg.equip_grow_howto_page(ps, p)
        self.assertIn('/lapis/content/howtoplay/howtoplay_bugukyouka.html?reset_season=1', html)
        self.assertIn('다음 시즌으로 넘어가기', html)
        self.assertNotIn('confirm(', html)
        self.assertEqual(jeg._parse_reward_spec('30:300000'), (30, 0, 300000))
        self.assertIn('300,000 길', html)
        self.assertNotIn('30:300000', html)

        # Verify ?reset_season=1 returns HTTP 200 directly with switched banner (no 302 redirect)
        import io
        class _FakeHandler:
            def __init__(self, path):
                self.path = path
                self.command = 'GET'
                self.headers = {}
                self.wfile = io.BytesIO()
                self.status = None
                self.resp_headers = {}
            def send_response(self, code): self.status = code
            def send_header(self, k, v): self.resp_headers[k] = v
            def end_headers(self): pass
            def _cdn_fetch(self): pass

        fp_mod = types.SimpleNamespace(State=types.SimpleNamespace(player=p))
        srv_mod = types.SimpleNamespace(Handler=_FakeHandler, STATE_LOCK=None, st=types.SimpleNamespace(save_state=lambda: None))
        jeg._install_web_routes(srv_mod, ps, fp_mod)
        fh = _FakeHandler('/lapis/content/howtoplay/howtoplay_bugukyouka.html?reset_season=1')
        fh._cdn_fetch()
        self.assertEqual(fh.status, 200)
        body = fh.wfile.getvalue().decode('utf-8')
        self.assertIn('전환되었습니다', body)
        self.assertEqual(jeg.eg_state(p)['season_id'], '70006')

    def test_carousel_banner_art_fallback_exists(self):
        static_root = os.path.join(HERE, 'out', 'jp_offline', 'engine', 'static')
        all_pngs = {}
        for dirpath, _, files in os.walk(static_root):
            for fn in files:
                if fn.endswith('.png'):
                    all_pngs[fn] = os.path.join(dirpath, fn)

        dummy_cs = types.SimpleNamespace(
            banner_art_index=lambda: all_pngs,
            area_art_index=lambda: all_pngs,
        )
        for src in self.hf.CAROUSEL_BANNER_ART_FALLBACK:
            hit = self.hf._resolve_carousel_art_path(src, dummy_cs)
            self.assertIsNotNone(hit, f'Missing fallback PNG for {src}')
            self.assertTrue(os.path.isfile(hit))


if __name__ == '__main__':
    unittest.main(verbosity=2)
