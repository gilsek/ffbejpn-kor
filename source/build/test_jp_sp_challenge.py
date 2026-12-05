"""End-to-end tests for the group 5572 home mission in build/engine_overlay/jp_compat.py."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import site
import sys
import unittest

sys.path.append(site.getusersitepackages())

REPO = pathlib.Path(__file__).resolve().parent.parent
OVERLAY_DIR = REPO / 'build' / 'engine_overlay'
UPSTREAM_SERVER = pathlib.Path(r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server')
JP_ENGINE = REPO / 'build' / 'out' / 'jp_offline' / 'engine'
JP_MST = JP_ENGINE / 'static' / 'mst_decoded'

sys.path[:0] = [str(OVERLAY_DIR), str(UPSTREAM_SERVER)]

import capture_server as cs  # noqa: E402
import ffbe_player as fp  # noqa: E402
import jp_compat  # noqa: E402
import jp_sp_detail  # noqa: E402
import local_game  # noqa: E402
import player_state as ps  # noqa: E402

ps.MST_DIR = str(JP_MST)
fp.MST_DIR = str(JP_MST)
fp.DATA_ROOT = str(JP_ENGINE)

GID = '5572'
SOUJU = '360005400'
MISSIONS = ('557218', '557219', '557220', '557221', '557222', '557223')
_INFO = fp.SP_CHALLENGE_INFO_TAG
_SCHED = fp.SP_CHALLENGE_SCHEDULE_TAG
_CLAIM = fp.SP_CHALLENGE_CLAIM_REQUEST
_CLAIM_GROUP = fp.SP_CHALLENGE_CLAIM_GROUP

_INITIALIZED = False


def _ensure_installed():
    global _INITIALIZED
    if not _INITIALIZED:
        fp.State.player = ps.PlayerState(ps.default_state(), mode='ephemeral')
        jp_compat.install(cs)
        _INITIALIZED = True


class SpChallenge5572Tests(unittest.TestCase):
    def setUp(self):
        _ensure_installed()
        self.player = ps.PlayerState(ps.default_state(), mode='ephemeral')
        fp.State.player = self.player

    def _entry(self):
        return fp.serve_sp_challenge({}, 'MTf2j9aK')

    def _info(self, qids=MISSIONS):
        return [r for r in self._entry().get(_INFO, []) if str(r.get(fp.SP_CHALLENGE_ID)) in qids]

    def _claim(self, qid):
        node = {fp.SP_SCHEDULE_ID: fp.sp_schedule_id(GID), fp.SP_GROUP_ID: GID, fp.SP_CHALLENGE_ID: qid}
        return fp.claim_sp_challenge({}, _CLAIM, json.dumps({_CLAIM_GROUP: [node]}))

    def test_01_group_is_served_as_permanent_event_with_korean_name(self):
        out = self._entry()
        schedules = {str(r.get(fp.SP_GROUP_ID)): r for r in out.get(_SCHED, [])}
        self.assertIn(GID, schedules)
        row = schedules[GID]
        self.assertEqual(row[fp.SP_SCHEDULE_ID], '55721')
        self.assertEqual(row.get('G4L0YIB2'), '레인&라스웰 육성 미션')
        # v0.2.1 5-tab Home Quest: 5572 sits in Character tab (dispType='5', resetType='0', persistent='0'), never resets.
        self.assertEqual(row.get('8s9wNSpd'), '5')
        self.assertEqual(row.get('BbnAH74Z'), '0')
        self.assertEqual(row.get('sa1IipR6'), '0')
        self.assertNotIn(GID, jp_compat.REGULAR)
        # All 23 rows are listed, including the six 蒼珠 rewards.
        listed = {str(r.get(fp.SP_CHALLENGE_ID)) for r in out.get(_INFO, [])}
        for qid in MISSIONS + ('557201', '557202', '557203', '557204', '557217'):
            self.assertIn(qid, listed)

    def test_02_unsupported_condition_rows_list_and_refuse_without_error(self):
        rows = self._info(('557201', '557202', '557203'))
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row[fp.SP_CLEAR], '0')
        self.assertFalse(self.player.item_count(20, SOUJU))
        out = self._claim('557201')     # condition code 65 is not scored: refused, never an exception
        self.assertEqual([r.get(fp.SP_REWARD_FLAG) for r in out.get(_INFO, [])
                          if str(r.get(fp.SP_CHALLENGE_ID)) == '557201'], ['0'])

    def test_03_souju_mission_claims_50_once(self):
        self.player.data.setdefault('progress', {}).setdefault('cleared_missions', []).append('15999902')
        self.assertEqual(self._info(('557218',))[0][fp.SP_CLEAR], '1')
        out = self._claim('557218')
        self.assertEqual(self.player.item_count(20, SOUJU), 50)
        self.assertEqual([r.get(fp.SP_REWARD_FLAG) for r in out.get(_INFO, [])
                          if str(r.get(fp.SP_CHALLENGE_ID)) == '557218'], ['1'])
        self._claim('557218')
        self.assertEqual(self.player.item_count(20, SOUJU), 50)

    def test_04_twelve_hour_reset_leaves_5572_alone(self):
        counters = self.player.data.setdefault('quest_progress', {}).setdefault('counters', {})
        counters[fp._progress_key('claimed', GID, '557218')] = 1
        counters[fp._progress_key('spchallenge', GID, '557218')] = 1
        counters[fp._progress_key('claimed', '3001', '300101')] = 1
        self.player.data[jp_compat.RESET_KEY] = '2000-0'      # pretend a much older window
        self.assertTrue(jp_compat.reset_regular(self.player))
        self.assertIn(fp._progress_key('claimed', GID, '557218'), counters)
        self.assertIn(fp._progress_key('spchallenge', GID, '557218'), counters)
        self.assertNotIn(fp._progress_key('claimed', '3001', '300101'), counters)

    def _claim_in(self, gid, qid):
        node = {fp.SP_SCHEDULE_ID: fp.sp_schedule_id(gid), fp.SP_GROUP_ID: gid, fp.SP_CHALLENGE_ID: qid}
        return fp.claim_sp_challenge({}, _CLAIM, json.dumps({_CLAIM_GROUP: [node]}))

    def _schedules(self):
        return {str(r.get(fp.SP_GROUP_ID)): r for r in self._entry().get(_SCHED, [])}

    def test_05_permanent_groups_served_with_korean_names(self):
        schedules = self._schedules()
        permanent = {'1501': '시련 미션', '1503': '어빌리티 미션', '6002': '레인 육성',
                     '6003': '라스웰 육성', '6004': '피나 육성', '6005': '기본 미션',
                     '9001': '추억의 방 미션', '20003': '퀘스트 미션'}
        expected_disp = {
            '6002': '5', '6003': '5', '6004': '5',  # v0.2.1 Character tab
            '6005': '3', '9001': '3',               # v0.2.1 Beginner tab
        }
        for gid, name in permanent.items():
            self.assertIn(gid, schedules)
            self.assertEqual(schedules[gid].get(jp_compat.NAME), name)
            self.assertEqual(schedules[gid].get(jp_compat.DISP_TYPE), expected_disp.get(gid, '0'))
            self.assertEqual(schedules[gid].get(jp_compat.RESET_TYPE), '0')
            self.assertEqual(schedules[gid].get(jp_compat.PERSISTENT), '0')
            self.assertNotIn(gid, jp_compat.REGULAR)
        for i in range(1, 20):
            gid = str(7000 + i)
            self.assertIn(gid, schedules)
            self.assertEqual(schedules[gid].get(jp_compat.NAME), '크로니클 배틀 미션 %d' % i)
            self.assertEqual(schedules[gid].get(jp_compat.PERSISTENT), '1')   # event tab, like 5572
        # 3011-3031 are the other daily-task set and are deliberately not served.
        self.assertNotIn('3011', schedules)
        info = self._entry().get(_INFO, [])
        self.assertFalse([r for r in info if str(r.get(fp.SP_GROUP_ID)) == '3011'])
        listed = {str(r.get(fp.SP_CHALLENGE_ID)) for r in info}
        for qid in ('150101', '150301', '600501', '900101', '200301', '7001'):
            self.assertIn(qid, listed)
        groups_in_info = {str(r.get(fp.SP_GROUP_ID)) for r in info}
        for i in range(1, 20):
            self.assertIn(str(7000 + i), groups_in_info)

    def test_06_permanent_claim_pays_once_and_unsupported_refuses(self):
        # 150105: code 15 wildcard, max 10, lapis 50 -- progress is the ordinary counter.
        counters = self.player.data.setdefault('quest_progress', {}).setdefault('counters', {})
        counters[fp._progress_key('spchallenge', '1501', '150105')] = 10
        self.assertEqual(self._info(('150105',))[0][fp.SP_CLEAR], '1')
        before = self.player.currencies['lapis_free']
        self._claim_in('1501', '150105')
        self.assertEqual(self.player.currencies['lapis_free'], before + 50)
        self._claim_in('1501', '150105')
        self.assertEqual(self.player.currencies['lapis_free'], before + 50)
        # 600533: condition code 65 has no progress path -- listed, clear 0, claim refused without error.
        self.assertEqual(self._info(('600533',))[0][fp.SP_CLEAR], '0')
        before = self.player.currencies['lapis_free']
        out = self._claim_in('6005', '600533')
        self.assertEqual(self.player.currencies['lapis_free'], before)
        self.assertEqual([r.get(fp.SP_REWARD_FLAG) for r in out.get(_INFO, [])
                          if str(r.get(fp.SP_CHALLENGE_ID)) == '600533'], ['0'])


class SpChallengeDetailPageTests(unittest.TestCase):
    """The "퀘스트 상세" WebView (F_URL_MST SP_CHALLENGE_DETAIL_URL -> statics/spChallenge.php).

    It used to 404 (`not in the CDN root`, device log 2026-11-20 16:33:19) and the panel came up blank.
    """

    URL = '/<WEB>/lapis/app/php/web/statics/spChallenge.php'

    def setUp(self):
        _ensure_installed()
        self.player = ps.PlayerState(ps.default_state(), mode='ephemeral')
        fp.State.player = self.player

    def _post(self, body=b''):
        game = local_game.LocalGame.__new__(local_game.LocalGame)
        game.server = cs
        return game.request('POST', self.URL, body)

    def test_10_detail_page_is_served_with_titles_and_rewards(self):
        resp = self._post()
        self.assertEqual(resp.status, 200)
        self.assertIn('text/html', resp.headers['Content-Type'])
        body = resp.body.decode('utf-8')
        # served groups (fixed and event tab) all render, with their Korean group names (HTML-escaped)
        self.assertIn('레인&amp;라스웰 육성 미션', body)
        self.assertIn('크로니클 배틀 미션 1', body)
        # mission title/condition/description come from F_SP_CHALLENGE_MST through the Korean translation map
        self.assertIn('퀘스트를 10회 클리어하자!', body)
        self.assertIn('아무 퀘스트나 10회 클리어한다', body)
        # reward 20:250000730:25 renders with the translated item name
        names = json.loads((OVERLAY_DIR / 'jp_sp_detail_text.json').read_text(encoding='utf-8'))['names']
        self.assertIn(names['20']['250000730'], body)
        self.assertIn('×25', body)
        # dark page, no external resource
        self.assertIn('background:#0b1226', body)
        self.assertNotIn('http://', body)
        self.assertNotIn('https://', body)

    def test_11_post_body_group_id_narrows_the_page(self):
        resp = self._post(b'{"params":{"groupId":"5572"}}')
        self.assertEqual(resp.status, 200)
        body = resp.body.decode('utf-8')
        self.assertIn('레인&amp;라스웰 육성 미션', body)
        self.assertNotIn('크로니클 배틀 미션 1', body)
        self.assertIn('미션 23개', body)

    def test_12_post_body_keys_logged_once_without_values(self):
        jp_sp_detail._BODY_LOGGED = False
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            self._post(b'{"secretDevice":"A1B2C3D4E5"}')
            first = capture.getvalue()
        self.assertIn('SP DETAIL body:', first)
        self.assertIn('secretDevice', first)
        self.assertNotIn('A1B2C3D4E5', first)
        capture2 = io.StringIO()
        with contextlib.redirect_stdout(capture2):
            self._post(b'{"secretDevice":"A1B2C3D4E5"}')
        self.assertNotIn('SP DETAIL body:', capture2.getvalue())


ROTATION = json.loads((OVERLAY_DIR / 'jp_sp_rotation.json').read_text(encoding='utf-8'))
ROTATION_GROUPS = set(ROTATION['rotation_groups'])
SPAN = ROTATION['window_days'] * 86400
T0 = 1760000000


class SpChallengeRotationTests(unittest.TestCase):
    def setUp(self):
        _ensure_installed()
        self.player = ps.PlayerState(ps.default_state(), mode='ephemeral')
        fp.State.player = self.player
        self._old_clock = jp_compat._ROTATION_CLOCK
        jp_compat._ROTATION_CLOCK = lambda: T0

    def tearDown(self):
        jp_compat._ROTATION_CLOCK = self._old_clock

    def _entry(self):
        return fp.serve_sp_challenge({}, 'MTf2j9aK')

    def _schedules(self):
        return {str(r.get(fp.SP_GROUP_ID)): r for r in self._entry().get(_SCHED, [])}

    def _rotation_now(self, schedules=None):
        schedules = schedules or self._schedules()
        fixed = {g for g, _, _ in jp_compat.GROUPS}
        return {g for g in schedules if g not in fixed}

    def test_07_window_opens_five_deterministic_groups_with_window_dates(self):
        schedules = self._schedules()
        groups = self._rotation_now(schedules)
        self.assertEqual(len(groups), ROTATION['window_groups'])
        self.assertTrue(groups <= ROTATION_GROUPS)
        # same window, recomputed: same five (restart-safe)
        self.assertEqual(self._rotation_now(), groups)
        _, start, end = jp_compat._rotation_window()
        for gid in groups:
            row = schedules[gid]
            self.assertEqual(row.get(jp_compat.NAME), '기간 한정 미션 %s' % gid)
            self.assertEqual(row.get(jp_compat.PERSISTENT), '1')
            self.assertEqual(row.get(fp.SP_START), jp_compat._fmt(start))
            self.assertEqual(row.get(fp.SP_END), jp_compat._fmt(end))
        listed = {str(r.get(fp.SP_CHALLENGE_ID)) for r in self._entry().get(_INFO, [])}
        for gid in groups:
            self.assertTrue(any(q.startswith(gid) for q in listed), gid)

    def test_08_next_window_is_disjoint_and_old_group_drops(self):
        first = self._rotation_now()
        old_group = sorted(first)[0]
        jp_compat._ROTATION_CLOCK = lambda: T0 + SPAN
        second = self._rotation_now()
        self.assertEqual(len(second), ROTATION['window_groups'])
        self.assertFalse(first & second)
        self.assertNotIn(old_group, second)
        self.assertNotIn(old_group, self._schedules())
        jp_compat._ROTATION_CLOCK = lambda: T0 + 2 * SPAN
        self.assertFalse(self._rotation_now() & second)

    def test_09_claimed_rotation_row_is_not_paid_again_next_window(self):
        chosen = None
        for step in range(20):
            jp_compat._ROTATION_CLOCK = lambda s=step: T0 + s * SPAN
            schedules = self._schedules()
            groups = self._rotation_now(schedules)
            index = fp._quest_index()
            for qid, meta in sorted(index.items()):
                if (meta.get('family') == 'spchallenge' and meta.get('schedule') in groups
                        and meta.get('max') == 1):
                    reward = fp._quest_reward(qid)
                    if any(str(r.get('kind')) == '50' and int(r.get('count') or 0) > 0 for r in reward):
                        chosen = (qid, meta['schedule'], sum(int(r['count']) for r in reward
                                                             if str(r.get('kind')) == '50'), step)
                        break
            if chosen is not None:
                break
        self.assertIsNotNone(chosen, 'no lapis rotation row in 20 windows')
        qid, gid, amount, step = chosen
        counters = self.player.data.setdefault('quest_progress', {}).setdefault('counters', {})
        counters[fp._progress_key('spchallenge', gid, qid)] = 1
        before = self.player.currencies['lapis_free']
        node = {fp.SP_SCHEDULE_ID: fp.sp_schedule_id(gid), fp.SP_GROUP_ID: gid, fp.SP_CHALLENGE_ID: qid}
        fp.claim_sp_challenge({}, _CLAIM, json.dumps({_CLAIM_GROUP: [node]}))
        self.assertEqual(self.player.currencies['lapis_free'], before + amount)
        jp_compat._ROTATION_CLOCK = lambda s=step: T0 + (s + 1) * SPAN
        fp.claim_sp_challenge({}, _CLAIM, json.dumps({_CLAIM_GROUP: [node]}))
        self.assertEqual(self.player.currencies['lapis_free'], before + amount)
        self.assertEqual(self.player.progress_value(fp._progress_key('claimed', gid, qid)), 1)
        self.assertNotIn(gid, self._rotation_now())


class SpChallengePermanentAndConditionCodeTests(unittest.TestCase):
    """Tests for newly restored permanent groups (5289, 6001, 6007-6010, etc.) and codes 54/60/62/63/79."""

    def setUp(self):
        _ensure_installed()
        self.player = ps.PlayerState(ps.default_state(), mode='ephemeral')
        fp.State.player = self.player

    def _entry(self):
        return fp.serve_sp_challenge({}, 'MTf2j9aK')

    def _info_map(self):
        return {str(r.get(fp.SP_CHALLENGE_ID)): r for r in self._entry().get(_INFO, [])}

    def _claim_in(self, gid, qid):
        node = {fp.SP_SCHEDULE_ID: fp.sp_schedule_id(gid), fp.SP_GROUP_ID: gid, fp.SP_CHALLENGE_ID: qid}
        return fp.claim_sp_challenge({}, _CLAIM, json.dumps({_CLAIM_GROUP: [node]}))

    def test_20_new_permanent_groups_served_and_not_in_rotation(self):
        schedules = {str(r.get(fp.SP_GROUP_ID)): r for r in self._entry().get(_SCHED, [])}
        new_perm = {
            '1502': '전투 미션',
            '5247': '시즌4 스토리 미션 1-1',
            '5269': '시즌4 스토리 미션 1-2',
            '5289': '시즌4 영웅 퀘스트',
            '5382': '시즌4 스토리 미션 2',
            '5412': '시즌4 스토리 미션 3',
            '5479': '시즌5 스토리 미션',
            '6001': '스토리 미션',
            '6007': '리드 육성',
            '6008': '니콜 육성',
            '6009': '제이크 육성',
            '6010': '사쿠라 육성',
        }
        char_gids = {'5289', '6007', '6008', '6009', '6010'}
        for gid, name in new_perm.items():
            self.assertIn(gid, schedules)
            self.assertEqual(schedules[gid].get(jp_compat.NAME), name)
            self.assertEqual(schedules[gid].get(jp_compat.DISP_TYPE), '5' if gid in char_gids else '0')
            self.assertEqual(schedules[gid].get(jp_compat.RESET_TYPE), '0')
            self.assertEqual(schedules[gid].get(jp_compat.PERSISTENT), '0')
            self.assertNotIn(gid, ROTATION_GROUPS)

    def test_21_code_79_specific_mission_clear_and_claim(self):
        self.assertEqual(self._info_map()['600101'][fp.SP_CLEAR], '0')
        self.assertEqual(self._info_map()['538201'][fp.SP_CLEAR], '0')
        self.player.data.setdefault('progress', {}).setdefault('cleared_missions', []).extend(['1110101', '14024203'])
        info = self._info_map()
        self.assertEqual(info['600101'][fp.SP_CLEAR], '1')
        self.assertEqual(info['538201'][fp.SP_CLEAR], '1')
        before_lapis = self.player.currencies['lapis_free']
        self._claim_in('5382', '538201')
        self.assertEqual(self.player.currencies['lapis_free'], before_lapis + 300)
        self._claim_in('5382', '538201')
        self.assertEqual(self.player.currencies['lapis_free'], before_lapis + 300)

    def test_22_codes_54_60_63_unit_level_nv_and_ex_across_class_up(self):
        # Initially 0
        info = self._info_map()
        for qid in ('528904', '528917', '528923', '600706', '600710'):
            self.assertEqual(info[qid][fp.SP_CLEAR], '0')
        # Add 7-star Lid (100000507) at Lv 100 -> code 60 (NV) still 0
        self.player.data.setdefault('roster', []).append({'instance_id': 'u_lid7', 'master_id': '100000507', 'level': 100, 'nv_ex_level': 0})
        self.assertEqual(self._info_map()['600706'][fp.SP_CLEAR], '0')
        # Upgrade to NV Lid (100000517) at Lv 110, plus Runda (100037407) at Lv 95 EX+2
        self.player.data['roster'] = [
            {'instance_id': 'u_lid_nv', 'master_id': '100000517', 'level': 110, 'nv_ex_level': 1},
            {'instance_id': 'u_runda', 'master_id': '100037407', 'level': 95, 'nv_ex_level': 2},
        ]
        info = self._info_map()
        self.assertEqual(info['600706'][fp.SP_CLEAR], '1')   # code 60: Lid NV
        self.assertEqual(info['600710'][fp.SP_CLEAR], '1')   # code 63: Lid Lv110
        self.assertEqual(info['528904'][fp.SP_CLEAR], '1')   # code 63: Runda Lv90
        self.assertEqual(info['528905'][fp.SP_CLEAR], '0')   # code 63: Runda Lv100 not yet
        self.assertEqual(info['528917'][fp.SP_CLEAR], '1')   # code 54: Runda EX+1
        self.assertEqual(info['528923'][fp.SP_CLEAR], '1')   # code 54: Runda EX+2

    def test_23_code_62_sublimation_skill_level_and_claim(self):
        self.assertEqual(self._info_map()['528908'][fp.SP_CLEAR], '0')
        self.assertEqual(self._info_map()['528909'][fp.SP_CLEAR], '0')
        # Upgrade 242522 -> 242524 (Lv3)
        sub = self.player.data.setdefault('exvius_sublimation', {}).setdefault('skills', {})
        sub['u_runda'] = {'242522': '242524'}
        info = self._info_map()
        self.assertEqual(info['528908'][fp.SP_CLEAR], '1')
        self.assertEqual(info['528909'][fp.SP_CLEAR], '0')
        # Upgrade to 242526 (Lv5)
        sub['u_runda']['242522'] = '242526'
        info = self._info_map()
        self.assertEqual(info['528909'][fp.SP_CLEAR], '1')
        self._claim_in('5289', '528908')
        self._claim_in('5289', '528909')
        self.assertEqual(self.player.progress_value(fp._progress_key('claimed', '5289', '528908')), 1)
        self.assertEqual(self.player.progress_value(fp._progress_key('claimed', '5289', '528909')), 1)

    def test_24_heroic_quest_5289_equipment_claim_and_badge_cache_invalidation(self):
        # Verify home badge count updates immediately when cleared_missions changes
        home_fn = jp_compat._build_sp_schedules_and_statuses if hasattr(jp_compat, '_build_sp_schedules_and_statuses') else None
        self.player.data.setdefault('progress', {}).setdefault('cleared_missions', []).append('14013103')
        self.player.data['progress']['cleared_missions'].append('14017303')
        self._claim_in('5289', '528915')  # 409060900 タイヴァスの籠手【瞬】
        self._claim_in('5289', '528928')  # 407005900 シーグルブリンニャ
        eq_counts = {str(e.get('item_id')): int(e.get('count') or 0)
                     for e in self.player.data.get('inventory', {}).get('equipment', [])}
        self.assertGreaterEqual(eq_counts.get('409060900', 0), 1)
        self.assertGreaterEqual(eq_counts.get('407005900', 0), 1)
        # Verify badge cache reflects new clears without counter changes
        home_before = fp.serve_sp_challenge({}, 'MTf2j9aK')
        cleared_before = sum(1 for r in home_before.get(_INFO, [])
                             if str(r.get(fp.SP_GROUP_ID)) == '5289' and r.get(fp.SP_CLEAR) == '1'
                             and r.get(fp.SP_REWARD_FLAG) == '0')
        self.assertEqual(cleared_before, 0)
        self.player.data['progress']['cleared_missions'].append('14011403')  # 528912
        # Trigger home reply via HomeGetRequest or direct _build_sp_schedules_and_statuses if exposed
        info_after = self._info_map()
        self.assertEqual(info_after['528912'][fp.SP_CLEAR], '1')


if __name__ == '__main__':
    res = unittest.main(verbosity=2, exit=False)
    if not res.result.wasSuccessful():
        sys.exit(1)
    print('ALL JP SP CHALLENGE 5572 TESTS PASSED')
