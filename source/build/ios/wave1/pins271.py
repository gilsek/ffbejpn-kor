"""Pinned stage271 source hashes shared by instrument modules without cycles."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALL_PINS = json.loads((HERE / 'stage271.json').read_text(encoding='utf-8'))
WAVE5_PIN_NAMES = ('jp_battle_source.py', 'ffbe_pipeline.py', 'ffbe_player.py',
                   'ffbe_state.py', 'ios_account_manager.m')
WAVE6_PIN_NAMES = ('jp_arena.py', 'jp_crash_report.py', 'jp_equip_grow.py',
                   'jp_home_features.py', 'jp_login_bonus.py', 'jp_seal_room.py')
WAVE7_PIN_NAMES = ('jp_fast_index.py',)


def _pin_subset(names):
    missing = [name for name in names if name not in ALL_PINS]
    if missing:
        raise ValueError(f'Missing stage271 pin hashes: {missing}')
    return {name: ALL_PINS[name] for name in names}


W5_PINS = _pin_subset(WAVE5_PIN_NAMES)
W6_PINS = _pin_subset(WAVE6_PIN_NAMES)
W7_PINS = _pin_subset(WAVE7_PIN_NAMES)
PINS = {k: v for k, v in ALL_PINS.items()
        if k not in WAVE5_PIN_NAMES and k not in WAVE6_PIN_NAMES
        and k not in WAVE7_PIN_NAMES}
