
import bisect
import collections
import hashlib
import io
import os
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

root, gen = Path(sys.argv[1]), Path(sys.argv[2])
gen.mkdir(parents=True, exist_ok=True)
HDR, BIN, STAMP = gen / 'exvkr_cow_carve.h', gen / 'cow_carve.bin', gen / 'cow_carve.stamp'
EN_SHA = 'a127654037f2f28a70cce7c64ff0a9d291770ea904cdf5bcba59a7af9a6937e4'
JP_SHA = '54ef0fe9a5c160254654a741bd8a3791e83bac80f7ece8c806af589e8fa1184e'
PART_CLASSES = ['TfaManageDifficultyScene', 'TfaBossLevelSelectionPopup',
                'GambitButtonObj', 'NumWheelScrollList', 'ScrlObjectList', 'ScrlObject',
                'EventGambitInfo', 'EventGambitInfoList', 'GambitMst', 'TfaEventInfo']
SCENE_SIZES = {'manage_difficulty': 0x6a0, 'boss_level_popup': 0x650}
PG = 0x1000
OVERRIDES = {
    '_ZN8CriUtils12groupBindCpkEPKcb': 'group_bind_cpk',
    'sub_1f38ef8': 0x15a246c,
    'sub_1f398a0': 0x15a27b4,
    '_ZN24TfaManageDifficultyScene10initializeEv': 'md_initialize',
    '_ZN24TfaManageDifficultyScene12showTutorialEb': 'md_show_tutorial',
    '_ZN24TfaManageDifficultyScene27updateReadyForMissionParamsEv': 'md_update_rfm_params',
    '_ZN19EventGambitInfoList26compileEventGambitInfoListEib': 'gambit_compile',
    '_ZN19EventGambitInfoList19getMaxPointsAllowedEv': 'gambit_max_points',
    '_ZN24TfaManageDifficultyScene15changeNextSceneEv': 'md_change_next_scene',
    '_ZN23TfaReadyForMissionSceneC1Ev': 'todo_scene_ctor',
    '_ZN23TfaReadyForMissionSceneC2Ev': 'todo_scene_ctor',
    '_ZN19LocalizationManager18setCurrentLanguageEi': 'noop',
    '_ZN15LayoutCacheList9getObjectERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEb':
        'lc_get_object_b',
    '_ZN11TextManager10getMstTextERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE':
        'mst_text_empty',
    '_ZN7TfaUtil22convertBossLevelToTierEii': 'cow_level_to_tier',
    '_ZN9GameScene7getTextERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': 'game_get_text',
    '_ZN26TfaBossLevelSelectionPopup16onConfirmPressedEv': 'md_confirm_pressed',
    '_ZN11LayoutUtils21createStringLabelListEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffffPKcRKN7cocos2d7Color3BEiiibibi':
        'gambit_create_desc_label',
}
# Carved functions whose bodies stay in take_f (for exvkr_cow_fn) while all
# PLT/GOT/branch callers redirect to our C wrapper in COW_OVERRIDES.
WRAPS = {
    '_ZN15GambitButtonObj9setLayoutEiiii': 'gambit_set_layout',
    '_ZN15GambitButtonObj9refreshUIEv': 'gambit_refresh_ui',
}
EN_METHOD_OK = {'GameScene': 'carve.remap_sites 필드·vtable 보정 대상',
                'LayoutUtils': '정적 함수(객체 없음), 일판 호출은 감사 대상', 'CommonUtils': '정적 순수 함수',
                'sgTagString': '정적 함수, 일판 호출은 감사 대상',
                'ScrlObjectList': 'NumWheelScrollList 전용 기반 클래스(영문판째 카빙, 일판 함수에 넘기지 않음)',
                'ScrlObject': 'NumWheelScrollObj/ScrlObjectList 전용 항목 클래스(영문판째 카빙)'}
AUDIT_ALLOW = {
    '_ZN11UICacheList6sharedEv': '화면 소멸자의 UI 캐시 정리 호출. 반환값은 removeAllObjects 인자로만 씀(필드 읽기 없음)',
    '_ZN11UICacheList16removeAllObjectsEv': '위와 같음. 일판 함수가 자기 레이아웃으로 처리',
    '_ZN10MapManager6sharedEv': 'sgTagString 태그 치환의 맵 변수 조회. 반환값은 getEventVariable 인자로만 씀',
    '_ZN10MapManager16getEventVariableEi': '정수 반환 함수 호출(필드 읽기 없음)',
    '_ZN12GraphicUtils16drawSystemWindowEiffff': '창 테두리 그리기 UI 함수(좌표만 넘김)',
}
JP_ANCHOR = 8
BSS_INIT = {0x3ab3cdc: b'\xff\xff\xff', 0x3ab48cc: b'\xff\xff\xff', 0x3ab3b8c: b'\xff\xff\xff'}


def roots_dirs():
    yield root
    try:
        common = subprocess.run(['git', '-C', str(root), 'rev-parse', '--git-common-dir'], capture_output=True,
                                text=True, check=True).stdout.strip()
        main = Path(common if os.path.isabs(common) else root / common).resolve().parent
        if main != root.resolve():
            yield main
    except (OSError, subprocess.CalledProcessError):
        pass


EN_CANDIDATES = ('build/out/gl_offline/dec/lib/arm64-v8a/libgame.so', 'build/out/audit/gl/libgame.so')
JP_CANDIDATES = ('build/out/jp_offline/orig/split_config.arm64_v8a.apk', 'build/out/login_msg/libgame.so')
HOME_CANDIDATES = {'EXVKR_EN_LIBGAME': ('Documents/Projects/ffbe_offline_modfix/artifacts/libgame.so',)}


def fail(why):
    for p in (HDR, BIN, STAMP):
        if p.exists():
            p.unlink()
    print('cow_carve: error -', why, file=sys.stderr)
    sys.exit(1)


def read_input(p):
    if not p.is_file():
        return None
    if p.suffix == '.apk':
        with zipfile.ZipFile(p) as z:
            return z.read('lib/arm64-v8a/libgame.so')
    return p.read_bytes()


def input_paths(env, rels):
    explicit = os.environ.get(env)
    if explicit:
        yield Path(explicit), True
    for rel in HOME_CANDIDATES.get(env, ()):
        yield Path.home() / rel, False
    for d in roots_dirs():
        for rel in rels:
            yield d / rel, False


def load_input(env, rels, sha, label):
    paths = list(input_paths(env, rels))
    tried = []
    for p, explicit in paths:
        data = read_input(p)
        if data is None:
            if explicit:
                tried.append(f'{p} missing')
            continue
        got = hashlib.sha256(data).hexdigest()
        if got == sha:
            return p, data, got
        tried.append(f'{p} sha256 {got[:12]}')
    fail(f'{label} libgame.so not found (need sha256 {sha[:12]}): ' +
         ('; '.join(tried) if tried else f'{len(paths)} candidate paths missing'))


en_path, en_bytes, en_sha = load_input('EXVKR_EN_LIBGAME', EN_CANDIDATES, EN_SHA, 'English 9.0.0')
jp_src, jp_bytes, jp_sha = load_input('EXVKR_JP_LIBGAME', JP_CANDIDATES, JP_SHA, 'JP 11.0.0')

carve_py = root / 'tools/cow_ref/carve.py'


def class_prefixes():
    return tuple('_ZN%d%s' % (len(c), c) for c in PART_CLASSES) + tuple('_ZNK%d%s' % (len(c), c) for c in PART_CLASSES)
stamp = hashlib.sha256(carve_py.read_bytes() + Path(__file__).read_bytes() + en_sha.encode() + jp_sha.encode() +
                       repr(PART_CLASSES).encode() + repr(OVERRIDES).encode() + repr(WRAPS).encode()).hexdigest()
if STAMP.is_file() and STAMP.read_text() == stamp and HDR.is_file() and BIN.is_file():
    print('cow_carve: up to date')
    sys.exit(0)

sys.path.insert(0, str(carve_py.parent))
import carve

jp_tmp = gen / '_jp_libgame.so'
jp_tmp.write_bytes(jp_bytes)
en, jp = carve.Elf(str(en_path)), carve.Elf(str(jp_tmp))
ROOTS = sorted(n for n in en.funcs if n.startswith(class_prefixes())) +     sorted(n for n in en.objs if any(n == '_ZTV%d%s' % (len(k), k) for k in PART_CLASSES))
EXPORTS = [n for n in ROOTS if n in en.funcs]
c = carve.Carver(en, jp, ROOTS, OVERRIDES)
for _wnm, _wcb in WRAPS.items():
    assert _wnm in c.take_f, f'wrapped function not carved: {_wnm}'
    OVERRIDES[_wnm] = _wcb
    c.decision[_wnm] = 'override'
audit_fail = []
jp_classes = {carve.class_of(n) for n in jp.funcs} - {None}
for fn in sorted(c.take_f):
    hits = {k: v for k, v in carve.jp_data_calls(en, jp, fn).items() if k not in AUDIT_ALLOW and k not in c.take_f}
    cl = carve.class_of(fn)
    if cl in jp_classes and cl not in EN_METHOD_OK:
        hits['en-method-of-jp-class:' + cl] = 1
    if hits:
        audit_fail.append((fn, hits))
if audit_fail:
    for fn, hits in audit_fail:
        print('cow_carve: AUDIT', fn[:90], dict(hits))
    raise SystemExit('cow_carve: %d carved functions touch JP game data; allow (with reason) or override' % len(audit_fail))
fmap, _ = carve.gs_field_map(en, jp)
vmap, ev, jv = carve.gs_vt_map(en, jp)

R_ABS64, R_GLOB_DAT, R_JUMP_SLOT, R_RELATIVE = 257, 1025, 1026, 1027


def decision(nm):
    if nm in c.decision:
        return c.decision[nm]
    if nm in jp.names:
        return 'jp'
    if nm in jp.imports or (nm in en.imports and nm not in en.names):
        return 'import'
    return 'self' if nm in en.names or nm.startswith('sub_') else 'null'


pages = set()


def cover(a, sz):
    for p in range(a & ~(PG - 1), a + max(sz, 1), PG):
        pages.add(p)


for a, sz in c.take_f.values():
    cover(a, sz)
for a, sz in c.take_o.values():
    cover(a, sz)
for _, a in c.anon_ranges:
    cover(a, 0x2000)
for a in c.got_used:
    cover(a, 8)
for a in c.plt_used:
    cover(a, 16)
for a in BSS_INIT:
    cover(a, 4)


def seg_of(va):
    for v, fs, o, ms, fl in en.segs:
        if v <= va < v + ms:
            return v, fs, o, ms, fl
    return None


pages = {p for p in pages if seg_of(p)}
lo = min(pages)
hi = max(pages) + PG
TRAMP = (hi + 0xffff) & ~0xffff
img = {}
prot = {}
for p in sorted(pages):
    v, fs, o, ms, fl = seg_of(p)
    buf = bytearray(PG)
    a0, a1 = p, min(p + PG, v + fs)
    if a1 > a0:
        buf[0:a1 - a0] = en.data[o + (a0 - v):o + (a1 - v)]
    img[p] = buf
    prot[p] = 'rx' if fl & 1 else ('rw' if fl & 2 else 'r')


def put(va, data):
    for i, b in enumerate(data):
        img[(va + i) & ~(PG - 1)][(va + i) & (PG - 1)] = b


def get32(va):
    return struct.unpack_from('<I', img[va & ~(PG - 1)], va & (PG - 1))[0]


def put32(va, w):
    put(va, struct.pack('<I', w))


names, name_idx = [], {}


def name_ref(nm, kind, fallback):
    if nm not in name_idx:
        name_idx[nm] = len(names)
        names.append((nm, kind, fallback))
    return name_idx[nm]


extra_code = []
tramp_end = [TRAMP]
STUB_FN = TRAMP
extra_code.append((STUB_FN, struct.pack('<4I', 0xd2800000, 0x9e6703e0, 0xd65f03c0, 0xd503201f)))
tramp_end[0] += 16
ZERO_OBJ = TRAMP + 0x10000
ZERO_OBJ_SIZE = 0x10000


def target_of(nm, off=0):
    d = decision(nm)
    if d == 'stub':
        return ('self', STUB_FN if nm in en.funcs else ZERO_OBJ)
    if d == 'self':
        a = en.funcs.get(nm) or en.objs.get(nm)
        return ('self', a[0] + off)
    if d in ('jp', 'import'):
        return ('name', name_ref(nm, d, 0), off)
    if d == 'override':
        v = OVERRIDES[nm]
        if isinstance(v, int):
            return ('name', name_ref('jp:%x' % v, 'jpva', 0), off)
        return ('name', name_ref(v, d, 0), off)
    if d == 'import_or_self':
        a = en.funcs.get(nm) or en.objs.get(nm)
        return ('name', name_ref(nm, d, a[0] if a else 0), off)
    return None


live = sorted([(a, a + sz) for a, sz in c.take_o.values()] + [(a, a + 8) for a in c.got_used] +
              [(a, a + 0x2000) for _, a in c.anon_ranges])
live_lo = [x[0] for x in live]
live_hi = []
for _, b in live:
    live_hi.append(max(b, live_hi[-1]) if live_hi else b)


def is_live(va):
    i = bisect.bisect_right(live_lo, va) - 1
    return i >= 0 and va < live_hi[i]


fix = {}
counts = collections.Counter()
for va, (typ, nm, add) in en.rel.items():
    if (va & ~(PG - 1)) not in img or ((va + 7) & ~(PG - 1)) not in img:
        continue
    put(va, b'\0' * 8)
    if not is_live(va):
        counts['dead'] += 1
        continue
    if typ == R_RELATIVE or (typ == R_ABS64 and not nm):
        f = en.obj_at(add) or ((lambda g: g if g and g[0] == add else None)(en.func_at(add)))
        redirect_ok = f and decision(f[2]) in ('jp', 'import', 'import_or_self', 'stub', 'override')
        fix[va] = target_of(f[2], add - f[0]) if redirect_ok else ('self', add)
    elif typ in (R_ABS64, R_GLOB_DAT, R_JUMP_SLOT) and nm:
        fix[va] = target_of(nm, add)
        if fix[va] is None:
            counts['null:' + decision(nm)] += 1
    else:
        counts['type%d' % typ] += 1
        continue
    counts[fix[va][0] if fix[va] else 'null'] += 1

tramps = {}
redirect = collections.Counter()
warn = collections.Counter()
plt0, pltsz = c.plt
for at, kind, t in c.direct:
    if kind == 'branch':
        if plt0 <= t < plt0 + pltsz:
            continue
        f = en.func_at(t)
        nm = f[2] if f else 'sub_%x' % t
        d = decision(nm)
        if d in ('self', 'import_or_self'):
            continue
        if f and t != f[0]:
            warn['branch-mid:' + nm] += 1
            continue
        if nm not in tramps:
            tv = tramp_end[0]
            tramp_end[0] += 16
            tramps[nm] = tv
            extra_code.append((tv, struct.pack('<2I', 0x58000050, 0xd61f0200)))
            fix[tv + 8] = target_of(nm)
        w = get32(at)
        disp = (tramps[nm] - at) >> 2
        assert -(1 << 25) <= disp < (1 << 25)
        put32(at, (w & 0xfc000000) | (disp & 0x3ffffff))
        redirect[d] += 1
    else:
        s = en.sec(t)
        if s in ('.got', '.plt'):
            continue
        f = en.func_at(t) or en.obj_at(t)
        if f and decision(f[2]) in ('jp', 'import', 'stub', 'override'):
            warn['pcrel-%s:%s' % (decision(f[2]), f[2])] += 1

assert tramp_end[0] <= ZERO_OBJ

scene_cls = set()
for k in c.take_f:
    cl = carve.class_of(k)
    if cl and ('_ZTI%d%s' % (len(cl), cl)) in en.objs and carve.derives(en, '_ZTI%d%s' % (len(cl), cl)):
        scene_cls.add(cl)


def patch_imm(at, old, new, mn):
    w = get32(at)
    if (w & 0x3B000000) == 0x39000000:
        size, v, opc = w >> 30, (w >> 26) & 1, (w >> 22) & 3
        sc = 4 if (v and opc & 2) else size
        assert ((w >> 10) & 0xfff) << sc == old, (hex(at), mn)
        assert new % (1 << sc) == 0 and (new >> sc) < 0x1000, (hex(at), hex(new))
        return (w & ~(0xfff << 10)) | ((new >> sc) << 10)
    if (w & 0x3B200C00) == 0x38000000:
        assert ((w >> 12) & 0x1ff) == old & 0x1ff and -256 <= new < 256, (hex(at), hex(new))
        return (w & ~(0x1ff << 12)) | ((new & 0x1ff) << 12)
    if (w & 0x3B800000) == 0x29000000:
        opc, v = w >> 30, (w >> 26) & 1
        sc = (2 + opc) if v else (3 if opc == 2 else 2)
        imm7 = (w >> 15) & 0x7f
        assert (imm7 - (0x80 if imm7 & 0x40 else 0)) << sc == old, (hex(at), mn)
        assert new % (1 << sc) == 0 and -64 <= (new >> sc) < 64, (hex(at), hex(new))
        return (w & ~(0x7f << 15)) | (((new >> sc) & 0x7f) << 15)
    if (w & 0x7F800000) == 0x11000000 and not (w >> 22) & 1:
        assert (w >> 10) & 0xfff == old, (hex(at), mn)
        assert new < 0x1000
        return (w & ~(0xfff << 10)) | (new << 10)
    raise AssertionError(f'cannot patch {hex(at)} {mn} {hex(w)}')


nsite, unknown = 0, []
for k in c.take_f:
    cl = carve.class_of(k)
    if cl in scene_cls or cl == 'GameScene':
        s, u = carve.remap_sites(en, k, fmap, vmap, carve.EN_GS_SIZE)
        unknown += u
        for at, kind, old, new, mn in s:
            put32(at, patch_imm(at, old, new, mn))
            nsite += 1
assert not unknown, unknown[:10]

inv = {j: e for e, j in vmap.items() if j is not None}
nvt = 0
for nm, (a, sz) in c.take_o.items():
    if not nm.startswith('_ZTV'):
        continue
    cl = nm[4:].lstrip('0123456789')
    if not carve.derives(en, '_ZTI' + nm[4:]) or cl == 'GameScene':
        continue
    ap = a + 0x10
    assert sz >= 0x10 + carve.VT_HI
    old = {o: (fix.get(ap + o), bytes(img[(ap + o) & ~(PG - 1)][(ap + o) & (PG - 1):][:8])) for o in
           range(carve.VT_LO, carve.VT_HI, 8)}
    for o in range(carve.VT_LO, carve.VT_HI, 8):
        if o in inv:
            f, raw = old[inv[o]]
        else:
            f, raw = target_of(jv[o // 8]), b'\0' * 8
        put(ap + o, raw)
        if f:
            fix[ap + o] = f
        else:
            fix.pop(ap + o, None)
    nvt += 1

STR_RENAMES = {'button_item1.png': 'tfa_item1.png', 'button_item2.png': 'tfa_item2.png',
               'button_item_off.png': 'tfa_item_off.png',
               'middlebutton_label_check.png': 'tfa_mb_label_check.png',
               'middlebutton_label_cancellation.png': 'tfa_mb_label_cancel.png'}
EXTRA_FONT_ID = 0x52
FONT_ID_MAP = {0x2f: 0x30, 0x28: 0x2b, 0x50: EXTRA_FONT_ID}
FONT_LABEL_PLT = 0x1368170
nstr = nfont = 0
for p in sorted(img):
    for old, new in STR_RENAMES.items():
        o, n = old.encode(), new.encode()
        assert len(n) <= len(o)
        i = img[p].find(o)
        while i >= 0:
            img[p][i:i + len(o)] = n + b'\0' * (len(o) - len(n))
            nstr += 1
            i = img[p].find(o, i + len(o))


def page32(va):
    return int.from_bytes(img[va & ~(PG - 1)][va & (PG - 1):(va & (PG - 1)) + 4], 'little')


for p in sorted(img):
    for i in range(0, PG - 16, 4):
        w = int.from_bytes(img[p][i:i + 4], 'little')
        if (w & 0xffe0001f) != 0x52800001:
            continue
        imm = (w >> 5) & 0xffff
        if imm not in FONT_ID_MAP:
            continue
        for j in range(1, 5):
            v = p + i + 4 * j
            if (v & ~(PG - 1)) not in img:
                continue
            nw = page32(v)
            if (nw & 0xfc000000) != 0x94000000:
                continue
            disp = nw & 0x3ffffff
            if disp & 0x2000000:
                disp -= 0x4000000
            if v + disp * 4 == FONT_LABEL_PLT:
                put32(p + i, (w & ~(0xffff << 5)) | (FONT_ID_MAP[imm] << 5))
                nfont += 1
                break
assert nstr, 'EN atlas literals are not in the carved pages'
assert nfont, 'bitmap font ids are not in the carved pages'

for va, val in BSS_INIT.items():
    assert (va & ~(PG - 1)) in img, hex(va)
    put(va, val)

for va, code in extra_code:
    cover_p = va & ~(PG - 1)
    if cover_p not in img:
        img[cover_p] = bytearray(PG)
        prot[cover_p] = 'rx'
    put(va, code)
for p in range(ZERO_OBJ, ZERO_OBJ + ZERO_OBJ_SIZE, PG):
    img[p] = bytearray(PG)
    prot[p] = 'rw'
for va in [v for v, t in fix.items() if t is None]:
    del fix[va]

span_hi = (max(img) + PG + 0xffff) & ~0xffff
lo64 = lo & ~0xffff
chunks, blob = [], io.BytesIO()
run = None
for p in sorted(img):
    zero = not any(img[p])
    if run and run[0] + run[1] == p and run[2] == prot[p] and run[3] == zero:
        run[1] += PG
        run[4].append(p)
    else:
        if run:
            chunks.append(run)
        run = [p, PG, prot[p], zero, [p]]
chunks.append(run)
rows = []
for va, ln, pr, zero, ps in chunks:
    off = -1
    if not zero:
        off = blob.tell()
        for p in ps:
            blob.write(img[p])
    rows.append(f'  {{0x{va - lo64:x}u, 0x{ln:x}u, {off}, {dict(r=1, rw=3, rx=5)[pr]}}},')
BIN.write_bytes(blob.getvalue())

frows = []
for va in sorted(fix):
    t = fix[va]
    if t[0] == 'self':
        frows.append(f'  {{0x{va - lo64:x}u, -1, 0x{t[1] - lo64:x}ll}},')
    else:
        frows.append(f'  {{0x{va - lo64:x}u, {t[1]}, {t[2]}ll}},')
KIND = {'jp': 0, 'import': 1, 'import_or_self': 2, 'override': 3, 'jpva': 4}
for nm, v in OVERRIDES.items():
    if isinstance(v, int):
        assert jp.off(v) is not None, nm
nrows = [f'  {{"{nm}", {KIND[k]}, 0x{(fb - lo64) if fb else 0:x}ll}},' for nm, k, fb in names]


def rel(nm):
    return (en.funcs.get(nm) or en.objs.get(nm))[0] - lo64


binpath = str(BIN.resolve()).replace('\\', '/')
h = ['// generated by datagen/cow_carve.py -- do not edit (contains offsets into English 9.0.0 libgame.so)',
     '#pragma once', '#include <stdint.h>', '#define EXVKR_COW_CARVE 1',
     f'#define EXVKR_COW_BLOB_PATH "{binpath}"', f'#define EXVKR_COW_BLOB_SIZE {blob.tell()}u',
     f'#define EXVKR_COW_SPAN 0x{span_hi - lo64:x}u',
     'typedef struct { uint32_t va; uint32_t len; int32_t blob; uint32_t prot; } exvkr_cow_chunk;',
     'typedef struct { uint32_t va; int32_t name; int64_t add; } exvkr_cow_fix;',
     'typedef struct { const char *name; int32_t kind; int64_t fallback; } exvkr_cow_name;  // kind 0 jp, 1 import, 2 import_or_self, 3 libexvkr override, 4 JP VA "jp:<hex>"',
     f'#define EXVKR_COW_JP_ANCHOR {JP_ANCHOR}',
     'typedef struct { uint32_t va; uint8_t w[%d]; } exvkr_cow_jp_anchor;' % JP_ANCHOR,
     'static const exvkr_cow_jp_anchor EXVKR_COW_JP_ANCHORS[] = {',
     *[f'  {{0x{v:x}u, {{{", ".join("0x%02x" % b for b in jp.data[jp.off(v):jp.off(v) + JP_ANCHOR])}}}}},'
       for v in OVERRIDES.values() if isinstance(v, int)],
     '};',
     f'#define EXVKR_COW_NJP_ANCHORS {sum(isinstance(v, int) for v in OVERRIDES.values())}',
     'static const exvkr_cow_chunk EXVKR_COW_CHUNKS[] = {', *rows, '};',
     f'#define EXVKR_COW_NCHUNKS {len(rows)}',
     'static const exvkr_cow_fix EXVKR_COW_FIXES[] = {', *frows, '};',
     f'#define EXVKR_COW_NFIXES {len(frows)}',
     'static const exvkr_cow_name EXVKR_COW_NAMES[] = {', *nrows, '};',
     f'#define EXVKR_COW_NNAMES {len(nrows)}']
h.append('typedef struct { const char *name; uint32_t off; } exvkr_cow_export;')
h.append('static const exvkr_cow_export EXVKR_COW_EXPORTS[] = {')
h += [f'  {{"{nm}", 0x{rel(nm):x}u}},' for nm in sorted(EXPORTS)]
h.append('};')
h.append(f'#define EXVKR_COW_NEXPORTS {len(EXPORTS)}')
for nm in ('_ZZN12TfaEventInfo6sharedEvE9singleton', '_ZZN19EventGambitInfoList6sharedEvE9singleton'):
    if nm in en.objs:
        h.append(f'#define EXVKR_COW_OBJ_{nm.split("6shared")[0].lstrip("_Z").lstrip("ZN0123456789").upper()} 0x{rel(nm):x}u  // {nm}')
if '_ZGVZN12TfaEventInfo6sharedEvE9singleton' in en.objs:
    h.append(f'#define EXVKR_COW_GUARD_TFAEVENTINFO 0x{rel("_ZGVZN12TfaEventInfo6sharedEvE9singleton"):x}u')
for k, v in SCENE_SIZES.items():
    h.append(f'#define EXVKR_COW_SIZE_{k.upper()} 0x{v:x}u')

font_base = jp.objs.get('_ZN15BitmapLabelUtil18FONT_RESOURCE_PATHE')
font_got = sorted(a for a, (t, s, add) in jp.rel.items() if s == '_ZN15BitmapLabelUtil18FONT_RESOURCE_PATHE')
if font_base and font_got:
    nfont_jp = font_base[1] // 8
    assert nfont_jp == EXTRA_FONT_ID, (nfont_jp, EXTRA_FONT_ID)
    h.append(f'#define EXVKR_COW_JP_FONT_TABLE 0x{font_base[0]:x}u  // const char* FONT_RESOURCE_PATH[{nfont_jp}]')
    h.append(f'#define EXVKR_COW_JP_FONT_COUNT {nfont_jp}u')
    h.append(f'#define EXVKR_COW_JP_FONT_GOT 0x{font_got[0]:x}u  // 이 표를 가리키는 .got 슬롯(R_GLOB_DAT)')
HDR.write_text('\n'.join(h) + '\n', encoding='utf-8')
STAMP.write_text(stamp)
import json
json.dump({'funcs': {k: [hex(a), sz] for k, (a, sz) in sorted(c.take_f.items())}, 'objs': sorted(c.take_o),
           'why': c.why, 'names': [n[0] for n in names], 'warn': dict(warn), 'relocs': dict(counts)},
          open(gen / 'cow_carve_report.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(f'cow_carve: funcs {len(c.take_f)} objs {len(c.take_o)} pages {len(img)} blob {blob.tell()}B '
      f'chunks {len(rows)} fixups {len(frows)} names {len(names)} field-sites {nsite} vtables {nvt} '
      f'str-renames {nstr} font-ids {nfont} '
      f'tramps {len(tramps)} {dict(redirect)} relocs {dict(counts)}')
for k, n in warn.most_common(30):
    print('  warn', n, k)
