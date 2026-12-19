
import argparse
import bisect
import collections
import json
import re
import struct
import sys

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from elftools.elf.elffile import ELFFile

COW = re.compile(r'Tfa|Gambit|Morale|NGauge')
STUB = re.compile(r'Reports|LapisAnalytics|Bundle|Download|Dlc|Gacha|Marquee|StoreLog|ItemInfoPopupLayer|'
                  r'sgBaseMissionEndRequest')
CXXRT = re.compile(r'_ZNSt6__ndk1|_ZNKSt6__ndk1|_ZT[VIS]N10__cxxabiv1|_ZT[VIS]St|_ZT[VIS]NSt6__ndk1|__cxa_|__gxx_|'
                   r'_ZSt|_Znwm|_Znam|_ZdlPv|_ZdaPv|_ZNSt|_ZNKSt|_Unwind')
GS_FIELD_LO = 0x3d8      
EN_GS_SIZE = 0x5d8       
JP_GS_SIZE = 0x548       
EN_ONLY_MOVE = (0x3d8, 0x428, 0x548 - 0x3d8)
EN_ONLY_KEEP = (0x598, 0x5d8)
VT_LO, VT_HI = 0x7a8, 0x820   


class Elf:
    def __init__(self, path):
        self.data = open(path, 'rb').read()
        self.e = e = ELFFile(open(path, 'rb'))
        ds = e.get_section_by_name('.dynsym')
        self.funcs, self.objs, self.imports = {}, {}, set()
        for s in ds.iter_symbols():
            if not s.name:
                continue
            if not s['st_value']:
                self.imports.add(s.name)
            elif s['st_info']['type'] == 'STT_FUNC':
                self.funcs[s.name] = (s['st_value'], s['st_size'])
            elif s['st_info']['type'] in ('STT_OBJECT', 'STT_TLS'):
                self.objs[s.name] = (s['st_value'], s['st_size'])
        self.names = set(self.funcs) | set(self.objs)
        self.segs = [(s['p_vaddr'], s['p_filesz'], s['p_offset'], s['p_memsz'], s['p_flags'])
                     for s in e.iter_segments() if s['p_type'] == 'PT_LOAD']
        self.secs = {s.name: (s['sh_addr'], s['sh_size']) for s in e.iter_sections() if s['sh_addr']}
        self.rel = {}      
        for rs in ('.rela.dyn', '.rela.plt'):
            for r in e.get_section_by_name(rs).iter_relocations():
                nm = ds.get_symbol(r['r_info_sym']).name if r['r_info_sym'] else None
                self.rel[r['r_offset']] = (r['r_info_type'], nm, r['r_addend'])
        self.fl = sorted((a, sz, n) for n, (a, sz) in self.funcs.items())
        self.fa = [x[0] for x in self.fl]
        self.ol = sorted((a, sz, n) for n, (a, sz) in self.objs.items())
        self.oa = [x[0] for x in self.ol]
        self.byaddr = {}
        for a, _, n in self.fl:
            self.byaddr.setdefault(a, n)

    def off(self, va):
        for v, fs, o, _, _ in self.segs:
            if v <= va < v + fs:
                return va - v + o
        return None

    def sec(self, a):
        for n, (s, z) in self.secs.items():
            if s <= a < s + z:
                return n
        return '?'

    @staticmethod
    def _cover(lst, keys, a):
        i = bisect.bisect_right(keys, a) - 1
        if i >= 0 and lst[i][0] <= a < lst[i][0] + max(lst[i][1], 1):
            return lst[i]
        return None

    def func_at(self, a):
        return self._cover(self.fl, self.fa, a)

    def obj_at(self, a):
        return self._cover(self.ol, self.oa, a)

    def u64(self, va):
        return struct.unpack_from('<Q', self.data, self.off(va))[0]


MD = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
MD.detail = False


def disasm(elf, name):
    a, sz = elf.funcs[name]
    o = elf.off(a)
    return list(MD.disasm(elf.data[o:o + sz], a))


def local_extent(elf, a, limit):
    o = elf.off(a)
    reach = a
    for ins in MD.disasm(elf.data[o:o + (limit - a)], a):
        m, ops = ins.mnemonic, ins.op_str
        t = None
        if (m == 'b' or m.startswith('b.') or m in ('cbz', 'cbnz', 'tbz', 'tbnz')) and '#0x' in ops:
            t = int(ops.rsplit('#', 1)[1], 16)
            if a <= t < limit:
                reach = max(reach, t)
        if m in ('ret', 'br') or (m == 'b' and (t is None or not (a <= t < limit) or t <= ins.address)):
            if ins.address >= reach:
                return ins.address + 4 - a
    return limit - a


class Carver:
    def __init__(self, en, jp, roots, override=()):
        self.en, self.jp = en, jp
        self.override = set(override)   
        self.take_f, self.take_o = {}, {}
        self.bind = collections.Counter()
        self.stubs, self.unk_text, self.anon = set(), collections.Counter(), collections.Counter()
        self.anon_ranges = set()   
        self.got_used = set()      
        self.plt_used = set()
        self.why = {}
        self.decision = {}
        self.unresolved = set()
        self.direct = []           
        self.work = []
        p0, pz = en.secs['.plt']
        self.plt = (p0, pz)
        for r in roots:
            self.want_name(r, 'root', force=True)
        i = 0
        while i < len(self.work):
            self.scan_func(self.work[i])
            i += 1

    def want_name(self, nm, src, force=False):
        en, jp = self.en, self.jp
        if not nm:
            return
        if nm in self.override:
            self.decision[nm] = 'override'
            return
        if not force and nm in jp.names:
            self.bind['jp'] += 1
            self.decision[nm] = 'jp'
            return
        if not force and (nm in jp.imports or (nm in en.imports and nm not in en.names)):
            self.bind['import'] += 1
            self.decision[nm] = 'import'
            return
        if not force and STUB.search(nm):
            self.bind['stub'] += 1
            self.stubs.add(nm)
            self.decision[nm] = 'stub'
            return
        self.decision.setdefault(nm, 'import_or_self' if CXXRT.match(nm) else 'self')
        if nm in en.funcs:
            if nm not in self.take_f:
                self.take_f[nm] = en.funcs[nm]
                self.work.append(nm)
                self.why[nm] = src
            return
        if nm in en.objs:
            if nm not in self.take_o:
                self.take_o[nm] = en.objs[nm]
                self.why[nm] = src
                self.scan_obj(nm)
            return
        self.decision.pop(nm, None)
        self.bind['unresolved'] += 1
        self.unresolved.add(nm)

    def pltname(self, t):
        en = self.en
        o = en.off(t)
        ins = list(MD.disasm(en.data[o:o + 8], t))
        page = int(ins[0].op_str.split('#')[1], 16)
        m = re.search(r'#(0x[0-9a-f]+)\]', ins[1].op_str)
        slot = page + (int(m.group(1), 16) if m else 0)
        self.got_used.add(slot)
        self.plt_used.add(t)
        r = en.rel.get(slot)
        return r[1] if r else None

    def want_addr(self, a, src):
        en = self.en
        s = en.sec(a)
        if s == '.plt':
            self.want_name(self.pltname(a), src)
            return
        if s == '.text':
            c = en.func_at(a)
            if c:
                self.want_name(c[2], src)
            else:
                self.unk_text[a] += 1
                i = bisect.bisect_right(en.fa, a)
                end = en.fa[i] if i < len(en.fa) else a + 0x1000
                nm = 'sub_%x' % a
                en.funcs.setdefault(nm, (a, local_extent(en, a, min(end, a + 0x10000))))
                self.want_name(nm, src)
            return
        if s == '.got':
            self.got_used.add(a)
            r = en.rel.get(a)
            if r and r[1]:
                self.want_name(r[1], src)
            elif r:
                self.want_addr(r[2], src)
            return
        c = en.obj_at(a)
        if c:
            self.want_name(c[2], src)
            return
        self.anon[s] += 1
        self.anon_ranges.add((s, a))

    def scan_obj(self, nm):
        en = self.en
        a, sz = en.objs[nm]
        for p in range(a, a + sz, 8):
            r = en.rel.get(p)
            if not r:
                continue
            if r[1]:
                self.want_name(r[1], nm)
            else:
                self.want_addr(r[2], nm)

    def scan_func(self, n):
        a, sz = self.en.funcs[n]
        page = {}
        for ins in disasm(self.en, n):
            m, ops = ins.mnemonic, ins.op_str
            if m in ('bl', 'b') and ops.startswith('#'):
                t = int(ops[1:], 16)
                if not (a <= t < a + sz):
                    self.direct.append((ins.address, 'branch', t))
                    self.want_addr(t, n)
            elif m == 'adrp':
                r, v = ops.split(', #')
                page[r] = int(v, 16)
            elif m == 'adr':
                t = int(ops.split('#')[1], 16)
                self.direct.append((ins.address, 'adr', t))
                self.want_addr(t, n)
            elif '#' in ops and m in ('add', 'ldr', 'ldrsw', 'str', 'ldrb', 'strb', 'ldrh', 'ldp', 'stp', 'ldur'):
                if m == 'add':
                    mm = re.match(r'(\w+), (\w+), #(0x[0-9a-f]+|\d+)$', ops)
                    if not mm:
                        continue
                    base, imm = mm.group(2), int(mm.group(3), 0)
                else:
                    mm = re.search(r'\[(\w+), #(-?0x[0-9a-f]+|-?\d+)\]', ops)
                    if not mm:
                        continue
                    base, imm = mm.group(1), int(mm.group(2), 0)
                if base in page:
                    t = page.pop(base) + imm
                    self.direct.append((ins.address, 'adrp', t))
                    self.want_addr(t, n)


def derives(en, cls_ti, target='_ZTI9GameScene', depth=0):
    if cls_ti == target:
        return True
    if depth > 20 or cls_ti not in en.objs:
        return False
    a, sz = en.objs[cls_ti]
    for p in range(a + 0x10, a + sz, 8):   
        r = en.rel.get(p)
        if r and r[1] and r[1].startswith('_ZTI') and derives(en, r[1], target, depth + 1):
            return True
    return False


def class_of(mangled):
    m = re.match(r'_ZN(?:K)?(\d+)', mangled)
    if not m:
        return None
    n = int(m.group(1))
    s = mangled[m.end():m.end() + n]
    return s if len(s) == n else None


def gs_field_map(en, jp):
    import difflib
    memre = re.compile(r'\[(\w+), #(0x[0-9a-f]+|\d+)\]')
    norm = lambda i: i.mnemonic + ' ' + re.sub(r'#-?0x[0-9a-f]+|#-?\d+', '#', i.op_str)
    pairs = collections.Counter()
    scene = {}
    for n in en.funcs:
        if n not in jp.funcs or en.funcs[n][1] > 6000:
            continue
        cl = class_of(n)
        if cl is None:
            continue
        if cl not in scene:
            ti = '_ZTI%d%s' % (len(cl), cl)
            scene[cl] = ti in en.objs and ti in jp.objs and derives(en, ti)
        if not scene[cl]:
            continue
        a, b = disasm(en, n), disasm(jp, n)
        sm = difflib.SequenceMatcher(None, [norm(x) for x in a], [norm(x) for x in b], autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag != 'equal':
                continue
            for x, y in zip(a[i1:i2], b[j1:j2]):
                mx, my = memre.search(x.op_str), memre.search(y.op_str)
                if mx and my and mx.group(1) in ('x0', 'x19', 'x20', 'x21', 'x22', 'x23'):
                    ex, jy = int(mx.group(2), 0), int(my.group(2), 0)
                    if GS_FIELD_LO <= ex < EN_GS_SIZE:
                        pairs[(ex, jy)] += 1
    best = {}
    for (e, j), c in pairs.items():
        if e not in best or c > best[e][1]:
            best[e] = (j, c)
    fmap = {e: j for e, (j, c) in best.items() if c >= 2 and abs(j - e) <= 0x58}
    fmap.update({0x590: 0x540, 0x594: 0x544})   
    for e in list(fmap):
        if EN_ONLY_MOVE[0] <= e < EN_ONLY_MOVE[1] or EN_ONLY_KEEP[0] <= e < EN_ONLY_KEEP[1]:
            del fmap[e]   
    return fmap, best


def map_field(fmap, e):
    if EN_ONLY_MOVE[0] <= e < EN_ONLY_MOVE[1]:
        return e + EN_ONLY_MOVE[2]
    if EN_ONLY_KEEP[0] <= e < EN_ONLY_KEEP[1]:
        return e
    if e in fmap:
        return fmap[e]
    for k in (e & ~7, e & ~3, e & ~1):
        if k in fmap:
            return fmap[k] + (e - k)
    return None


def vt_names(elf, name):
    a, sz = elf.objs[name]
    out = []
    for p in range(a, a + sz, 8):
        r = elf.rel.get(p)
        if not r:
            out.append(None)
        else:
            out.append(r[1] or elf.byaddr.get(r[2], hex(r[2])))
    return out


def gs_vt_map(en, jp):
    ev, jv = vt_names(en, '_ZTV9GameScene'), vt_names(jp, '_ZTV9GameScene')
    ev, jv = ev[2:], jv[2:]
    m = {}
    used = set()
    for i, nm in enumerate(ev):
        off = i * 8
        if not (VT_LO <= off < VT_HI):
            continue
        cand = [k * 8 for k, x in enumerate(jv) if x == nm and VT_LO <= k * 8 < VT_HI and k * 8 not in used]
        m[off] = cand[0] if cand else None
        if cand:
            used.add(cand[0])
    return m, ev, jv


WREG = re.compile(r'^([xw]\d+|x29|x30|sp)')


def remap_sites(en, name, fmap, vmap, en_gs_size):
    sites, unknown = [], []
    this = {'x0'}
    vptr = {}   
    for ins in disasm(en, name):
        m, ops = ins.mnemonic, ins.op_str
        regs = [r.strip() for r in ops.split(',')]
        dst = regs[0].replace('w', 'x', 1) if regs and re.match(r'^[xw]\d+$', regs[0]) else None
        mem = re.search(r'\[(x\d+|sp)(?:, #(-?0x[0-9a-f]+|-?\d+))?\]', ops)
        base = mem.group(1) if mem else None
        imm = int(mem.group(2), 0) if mem and mem.group(2) else 0
        if mem and base in this and GS_FIELD_LO <= imm < en_gs_size and m not in ('prfm',):
            t = map_field(fmap, imm)
            if t is None:
                unknown.append((ins.address, 'field', imm, m))
            elif t != imm:
                sites.append((ins.address, 'field', imm, t, m))
        if m == 'add' and len(regs) == 3 and regs[1] in this and regs[2].startswith('#'):
            v = int(regs[2][1:], 0)
            if GS_FIELD_LO <= v < en_gs_size:
                t = map_field(fmap, v)
                if t is None:
                    unknown.append((ins.address, 'field_add', v, m))
                elif t != v:
                    sites.append((ins.address, 'field_add', v, t, m))
        if m == 'ldr' and mem and base in vptr and VT_LO <= imm < VT_HI:
            if vmap.get(imm) is None:
                unknown.append((ins.address, 'vcall_en_only', imm, m))
            elif vmap[imm] != imm:
                sites.append((ins.address, 'vcall', imm, vmap[imm], m))
        if m in ('bl', 'blr'):
            for r in ['x%d' % k for k in range(19)]:
                this.discard(r)
                vptr.pop(r, None)
            continue
        if m == 'mov' and len(regs) == 2 and regs[1] in this and dst:
            this.add(dst)
            continue
        if m in ('ldr',) and mem and imm == 0 and dst and ', #' not in ops.split(']')[-1]:
            vptr[dst] = True
            this.discard(dst)
            continue
        if m in ('ldp',) and len(regs) >= 2:
            for r in regs[:2]:
                rr = r.replace('w', 'x', 1)
                this.discard(rr)
                vptr.pop(rr, None)
            continue
        if dst and m not in ('str', 'strb', 'strh', 'stp', 'stur', 'cmp', 'cmn', 'tst', 'cbz', 'cbnz', 'tbz', 'tbnz',
                             'b', 'br', 'ret', 'stlr', 'prfm') and not m.startswith('b.') and not m.startswith('st'):
            this.discard(dst)
            vptr.pop(dst, None)
    return sites, unknown


def init_funcs_touching(en, carved_data_ranges):
    a, sz = en.secs['.init_array']
    out = []
    for p in range(a, a + sz, 8):
        r = en.rel.get(p)
        fa = r[2] if r else en.u64(p)
        f = en.func_at(fa)
        name = f[2] if f else hex(fa)
        if not f:
            out.append((name, None))
            continue
        page = {}
        hit = False
        for ins in disasm(en, name):
            if ins.mnemonic == 'adrp':
                rr, v = ins.op_str.split(', #')
                page[rr] = int(v, 16)
            else:
                mm = re.search(r'(\w+), (\w+), #(0x[0-9a-f]+)$', ins.op_str) if ins.mnemonic == 'add' else \
                    re.search(r'\[(\w+), #(0x[0-9a-f]+)\]', ins.op_str)
                if not mm:
                    continue
                base = mm.group(2) if ins.mnemonic == 'add' else mm.group(1)
                if base in page:
                    t = page[base] + int(mm.groups()[-1], 16)
                    if any(lo <= t < hi for lo, hi in carved_data_ranges):
                        hit = True
                        break
        if hit:
            out.append((name, True))
    return [x for x in out if x[1]]


UI_SAFE = re.compile(
    r'^_Z(?:N|NK)?\d+(?:LayoutUtils|LayoutCache|LayoutCacheList|GameSprite|GameLayer|GameScene|SpriteButton|'
    r'StringLabel|StringLabelList|BitmapLabelEx|BitmapLabel|ScrlLayer|CommonUtils|ParamList|sgTagString|TextManager|'
    r'LapisSoundPlayer|CriFileLoader|CriUtils)'
    r'|cocos2d|^_ZNSt6__ndk1|^_ZNKSt6__ndk1|^_Zn|^_Zd|^__|^mem|^str|^_Unwind|computeMethodName')


def callee_name(en, t):
    if en.sec(t) == '.plt':
        o = en.off(t)
        ins = list(MD.disasm(en.data[o:o + 8], t))
        page = int(ins[0].op_str.split('#')[1], 16)
        m = re.search(r'#(0x[0-9a-f]+)\]', ins[1].op_str)
        r = en.rel.get(page + (int(m.group(1), 16) if m else 0))
        return r[1] if r else None
    f = en.func_at(t)
    return f[2] if f else None


def jp_data_calls(en, jp, name):
    a, sz = en.funcs[name]
    out = collections.Counter()
    page = {}
    for i in disasm(en, name):
        if i.mnemonic in ('bl', 'b') and i.op_str.startswith('#'):
            t = int(i.op_str[1:], 16)
            if a <= t < a + sz:
                continue
            nm = callee_name(en, t)
            if nm and nm in jp.names and not UI_SAFE.search(nm):
                out[nm] += 1
        elif i.mnemonic == 'adrp':
            r, v = i.op_str.split(', #')
            page[r] = int(v, 16)
            continue
        elif i.mnemonic == 'ldr':
            m = re.search(r'\[(\w+), #(0x[0-9a-f]+)\]', i.op_str)
            if m and m.group(1) in page and en.sec(page[m.group(1)] + int(m.group(2), 16)) == '.got':
                r = en.rel.get(page[m.group(1)] + int(m.group(2), 16))
                nm = r[1] if r else None
                if nm and nm in jp.objs and not UI_SAFE.search(nm) and not re.match(r'_ZT[VISC]|_ZGV', nm):
                    out['obj:' + nm] += 1
        dst = i.op_str.split(',')[0].strip()
        if dst:
            page.pop(dst, None)
            page.pop('x' + dst[1:] if dst[:1] == 'w' else dst, None)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('en')
    ap.add_argument('jp')
    ap.add_argument('--root', action='append')
    ap.add_argument('--report')
    a = ap.parse_args()
    en, jp = Elf(a.en), Elf(a.jp)
    roots = a.root or ['_ZN24TfaManageDifficultySceneC1Ev', '_ZTV24TfaManageDifficultyScene']
    c = Carver(en, jp, roots)
    tb = sum(v[1] for v in c.take_f.values())
    ob = sum(v[1] for v in c.take_o.values())
    print(f'함수 {len(c.take_f)}개 {tb}B / 데이터 객체 {len(c.take_o)}개 {ob}B')
    print('  CoW 이름', sum(1 for k in c.take_f if COW.search(k)), '/ 그 외', sum(1 for k in c.take_f if not COW.search(k)))
    print('연결', dict(c.bind), '스텁 이름', len(c.stubs), '미해결', sorted(c.unresolved)[:10])
    print('결정', collections.Counter(v for k, v in c.decision.items()))
    print('이름 없는 text 참조', len(c.unk_text), [hex(x) for x in list(c.unk_text)[:8]])
    print('익명 데이터 참조', dict(c.anon))
    print('GOT 슬롯', len(c.got_used), 'PLT 스텁', len(c.plt_used))

    fmap, fbest = gs_field_map(en, jp)
    vmap, ev, jv = gs_vt_map(en, jp)
    en_gs = EN_GS_SIZE
    scene_cls = set()
    for k in c.take_f:
        cl = class_of(k)
        if cl and ('_ZTI%d%s' % (len(cl), cl)) in en.objs and derives(en, '_ZTI%d%s' % (len(cl), cl)):
            scene_cls.add(cl)
    print('GameScene 파생 클래스', sorted(scene_cls))
    allsites, allunk = [], []
    for k in c.take_f:
        cl = class_of(k)
        if cl in scene_cls or cl == 'GameScene':
            s, u = remap_sites(en, k, fmap, vmap, en_gs)
            allsites += [(k,) + x for x in s]
            allunk += [(k,) + x for x in u]
    kinds = collections.Counter(x[2] for x in allsites)
    print('재매핑 지점', len(allsites), dict(kinds), '/ 표에 없는 오프셋', len(allunk))
    uk = collections.Counter((x[2], x[3]) for x in allunk)
    print('  표에 없는 것(종류,오프셋) 상위', [(k[0], hex(k[1]), n) for k, n in uk.most_common(20)])
    data_ranges = [(v[0], v[0] + v[1]) for v in c.take_o.values()]
    inits = init_funcs_touching(en, data_ranges)
    print('정적 초기화 함수(잘라 온 데이터 접근)', len(inits), [x[0][:60] for x in inits[:10]])
    cls_bytes = collections.Counter()
    for k, (ad, sz) in c.take_f.items():
        if not COW.search(k):
            cls_bytes[class_of(k) or k[:40]] += sz
    print('CoW 외 의존 상위', cls_bytes.most_common(25))
    if a.report:
        json.dump({'funcs': sorted(c.take_f), 'objs': sorted(c.take_o), 'stubs': sorted(c.stubs),
                   'fmap': {hex(k): hex(v) for k, v in sorted(fmap.items())},
                   'fbest': {hex(k): [hex(v[0]), v[1]] for k, v in sorted(fbest.items())},
                   'vmap': {hex(k): (hex(v) if v is not None else None) for k, v in sorted(vmap.items())},
                   'sites': [[x[0], hex(x[1]), x[2], hex(x[3]), hex(x[4])] for x in allsites],
                   'unknown': [[x[0], hex(x[1]), x[2], hex(x[3])] for x in allunk],
                   'why': c.why}, open(a.report, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
