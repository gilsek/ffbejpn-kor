from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'jp_glance_castle_monsters.json')
MISSIONS = ('7640101', '7640102')

_installed = False


class _RepairedMixin:

    def _repaired_setup(self, inner, monsters, parts):
        self._inner = inner
        self._monsters = monsters
        self._parts = parts
        self._merged = {}

    def load(self, table):
        if table not in ('F_MONSTER_MST', 'F_MONSTER_PARTS_MST'):
            return self._inner.load(table)
        merged = self._merged.get(table)
        if merged is None:
            rows = self._inner.load(table)
            have = {str(row.get('xqartN26')) for row in rows}
            extra = self._monsters if table == 'F_MONSTER_MST' else self._parts
            merged = rows + [dict(row) for row in extra if str(row.get('xqartN26')) not in have]
            self._merged[table] = merged
        return merged

    def area_of(self, mission):
        return self._inner.area_of(mission)


def load_document(path: str = DATA) -> dict:
    with open(path, encoding='utf8') as stream:
        return json.load(stream)


def install(server=None):
    global _installed
    if _installed:
        return
    import battle_content as bc

    try:
        doc = load_document()
        monsters = doc['monsters']
        parts = doc['parts']
    except Exception as exc:  # noqa: BLE001 - a broken data file must not take the server down
        print('JP glance castle: monster repair NOT installed (%r)' % (exc,), flush=True)
        return

    class RepairedSource(_RepairedMixin, bc.Source):
        def __init__(self, inner):
            self._repaired_setup(inner, monsters, parts)

    jp_compat = sys.modules.get('jp_compat')
    register = getattr(jp_compat, 'register_repaired_parts', None)
    if register is not None:
        try:
            register({row['xqartN26']: int(row['fh31sk7B']) for row in parts})
        except Exception as exc:  # noqa: BLE001 - never block the server over a registry update
            print('JP glance castle: repaired-part registration failed (%r)' % (exc,), flush=True)

    inner_default = bc._default_index_source
    wrapper = RepairedSource(inner_default())

    def _default_index_source():
        return wrapper

    bc._default_index_source = _default_index_source
    _installed = True
    print('JP glance castle: %d reconstructed monster rows (%s) appended to the battle index'
          % (len(monsters), ','.join(MISSIONS)), flush=True)
