#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'build'))
import make_en_story_fill as F  # noqa: E402  (build_master, cpk, cpk_inplace, key16, NC, decode_master)

MST = ROOT / 'build/out/jp_offline/engine/static/mst_decoded'
FILL = ROOT / 'build/out/en_story_fill'
NOSCENE = ROOT / 'build/engine_overlay/jp_rm_noscene.json'
OUT = ROOT / 'build/out/jp_noscene_stub'
SRC_SCENE = '737060701'
SRC_SCENE_ROW = '397370602'
SRC_MAP_ROW = '251101'
RESOURCE_VERSION = 766
STUB = '999000101'
NOTICE = '(이 이야기의 장면 자료는 남아 있지 않습니다.)<wait=120>'
REST = '……<wait=40>'


def ndjson(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def main():
    res = {str(r['Nnb20keZ']): r for r in ndjson(MST / 'F_RESOURCE_MAP_MST.ndjson')}
    res.update({str(r['Nnb20keZ']): r for r in ndjson(FILL / 'resource_map_add.ndjson')})
    missions = {str(r['qo3PECw6']): r for r in ndjson(MST / 'F_MISSION_MST.ndjson')}
    noscene = json.loads(NOSCENE.read_text(encoding='utf-8'))['missions']
    scene_row, map_row = res[SRC_SCENE_ROW], res[SRC_MAP_ROW]
    assert scene_row['pJ56sAEo'] == SRC_SCENE + '.cpk' and STUB + '.cpk' not in {r['pJ56sAEo'] for r in res.values()}

    orig = (F.JP_PACK / scene_row['pJ56sAEo']).read_bytes()
    pack = F.cpk.Cpk.load_bytes(orig, encoding='utf-8')
    infos = {e.filename: e for e in pack.file_infos()}
    text_name = SRC_SCENE + '_event_text.txt'
    rows = F.text_rows(pack.file_bytes(infos[text_name].toc_index))
    first = min(rows, key=lambda r: int(r[0]))[0]
    new_text = ''.join('%s,%s\n' % (rid, NOTICE if rid == first else REST) for rid, _sep, _body in rows)
    patched = F.cpk_inplace.patch(orig, {infos[text_name].full_path: new_text.encode('utf-8')}, encoding='utf-8')
    ci, d = F.cpk_inplace, bytearray(patched)
    hdr, _hsize, _henc = ci._table(d, 0)
    toc_off = hdr.value(0, 'TocOffset')
    _toc, tsize, tenc = ci._table(d, toc_off)
    raw = bytes(d[toc_off + 16:toc_off + 16 + tsize])
    plain = ci._crypt(raw) if tenc else raw
    assert plain.count(SRC_SCENE.encode()) == len(infos), 'template stem count differs from the file count'
    plain = plain.replace(SRC_SCENE.encode(), STUB.encode())
    d[toc_off + 16:toc_off + 16 + tsize] = ci._crypt(plain) if tenc else plain
    stub = bytes(d)
    check = F.cpk.Cpk.load_bytes(stub, encoding='utf-8')
    names = sorted(e.filename for e in check.file_infos())
    assert names == sorted(n.replace(SRC_SCENE, STUB) for n in infos), names
    for e in check.file_infos():
        old = pack.file_bytes(infos[e.filename.replace(STUB, SRC_SCENE)].toc_index)
        new = check.file_bytes(e.toc_index)
        assert (new == new_text.encode('utf-8')) if e.filename.endswith('_event_text.txt') else (new == old), e.filename
    (OUT / 'flat_ko').mkdir(parents=True, exist_ok=True)
    (OUT / 'flat_ko' / (STUB + '.cpk')).write_bytes(stub)

    def line(rid, like, name):
        row = dict(like)
        row['Nnb20keZ'], row['pJ56sAEo'] = rid, name
        return json.dumps(row, ensure_ascii=False, separators=(',', ':'))

    add, kept_map = {}, 0
    for mid, info in sorted(noscene.items()):
        ids = [x for x in str(missions[mid].get('q4f9IdMs') or '').split(',') if x]
        has_map = False
        for rid in ids:
            if rid in info['scenes']:
                add[rid] = line(rid, scene_row, STUB + '.cpk')
            elif rid in res:
                has_map = has_map or res[rid]['dX0SkK3j'] == '200'
            elif rid[0] == '2' and len(rid) == 6:
                add[rid] = line(rid, map_row, map_row['pJ56sAEo'])
                has_map = True
            else:
                raise SystemExit('mission %s: unexpected id %s without a resource row' % (mid, rid))
        if not has_map:
            raise SystemExit('mission %s has no map id' % mid)
        kept_map += all(rid in res or rid in info['scenes'] for rid in ids)
    assert not set(add) & set(res)

    token, key = F.NC.masters()[F.RESOURCE_TABLE]
    base = FILL / 'mst' / ('Ver765_%s.dat' % token)
    orig_lines, merged, _pad = F.build_master(base, add, F.key16(key))
    (OUT / 'mst').mkdir(parents=True, exist_ok=True)
    out_dat = OUT / 'mst' / ('Ver%d_%s.dat' % (RESOURCE_VERSION, token))
    out_dat.write_text('\n'.join(merged) + '\n', encoding='ascii')
    (OUT / 'resource_map_add.ndjson').write_text(
        ''.join(add[rid] + '\n' for rid in sorted(add, key=int)), encoding='utf-8')
    _mode, decoded = F.decode_master(out_dat.read_bytes(), key)
    got = {str(r[F.ID_KEY]): r for r in decoded}
    assert len(decoded) == len(orig_lines) + len(add) and set(orig_lines) <= set(merged)
    assert all(got[rid][F.FILE_KEY] == json.loads(add[rid])[F.FILE_KEY] for rid in add)
    scenes = sum(1 for v in add.values() if json.loads(v)['dX0SkK3j'] == '300')
    print('nodes %d: scene rows %d, map rows %d, nodes on their own map %d' %
          (len(noscene), scenes, len(add) - scenes, kept_map))
    print('master %d -> %d rows: %s' % (len(orig_lines), len(decoded), out_dat))
    print('stub %s (%d bytes), text rows %d' % (OUT / 'flat_ko' / (STUB + '.cpk'), len(stub), len(rows)))


if __name__ == '__main__':
    main()
