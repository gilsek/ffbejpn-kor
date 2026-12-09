import argparse, csv, json, re, struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/vendor'))
from cricodecs import cpk  # noqa: E402

HANGUL = re.compile(r'[\uac00-\ud7a3]')
JP_CHAR = re.compile(r'[\u3040-\u30fa\u30fd-\u30ff\u4e00-\u9fff]')
NAME_TAG = re.compile(r'^((?:<invalid_touchwait>)?[\r\n \t\u3000]*<name(?:_npc)?=([^>]+)>(?:<br>)?)', re.IGNORECASE)
TAIL = re.compile(r'((?:<wait=\d+>|<keywait>|<invalid_touchwait>|<br>|\s)+)$', re.IGNORECASE)
PAGE_TAG_RE = re.compile(r'((?:<wait=\d+>|<keywait>)*)<page>(?:<br>)?', re.IGNORECASE)
OUT = ROOT / 'build/out/ko_story'


def load_translations():
    tr = {}
    for src in (ROOT / 'translations/chapter1-ko/gt_output', ROOT / 'translations/story-gap-ko/gt_output'):
        for f in sorted(src.glob('*.json')):
            try:
                rows = json.loads(f.read_text(encoding='utf-8-sig'))
            except Exception:
                continue
            d = tr.setdefault(f.stem.split('__', 1)[0].lower(), {})
            for r in rows:
                if isinstance(r, dict) and r.get('ffbe_id') is not None and HANGUL.search(r.get('message', '')):
                    d[str(r['ffbe_id'])] = r
    return tr


def load_names():
    names = {}
    for p in (ROOT / 'translations/story-gap-ko/name替换表.csv',):
        for row in csv.reader(p.open(encoding='utf-8-sig')):
            if len(row) >= 2 and row[0] != 'SRC_Name' and row[1]:
                names[row[0]] = row[1]
    return names


def split_rows(data):
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = data.decode('cp932')
    nl = '\r\n' if '\r\n' in text else '\n'
    return text.split(nl), nl, data.startswith(b'\xef\xbb\xbf')


def join_rows(lines, nl, bom):
    b = nl.join(lines).encode('utf-8')
    return b'\xef\xbb\xbf' + b if bom else b


COMMA = '‚'


def ko_body(msg, page_tags=None):
    msg = msg.replace('\r', '').replace(',', COMMA)
    if isinstance(page_tags, list):
        it = iter(page_tags)
        def _rep(_m):
            return next(it, '<page><br>')
        msg = re.sub(r'\[PAGE\]\n?', _rep, msg)
        return msg.replace('\n', '<br>')
    page = page_tags or '<page><br>'
    return msg.replace('[PAGE]\n', page).replace('[PAGE]', page).replace('\n', '<br>')


def patch_scene(data, rows, names, stats):
    try:
        pkg = cpk.Cpk.load_bytes(data, encoding='cp932')
        infos = list(pkg.file_infos())
        [i.full_path for i in infos]
        renamed = []
    except RuntimeError:
        data, renamed = sanitize_names(data)
        pkg = cpk.Cpk.load_bytes(data, encoding='cp932')
        infos = list(pkg.file_infos())
    replace, speaker_ko = {}, {}
    for info in infos:
        if not info.filename.endswith('_event_text.txt'):
            continue
        lines, nl, bom = split_rows(pkg.file_bytes(info.toc_index))
        out = []
        for line in lines:
            rid, sep, body = line.partition(',')
            r = rows.get(rid.strip()) if sep else None
            if r is None:
                out.append(line); continue
            m = NAME_TAG.match(body)
            prefix = m.group(1) if m else ''
            if m and r.get('name') and not JP_CHAR.search(r['name']):
                speaker_ko.setdefault(m.group(2), r['name'])
            t = TAIL.search(body)
            page_tags = [
                (pm.group(1) or '') + '<page><br>'
                for pm in PAGE_TAG_RE.finditer(body)
            ] or ('<keywait><page><br>' if '<keywait><page>' in body.lower() else '<page><br>')
            out.append(rid + ',' + prefix + ko_body(r['message'], page_tags) + (t.group(1) if t else ''))
            stats['rows'] += 1
        replace[info.full_path] = join_rows(out, nl, bom)
    for info in infos:
        if not info.filename.endswith('_event_teller.txt'):
            continue
        lines, nl, bom = split_rows(pkg.file_bytes(info.toc_index))
        out = []
        for line in lines:
            sid, sep, name = line.partition(',')
            ko = speaker_ko.get(sid.strip()) or names.get(name.strip()) if sep else None
            if ko and JP_CHAR.search(ko):
                ko = names.get(name.strip())
            if sep and ko:
                out.append(sid + ',' + ko.replace(',', COMMA)); stats['speakers'] += 1
            else:
                out.append(line)
        replace[info.full_path] = join_rows(out, nl, bom)
    if not replace:
        return None
    new = cpk.create(preset=cpk.CpkPreset.FILENAME_GROUP, align=pkg.alignment, encoding='cp932')
    for info in infos:
        new.add_bytes(replace.get(info.full_path, pkg.file_bytes(info.toc_index)), info.full_path, compress=False, id=None)
    out = new.save_bytes()
    return restore_names(out, renamed) if renamed else out


def utf_mask(buf):
    out, m = bytearray(buf), 0x655f
    for i in range(len(out)):
        out[i] ^= m & 0xff
        m = (m * 0x4115) & 0xffffffff
    return bytes(out)


def toc_strings(buf):
    i = buf.find(b'TOC ', 0x10)
    size = struct.unpack('<Q', buf[i + 8:i + 16])[0]
    t = bytes(buf[i + 16:i + 16 + size])
    masked = t[:4] != b'@UTF'
    return i + 16, size, masked, (utf_mask(t) if masked else t)


CP932_MB = re.compile(rb'[\x81-\x9f\xe0-\xfc][\x40-\xfc]|[\x80-\xff]')


def blank(b):
    return CP932_MB.sub(lambda m: b'_' * len(m.group()), b)


def sanitize_names(data):
    buf = bytearray(data)
    start, size, masked, t = toc_strings(buf)
    so, do = struct.unpack('>II', t[12:20])
    t = bytearray(t); renamed = []
    for name in bytes(t[8 + so:8 + do]).split(b'\0'):
        if re.search(rb'[\x80-\xff]', name):
            renamed.append((blank(name), name))
    t[8 + so:8 + do] = blank(bytes(t[8 + so:8 + do]))
    buf[start:start + size] = utf_mask(bytes(t)) if masked else bytes(t)
    return bytes(buf), renamed


def restore_names(data, renamed):
    buf = bytearray(data)
    start, size, masked, t = toc_strings(buf)
    for placeholder, original in renamed:
        t = t.replace(b'\0' + placeholder + b'\0', b'\0' + original + b'\0', 1)
    buf[start:start + size] = utf_mask(t) if masked else t
    return bytes(buf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--archive', default='D:/Downloads/ffbejpdata/ffbejpdata')
    ap.add_argument('--only', default='')
    args = ap.parse_args()
    tr, names = load_translations(), load_names()
    sys.path.insert(0, str(ROOT / 'tools'))
    import name_coverage as NC
    known = dict(NC.name_sources()[0])
    for f in sorted((ROOT / 'translations/names-ko').glob('names_pass[0-9].json')):
        for jp, ko in json.loads(f.read_text(encoding='utf-8')).items():
            if HANGUL.search(ko) and not NC.LEFT_JP.search(ko):
                known.setdefault(jp, ko)
    known.update(names)
    names = known
    only = {s.strip().lower() for s in args.only.split(',') if s.strip()}
    dest = OUT / 'flat_ko'; dest.mkdir(parents=True, exist_ok=True)
    stats = {'scenes': 0, 'rows': 0, 'speakers': 0, 'bytes': 0, 'errors': []}
    for path in sorted(Path(args.archive).glob('*.cpk')):
        stem = path.stem.lower()
        if stem not in tr or (only and stem not in only):
            continue
        try:
            data = patch_scene(path.read_bytes(), tr[stem], names, stats)
        except Exception as ex:
            stats['errors'].append(f'{path.name}: {str(ex)[:100]}'); continue
        if data:
            (dest / path.name).write_bytes(data)
            stats['scenes'] += 1; stats['bytes'] += len(data)
    common = Path(args.archive) / 'map_common.cpk'
    pkg = cpk.Cpk.load_bytes(common.read_bytes(), encoding='cp932')
    infos = list(pkg.file_infos()); replace = {}
    for info in infos:
        if info.filename == 'common_teller.txt':
            lines, nl, bom = split_rows(pkg.file_bytes(info.toc_index))
            out = []
            for line in lines:
                sid, sep, name = line.partition(',')
                ko = known.get(name.strip()) if sep else None
                out.append(sid + ',' + ko.replace(',', COMMA) if ko else line)
                stats['speakers'] += bool(ko)
            replace[info.full_path] = join_rows(out, nl, bom)
    import cpk_inplace
    (dest / common.name).write_bytes(cpk_inplace.patch(common.read_bytes(), replace))
    stats['common_teller'] = 'map_common.cpk'
    (OUT / 'report.json').write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"scenes {stats['scenes']}, rows {stats['rows']}, speaker names {stats['speakers']}, "
          f"{stats['bytes'] / 1e6:.1f} MB, errors {len(stats['errors'])} -> {dest}")


if __name__ == '__main__':
    main()
