"""Assemble/push JP hooks; --trace appends read-only gacha diagnostics, --restart restarts the app.

Dev builds keep the bundle on /data/local/tmp. Release builds (build/jp_offline_build.py --release)
embed a bundle built by build_bundle(release=True) as lib/arm64-v8a/libexviustest.js.so; that bundle
uses the app-private files/ paths and turns the debug/art staging hooks off.
"""
import argparse
import json
import subprocess
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEV_NAMES = ['jp_summon_menu.js', 'jp_title_menu.js', 'jp_offline.js', 'jp_parade_res.js', 'jp_orientation.js',
             'jp_hide_explore.js', 'jp_clock.js', 'jp_hide_lump.js', 'jp_encount.js', 'jp_lb_index.js',
             'jp_profile_hangul.js', 'jp_seal_guard.js', 'jp_vc_guard.js', 'jp_mst_slice.js', 'jp_ui_override.js',
             'jp_icon_fallback.js', 'jp_event_menu.js', 'jp_rm_noscene.js', 'jp_talk_wrap.js', 'jp_stepup_tab.js',
             'jp_raid_result_scroll.js']
# Never embedded in the release bundle: dev-only slicing/clock/dump/diagnostic scripts.
RELEASE_EXCLUDE = {'jp_mst_slice.js', 'jp_clock.js', 'jp_sound_trace.js', 'jp_sound_check.js',
                   'jp_mst_timing.js', 'jp_cpk_dump.js', 'jp_gate_tab_trace.js', 'jp_find_miss.js',
                   'jp_gacha_trace.js'}
DEV_PKG = 'com.exvius.jpkorean.app'
# Release builds install beside the dev app under their own applicationId (same length: rename_package.py patches in place).
RELEASE_PKG = 'com.exvius.offline.jpkr'
RELEASE_FILES = '/data/data/' + RELEASE_PKG + '/files/'


def adb(serial, *args):
    """adb argv as a list (Git Bash path conversion); --serial selects the device when given."""
    return ['adb'] + (['-s', serial] if serial else []) + list(args)


def bundle_names(release=False, trace=False, sound_trace=False, sound_check=False, mst_timing=False,
                 cpk_dump=False, gate_trace=False, find_miss=False):
    names = [n for n in DEV_NAMES if not (release and n in RELEASE_EXCLUDE)]
    if os.environ.get('EXVIUS_STATIC_PATCH') == '1':  # libgame.so carries build/static_patch: skip ported scripts
        ported = (ROOT / 'build/static_patch/ported.txt').read_text(encoding='utf-8').split()
        names = [n for n in names if n not in ported]
    if not release:
        if trace:
            names.append('jp_gacha_trace.js')
        if sound_trace:
            names.append('jp_sound_trace.js')
        if sound_check:
            names.append('jp_sound_check.js')
        if mst_timing:
            names.append('jp_mst_timing.js')
        if cpk_dump:
            names.append('jp_cpk_dump.js')
        if gate_trace:
            names.append('jp_gate_tab_trace.js')
        if find_miss:
            names.append('jp_find_miss.js')
    return names


def build_bundle(release=False, loading_trace=False, trace=False, sound_trace=False, sound_check=False,
                 mst_timing=False, cpk_dump=False, gate_trace=False, find_miss=False):
    """Concatenate the hook scripts; release mode rewrites the /data/local/tmp paths."""
    names = bundle_names(release, trace, sound_trace, sound_check, mst_timing, cpk_dump, gate_trace, find_miss)
    source = '\n'.join((ROOT / 'build/frida' / name).read_text(encoding='utf-8') for name in names)
    if loading_trace:
        source = source.replace('const TRACE_INSTALL = false;', 'const TRACE_INSTALL = true;')
    # story nodes with no scene file: jp_rm_noscene.js clears them on entry (list from make_jp_rm_noscene.py)
    noscene = json.loads((ROOT / 'build/engine_overlay/jp_rm_noscene.json').read_text(encoding='utf-8'))['missions']
    marker = '/*__RM_NOSCENE__*/[]'
    if source.count(marker) != ('jp_rm_noscene.js' in names):  # absent when ported to the static patch
        raise ValueError('jp_rm_noscene marker not found exactly once')
    source = source.replace(marker, json.dumps(sorted(int(x) for x in noscene)))
    if release:
        source = source.replace("const LOCAL = '/data/local/tmp/ffbe/';", "const LOCAL = '" + RELEASE_FILES + "ffbe/';")
        source = source.replace('const DEBUG = true;', 'const DEBUG = false;')
        source = source.replace('const ART_DEV_OVERRIDE = true;', 'const ART_DEV_OVERRIDE = false;')
        source = source.replace("const FLAT = '/data/local/tmp/ffbe/';", "const FLAT = '" + RELEASE_FILES + "ffbe/';")
        source = source.replace("const DIR = '/data/local/tmp/ffbe/ui_ko/';", "const DIR = '" + RELEASE_FILES + "exvius/ui_ko/';")
        # Any leftover mention (mostly comments) must not ship the dev path.
        source = source.replace('/data/local/tmp/ffbe/', RELEASE_FILES + 'ffbe/')
        source = source.replace('/data/local/tmp', RELEASE_FILES.rstrip('/'))
        if '/data/local/tmp' in source:
            raise ValueError('release bundle still mentions /data/local/tmp')
        source = source.replace('/data/data/' + DEV_PKG + '/', '/data/data/' + RELEASE_PKG + '/')
        if DEV_PKG in source:
            raise ValueError('release bundle still mentions the dev package ' + DEV_PKG)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', action='store_true')
    parser.add_argument('--loading-trace', action='store_true', help='읽기 전용 설치 추적 활성화')
    parser.add_argument('--sound-trace', action='store_true', help='읽기 전용 사운드 추적(jp_sound_trace.js) 추가')
    parser.add_argument('--sound-check', action='store_true', help='빠진 소리 기록(jp_sound_check.js) 추가 -> files/exvius/sound_check.log')
    parser.add_argument('--mst-timing', action='store_true', help='로그인 마스터 로딩 시간 측정(jp_mst_timing.js) 추가')
    parser.add_argument('--cpk-dump', action='store_true', help='시험용: spdungeon CPK 배너 원본 덤프(jp_cpk_dump.js) 추가 + 목록을 기기 플래그 파일로 푸시')
    parser.add_argument('--cpk-dump-list', default='build/out/seal_room/banner_files.tsv', help='--cpk-dump 목록(cpk, file, size[, pin]) 경로, 저장소 기준')
    parser.add_argument('--cpk-dump-off', action='store_true', help='기기의 덤프 플래그 파일(/data/local/tmp/ffbe/dump_banners) 삭제')
    parser.add_argument('--cpk-dump-clean', action='store_true', help='앱 내부 files/cpk_dump 삭제용 1회 실행(jp_cpk_dump.js + 기기 dump_cleanup 플래그)')
    parser.add_argument('--gate-trace', action='store_true', help='읽기 전용: 차원의 틈새 탭 필터 비교값 기록(jp_gate_tab_trace.js)')
    parser.add_argument('--find-miss', action='store_true', help='읽기 전용: 찾지 못한 파일 이름 기록(jp_find_miss.js), 빈 텍스처 크래시 진단용')
    parser.add_argument('--release-out', type=Path, help='배포용 묶음을 이 파일로 쓴다(푸시하지 않음)')
    parser.add_argument('--serial', help='adb -s 지정(무선 adb 등 기기가 여럿일 때)')
    parser.add_argument('--no-static-patch', action='store_true',
                        help='개발 앱에 정적 패치가 없을 때: 포팅된 스크립트도 함께 푸시한다 '
                             '(기본값은 EXVIUS_STATIC_PATCH=1 번들, 정적 패치가 libgame/libexvkr에 있음)')
    parser.add_argument('--restart', action='store_true')
    parser.add_argument('--no-push', action='store_true')
    args = parser.parse_args()
    if args.release_out:
        data = build_bundle(release=True)
        args.release_out.parent.mkdir(parents=True, exist_ok=True)
        args.release_out.write_text(data, encoding='utf-8')
        print('release bundle:', len(data), 'bytes ->', args.release_out)
        return
    # Dev pushes default to the static-patch bundle: libgame.so carries build/static_patch, so the ported
    # scripts (ported.txt) must not be pushed as well or every hook runs twice.
    if args.no_static_patch:
        os.environ.pop('EXVIUS_STATIC_PATCH', None)
    else:
        os.environ['EXVIUS_STATIC_PATCH'] = '1'
    source = build_bundle(release=False, loading_trace=args.loading_trace, trace=args.trace,
                          sound_trace=args.sound_trace, sound_check=args.sound_check,
                          mst_timing=args.mst_timing, cpk_dump=args.cpk_dump,
                          gate_trace=args.gate_trace, find_miss=args.find_miss)
    script = ROOT / 'build/out/jp_offline/frida_script.js'
    script.write_text(source, encoding='utf-8')
    subprocess.run(['node', '--check', str(script)], check=True)
    if not args.no_push:
        subprocess.run(adb(args.serial, 'push', str(script), '/data/local/tmp/frida_script.js'), check=True)
        if args.cpk_dump:  # jp_cpk_dump.js runs only while this list file exists on the device
            subprocess.run(adb(args.serial, 'push', str(ROOT / args.cpk_dump_list),
                               '/data/local/tmp/ffbe/dump_banners'), check=True)
        if args.cpk_dump_clean:  # one-shot: jp_cpk_dump.js deletes files/cpk_dump while this flag exists
            subprocess.run(adb(args.serial, 'shell', 'touch', '/data/local/tmp/ffbe/dump_cleanup'), check=True)
    if args.cpk_dump_off:
        subprocess.run(adb(args.serial, 'shell', 'rm', '-f', '/data/local/tmp/ffbe/dump_banners',
                           '/data/local/tmp/ffbe/dump_cleanup'), check=True)
    if args.restart:
        if args.no_push:
            parser.error('--restart requires pushing the script')
        subprocess.run(adb(args.serial, 'shell', 'am', 'force-stop', DEV_PKG), check=True)
        subprocess.run(adb(args.serial, 'shell', 'am', 'start', '-n',
                           DEV_PKG + '/com.square_enix.ffbejpn.Lapis'), check=True)


if __name__ == '__main__':
    main()
