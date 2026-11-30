#!/usr/bin/env python3
"""레이드 화면 배경(RaidMenuInfo 7DTnc2Lt)을 일본판 raid1.cpk 파일 이름으로 바꾸는 표를 만든다.

영문판 엔진의 raid_archive.json은 레이드마다 `event_<구역>.png`(영문판 이름)를 배경으로 넘긴다. 일본판 팩에는
그 이름이 없어서 클라이언트가 배경을 못 찾고 빈칸으로 둔다(2026-11-14, 6260 봉인된 화산). 이 스크립트는
구역 -> 일본판 raid1.cpk 파일 대응표(TSV: area, file[, confidence, ...])를 읽어,
파일이 실제 일본판 raid1.cpk TOC(135개)에 있는지 확인한 뒤 build/engine_overlay/jp_raid_bg.json 을 쓴다.
jp_compat._jp_raid_event 가 이 표로 menu_background 를 바꾼다.

usage:
  python -I -X utf8 build/make_jp_raid_bg.py --map <TSV> [--min-confidence low] [--cpk <raid1.cpk>]
"""
import argparse
import csv
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/engine_overlay/jp_raid_bg.json'
RANK = {'high': 3, 'medium': 2, 'low': 1, 'none': 0, '': 0}

# Exact file inventory of JP 11.0.0 /data/local/tmp/ffbe/flat/raid1.cpk (135 files).
# NOTE: Ver49_raid1_common is the Global CPK extract and lacks 38 JP files (while containing 24 GL-only
# names such as raid_efreet.png / raid_titan.png / raid_kh2.png / raid_mandragora.png / raid_bahamut01.png).
JP_RAID1_FILES = frozenset((
    'DV_8th.png', 'DV_9th.png', 'DV_finale1.png', 'DV_finale2.png',
    'darkvisions_ranking.png', 'darkvisions_ranking20210419.png', 'darkvisionsabyss_ranking.png',
    'raid_3rd_anniv_1day.png', 'raid_3rd_anniv_bomb.png', 'raid_4ma_kizoku.png',
    'raid_4th_anniv_1day.png', 'raid_6th.png', 'raid_Byblos.png', 'raid_CCFF7R.png',
    'raid_FA.png', 'raid_FF0.png', 'raid_FF10.png', 'raid_FF10_20240710.png',
    'raid_FF12.png', 'raid_FF13.png', 'raid_FF13_20241011.png', 'raid_FF15.png',
    'raid_FF15_20240809.png', 'raid_FF16.png', 'raid_FF4.png', 'raid_FF4_20250210.png',
    'raid_FF5.png', 'raid_FF6.png', 'raid_FF7.png', 'raid_FF7_20240318.png',
    'raid_FF7_20250110.png', 'raid_FF8.png', 'raid_FF8_20241209.png', 'raid_FF9.png',
    'raid_FF9_20250310.png', 'raid_FFBE.png', 'raid_FFBE_20231010.png',
    'raid_FFBE_20240510.png', 'raid_FFBE_20240911.png', 'raid_FFBE_20241111.png',
    'raid_FFBE_20250411.png', 'raid_FFBE_20250616.png', 'raid_FFBE_20250715.png',
    'raid_FFT.png', 'raid_Maenad_bahamut.png', 'raid_PE.png', 'raid_Pandemonium.png',
    'raid_ROTO.png', 'raid_Rubicant.png', 'raid_RubrumDragon.png', 'raid_air_force.png',
    'raid_alexander.png', 'raid_apep.png', 'raid_ark.png', 'raid_atomos.png',
    'raid_baha-ashura.png', 'raid_bahamut.png', 'raid_barbarossa.png', 'raid_charybdis.png',
    'raid_chocoboeater.png', 'raid_cypher.png', 'raid_dahaka.png', 'raid_dai.png',
    'raid_daikuuryuu.png', 'raid_dark_bahamut_phantom.png', 'raid_deus.png', 'raid_devil.png',
    'raid_engels.png', 'raid_esturk.png', 'raid_g_elements.png', 'raid_gagadodo.png',
    'raid_garuda.png', 'raid_gaston.png', 'raid_gigantuar.png', 'raid_glutonny.png',
    'raid_grab.png', 'raid_guard_armor.png', 'raid_hecatoncheir.png', 'raid_heligunner.png',
    'raid_ifrit.jpg', 'raid_inferno.png', 'raid_jie_revorse.png', 'raid_jin.png',
    'raid_kiganjyou.png', 'raid_king_behemoth.png', 'raid_king_mog.png',
    'raid_kookera-guy.png', 'raid_lady_lilith.png', 'raid_large_body.png', 'raid_loki.png',
    'raid_mana_beast.png', 'raid_mandragoras.png', 'raid_maniple.png', 'raid_mds.png',
    'raid_metalking.png', 'raid_nephgarmd.png', 'raid_nian_beast.png', 'raid_oceanus.png',
    'raid_omega.png', 'raid_omegarose.png', 'raid_papuwa.png', 'raid_pride.png',
    'raid_rapps.png', 'raid_reddragon.png', 'raid_saga.png', 'raid_shadow_lord.png',
    'raid_titan_02.png', 'raid_tri_trinity.png', 'raid_ulnoga.png', 'raid_ultima.png',
    'raid_weapon.png', 'raid_wolframiter.png', 'raid_xande.png', 'raid_xeno.png',
    'scoreattack_christmas.png', 'scoreattack_ranking.png',
    'worldevent_FF16.png', 'worldevent_Xeno.png', 'worldevent_dai.png',
    'worldevent_dai_20230519.png', 'worldevent_ff10.png', 'worldevent_ff13.png',
    'worldevent_ff15.png', 'worldevent_ff15_20240731.png', 'worldevent_ff7.png',
    'worldevent_ff7_20241227.png', 'worldevent_ff8.png', 'worldevent_ffbe.png',
    'worldevent_ffbe_20250616.png', 'worldevent_ffbe_20250815.png', 'worldevent_roto.png',
    'worldevent_seiken3.png', 'worldevent_seikenLOM.png', 'worldevent_xeno_20231120.png',
))


def _read_cpk_toc(cpk_path):
    sys.path.insert(0, str(ROOT / 'tools'))
    from inspect_cpk import utf_table
    data = bytearray(cpk_path.read_bytes())

    def unmask(buf, off):
        size = struct.unpack_from('<Q', buf, off + 8)[0]
        if buf[off + 16:off + 20] == b'@UTF':
            return
        m, t = 0x655f, 0x4115
        for i in range(off + 16, off + 16 + size):
            buf[i] ^= m & 0xff
            m = (m * t) & 0xffff

    unmask(data, 0)
    hdr = utf_table(data, 16)[0]
    toc = hdr['TocOffset']
    unmask(data, toc)
    return frozenset(r['FileName'] for r in utf_table(data, toc + 16))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--map', type=Path, required=True)
    ap.add_argument('--min-confidence', default='low', choices=['high', 'medium', 'low'])
    ap.add_argument('--cpk', type=Path, default=None, help='Optional JP raid1.cpk to inspect live TOC')
    a = ap.parse_args()
    shipped = _read_cpk_toc(a.cpk) if a.cpk else JP_RAID1_FILES
    floor = RANK[a.min_confidence]
    by_area, skipped, bad = {}, [], []
    with open(a.map, encoding='utf-8') as fh:
        for row in csv.DictReader(fh, delimiter='\t'):
            area, name = (row.get('area') or '').strip(), (row.get('file') or '').strip()
            conf = (row.get('confidence') or 'high').strip().lower()
            if not area or not name:
                skipped.append(area)
                continue
            if RANK.get(conf, 0) < floor:
                skipped.append(area)
                continue
            if name not in shipped:
                bad.append('%s:%s' % (area, name))
                continue
            by_area[area] = name
    if bad:
        sys.exit('raid1.cpk 에 없는 파일: %s' % ', '.join(bad))
    OUT.write_text(json.dumps({
        'version': 1,
        'note': 'Raid area id -> JP raid1.cpk background (RaidMenuInfo 7DTnc2Lt); build/make_jp_raid_bg.py',
        'source': str(a.map.name),
        'min_confidence': a.min_confidence,
        'by_area': dict(sorted(by_area.items(), key=lambda kv: int(kv[0]))),
    }, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('written %s: %d areas, skipped %d (%s)' % (OUT.name, len(by_area), len(skipped), ','.join(skipped)))


if __name__ == '__main__':
    main()
