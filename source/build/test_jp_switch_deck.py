"""Tests for the UpdateSwitchInfoRequest (mRPo5n2j) deck-list drop in jp_unit_fixes.apply_to_reply.

Run:  PYTHONIOENCODING=utf-8 python -I -X utf8 build/test_jp_switch_deck.py

The engine projects every player group into a reply that carries LhVz6aD2 (user-state refresh).
UpdateSwitchInfoRequest is such a reply, and injecting the old 5Eb0Rig6 deck list there made
UserPartyDeckInfoResponse::onReadStarted clear-and-rebuild the deck list right before
PartyDeckEditRequest, wiping the pending edit (device 2026-11-18). The wrapper drops the four
deck-related tags for that reply_id only; every other reply (PartyDeckEdit 6xkK4eDG, login, ...)
keeps the full projection, and the loaded spec is never mutated.
"""
import copy
import os
import site
import sys

# `python -I` hides the user site, where the engine's PyYAML lives; the test needs it.
sys.path.append(site.getusersitepackages())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = r'C:\Users\USER\Documents\Projects\ffbe_offline_modfix\upstream\source\server'
MST = os.path.join(ROOT, 'build', 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')
OVERLAY = os.path.join(ROOT, 'build', 'engine_overlay')

os.environ['MST_DIR'] = MST
sys.path.insert(0, ENGINE)
sys.path.insert(0, OVERLAY)

import ffbe_state                      # noqa: E402
import player_state                    # noqa: E402

# The ORIGINAL apply_to_reply, saved before jp_unit_fixes.install wraps it.
ORIG_APPLY = player_state.PlayerState.apply_to_reply

import jp_unit_fixes                   # noqa: E402
jp_unit_fixes.install(None)

RESULTS = []
DECK_TAGS = ('5Eb0Rig6', 'fqTUI1z6', 'GV7Ej6n0', 'zeucwm6H')
EQUIP_TAGS = ('TJ9eL80N', 'DW7uH6Mn', 'VE7KZ8CY', 'wc8vSHPS')
BEAST_TAGS = ('49rQB3fP', 'REbh19u0', 'qVX5Lab8', 'g8ZuTVvQ')
SWITCH = jp_unit_fixes.SWITCH_REQUEST          # 'mRPo5n2j'
EQUIP = jp_unit_fixes.EQUIP_REQUEST            # 'pB3st6Tg'
PARTY_EDIT = 'TS5Dx9aZ'                       # PartyDeckEditRequest
LOGIN = 'pC3a2JWU'                            # an unrelated reply (login/user-state boundary)


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))
    print(('PASS ' if ok else 'FAIL ') + name + ((' -- ' + detail) if detail and not ok else ''))


def fresh_player():
    ffbe_state.State.player = player_state.PlayerState(player_state.default_state(), mode='live')
    return ffbe_state.State.player


def switch_spec():
    """A user-state-refresh reply the way UpdateSwitchInfoRequest leaves it: LhVz6aD2 present."""
    return {'LhVz6aD2': [{'D3fzIL1s': 'user-state'}],
            'someActionGroup': [{'keep': '1'}]}


if not os.path.isdir(MST):
    print('SKIP: JP masters not found at ' + MST)
    raise SystemExit(2)

# --- install wiring -------------------------------------------------------------------------------
check('install: apply_to_reply wrapped',
      player_state.PlayerState.apply_to_reply is not ORIG_APPLY)
jp_unit_fixes.install(None)          # second call must be a no-op for the wrapper
check('install: wrapper idempotent (same function after reinstall)',
      player_state.PlayerState.apply_to_reply.__name__ == 'apply_to_reply')

p = fresh_player()
# Special party types 7/8/11 put fqTUI1z6 / GV7Ej6n0 / zeucwm6H into groups(); without them only
# 5Eb0Rig6 (type 1) would ever be projected and the four-tag drop could not be observed.
for kind in ('7', '8', '11'):
    p.special_party(kind)
groups = p.groups()
check('fixture: all four deck tags projected into a LhVz6aD2 reply (baseline)',
      all(tag in groups for tag in DECK_TAGS),
      repr(sorted(groups)))
check('fixture: baseline reply carries the four deck tags',
      all(tag in ORIG_APPLY(p, switch_spec(), reply_id=SWITCH) for tag in DECK_TAGS),
      repr(sorted(ORIG_APPLY(p, switch_spec(), reply_id=SWITCH))))

# --- 1. mRPo5n2j: deck, equip, and beast-deck tags are dropped -----------------------------------
spec = switch_spec()
before = copy.deepcopy(spec)
out = p.apply_to_reply(spec, reply_id=SWITCH)
check('switch: reply is a dict', isinstance(out, dict), type(out).__name__)
for tag in DECK_TAGS + EQUIP_TAGS + BEAST_TAGS:
    check(f'switch: {tag} dropped', tag not in out, repr(sorted(out)))
check('switch: user-state group kept', 'LhVz6aD2' in out, repr(sorted(out)))
check('switch: non-group action payload kept', out.get('someActionGroup') == [{'keep': '1'}],
      repr(out.get('someActionGroup')))
check('switch: other player groups still projected',
      any(tag in out for tag in groups if tag not in DECK_TAGS + EQUIP_TAGS + BEAST_TAGS),
      repr(sorted(out))[:200])
check('switch: original spec not mutated', spec == before,
      '%r vs %r' % (spec, before))

# --- 2. TS5Dx9aZ (PartyDeckEdit): deck & beast-deck kept, equip tags dropped ----------------------
spec_pe = switch_spec()
before_pe = copy.deepcopy(spec_pe)
out_pe = p.apply_to_reply(spec_pe, reply_id=PARTY_EDIT)
for tag in DECK_TAGS + BEAST_TAGS:
    check(f'party-edit: {tag} kept', tag in out_pe, repr(sorted(out_pe)))
for tag in EQUIP_TAGS:
    check(f'party-edit: {tag} dropped', tag not in out_pe, repr(sorted(out_pe)))
check('party-edit: original spec not mutated', spec_pe == before_pe,
      '%r vs %r' % (spec_pe, before_pe))

# --- 3. another reply_id (login boundary): full projection stays ---------------------------------
spec_li = switch_spec()
before_li = copy.deepcopy(spec_li)
out_li = p.apply_to_reply(spec_li, reply_id=LOGIN)
for tag in DECK_TAGS + EQUIP_TAGS + BEAST_TAGS:
    check(f'login: {tag} kept', tag in out_li, repr(sorted(out_li)))
check('login: original spec not mutated', spec_li == before_li,
      '%r vs %r' % (spec_li, before_li))

# --- 4. pB3st6Tg (UnitEquip): deck & beast-deck dropped, equip tags kept --------------------------
spec_eq = switch_spec()
out_eq = p.apply_to_reply(spec_eq, reply_id=EQUIP)
for tag in DECK_TAGS + BEAST_TAGS:
    check(f'unit-equip: {tag} dropped', tag not in out_eq, repr(sorted(out_eq)))
for tag in EQUIP_TAGS:
    check(f'unit-equip: {tag} kept', tag in out_eq, repr(sorted(out_eq)))

# --- 5. no LhVz6aD2 and no group: the spec is returned untouched (wrapper must not strip) ---------
spec_bare = {'onlyAction': [{'x': '1'}]}
out_bare = p.apply_to_reply(spec_bare, reply_id=SWITCH)
check('bare switch: spec returned as-is', out_bare is spec_bare,
      repr(sorted(out_bare) if isinstance(out_bare, dict) else type(out_bare).__name__))
check('bare switch: no deck tags invented',
      not any(tag in (out_bare or {}) for tag in DECK_TAGS))

# --- summary ---------------------------------------------------------------------------------------
failed = [name for name, ok, _ in RESULTS if not ok]
print('\n%d/%d passed' % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    print('FAILED: ' + ', '.join(failed))
raise SystemExit(1 if failed else 0)
