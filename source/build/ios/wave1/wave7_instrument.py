"""Apply only to instrument.prepare(wave6=True)'s private copy."""
from pathlib import Path
import hashlib
import shutil
import tempfile
import instrument
from pins271 import W7_PINS

HERE = Path(__file__).resolve().parent

_JP_FAST_INDEX_HOOK_270 = '''def install_sqlite_ndjson_hook(target_module=None, sqlite_path=None):
    if target_module is None:
        import player_state as target_module
    root = Path(target_module.MST_DIR).resolve()
    _db[root] = Path(sqlite_path).resolve() if sqlite_path else root.parent / DEFAULT_DB_NAME
    original = target_module._load_ndjson
    if getattr(original, '_jp_index', False):
        return True

    def load(fname, key_token=None):
        cache = target_module._TABLES
        key = (fname, key_token)
        if key in cache or fname in _RESTORED:
            return original(fname, key_token)
        source = rows(Path(target_module.MST_DIR) / fname)
        if not isinstance(source, list):
            return original(fname, key_token)
        if key_token:
            result = {str(row.get(key_token, '')): row for row in source}
        else:
            result = {'__rows__': source} if source else {}
        return cache.setdefault(key, result)

    load._jp_index = True
    target_module._load_ndjson = load
    # ffbe_player binds this alias before the overlay is installed.
    import sys
    fp = sys.modules.get('ffbe_player')
    if fp is not None and getattr(fp, '_load_mst_rows', None) is original:
        fp._load_mst_rows = load
    return True'''

_JP_FAST_INDEX_HOOK_IOS = '''def install_sqlite_ndjson_hook(target_module=None, sqlite_path=None):
    # Staging inserts the hook at the file iterator (before restored_master).
    if target_module is None:
        import player_state as target_module
    root = Path(target_module.MST_DIR).resolve()
    _db[root] = Path(sqlite_path).resolve() if sqlite_path else root.parent / DEFAULT_DB_NAME
    return True'''


def edit(s, old, new):
    if s.count(old) != 1:
        raise ValueError('Unexpected staged 268 pattern: ' + old[:48])
    return s.replace(old, new)


def native(s):
    s = '''#include <fcntl.h>
#include <unistd.h>
#include <cerrno>
#include <mutex>
#include <memory>
#include <condition_variable>
#include <new>
#include "mst.h"
#include "ios_wave7.h"
''' + s
    s = edit(s, 'struct Session {', '''struct Session;
// Reentrant game callbacks borrow the outer guard. Exactly one physical
// lock is held, so joining can release it even from a nested leave/close.
static std::mutex lifetimeLock;
static std::condition_variable joined;
static bool joining;
static MstAsync *workers;
static thread_local std::unique_lock<std::mutex> *held;
struct LifetimeGuard {
    std::unique_lock<std::mutex> lock{lifetimeLock, std::defer_lock};
    LifetimeGuard() {
        if (held) return;
        lock.lock();
        if (!mst_on_worker()) joined.wait(lock, [] { return !joining; });
        held = &lock;
    }
    ~LifetimeGuard() { if (held == &lock) held = nullptr; }
};
struct IndexScope {
    bool &flag;
    bool previous;
    explicit IndexScope(bool &f, bool enable = true) : flag(f), previous(f) { flag = enable; }
    ~IndexScope() { flag = previous; }
};
static std::array<MstJob, 512> jobs{};
static void launch(Session &);
static bool joinJobs(bool);
static bool take(Session &);
static MstReply reply(Ptr, Ptr);
static void produced(size_t, int);
static void preparePost(Ptr);

struct Session {
    uint64_t launchGen = 0, launchLifetime = 0;
    MstReply fast{};
    MstSchema schema{};
    char rowScratch[MST_MAX_LINE]{};
    bool scopedFrames{};
    void beginFrames() {
        if (!scopedFrames) { mst_frames_begin(); scopedFrames = true; }
    }
    void endFrames() {
        if (scopedFrames) { mst_frames_end(); scopedFrames = false; }
    }
    struct FrameCleanup {
        Session &s;
        ~FrameCleanup() { s.endFrames(); }
    };
    void resetTable() {
        endFrames();
        fast = {};
        schema = {};
    }''')
    s = edit(s, 'static Session session;', '''static Session session;
int step(uint64_t *, Ptr);
#include "ios_wave7.mm"
static void produced(size_t i, int code) {
    if (!code) satisfied |= jobs[i].rule.produces;
}
static void preparePost(Ptr base) {
    Ptr list = function<Ptr (*)()>(base + 0x685ec8)();
    w1_emit("w7_post_init", list == base + 0x1575400, parallelCount, satisfied);
}''')
    s = edit(s, '        active = false;\n        phase = status;',
             '''        FrameCleanup cleanup{*this};
        if (!joinJobs(true)) status = Phase::CANCELLED;
        active = false;
        phase = status;''')
    s = edit(s, '        if (!active) return;\n        cancel = true;', '''        FrameCleanup cleanup{*this};
        if (!active) return;
        cancel = true;
        joinJobs(true);''')
    s = edit(s, '        scene = bird = sprite = 0;\n        invalidate(why);',
             '''        FrameCleanup cleanup{*this};
        scene = bird = sprite = 0;
        joinJobs(true);
        invalidate(why);''')
    s = edit(s, '                       tree.currentManager(base, manager);',
             '                       tree.valid(base, manager);')
    s = edit(s, '            if (mission()) { index.checking = true;',
             '            IndexScope checking(index.checking, mission());\n            if (mission()) {')
    s = edit(s, 'w5(W5_MISSION_CACHE_END, cached); index.checking = false;', 'w5(W5_MISSION_CACHE_END, cached);')
    s = edit(s, '            if (mission()) { index.saving = true;',
             '            IndexScope saving(index.saving, mission());\n            if (mission()) {')
    s = edit(s, 'w5(W5_MISSION_WRITE_END); index.saving = false;', 'w5(W5_MISSION_WRITE_END);')
    s = edit(s, '        ++cursor;\n        phase', '        produced(cursor, code);\n        ++cursor;\n        phase')
    s = edit(s, '        open = true;\n        if (e.loader',
             '        open = true;\n        if (take(*this)) return;\n        if (e.loader')
    s = edit(s, '            phase = Phase::NEXT_TABLE;\n            break;',
             '            launch(*this);\n            if (aborted()) break;\n            phase = Phase::NEXT_TABLE;\n            break;')
    s = edit(s, 'case Phase::POST_66B9A4: post(0);',
             'case Phase::POST_66B9A4: preparePost(base); if (aborted()) break; post(0);')
    s = edit(s, '            s.advance();', '''            s.advance();
            if (workers) break;''')
    s = edit(s, '    auto &s = session;\n    Ptr owner', '''    LifetimeGuard guard;
    auto &s = session;
    if (workers || joining) return 2;
    Ptr owner''')
    # A session can leave off-main between ticks. Never strand TLS on a suspended tick.
    s = edit(s, '        s.active = true;', '''        // A fresh capture supersedes cancellations received while idle.
        s.cancel = false;
        s.active = true;''')
    s = edit(s, '    s.busy = true;', '''    IndexScope busy(s.busy);
    Session::FrameCleanup cleanup{s};''')
    s = edit(s, '    s.busy = false;\n', '')
    s = edit(s, '    ++w6::generation;', '''    w6::LifetimeGuard guard;
    ++w6::generation;
    w6::session.cancel = true;
    w6::joinJobs(true);''')
    s = edit(s, '    if (!onMain()) return 0;\n    auto &s = session;', '''    if (!onMain()) {
        if (id >= W6_ERROR && id <= W6_DESTROY) w6_exit(x[0]);
        return 0;
    }
    LifetimeGuard guard;
    auto &s = session;''')
    s = edit(s, '    if (w6::onMain() && w6::session.scene == scene) w6::session.leave(4);',
             '''    w6::LifetimeGuard guard;
    if (w6::session.scene != scene) return;
    if (!mst_on_worker() && w6::onMain()) w6::session.leave(4);
    else {
        ++w6::generation;
        w6::session.scene = 0;
        w6::joinJobs(true);
    }''')
    # Manager events share w6_invalidate's generation/cancel/join on every
    # thread. Only the main thread can also clean up the scene and its TLS.
    s = edit(s, '    if (id == W5_DESTROY) ++w6::managerLifetime;',
             '    w6::LifetimeGuard guard;\n    if (id == W5_DESTROY) ++w6::managerLifetime;')
    s = edit(s, 'if (w6::onMain()) w6::session.invalidate(7);',
             'if (!mst_on_worker() && w6::onMain()) w6::session.invalidate(7);')
    s = edit(s, 'int w6_pending(uintptr_t scene) {',
             'int w6_pending(uintptr_t scene) {\n    w6::LifetimeGuard guard;')
    # Validate serial rows in bounded batches too. For atypical inputs
    # invoke the original parser once, before its first callback.
    s = edit(s, '        Ptr ownedResponse =', '''        resetTable();
        Ptr ownedResponse =''')
    i, j = s.index('        if (!w5_move_input'), s.index('    bool apply(char *text)')
    s = s[:i] + '''        plaintext.swap(input);
        markParse(plaintext);
        fast = reply(base, response);
        ++commonTables;
        phase = Phase::COMMON_ROWS;
    }
    void scanBatch() {
        for (int i = 0; i < 32 && offset < plaintext.size() && fast.self; ++i) {
            size_t start = offset, lf = plaintext.find('\\n', start);
            size_t end = lf == Text::npos ? plaintext.size() : lf;
            offset = end + (lf != Text::npos);
            if (lf != Text::npos && end == start+1 && plaintext[start] == '\\r') continue;
            if (end != start && !mst_unpack(plaintext.data()+start, end-start, &schema, rowScratch))
                fast = {};
        }
        if (fast.self && offset < plaintext.size()) return;
        beginFrames();
        if (!mst_eligible(&fast) || !schema.rows) {
            int rc = function<int (*)(Ptr, const Text &)>(base + 0x1d9d8c)(response, plaintext);
            finish((rc & 1) ? 0 : 2);
            return;
        }
        offset = 0;
        initialized = true;
        fast.start(fast.self);
    }
''' + s[j:]
    s = edit(s, '               initialized && !finalized &&', '               !finalized &&')
    s = edit(s, '    void commonBatch() {', '''    void commonBatch() {
        if (!initialized) { scanBatch(); return; }
        beginFrames();''')
    s = edit(s, '            if (start == end) continue;',
             "            if (start == end || (lf != Text::npos && end == start+1 && plaintext[start] == '\\r')) continue;")
    s = edit(s, '            if (!apply(plaintext.data() + start)) { ok = false; break; }',
             '''            if (!mst_unpack(plaintext.data()+start, end-start, &schema, rowScratch)
                || !mst_emit_row(&fast, &schema, rowScratch)) { ok = false; break; }''')
    s = s[:s.index('    bool apply(char *text)')] + s[s.index('    void commonBatch()'):]
    s = edit(s, '    // Never create the singleton or mutate the list.', '''    uint64_t causes[8]{};
    // A getter alone cannot establish emptiness.''')
    s = edit(s, 'auto unknownList = [&] { ++unknown; return false; };',
             'auto unknownList = [&](unsigned i) { ++unknown; ++causes[i]; return false; };')
    s = edit(s, 'readAt(result) != readAt(result + 8) ||\n            !(__atomic',
             'readAt(result) != readAt(result + 8)) return unknownList(0);\n        if (!(__atomic')
    s = edit(s, '__ATOMIC_ACQUIRE) & 1) ||\n            readAt(base + 0x1575400)',
             '__ATOMIC_ACQUIRE) & 1)) return unknownList(1);\n        if (readAt(base + 0x1575400)')
    s = edit(s, 'if (!copyChecked(data, &a, sizeof a) || !a.capacity',
             'if (!copyChecked(data, &a, sizeof a)) return unknownList(3);\n        if (!a.capacity')
    if s.count('return unknownList();') != 5:
        raise ValueError('Unexpected Post layout')
    for n in (2, 4, 5, 6, 7):
        s = s.replace('return unknownList();', f'return unknownList({n});', 1)
    return edit(s, '        auto &p = posts[i];', '''        auto &p = posts[i];
        for (unsigned k = 0; k < 8; ++k) w1_emit("w7_post_reason", i, k, p.causes[k]);''')


def python(name, s):
    if name == 'jp_korean.py':
        s = edit(s, 'def _make_dat_decryptor(token):',
                 'import _ios_wave7 as _w7\n\ndef _make_dat_decryptor(token):')
        s = edit(s, '    if not key_str:\n        return None',
                 '    if not key_str:\n        return _w7.table_decryptor(token, _DAT_IV)')
        s = edit(s, '''        except ImportError:
            return None
        if not hasattr(_exv_cc, 'aes128_cbc'):
            return None''', '''        except ImportError:
            _exv_cc = None
        if not hasattr(_exv_cc, 'aes128_cbc'):
            return _w7.common_crypto(key, _DAT_IV)''')
        s = edit(s, "    patch = json.loads(patch_bytes)", '''    patch_path = patch_path.resolve()
    try:
        _before = _w7.index.file_sig(patch_path)
    except (OSError, ValueError):
        _before = None
    patch = json.loads(patch_bytes)''')
        # Keep the original repair decision and install()'s subsequent
        # pruning/index invalidation. Only the DAT verification is cached.
        pass  # 269 native fast stamp; wave7 stamp cache dropped
        if s.count('    if isinstance(_verified, _w5d.PatchProofs):\n        _cached')==1:
            s = edit(s, '    if isinstance(_verified, _w5d.PatchProofs):\n        _cached',
                     '    if not _w7.forced() and isinstance(_verified, _w5d.PatchProofs):\n        _cached')
        s = edit(s, 'invalidate_stale_mst_indexes(native_files, _verified=_verified)',
                 'invalidate_stale_mst_indexes(native_files, _verified=_verified, force_hash=_w7.forced())')
    elif name == 'jp_compat.py':
        s = edit(s, '    _INSTALLED_SERVERS.add(id(server))', '''    _INSTALLED_SERVERS.add(id(server))
    _w7.install(server)''')
        s = edit(s, 'def install(server):', 'import _ios_wave7 as _w7\n\ndef install(server):')
        s = edit(s, '    ids: set[str] = {\n        str(COMMON_RAID_COIN_ID)', '''    _disk, _sig, _ids = _w7.currency_cache(ps, __file__)
    if _ids is not None:
        _EXCHANGE_CURRENCY_IDS_CACHE = (key, _ids)
        return _ids
    ids: set[str] = {
        str(COMMON_RAID_COIN_ID)''')
        s = edit(s, '    _EXCHANGE_CURRENCY_IDS_CACHE = (key, frozen)', '''    if _disk is not None and _w7.valid_currency_ids(list(frozen)):
        _w7.index.save_json_cache(_disk, _sig, sorted(frozen))
    _EXCHANGE_CURRENCY_IDS_CACHE = (key, frozen)''')
        # Retain W3b's live catalogue and bag-budget checks on every scan.
        s = edit(s, "    @_w1.tables('home_warm')", '''    def _run_then_index():
        _run()
        _w7.after_prewarm()

    @_w1.tables('home_warm')''')
        s = edit(s, "target=_run, name='jp-home-prewarm'", "target=_run_then_index, name='jp-home-prewarm'")
    elif name == 'player_state.py':
        # Keep the key, missing token, duplicate, empty and non-dict
        # semantics exactly as written in 268. Only replace the iterator.
        i = s.index('    with open(path, encoding="utf-8") as fh:', s.index('def _load_ndjson('))
        j = s.index('            if key_token:', i)
        k = s.index('    if fname in (', j)
        s = s[:i] + "    import jp_fast_index\n    for row in jp_fast_index.rows(path):\n" + ''.join(
            line[4:] for line in s[j:k].splitlines(True)) + s[k:]
    elif name == 'jp_seal_room.py':
        # Non-carriers must still have a chance to grant; _mark_grant and
        # _done_grant own the existing session flag, including frozen retries.
        s = edit(s, '            ensure_test_keys(server)',
                 "            if not _state.get('keys_done'):\n                ensure_test_keys(server)")
    elif name == 'jp_login_bonus.py':
        _old_login = '''            out = _home(server, out, reply_id)
            out = _serve_login(server, out, reply_id)
            if reply_id == HOME_REQUEST:'''
        _new_login = '''            if reply_id == LOGIN_REQUEST:
                out = _serve_login(server, out, reply_id)
            elif reply_id == HOME_REQUEST:
                out = _home(server, out, reply_id)'''
        if _old_login in s:
            s = edit(s, _old_login, _new_login)
        elif _new_login not in s:
            raise ValueError('Unexpected jp_login_bonus home/login order')
    elif name == 'jp_fast_index.py':
        s = edit(s, _JP_FAST_INDEX_HOOK_270, _JP_FAST_INDEX_HOOK_IOS)
    compile(s, name, 'exec')
    return s


def prepare(src, engine, **options):
    if not options.get('wave6') or options.get('fast_startup'):
        raise ValueError('Wave 7 requires the pinned Wave 6 base')
    # Wave 1 and Wave 6 also instrument jp_qol.c. Keep their pin check
    # but direct those writes to a disposable copy, never the build input.
    with tempfile.TemporaryDirectory() as tmp:
        qol = Path(tmp) / 'jp_qol.c'
        shutil.copyfile(src / qol.name, qol)

        class NativeSources:
            def __truediv__(self, name):
                return qol if name == qol.name else src / name

        instrument.prepare(NativeSources(), engine, **options)
    fast_index = engine / 'jp_fast_index.py'
    digest = hashlib.sha256(fast_index.read_text(encoding='utf-8').encode('utf-8')).hexdigest()
    if digest != W7_PINS['jp_fast_index.py']:
        raise ValueError('Unexpected 271 jp_fast_index.py hash')
    for name in ('ios_wave7.h', 'ios_wave7.mm', 'ios_wave7_cbc.inc'):
        shutil.copyfile(HERE/name, src/name)
    for path in (HERE/'shared').iterdir():
        if path.suffix in ('.h', '.c'):
            shutil.copyfile(path, src/path.name)
    wave7_py = engine / '_ios_wave7.py'
    if wave7_py.exists():
        raise FileExistsError(wave7_py)
    shutil.copyfile(HERE / '_ios_wave7.py', wave7_py)
    for name in ('jp_korean.py', 'jp_compat.py', 'player_state.py', 'jp_login_bonus.py',
                 'jp_seal_room.py', 'jp_fast_index.py'):
        path = engine/name
        path.write_bytes(python(name, path.read_text(encoding='utf8')).encode())
    for name in ('ios_wave6.cpp', 'core.c', 'jp_ui_override_art.c', 'ios_python_engine.m', 'ios_wave5.mm'):
        path = src/name
        s = path.read_text(encoding='utf8')
        if name == 'ios_wave6.cpp':
            s = native(s)
        if name == 'core.c':
            s = '#include "ios_wave7.h"\n' + edit(s, '  if (g_base && id >= W6_FIRST',
                '''  if (g_base && id >= 0x4300 && id <= 0x4307) return w7_dispatch(id, c->x, c->sp, g_base);
  if (g_base && id >= W6_FIRST''')
        if name == 'jp_ui_override_art.c':
            s = '#include "ios_wave7.h"\n' + edit(s, '''int exvkr_h_uiovr_pool_mgr(exvkr_ctx *c) {
  exvkr_call_orig''', '''int exvkr_h_uiovr_pool_mgr(exvkr_ctx *c) {
  void *pm = mst_pool_manager();
  if (pm) { c->x[0] = (uintptr_t)pm; return 1; }
  exvkr_call_orig''')
        if name == 'ios_wave5.mm':
            # Wave 7 owns all background work. Do not launch a second GCD queue.
            s = edit(s, 'std::atomic<int> prefetch_gate{0};', 'static constexpr int prefetch_gate = 2;')
            s = edit(s, '    int expected = 0;\n    prefetch_gate.compare_exchange_strong(expected, 1);', '')
            s = edit(s, '    prefetch_gate.store(2);', '')
            s = s.replace('prefetch_gate.load()', 'prefetch_gate')
            s = edit(s, 'void w5_frame(void) {', 'void w5_frame(void) {\n    return;')
            s = edit(s, 'void w5_title(uintptr_t base) {', 'void w5_title(uintptr_t base) {\n    return;')
        if name == 'ios_python_engine.m':
            if '#define PY_SSIZE_T_CLEAN' not in s[:s.index('#include <Python.h>')]:
                s = '#define PY_SSIZE_T_CLEAN\n' + s
            s = edit(s, 'static PyMethodDef g_exv_cc_methods[] = {',
                     '''#include "ios_wave7_cbc.inc"
static PyMethodDef g_exv_cc_methods[] = {
    {"_wave7_table_cbc", py_w7_table_cbc, METH_VARARGS, NULL},''')
        path.write_bytes(s.encode())
