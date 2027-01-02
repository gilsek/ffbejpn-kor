"""Add observation points to disposable iOS build 268 staging copies only.

Locations are 1-based source lines of a pinned release. Refuse *any* drift
before writing. Neither the Android nor the regular iOS builder imports this.
"""
import ast
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from pins271 import ALL_PINS, WAVE5_PIN_NAMES, WAVE6_PIN_NAMES, PINS, W5_PINS, W6_PINS
import wave5_instrument as w5

HERE = Path(__file__).resolve().parent

import wave6_instrument as w6

BRIDGE = r'''static PyObject *py_wave1(PyObject *self, PyObject *args) {
    const char *tag;
    long long a, b, c;
    if (!PyArg_ParseTuple(args, "sLLL", &tag, &a, &b, &c)) return NULL;
    if (strlen(tag) <= 48 && strspn(tag, "abcdefghijklmnopqrstuvwxyz_0123456789") == strlen(tag))
        w1_emit(tag, a, b, c);
    Py_RETURN_NONE;
}'''

# Insert before a line. A negative location inserts directly after that line.
NATIVE = {
    'core.c': {56: 'w1_boot();'},
    'ios_python_engine.m': {
        297: BRIDGE, -297: '{"_wave1", py_wave1, METH_VARARGS, NULL},',
        470: 'W1("lock_wait");', -470: 'W1("lock_acquired");',
        481: 'W1("py_init");', 516: 'W1("cpy_begin");', -516: 'W1("cpy_end");',
        536: 'W1("overlay");',
        540: 'W1("import_begin");', -540: 'W1("import_end");',
        551: 'W1("start_begin");', 554: 'W1("start_end");',
        572: 'W1("unlock");', 574: 'W1("py_ready");',
        588: 'W1("prewarm_queue");', 589: 'W1("prewarm_start");',
        -589: 'W1("prewarm_finish");',
        597: 'W1("ensure");', 601: 'W1("gil_wait");', -601: 'W1("gil_acquired");',
        628: 'W1("request_begin");', 632: 'W1("request_end");', -700: 'W1("gil_released");',
    },
    'ios_runtime.m': {
        491: '@property (atomic, assign) unsigned w1Number;',
        550: 'unsigned w1saved __attribute__((cleanup(w1_restore))) = w1_bind(n);\nW1("worker");',
        557: 'w1_emit("result", pyStatus, pyBody.length, pySelf.exvCancelled);',
        558: 'w1_emit("response", pyStatus, pyBody.length, 0);',
        -570: 'W1("delivered");',
        -624: 'self.w1Number = n;\nw1_forward(n, self.request.timeoutInterval);',
        -648: 'w1_stop(self.w1Number);', -801: 'w1_frame_done();',
    },
    'ios_updater.m': {
        677: 'W1("updater_ready");',
        -2156: 'w1_emit("installed", [installed[@"revision"] longLongValue], installedReady, hasPartial);',
        2195: 'W1("manifest_begin");', -2195: 'w1_emit("manifest_end", manifest != nil, 0, 0);',
        -2259: 'w1_emit("revision", curRev, manRev, mustFinish);',
        2318: 'w1_emit("current", manRev, packs.count, 0);',
        2370: 'w1_emit("prompt", mustFinish, requiredBytes, 0);',
        -2383: 'w1_emit("answer", g_user_action_kind, 0, 0);',
        2490: 'w1_emit("download_begin", i + 1, pSize, attempt);',
        2498: 'w1_emit("download_end", i + 1, pSize, 1);',
        -2499: 'w1_emit("download_end", i + 1, pSize, 0);',
        2557: 'w1_emit("verify_begin", i + 1, pSize, 0);',
        -2557: 'w1_emit("verify_end", i + 1, pSize, [gotSha isEqualToString:sha]);',
        2598: 'w1_emit("extract_begin", i + 1, pUnpacked, 0);',
        -2598: 'w1_emit("extract_end", i + 1, pUnpacked, 0);',
        2617: 'w1_emit("extract_end", i + 1, pUnpacked, 1);',
        2679: 'w1_emit("update_finish", manRev, 0, 0);', -2692: 'W1("updater_start");',
    },
    'jp_title_menu.c': {
        106: 'W1("title_touch");', -108: 'W1("title_touch_end");',
        167: 'w1_milestone(W1_TITLE);', 181: 'w1_milestone(W1_MENU);',
    },
    'jp_ui_override_art.c': {
        700: 'uint64_t w1start = w1_now();', -700: 'w1_master_done(w1start);',
        -1132: 'W1("login_exit");\nw1_master_summary();',
    },
    'jp_offline_misc.c': {33: 'W1("confirm");'},
    'jp_qol.c': {270: 'W1("ore");'},
    'jp_stepup_tab.c': {112: 'w1_milestone(W1_FOOTER);'},
    'jp_hide_lump.c': {-20: 'w1_milestone(W1_HOME);'},
}

# Each pair surrounds complete original statements. No new control flow.
PHASES = {
    'android_game.py': {
        'equip': (39, 40), 'local_import': (41, 41), 'local': (42, 42),
        'versions': (46, 47), 'korean_import': (48, 48), 'korean': (49, 49),
        'mission': (131, 132), 'mail': (135, 136), 'compat_import': (138, 138),
        'compat': (139, 139), 'gacha': (140, 142),
    },
    'local_game.py': {'server_import': (51, 51), 'server': (52, 52), 'handler': (82, 82)},
    'capture_server.py': {
        'state_load': (940, 940), 'replies': (1053, 1057),
        'pipeline': (289, 290), 'serialize': (293, 293),
    },
    'jp_korean.py': {
        'ko_patch': (1348, 1348), 'areas': (1350, 1351), 'prune': (1361, 1361),
        'story': (1367, 1367), 'names': (1389, 1391),
    },
}


def python_points(name, source, wave2=False):
    tree = ast.parse(source)
    points = defaultdict(list)
    # Preserve the module docstring and all __future__ directives.
    first = next(n for n in tree.body if not isinstance(n, ast.Expr)
                 and not (isinstance(n, ast.ImportFrom) and n.module == '__future__'))
    points[first.lineno].append('import _ios_wave1 as _w1')
    for tag, (start, end) in PHASES.get(name, {}).items():
        points[start].append(f"_w1.mark('{tag}_begin')")
        points[-end].append(f"_w1.mark('{tag}_end')")
    if name == 'android_game.py':
        points[7].append("@_w1.tables('game')")
        points[173].append("_w1.mark('art_begin')")
        points[415].append("_w1.mark('art_end')")
    if name == 'local_game.py':
        points[58].append("@_w1.tables('local_request')")
        points[81].append("_w1.mark('state_wait')")
        points[83].append("_w1.mark('state_released')")
    if name == 'jp_korean.py':
        points[542].append('@_w1.scan')
        points[436].extend(['_w1start = _w1.now()', '_w1bytes = 0'])
        points[-439].append('_w1bytes += len(chunk)')
        points[440].append('_w1.hashed(_w1bytes, _w1start)')
    if name == 'player_state.py':
        points[334].append('_w1start = _w1.now()')
        points[336].append('_w1.table(True, _w1start)')
        points[369].append('_w1.table(False, _w1start)')
    if name == 'jp_compat.py':
        source_lines = source.splitlines()
        for line_no, expected in ((8526, 'def _run'), (8585, 'threading.Thread'),
                                  (10675, 'def _mst_item_meta'), (10736, 'def _exchange_currency'),
                                  (11419, 'trimmed, gil_gain = _trim_overflow_item_stacks(ps, player.data)')):
            if line_no < 1 or line_no > len(source_lines):
                raise ValueError(f'Unexpected 270 jp_compat.py anchor at line {line_no}: {expected!r}')
            if not source_lines[line_no - 1].lstrip().startswith(expected):
                raise ValueError(f'Unexpected 270 jp_compat.py anchor at line {line_no}: {expected!r}')
        # Count only, never include file names, row data or the stamp itself.
        points[823].append("_w1.mark('cow_targets', len(prepared), len(all_targets))")
        points[829].append("_w1.mark('cow_cache', isinstance(stamp, dict), "
                           "isinstance(stamp, dict) and stamp.get('bundle_sha256') == bundle_sha, "
                           "isinstance(stamp, dict) and stamp.get('files') == current_stats)")
        points[834].append("_w1.mark('cow_hit')")
        if wave2:
            # After the existing cache hit check, before the first row read.
            # Do not touch master files, the index, or a completion stamp.
            points[836].append("if _w1.cow_package_missing():\n"
                               "    _w1.mark('cow_missing_package')\n"
                               "    return 0")
        points[843].append('_w1read = _w1.now()')
        points[-843].append('_w1io = _w1.now() - _w1read')
        points[847].append("_w1.mark('cow_read_error')")
        points[868].append("_w1.mark('cow_rows', len(lines), len(raw_bytes), _w1io)")
        points[872].append("_w1.mark('cow_work', len(existing_ids), len(additions), _w1.now() - _w1read)")
        points[877].append("_w1.mark('cow_prepare_error')")
        points[887].append("_w1.mark('cow_write_error')")
        points[-905].append("_w1.mark('cow_stamp_written')")
        points[907].append("_w1.mark('cow_stamp_error')")
        points[913].append("_w1.mark('cow_done', total, all_ok)")
        points[8526].append("@_w1.tables('home_warm')")
        points[8585].append("_w1.mark('home_queue')")
        install = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'install')
        for node in install.body:
            if isinstance(node, (ast.Expr, ast.Try, ast.Import, ast.ImportFrom, ast.Assign)):
                points[node.lineno].append('_w1start = _w1.now()')
                points[-node.end_lineno].append(f'_w1.slow({node.lineno}, _w1start)')
    return points


def shorten_startup(lines, points):
    """Pinned 268 StartupScene only. Keep the game's original state transitions."""
    # The common helper uses Android fields. In 268 the iOS scene prefix is
    # shorter by 0x68 for both the state and all four Cocos action nodes.
    for line, old, new in (
        (619, 'self + 0x548', 'self + EXVKR_SCENE_OFF(0x548)'),
        (620, 'self + 0x548', 'self + EXVKR_SCENE_OFF(0x548)'),
        (633, '1500000000ULL', '16000000ULL'),
        (635, 'self + offs[st - 2]', 'self + EXVKR_SCENE_OFF(offs[st - 2])'),
    ):
        if lines[line - 1].count(old) != 1:
            raise ValueError(f'Unexpected StartupScene code at {line}')
        lines[line - 1] = lines[line - 1].replace(old, new)
    points[608] = ['_Static_assert(EXVKR_SCENE_OFF(0x548) == 0x4e0, "Unexpected iOS scene layout");']
    points[614] = ['static int first_update;\nif (!first_update) { first_update = 1; W1("startup_frame"); }']
    points[-630] = ['w1_emit("logo_begin", st, 0, 0);']
    # Both arms observe the same states. Only B may stop the current action.
    points[633] = ['if (!w1_shorten_logos()) return 0;']
    # At most one stop per logo in this launch. Do not write state or send a touch.
    points[634] = ['if (logged_mask & (1u << st)) return 0;']
    points[-641] = ['w1_emit("logo_stop", st, (now_ns - st_enter_ns) / 1000, 0);']


def optimize_catalogues(name, lines, points):
    """Pinned read-only lookups. Keep all original reply and state transforms."""
    if name == 'jp_compat.py':
        pass  # 269 native _monster_table lazy load; wavedrop
        points[10675].extend(['import _ios_wave3b as _w3b', '@_w3b.catalogue'])
        points[10736].append('@_w3b.catalogue')
        target = '_trim_overflow_item_stacks(ps, player.data)'
        line_no = 11419
        if line_no < 1 or line_no > len(lines):
            raise ValueError(f'Unexpected 270 jp_compat.py anchor at line {line_no}: {target!r}')
        if not lines[line_no - 1].lstrip().startswith('trimmed, gil_gain = ' + target):
            raise ValueError(f'Unexpected 270 jp_compat.py anchor at line {line_no}: {target!r}')
        if lines[line_no - 1].count(target) != 1:
            raise ValueError('Unexpected 270 inventory check')
        lines[line_no - 1] = lines[line_no - 1].replace(
            target, '_w3b.check_inventory(ps, player.data, _items_need_overflow_scan, _trim_overflow_item_stacks)')
    if name == 'jp_korean.py':
        # Carry only exact, unmodified reads from this install to its index
        # scan. No state survives in the caller or on disk between launches.
        for n, old, new in [
                (229, '(target, spec):', '(target, spec, _verified=None):'),
                (787, '(server):', '(server, _verified=None):'),
                *((n, ', spec)', ', spec, _verified)') for n in (836,)),
                (1348, 'apply_mst_ko_patch(server)', 'apply_mst_ko_patch(server, _verified)'),
                (1362, '(native_files)', '(native_files, _verified=_verified)'),
                (542, 'bool = False)', 'bool = False, _verified=None)'),
                (544, 'force_hash=force_hash)', 'force_hash=force_hash, _verified=_verified)'),
                (547, 'bool = False)', 'bool = False, _verified=None)')]:
            if lines[n - 1].count(old) != 1:
                raise ValueError(f'Unexpected 268 patch scan at {n}')
            lines[n - 1] = lines[n - 1].replace(old, new)
        points[229].append('import _ios_wave3b as _w3b')
        points[233].append('_before = _w3b.before_read(target) if _verified is not None else None')
        points[238].append("if _before:\n    _w3b.remember_exact(_verified, target, _before, len(raw), spec['sha256'])")
        points[1348].append('_verified = {}')


def master_points(name, points):
    if name == 'core.c':
        points[18] = ['_Static_assert(EXVKR_SITE_COUNT == 328 && EXVKR_SITE_uiovr_mst_load == 0x888cc4 && '
                      'EXVKR_ORIG_uiovr_mst_load == 0x15fb510 && EXVKR_ID_uiovr_mst_load == 320 && '
                      'EXVKR_ID_uiovr_login_next == 319 && EXVKR_SITE_uiovr_login_next == 0x889e3c && EXVKR_ORIG_uiovr_login_next == 0x15fb4e0 && '
                      'EXVKR_ID_uiovr_pool_mgr == 321 && EXVKR_SITE_uiovr_pool_mgr == 0xcc1474 && EXVKR_ORIG_uiovr_pool_mgr == 0x15fb540 && '
                      'EXVKR_SITE_minimap_draw_event == 0x4b0ed8 && EXVKR_ORIG_minimap_draw_event == 0x15f9c58 && '
                      'EXVKR_SITE_minimap_clear == 0x4aef34 && EXVKR_ORIG_minimap_clear == 0x15f9c7c && '
                      'EXVKR_SITE_minimap_set_invisible == 0x4ae8d8 && EXVKR_ORIG_minimap_set_invisible == 0x15f9ca0, "Unexpected 271 site layout");',
                      '_Static_assert(sizeof(exvkr_ctx) == 0x320 && __builtin_offsetof(exvkr_ctx, x) == 0 && '
                      '__builtin_offsetof(exvkr_ctx, sp) == 0x100 && __builtin_offsetof(exvkr_ctx, result) == 0x108, '
                      '"Unexpected 268 register layout");']
        points[56].append('w1_emit("wave4", W4_ACCELERATE, 0, 0);')
        points[71] = ['if (g_base && id >= W4_BEGIN && id <= W4_LINE) '
                      'return w4_dispatch(id, c->x, c->sp, g_base);']
    if name == 'ios_updater.m':
        points[2318].append('if (installedReady && !hasPartial && !mustFinish && !pendingManifest && !iosApp && '
                            '!gameWasReady && curRev == 25 && manRev == 25 && packs.count == 14) w4_current();')
    if name == 'jp_title_menu.c':
        points[106].append('w4_manual();')
        # title_touch also fires on the new-game and recovery buttons. Never
        # shorten a login after either action, including a cancelled dialog.
        for line in (121, 125, 137):
            points[line] = ['w4_disable();']
        points[181].append('w4_disable();')
    if name == 'jp_ui_override_art.c':
        points[700].insert(0, 'unsigned char *w4scene = (unsigned char *)(uintptr_t)c->x[0];\n'
                           'w4_enter(w4scene && mem_ok(w4scene, 0x513) ? w4scene : NULL);')
        points[-700].append('w4_leave();')
        points[-1132].append('w4_disable();')


def instrument(name, source, wave2=False, fast_startup=False, wave3=False, wave3b=False, wave4=False,
               wave5=False, wave6=False):
    wave5 = wave5 or wave6
    if wave5 and fast_startup:
        raise ValueError('Wave 5 preserves the original logo actions')
    wave4 = wave4 or wave5
    wave3b = wave3b or wave4
    wave3 = wave3 or wave3b
    wave2 = wave2 or wave3 or fast_startup
    py = name.endswith('.py')
    points = python_points(name, source, wave2) if py else {i: [s] for i, s in NATIVE.get(name, {}).items()}
    if name == 'core.c' and wave2:
        points[56].append('W1("wave2");')
        if fast_startup:
            points[56].append('w1_configure_startup();')
        if wave3:
            points[56].append('W1("wave3");')
        if wave3b:
            points[56].append('W1("wave3b");')
    if fast_startup and name == 'ios_runtime.m':
        # Observe input before the first unpaused Cocos frame. Do not consume it.
        points[780] = ['if (w1_needs_window()) w1_watch_window(exv_active_window());']
    if fast_startup and name == 'capture_server.py':
        points[-940].append('_w1.startup_state(st.STATE_FILE)')
    output = [] if py else ['#include "ios_wave1.h"\n']
    if wave4 and not py:
        output.append('#include "ios_wave4.h"\n')
        master_points(name, points)
    if wave5 and not py:
        output.append('#include "ios_wave5.h"\n')
        w5.native(name, points)
    lines = source.splitlines(keepends=True)
    if wave6 and not py:
        output.append('#include "ios_wave6.h"\n')
        w6.native(name, lines, points)
    if wave3b:
        optimize_catalogues(name, lines, points)
    pass  # 269 jp_korean native scan; wave3 scan dropped
    if fast_startup and name == 'jp_ui_override_art.c':
        shorten_startup(lines, points)
    elif wave4 and name == 'jp_ui_override_art.c':
        (w5.replace(lines, 608, 644, w5.OBSERVE) if any('exvkr_h_uiovr_startup_update' in l for l in lines) else None)
    if wave5 and py:
        first = next(n for n, blocks in points.items() if 'import _ios_wave1 as _w1' in blocks)
        points[first].insert(1, 'import _ios_wave5 as _w5')
        w5.python(name, lines, points)
        if wave6:
            points[first].insert(2, 'import _ios_wave6 as _w6')
            w6.python(name, lines, points)
    starts = {-end: start for start, end in PHASES.get(name, {}).values()}
    if name == 'jp_compat.py':
        starts.update({-n.end_lineno: n.lineno for n in ast.walk(ast.parse(source))
                       if isinstance(n, ast.stmt) and -n.end_lineno in points
                       and n.lineno in points and '_w1start = _w1.now()' in points[n.lineno]})
    for i, line in enumerate(lines, 1):
        for pos in (i, -i):
            if pos < 0:
                output.append(line)
            base = lines[starts.get(pos, i) - 1]
            indent = base[:len(base) - len(base.lstrip())]
            for block in points.get(pos, []):
                output.extend(indent + text + '\n' for text in block.splitlines())
    text = ''.join(output)
    if py:
        compile(text, name, 'exec')
    return text


def prepare(src, engine, wave2=False, fast_startup=False, wave3=False, wave3b=False, wave4=False,
            wave5=False, wave6=False):
    wave5 = wave5 or wave6
    wave4 = wave4 or wave5
    writes = {}
    pins = PINS | W5_PINS if wave5 else PINS
    if wave6:
        pins = pins | w6.PINS
    for name in sorted(pins):
        path = (engine if name.endswith('.py') else src) / name
        source = path.read_text(encoding='utf-8')
        if hashlib.sha256(source.encode()).hexdigest() != pins[name]:
            raise ValueError(f'Unexpected 268 source: {name}')
        writes[path] = instrument(name, source, wave2, fast_startup, wave3, wave3b, wave4, wave5, wave6)
    helpers = ['ios_wave1.h', 'ios_wave1.m', '_ios_wave1.py']
    if wave3 or wave3b or wave4:
        helpers.append('_ios_wave3.py')
    if wave3b or wave4:
        helpers.append('_ios_wave3b.py')
    if wave4:
        helpers.extend(['ios_wave4.h', 'ios_wave4.c', 'ios_wave4_rows.cpp'])
    if wave5:
        helpers.extend(['_ios_wave5.py', '_ios_wave5_digest.py', 'ios_wave5.h', 'ios_wave5.mm',
                        'ios_wave5_queue.hpp'])
    if wave6:
        helpers.extend(['_ios_wave6.py', 'ios_wave6.h', 'ios_wave6.cpp', 'ios_wave6_metrics.hpp'])
    for name in helpers:
        path = (engine if name.endswith('.py') else src) / name
        if path.exists():
            raise FileExistsError(path)
        writes[path] = (HERE / name).read_text(encoding='utf-8')
    for path, text in writes.items():
        path.write_bytes(text.encode('utf-8'))
