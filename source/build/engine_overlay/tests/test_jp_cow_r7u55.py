import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
OVERLAY = ROOT / 'build/engine_overlay'

ENGINE = Path(os.environ.get('EXVIUS_ENGINE_SERVER')
              or (ROOT.parent / 'ffbe_offline_modfix/upstream/source/server'))


def _static_dir():
    for cand in (
        os.environ.get('EXVIUS_ENGINE_STATIC'),
        ROOT / 'build/out/jp_offline/engine/static',
    ):
        if cand and (Path(cand) / 'mst_decoded/F_UNIT_MST.ndjson').is_file():
            return Path(cand)
    common = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'],
                            capture_output=True, text=True, check=True).stdout.strip()
    main = Path(common if os.path.isabs(common) else ROOT / common).resolve().parent
    return main / 'build/out/jp_offline/engine/static'


STATIC = _static_dir()
os.environ['MST_DIR'] = str(STATIC / 'mst_decoded')
os.environ['TEXT_DIR'] = str(STATIC / 'text_decoded')
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))
if str(OVERLAY) not in sys.path:
    sys.path.insert(0, str(OVERLAY))

import player_state as ps  # noqa: E402
import jp_cow_ui as cu  # noqa: E402


def _make_player():
    state = ps.default_state()
    party = state.setdefault('party', {})
    party['active_deck'] = 0
    special = party.setdefault('special', {})
    decks8 = [{'id': i, 'members': []} for i in range(17)]
    special['8'] = {'decks': decks8, 'active_deck': 0, 'beast_decks': {}}
    return ps.PlayerState(state, mode='live')


def test_tier_boundaries_match_official_echelon_ranges():
    cases = {1: 1, 19: 1, 20: 2, 39: 2, 40: 3, 59: 3, 60: 4, 79: 4, 80: 5, 99: 5}
    for lv, tier in cases.items():
        assert cu.tier_for_level(lv) == tier, lv
    assert cu.TIER_RANGES == {1: 'Lv.1-19', 2: 'Lv.20-39', 3: 'Lv.40-59',
                              4: 'Lv.60-79', 5: 'Lv.80-99'}


def test_fortuna_policy_packaged_in_overlay_and_sums_to_100():
    path = OVERLAY / 'fortuna_rewards.json'
    assert path.is_file(), 'fortuna_rewards.json must ship inside engine_overlay (Android packaging)'
    policy = json.loads(path.read_text(encoding='utf-8'))
    expected_rows = {1: 7, 2: 7, 3: 8, 4: 7, 5: 8}
    for tier in range(1, 6):
        rows = cu.fortuna_preview(tier)
        assert len(rows) == expected_rows[tier]
        assert sum(r['weight'] for r in rows) == 100000
        assert abs(sum(r['rate'] for r in rows) - 100.0) < 1e-9
        for r in rows:
            assert r['name'] and '#' not in r['name'] and '?' not in r['name']
            assert r['kind'] > 0 and r['id'] > 0 and r['count'] >= 1
        policy_rows = policy['tiers'][str(tier)]
        assert [r['is_rare'] for r in rows] == [1 if p['rare'] else 0 for p in policy_rows]


def test_fortuna_korean_names_for_all_items():
    names = set()
    for tier in range(1, 6):
        names.update(r['name'] for r in cu.fortuna_preview(tier))
    for expected in ('5★ 셀렉트 소환 티켓', 'EX 코인', 'NV EX 티켓 (3★/4★/5★/NV)',
                     'NV EX 티켓 (4★/5★/NV)', 'NV EX 티켓 (5★/NV)', '라피스',
                     '레어 소환 티켓 (3★/4★/5★/NV)', '승천의 진주', '초월의 진주',
                     'VIP 코인', '슈트모 교환 티켓', '★4/★5/NV 확정 티켓'):
        assert expected in names, expected


def test_projected_rewards_mode2_single_echelon_and_bonus_counts():
    player = _make_player()
    p8_before = json.dumps(player.data['party']['special']['8'], sort_keys=True)

    base = cu.handle(player, 'cow_rewards:9503:19')
    assert base['ok'] == 1 and base['mode'] == 2
    assert base['level'] == 19 and base['tier'] == 1 and base['echelon'] == 1
    assert base['tier_range'] == 'Lv.1-19'
    assert len(base['fortuna_items']) == 7
    assert base['gambit_bonus'] == 0 and base['unit_bonus'] == 0
    ex_coin = next(r for r in base['fortuna_items'] if r['name'] == 'EX 코인')
    assert ex_coin['count'] == 1000 and ex_coin['rate'] == 63.7 and ex_coin['is_rare'] == 0
    rare = next(r for r in base['fortuna_items'] if '레어 소환' in r['name'])
    assert rare['is_rare'] == 1 and abs(rare['rate'] - 0.2) < 1e-9

    boosted = cu.handle(player, 'cow_rewards:9503:20:10:20')
    assert boosted['tier'] == 2 and boosted['echelon'] == 2 and boosted['tier_range'] == 'Lv.20-39'
    assert boosted['gambit_bonus'] == 10 and boosted['unit_bonus'] == 20
    ex_coin2 = next(r for r in boosted['fortuna_items'] if r['name'] == 'EX 코인')
    # (1000 + 10*20) * (1000 + 10*10) / 1e6 = 1.32 -> 1000 * 1.32 = 1320
    assert ex_coin2['count'] == 1320 and ex_coin2['base_count'] == 1000
    sel = next(r for r in boosted['fortuna_items'] if '셀렉트' in r['name'])
    assert sel['count'] == 2  # max(1, 2*1320000//1000000) = 2

    top = cu.handle(player, 'cow_rewards:9503:99')
    assert top['echelon'] == 5 and top['tier_range'] == 'Lv.80-99'
    assert len(top['fortuna_items']) == 8
    assert any(r['is_rare'] for r in top['fortuna_items'])
    # Legacy level-reward rows stay available for older consumers.
    assert len(base['items']) >= 2
    assert json.dumps(player.data['party']['special']['8'], sort_keys=True) == p8_before


def test_rfm_rewards_scene_mode2_static_contract():
    rfm = RFM.read_text(encoding='utf-8')
    init = rfm.split('static void cow_rfm_rwd_init(void *self)', 1)[1].split('\n}\n', 1)[0]
    rows = rfm.split('static void cow_rfm_rwd_draw_rows(void *self)', 1)[1].split('\n}\n', 1)[0]
    load = rfm.split('static void cow_rfm_rwd_load(void *self)', 1)[1].split('\n}\n', 1)[0]
    create = rfm.split('static void *cow_rfm_rwd_create(void)', 1)[1].split('\n}\n', 1)[0]

    # All 3 pure-virtual GameScene slots stay overridden.
    assert 'vt[COW_SLOT(0x558)] = (void *)cow_rfm_rwd_init;' in create
    assert 'vt[COW_SLOT(0x760)] = (void *)cow_rfm_rwd_update;' in create
    assert 'vt[COW_SLOT(0x798)] = (void *)cow_rfm_rwd_back;' in create

    # Back button + title only; bottom prev/close/next buttons removed.
    # r7u58: title bar + back button now come from JP setSubHeader via
    # the initSubHeader slot (no manual label/button in init).
    sub = rfm.split('static void cow_rfm_rwd_init_subheader(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'COW_RFM_TAG_BACK' in sub
    assert '획득 가능 보상' in sub
    assert 'vt[COW_SLOT(0x780)] = (void *)cow_rfm_rwd_init_subheader;' in create
    assert '획득 가능 보상' in init or 'cow_rfm_rwd_init_subheader' in rfm  # title still present via slot
    for gone in ('COW_RFM_TAG_REWARD_PREV', 'COW_RFM_TAG_REWARD_NEXT',
                 'COW_RFM_TAG_REWARD_CLOSE', '"이전"', '"다음"', '"닫기"'):
        assert gone not in init, gone

    # Official mode-2 header assets; r7u58 draws the echelon highlight
    # bar too (official CSV element tfa_abr_highlight 0,536 640x36).
    for frame in ('eg_web_frame_top.png', 'eg_rareability_bg.png',
                  'tfa_available_bonus_text.png', 'eg_mission_line.png'):
        assert frame in init, frame
    assert 'tfa_abr_highlight.png' in init
    assert '"단계 %d"' in init

    # Bonus badges: green badge frames, number only, only when > 0.
    assert 'tfa_gambit_bonus_badge.png' in init
    assert 'unit_badge_rb_unitbonus2.png' in init
    assert 'snprintf(bonus_buf, sizeof bonus_buf, "%d", gbonus)' in init
    assert 'snprintf(bonus_buf, sizeof bonus_buf, "%d", ubonus)' in init
    assert '+%d%%' not in init
    assert 'if (gbonus > 0)' in init and 'if (ubonus > 0)' in init

    # item_frame sheet loaded before rows are drawn.
    assert 'image/ui/item/item_frame.plist' in load
    assert 'image/ui/item/item.plist' in load

    # Row geometry contract from the official spec.
    for token in ('item_list_long_bg1.png', 'result_raredrop.png', '%.3f%%',
                  'fortuna_items', 'is_rare', 'COW_RWD_ROW_PITCH 53.0f',
                  'COW_RWD_ROW_H 32.0f', 'COW_RWD_ROW_X 51.0f', 'COW_RWD_ROW_W 550.0f'):
        assert token in rows or token in rfm, token
    assert '391.0f' in rows and '474.0f' in rows and '120.0f' in rows

    # 8 rows fit the 640x1136 screen with the fallback anchor and pitch.
    assert 560.0 + 7 * 53.0 + 32.0 <= 1136.0 - 24.0
