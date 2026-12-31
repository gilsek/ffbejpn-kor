"""Selective source edits on SHA-pinned staging copies of 268 only."""

# The original handler is a shortcut added by the offline shim. Replace the
# entire body, including the lookup of stopAllActions. Always return unhandled.
OBSERVE = r'''_Static_assert(EXVKR_SCENE_OFF(0x548) == 0x4e0, "Unexpected iOS scene layout");
int exvkr_h_uiovr_startup_update(exvkr_ctx *c) {
  static const size_t nodes[] = {0x4e8, 0x4f0, 0x500, 0x508};
  static unsigned first, last, had_node;
  static uint64_t begin;
  if (!first) { first = 1; W1("startup_frame"); }
  const char *self = (const char *)(uintptr_t)c->x[0];
  if (!self || !mem_ok(self + 0x4e0, 0x30)) return 0;
  uint32_t state;
  memcpy(&state, self + 0x4e0, sizeof state);
  if (state < 2 || state > 5) state = 0;
  uintptr_t node = 0;
  if (state) memcpy(&node, self + nodes[state - 2], sizeof node);
  if (last != state) {
    uint64_t now = w1_now();
    if (last) w1_emit("logo_end", last, now - begin, had_node);
    if (state) w1_emit("logo_begin", state, node != 0, 0);
    begin = now;
    last = state;
    had_node = 0;
  }
  had_node |= node != 0;
  return 0;
}'''


def replace(lines, first, last, text):
    lines[first - 1:last] = [text + '\n'] + [''] * (last - first)


def native(name, points):
    if name == 'core.c':
        points[56].append('_Static_assert(EXVKR_IOS_SLOT_FN_OFF + sizeof(uintptr_t) == W5_LINE_FLAG_RVA, '
                          '"Unexpected 269 dispatch slot");')
        points[56].append('W1("wave5");')
        points[71].insert(0, 'if (g_base && id >= W5_FIRST && id < W5_LIMIT) '
                          'return w5_dispatch(id, c->x, c->sp, g_base);')
    elif name == 'ios_python_engine.m':
        points[297].append('static PyObject *py_w5_current(PyObject *self, PyObject *unused) {\n'
                           '    return PyBool_FromLong(w5_is_current());\n}')
        points[-297].append('{"_wave5_current", py_w5_current, METH_NOARGS, NULL},')
    elif name == 'ios_account_manager.m':
        points[259] = ['w5_cancel();']
    elif name == 'ios_runtime.m':
        points[-801].append('w5_frame();')
        points[491].append('@property (atomic, assign) BOOL w5Delivered;')
        points[566] = ['pySelf.w5Delivered = YES;',
                       'if (n >= 2 && n <= 7 && pyStatus != 200) w5_cancel();']
        points[-648].append('if (self.w1Number >= 2 && self.w1Number <= 7 && !self.w5Delivered) w5_cancel();')
    elif name == 'ios_updater.m':
        # Only the updater withdraws the data verdict. A title/login exit
        # cancels speculative I/O without revoking verified digest reuse.
        points[2318][-1] = points[2318][-1].replace('w4_current();', '{ w4_current(); w5_current(); }')
        for line in (2156, 2259):
            condition = ('!installedReady || hasPartial || pendingManifest' if line == 2156
                         else 'curRev != 25 || manRev != 25 || mustFinish')
            points[-line].append(f'if ({condition}) w5_data_invalidate();')
        points[2303] = ['if (needUpdate || packs.count != 14) w5_data_invalidate();']
        points[1823] = ['w5_data_invalidate();']  # registry and index installation
        for line in (2370, 2490, 2598):
            points[line].insert(0, 'w5_data_invalidate();')
    elif name == 'jp_title_menu.c':
        points[167].append('w5_title(exvkr_base());')
        for line in (121, 125, 137, 181):
            points[line].append('w5_cancel();')
        points[129] = ['w5_cancel();']
        points[145] = ['w5_cancel();']
    elif name == 'jp_ui_override_art.c':
        points[-1132].append('w5_cancel();')
    elif name == 'jp_hide_lump.c':
        points[-20].insert(0, 'w5_home_summary();')


def python(name, lines, points):
    if name == 'jp_battle_source.py':
        points[1914].append("_w1.mark('kyros_stamp_hit')")
        points[1917].append("if _w1.cow_package_missing():\n"
                            "    _w1.mark('kyros_missing_package')\n"
                            "    return 0\n_w1.mark('kyros_original')")
    if name == 'jp_korean.py':
        korean(lines, points)
    if name == 'local_game.py':
        points[58].extend(['@_w5.request'])
    if name == 'ffbe_pipeline.py':
        replace(lines, 522, 524, '''    _samples = []
    _complete = False
    try:
        for _i, step in enumerate(PIPELINE):
            _started = _w1.now()
            try:
                ctx.spec = step.call(ctx)
            finally:
                _samples.append((_w1.now() - _started, _i, step.key))
        _complete = True
        return ctx.spec
    finally:
        _w5.pipeline(_samples, _complete)''')
    if name == 'player_state.py':
        points[513].append('''_values = _w5.experience(_load_ndjson("F_UNIT_EXP_PATTERN_MST.ndjson").get("__rows__", []),
                         pid, EXP_PATTERN_KEY, EXP_LEVEL, EXP_NEED)
if _values is not None:
    return _values''')
        points[1329].append('''_values = _w5.awakening(rows, group, level)
if _values is not None:
    return _values''')
        points[-2163].append('_w5.count(5)')
    if name == 'ffbe_player.py':
        replace(lines, 808, 808, '    if unlock and int(unlock[1]) not in '
                'State.player.switches.get(str(unlock[0]), ()):')
    if name == 'jp_compat.py':
        for line_no, expected in ((11192, 'def groups'), (11201, 'return _clone_groups')):
            if line_no < 1 or line_no > len(lines):
                raise ValueError(f'Unexpected 270 jp_compat.py anchor at line {line_no}: {expected!r}')
            if not lines[line_no - 1].lstrip().startswith(expected):
                raise ValueError(f'Unexpected 270 jp_compat.py anchor at line {line_no}: {expected!r}')
        points[11192].append('@_w5.groups')
        points[11201].append('_w5.count(1)')
    if name == 'ffbe_state.py':
        points[468].append('_w5.count(3)')
        points[472].append('_w5.count(4)')


def korean(lines, points):
    return  # 269 native fast-stamp/scan; wave5 korean dropped
