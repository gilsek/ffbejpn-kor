"""268 staging-only edits. All source hashes are checked before any writes."""
from pins271 import W6_PINS
from wave5_instrument import replace

PINS = W6_PINS
W6_COMPAT_ANCHORS = {
    4443: 'def reply_pipeline', 5052: 'def reply_pipeline', 5243: 'def reply_pipeline',
    8569: 'def _reply', 13060: 'def _sync_vision_cards_live',
    13319: 'def _sync_field_character_id', 13437: 'def _nonempty_reply_pipeline',
}

WRAPPERS = (
    ('jp_korean.py', 1369, 'korean'), ('jp_login_bonus.py', 1203, 'login_bonus'),
    ('jp_seal_room.py', 861, 'seal_room'), ('jp_home_features.py', 292, 'home_features'),
    ('jp_equip_grow.py', 2493, 'equip_grow'), ('jp_arena.py', 940, 'arena'),
    ('jp_crash_report.py', 1188, 'report_guard'),
    ('jp_compat.py', 1563, 'home_badges'), ('jp_compat.py', 2894, 'story_units'),
    ('jp_compat.py', 3485, 'quest_info'), ('jp_compat.py', 3730, 'dictionary'),
    ('jp_compat.py', 4443, 'map_event'), ('jp_compat.py', 5052, 'encounter'),
    ('jp_compat.py', 5243, 'skill_names'), ('jp_compat.py', 8569, 'home_prewarm'),
    ('jp_compat.py', 13060, 'vision_cards'), ('jp_compat.py', 13319, 'field_character'),
    ('jp_compat.py', 13437, 'nonempty_guard'),
)


def native(name, lines, points):
    if name == 'core.c':
        points[56].append('W1("wave6");')
        points[71][:0] = [
            'if (g_base && id >= W6_FIRST && id < W6_LIMIT) return w6_dispatch(id, c->x, c->sp, g_base);',
            'if (g_base && id >= W5_REBUILD && id <= W5_VERSION) w6_manager_event(id, c->x);']
    elif name == 'jp_ui_override_art.c':
        points[-1132].insert(0, 'w6_exit((uintptr_t)c->x[0]);')
    elif name == 'jp_title_menu.c':
        points[106].append('w6_login();')
    elif name == 'jp_hide_lump.c':
        points[-20].append('w6_home();')
    elif name == 'ios_runtime.m':
        points[780] = ['w6_frame_begin();']
        points[-801].append('w6_frame_end();')
    elif name == 'ios_python_engine.m':
        points[297].append('''static PyObject *py_w6_request(PyObject *self, PyObject *unused) {
    return PyLong_FromUnsignedLong(w6_request());
}
static PyObject *py_w6_mission(PyObject *self, PyObject *arg) {
    const char *value = PyUnicode_AsUTF8(arg);
    if (!value) return NULL;
    return PyBool_FromLong(w6_mission_name(value));
}''')
        points[-297].extend(['{"_wave6_request", py_w6_request, METH_NOARGS, NULL},',
                             '{"_wave6_mission", py_w6_mission, METH_O, NULL},'])
    elif name == 'jp_qol.c':
        # Preserve all predicates, 650 ms waits, 400/500 ms retries and limits.
        for line, stage, origin in ((94, 0, 'g_lb_t0'), (111, 1, 'g_lb_total_stage1_t0'),
                                    (127, 2, 'g_lb_t0'), (132, 3, 'g_lb_t0')):
            points[line] = [f'uint64_t w6_wait = (uint64_t)(now - {origin}) / 1000;',
                            'uint64_t w6_start = w1_now();']
            points[-line] = [f'w6_auto({stage}, w6_wait, w1_now() - w6_start);']
    elif name == 'ios_updater.m':
        points[1803] = ['unsigned w6_seen[2] = {0}, w6_removed[2] = {0};']
        replace(lines, 1811, 1811, '''                    unsigned w6_i = w6_mission_name(item.UTF8String);
                    ++w6_seen[w6_i];
                    if ([fm removeItemAtPath:p error:nil]) { removed++; ++w6_removed[w6_i]; }''')
        points[1816] = ['for (unsigned i = 0; i < 2; ++i) if (w6_seen[i]) '
                        'w1_emit("w6_update_unlink", i, w6_seen[i], w6_removed[i]);']


def python(name, lines, points):
    for i, (filename, line, _) in enumerate(WRAPPERS):
        if name == filename:
            if line < 1 or line > len(lines):
                raise ValueError(f'Unexpected 270 {filename} anchor at line {line}')
            if not lines[line - 1].lstrip().startswith('def '):
                raise ValueError('Unexpected 270 wrapper')
            if filename == 'jp_compat.py' and line in W6_COMPAT_ANCHORS:
                expected = W6_COMPAT_ANCHORS[line]
                if not lines[line - 1].lstrip().startswith(expected):
                    raise ValueError(f'Unexpected 270 jp_compat.py anchor at line {line}: {expected!r}')
            points[line].append(f'@_w6.wrapper({i})')
    if name == 'local_game.py':
        points[58].append('@_w6.request')
    elif name == 'ffbe_pipeline.py':
        lines[521] = lines[521].replace('        _w5.pipeline(_samples, _complete)',
                                        '        _w5.pipeline(_samples, _complete)\n        _w6.returned()')
    elif name == 'jp_login_bonus.py':
        replace(lines, 916, 916, 'def _credit_groups(player, kinds, _currency=None):')
        replace(lines, 919, 919, '        groups.update(player.currency_groups() if _currency is None else _currency)')
        replace(lines, 1169, 1169, '''    _currency = player.currency_groups()
    out.update(_currency)''')
        replace(lines, 1171, 1171, "        for tag, rows in _credit_groups(player, info['credited'], _currency).items():")
    elif name == 'jp_korean.py':
        korean(lines, points)


def korean(lines, points):
    return  # 269 native; wave6 korean dropped
