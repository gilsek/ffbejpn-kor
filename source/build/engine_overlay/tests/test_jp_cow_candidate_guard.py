import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import jp_equip_grow as eg


class FakePlayer:
    def __init__(self):
        self.data = {
            'party': {
                'active_deck': 1,
                'decks': [{'id': 0, 'members': []}, {'id': 1, 'members': []},
                          {'id': 2, 'members': []}],
                'special': {
                    '8': {'active_deck': 0,
                          'decks': [{'id': i, 'members': []} for i in range(17)]},
                    '11': {'active_deck': 3,
                           'decks': [{'id': i, 'members': []} for i in range(4)]},
                },
            },
        }
        self.dirty = False
        self.story_calls = []

    def special_party(self, kind):
        return self.data['party']['special'][str(kind)]

    def set_active_deck(self, deck_id):
        self.story_calls.append(str(deck_id))
        self.data['party']['active_deck'] = int(deck_id)


def _simulate_orig(player, special_kind, candidate):
    """Mimic upstream apply_party_edit's active write for one candidate."""
    if special_kind:
        special = player.special_party(special_kind)
        special['active_deck'] = int(candidate)
        if special_kind == '11':
            player.set_active_deck(candidate)
    else:
        player.set_active_deck(candidate)


def test_guard_mapping_covers_kind8_11_and_50():
    assert eg.COW_GUARD_SPECIAL_KIND == {'8': '8', '11': '11', '50': '11'}


def test_dv_normal_edit_candidate_passes_through():
    player = FakePlayer()
    snap = eg._cow_active_snapshot(player, '8')
    _simulate_orig(player, '8', '3')
    assert eg._cow_active_restore(player, snap, '3') is False
    assert player.data['party']['special']['8']['active_deck'] == 3
    assert player.data['party']['active_deck'] == 1
    assert player.story_calls == []


def test_cow_candidate16_blocked_on_kind8():
    player = FakePlayer()
    before_decks = copy.deepcopy(player.data['party']['special']['8']['decks'])
    snap = eg._cow_active_snapshot(player, '8')
    _simulate_orig(player, '8', '16')
    assert player.data['party']['special']['8']['active_deck'] == 16
    assert eg._cow_active_restore(player, snap, '16') is True
    assert player.data['party']['special']['8']['active_deck'] == 0
    assert player.data['party']['special']['8']['decks'] == before_decks
    assert player.data['party']['active_deck'] == 1
    assert player.story_calls == []


def test_kind11_candidate16_restores_special_and_story():
    player = FakePlayer()
    snap = eg._cow_active_snapshot(player, '11')
    _simulate_orig(player, '11', '16')
    assert player.data['party']['special']['11']['active_deck'] == 16
    assert player.data['party']['active_deck'] == 16
    assert eg._cow_active_restore(player, snap, '16') is True
    assert player.data['party']['special']['11']['active_deck'] == 3
    assert player.data['party']['active_deck'] == 1
    assert player.story_calls[-1] == '1'


def test_kind11_normal_candidate_passes_through():
    player = FakePlayer()
    snap = eg._cow_active_snapshot(player, '11')
    _simulate_orig(player, '11', '2')
    assert eg._cow_active_restore(player, snap, '2') is False
    assert player.data['party']['special']['11']['active_deck'] == 2
    assert player.data['party']['active_deck'] == 2


def test_restore_is_idempotent_after_release():
    player = FakePlayer()
    snap = eg._cow_active_snapshot(player, '8')
    _simulate_orig(player, '8', '16')
    assert eg._cow_active_restore(player, snap, '16') is True
    assert eg._cow_active_restore(player, snap, '16') is False
    assert player.data['party']['special']['8']['active_deck'] == 0


def test_wrapper_uses_guard_for_kind8_and_11():
    src = (ROOT / 'build/engine_overlay/jp_equip_grow.py').read_text(encoding='utf-8')
    body = src.split('    def apply_party_edit(plaintext):', 1)[1].split(
        '\n    fp.apply_party_edit = apply_party_edit', 1)[0]
    assert 'COW_GUARD_SPECIAL_KIND.get(kind)' in body
    assert "_cow_active_snapshot(fp.State.player, guard_special)" in body
    assert "_cow_active_restore(fp.State.player, guard_snap, guard_candidate)" in body
    assert body.count('_cow_active_restore(fp.State.player, guard_snap, guard_candidate)') == 2
    assert "'b61ICxJk' if guard_special == '8' else 'r21y0YzS'" in body


def test_party_slots_beast_id_comes_from_beast_decks16():
    ui = (ROOT / 'build/engine_overlay/jp_cow_ui.py').read_text(encoding='utf-8')
    slots = ui.split('def _party_slots(player)', 1)[1].split('\ndef ', 1)[0]
    assert "party.get('beast_decks')" in slots
    assert 'COW_PARADE_DECK_ID' in slots
    assert "'beast_id': beast_slots[order]" in slots
    assert "int(m.get('beast_id') or 0)" not in slots
    sync = ui.split('def sync_party(player, arg: str, mission_row=None) -> dict:', 1)[1].split(
        '\ndef ', 1)[0]
    assert "str(deck.get('id')) != COW_PARADE_DECK_ID" in sync
