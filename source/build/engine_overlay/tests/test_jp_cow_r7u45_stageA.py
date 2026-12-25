import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'build/static_patch/src/jp_cow.c'
RFM = ROOT / 'build/static_patch/src/jp_cow_rfm.inc'
MDC = ROOT / 'build/static_patch/src/jp_cow_md_c.inc'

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
if str(ROOT / 'build/engine_overlay') not in sys.path:
    sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import player_state as ps
import jp_cow_ui as cu


def _make_player():
    state = ps.default_state()
    roster = state.setdefault('roster', [])
    roster.clear()
    for i in range(6):
        roster.append({
            'instance_id': str(1796000000000 + i),
            'master_id': 100000001 + i,
            'level': 120,
            'rarity': 7,
            'granted_rarity': 7,
            'nv_ex_level': 1,
            'name': f'u{i}',
        })
    party = state.setdefault('party', {})
    party['active_deck'] = 0
    special = party.setdefault('special', {})
    decks8 = [{'id': i, 'name': f'P{i}', 'members': []} for i in range(17)]
    decks8[0]['members'] = [{'member_type': 0, 'disp_order': 0, 'instance_id': '1796000000000'}]
    decks8[16]['members'] = [
        {'member_type': 0 if i == 0 else 1, 'disp_order': i, 'instance_id': str(1796000000000 + i)}
        for i in range(6)
    ]
    special['8'] = {
        'decks': decks8,
        'active_deck': 0,
        'beast_decks': {'0': [0, 1, 0, 0, 0, 0], '16': [0, 0, 0, 7, 0, 0]},
    }
    return ps.PlayerState(state, mode='live')


def test_sync_party_updates_beast_decks16_and_preserves_dv_decks():
    player = _make_player()
    p8 = player.data['party']['special']['8']
    dv_decks_before = json.dumps(p8['decks'][:16], sort_keys=True)
    dv_beasts_before = json.dumps({k: v for k, v in p8['beast_decks'].items() if k != '16'}, sort_keys=True)

    arg = ','.join(f'{i}={1796000000000 + i}' for i in range(6)) + ',b0=1,b1=0,b2=4,b3=0,b4=0,b5=15'
    res = cu.handle(player, 'cow_sync:' + arg)
    assert res == {'ok': 1, 'count': 6}
    assert p8['beast_decks']['16'] == [1, 0, 4, 0, 0, 15]
    # _party_slots must immediately read the updated espers from beast_decks['16']
    _, _, _, slots = cu._party_slots(player)
    assert [s['beast_id'] for s in slots] == [1, 0, 4, 0, 0, 15]
    # DV decks 0-15 and active_deck must be completely unchanged
    assert json.dumps(p8['decks'][:16], sort_keys=True) == dv_decks_before
    assert json.dumps({k: v for k, v in p8['beast_decks'].items() if k != '16'}, sort_keys=True) == dv_beasts_before
    assert p8['active_deck'] == 0


def test_sync_party_preserves_beast_decks16_when_no_beast_tokens():
    player = _make_player()
    p8 = player.data['party']['special']['8']
    arg = ','.join(f'{i}={1796000000000 + i}' for i in range(6))
    res = cu.handle(player, 'cow_sync:' + arg)
    assert res == {'ok': 1, 'count': 6}
    assert p8['beast_decks']['16'] == [0, 0, 0, 7, 0, 0]


def test_sync_deck16_sets_pos_after_prefix():
    rfm = RFM.read_text(encoding='utf-8')
    body = rfm.split('static void cow_rfm_sync_deck16(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'pos = snprintf(req, sizeof req, "cow_sync:");' in body
    assert 'if (pos < 0 || pos >= (int)sizeof req) {' in body
    assert 'sync_deck16 cancelled (req header truncated pos=%d)' in body
    assert 'return;' in body


def test_seed_party_skips_when_deck16_populated_and_prepare_presyncs():
    rfm = RFM.read_text(encoding='utf-8')
    seed = rfm.split('static void cow_rfm_seed_party(void)', 1)[1].split('\n}\n', 1)[0]
    assert 'int cur_cnt = p_count(deck);' in seed
    assert 'if (cur_cnt > 0)' in seed
    assert 'seed skipped (deck 16 populated' in seed
    prep = rfm.split('static void cow_rfm_prepare(void)', 1)[1].split('\n}\n', 1)[0]
    assert prep.index('cow_rfm_sync_deck16();') < prep.index('cow_rfm4:%d:%d:%d:%d')


def test_touch_party6_guards_drag_and_scroll_and_clears_state():
    rfm = RFM.read_text(encoding='utf-8')
    body = rfm.split('static int cow_rfm_touch_party6', 1)[1].split('\n}\n', 1)[0]
    assert '*(int *)((uint8_t *)gs + 0x5b0) != 0' in body
    assert '*(int *)((uint8_t *)gs + 0x588) == 2' in body
    assert '_ZN14ScrlObjectList8getAccelEv' in body
    assert 'gvt[0x958 / 8]' in body
    assert 'gvt[0x960 / 8]' in body
    assert '*(void **)((uint8_t *)bui + 0x50)' in body
    assert '*(int *)((uint8_t *)gs + 0x588) = 0;' in body
    assert '*(int *)((uint8_t *)gs + 0x5b4) = 0;' in body


def test_rfm_depart_hooks_protect_createbody_and_log_linked_beasts():
    src = SRC.read_text(encoding='utf-8')
    dobj = src.split('int exvkr_h_cow_dvr_deck_object(exvkr_ctx *c)', 1)[1].split('\n}\n', 1)[0]
    # Must NOT remap general getObject(0) during RFM depart (would corrupt PartyDeckEditRequest::createBody row 0)
    assert 'lr == 0x19dde50' in dobj
    eq = src.split('int exvkr_h_cow_dvr_equip_deck(exvkr_ctx *c)', 1)[1].split('\n}\n', 1)[0]
    assert 'g_cow_dvr_active && !g_cow_depart_started' in eq
    link = src.split('int exvkr_h_cow_dvr_link_info(exvkr_ctx *c)', 1)[1].split('\n}\n', 1)[0]
    assert 'ptype=%d/%d d16=%p(%d) b16=%p' in link
    bname = src.split('int exvkr_h_cow_battle_name_skip(exvkr_ctx *c)', 1)[1].split('\n}\n', 1)[0]
    assert 'cow_s0_dump_linked_beasts("battle_name")' in bname


def test_md_odd_gambit_count_counts_every_row():
    mdc = MDC.read_text(encoding='utf-8')
    body = mdc.split('static void cow_mdc_layout_gambit(void *self)', 1)[1].split('\n}\n', 1)[0]
    assert 'if ((i % 2) == 0) total_h += 108;' in body
    assert 'if (i % 2) total_h += 108;' not in body
