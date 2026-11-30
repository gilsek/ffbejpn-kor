"""개발용 빌드 -> 설치 -> Frida 푸시 -> mst_ko/배너 그림 동기화 -> 확인.

정적 패치(libgame + libexvkr.so)와 FastDecode가 들어간 개발 APK 세트(build/out/jp_offline/dist-dev)를
한 번에 설치하고, 기기에서 오래된 데이터만 다시 푸시한다. 기기에만 있는 파일은 지우지 않고 목록만 출력한다.

usage: python -I -X utf8 build/dev_install.py --serial <adb serial> [--skip-build] [--no-sync] [--dry-run]
"""
import argparse, hashlib, json, re, shutil, subprocess, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build'
OUT = BUILD / 'out/jp_offline'
DIST_DEV = OUT / 'dist-dev'
STATIC = OUT / 'engine/static'
OVERLAY = BUILD / 'engine_overlay'
MST_SRC = BUILD / 'out/ko_names/mst_ko'
DEV_OVERLAY = BUILD / 'out/release/dev_overlay'
DEV_PKG = 'com.exvius.jpkorean.app'
DEVICE_FFBE = '/data/local/tmp/ffbe/'
ART_PREFIX = 'exvius/data/static/'
APK_ORDER = ('base', 'split_config.arm64_v8a', 'split_config.xhdpi', 'split_config.ja')
# 기기 ffbe/ 루트에 남아 있지만 현재 코드가 읽지 않는 파일(docs/plans/static-port/dev-vs-release.md 28행)
LEGACY_FFBE = ('gacha_authored.json', 'jp_banner_art.json')


def run(cmd, **kw):
    print('$', ' '.join(map(str, cmd))[:220], flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def adb(serial, *args, capture=False, strict=True):
    cmd = ['adb', '-s', serial] + [str(a) for a in args]
    if capture:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode and strict:
            raise RuntimeError('adb failed: ' + ' '.join(cmd) + '\n' + (p.stderr or '')[:2000])
        return p.stdout
    run(cmd)


def shell(serial, command, strict=True):
    return adb(serial, 'shell', command, capture=True, strict=strict)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def parse_sha256sum(text):
    """sha256sum output ('<hash>  <path>') -> {basename: hash}."""
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r'[0-9a-f]{64}', parts[0]):
            out[parts[-1].rsplit('/', 1)[-1]] = parts[0]
    return out


def device_dir_hashes(serial, remote_dir):
    return parse_sha256sum(shell(serial, f'sha256sum {remote_dir}* 2>/dev/null'))


def art_refs():
    """맵이 참조하는 배너 그림: {기기 파일명: 로컬 원본}. 기기 경로는 /data/local/tmp/ffbe/art/<파일명>."""
    refs, missing = {}, []
    for name in ('jp_banner_art.json', 'jp_event_art.json'):
        path = OVERLAY / name
        if not path.is_file():
            raise SystemExit(f'그림 맵이 없음: {path}')
        data = json.loads(path.read_text(encoding='utf-8'))
        for item in data.get('art', {}).values():
            rel = item.get('path')
            if not rel:
                continue
            if rel.startswith(ART_PREFIX):
                rel = rel[len(ART_PREFIX):]
            src = STATIC / rel
            fname = rel.rsplit('/', 1)[-1]
            if not src.is_file():
                missing.append(str(src))
                continue
            if fname in refs and refs[fname] != src:
                raise SystemExit(f'그림 파일명 충돌: {fname}: {refs[fname]} vs {src}')
            refs[fname] = src
    if missing:
        raise SystemExit('맵이 참조하는 그림이 engine/static에 없음: ' + ', '.join(missing[:5]))
    # 개발판 그림: 릴리스 팩(build_release_data_jp.py)과 jp_offline.js ART_DEV_OVERRIDE가 같은 규칙으로
    # dev_overlay/art 를 이름(basename) 단위로 static 그림 위에 덮는다. 같은 이름이면 dev_overlay가 이긴다.
    dev_art = DEV_OVERLAY / 'art'
    if dev_art.is_dir():
        for src in sorted(dev_art.glob('*.png')):
            refs[src.name] = src
    return refs


def mst_local():
    """기기 mst_ko에 있어야 할 마스터. ko_names 다음에 dev_overlay/mst_ko를 덮는다(같은 이름은 dev_overlay 우선)."""
    files = sorted(MST_SRC.glob('Ver*_*.dat'))
    if not files:
        raise SystemExit(f'로컬 mst_ko가 없음: {MST_SRC}')
    out = {f.name: f for f in files}
    dev = DEV_OVERLAY / 'mst_ko'
    if dev.is_dir():
        for f in sorted(dev.glob('Ver*_*.dat')):
            out[f.name] = f
    return out


def push_mst(serial, files):
    """고른 마스터만 mst_ko/ 에 푸시하고, 앱이 이미 설치해 둔 files/ 사본도 바꾼다(deploy_ko_names.py와 같은 규칙)."""
    shell(serial, f'mkdir -p {DEVICE_FFBE}mst_ko')
    by_dir = {}
    for name, src in files.items():
        by_dir.setdefault(src.parent, []).append(str(src))
    for _, srcs in sorted(by_dir.items()):
        adb(serial, 'push', *sorted(srcs), DEVICE_FFBE + 'mst_ko/')
    targets = ' '.join(DEVICE_FFBE + 'mst_ko/' + name for name in sorted(files))
    shell(serial, 'chmod 644 ' + targets)
    # 행 길이가 바뀐 .dat 에 옛 행 인덱스 files/<token>.i 가 남으면 엉뚱한 행을 읽는다. 지우면 클라이언트가 다시 만든다.
    script = ('n=0; for f in ' + targets + '; do b=${f##*/}; t=${b#*_}; t=${t%.dat}; '
              'if [ -f files/$b ]; then cp $f files/$b && n=$((n+1)); fi; rm -f files/$t.i; done; '
              'echo installed-copies-replaced $n')
    print(shell(serial, f"run-as {DEV_PKG} sh -c '{script}'").strip(), flush=True)


def split_lib_hashes(serial):
    """설치된 arm64 split 안의 libgame/libexvkr sha256 (run-as + unzip, adb 1회)."""
    pm = shell(serial, f'pm path {DEV_PKG}')
    splits = [line.split(':', 1)[1].strip() for line in pm.splitlines()
              if line.startswith('package:') and 'split_config.arm64_v8a.apk' in line]
    if not splits:
        return None
    split = splits[0]
    inner = (f'unzip -p {split} lib/arm64-v8a/libgame.so | sha256sum; '
             f'unzip -p {split} lib/arm64-v8a/libexvkr.so | sha256sum')
    out = shell(serial, f'run-as {DEV_PKG} sh -c "{inner}"')
    hashes = [line.split()[0] for line in out.splitlines() if re.fullmatch(r'[0-9a-f]{64}\s.*', line)]
    return split, hashes


def apk_lib_hashes(apk):
    out = {}
    with zipfile.ZipFile(apk) as z:
        for key in ('libgame', 'libexvkr'):
            entry = f'lib/arm64-v8a/{key}.so'
            if entry in z.namelist():
                out[key] = sha256_bytes(z.read(entry))
    return out


def installed_version(serial):
    text = shell(serial, f'dumpsys package {DEV_PKG}')
    m = re.search(r'versionCode=(\d+)', text)
    return m[1] if m else None


def build_dev():
    log = OUT / 'dev_install_build.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    print('dev build ->', log, flush=True)
    with open(log, 'w', encoding='utf-8', errors='replace') as f:
        p = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(BUILD / 'jp_offline_build.py')],
                           cwd=str(ROOT), stdout=f, stderr=subprocess.STDOUT, text=True)
    if p.returncode:
        lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
        raise SystemExit('개발 빌드 실패. 로그 마지막 20줄:\n' + '\n'.join(lines[-20:]))
    print('dev build OK', flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--serial', required=True, help='adb -s 값 (예: adb-HA261BB2-spJg9u._adb-tls-connect._tcp)')
    ap.add_argument('--skip-build', action='store_true', help='dist-dev를 다시 만들지 않고 사용')
    ap.add_argument('--no-sync', action='store_true', help='mst_ko/그림 동기화를 건너뜀')
    ap.add_argument('--dry-run', action='store_true', help='설치·푸시 없이 동기화 대상과 해시 비교만 출력')
    args = ap.parse_args()

    if not args.skip_build and not args.dry_run:
        build_dev()
    apks = [(name, DIST_DEV / f'{name}.apk') for name in APK_ORDER]
    absent = [str(path) for _, path in apks if not path.is_file()]
    if absent:
        raise SystemExit('dist-dev APK가 없음(-빌드 먼저): ' + ', '.join(absent))

    print('== 설치 ==', flush=True)
    print('설치된 versionCode(현재):', installed_version(args.serial), flush=True)
    install_cmd = ['adb', '-s', args.serial, 'install-multiple', '-r'] + [str(path) for _, path in apks]
    if args.dry_run:
        print('[dry-run] $', ' '.join(install_cmd)[:300], flush=True)
    else:
        run(install_cmd)

    print('== Frida 푸시 ==', flush=True)
    push_cmd = [sys.executable, '-I', '-X', 'utf8', str(BUILD / 'deploy_jp_frida.py'), '--serial', args.serial]
    if args.dry_run:
        print('[dry-run] $', ' '.join(push_cmd), flush=True)
    else:
        run(push_cmd)

    print('== 기기 데이터 확인 ==', flush=True)
    dev_hash = split_lib_hashes(args.serial)
    local_split = DIST_DEV / 'split_config.arm64_v8a.apk'
    local_hash = apk_lib_hashes(local_split)
    if dev_hash:
        split, hashes = dev_hash
        got = dict(zip(('libgame', 'libexvkr'), hashes))
        for key in ('libgame', 'libexvkr'):
            dev16 = got.get(key, '없음')[:16]
            loc16 = local_hash.get(key, '없음')[:16]
            print(f'{key}: 기기 {dev16} / 빌드 {loc16}', 'OK' if dev16 == loc16 else '불일치', flush=True)
    else:
        print('설치된 arm64 split을 찾지 못함', flush=True)

    if args.no_sync:
        print('--no-sync: 데이터 동기화 생략', flush=True)
        return

    refs = art_refs()
    mst = mst_local()
    dev_art = device_dir_hashes(args.serial, DEVICE_FFBE + 'art/')
    dev_mst = device_dir_hashes(args.serial, DEVICE_FFBE + 'mst_ko/')
    art_bad = {name: src for name, src in sorted(refs.items())
               if dev_art.get(name) != sha256_file(src)}
    mst_bad = {name: src for name, src in sorted(mst.items())
               if dev_mst.get(name) != sha256_file(src)}
    mst_only = sorted(set(dev_mst) - set(mst))
    art_extra = sorted(set(dev_art) - set(refs))
    root_list = shell(args.serial, f'ls -1 {DEVICE_FFBE}')
    root_names = {line.strip() for line in root_list.splitlines() if line.strip()}
    legacy = [name for name in LEGACY_FFBE if name in root_names]

    print('== 동기화 ==', flush=True)
    print(f'푸시 예정 그림 {len(art_bad)}개 / mst {len(mst_bad)}개', flush=True)
    print('기기에만 있음:', flush=True)
    print('  mst_ko:', ', '.join(mst_only) if mst_only else '없음', flush=True)
    print('  ffbe 레거시(미참조):', ', '.join(legacy) if legacy else '없음', flush=True)
    if art_extra:
        extra_list = OUT / 'dev_install_device_only_art.txt'
        extra_list.write_text('\n'.join(art_extra) + '\n', encoding='utf-8')
        print(f'  art(맵 미참조) {len(art_extra)}개 (삭제하지 않음, 전체 목록 {extra_list})', flush=True)
    else:
        print('  art(맵 미참조): 없음', flush=True)

    if args.dry_run:
        for name, src in list(art_bad.items())[:10]:
            print(f'  push {src} -> {DEVICE_FFBE}art/{name}', flush=True)
        if len(art_bad) > 10:
            print(f'  ... 외 {len(art_bad) - 10}개', flush=True)
        print(f'남은 불일치(그림 {len(art_bad)} / mst {len(mst_bad)}) - dry-run이라 푸시하지 않음', flush=True)
        return

    if art_bad:
        stage = OUT / 'dev_install_art'
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir(parents=True)
        for name, src in art_bad.items():
            shutil.copyfile(src, stage / name)
        adb(args.serial, 'push', *sorted(str(p) for p in stage.glob('*.png')), DEVICE_FFBE + 'art/')
    if mst_bad:
        push_mst(args.serial, mst_bad)

    # 확인: 방금 푸시한 항목만 다시 해시해 남은 불일치가 0인지 본다.
    remaining_art = remaining_mst = 0
    if art_bad:
        after = parse_sha256sum(shell(args.serial, 'sha256sum ' + ' '.join(
            f'{DEVICE_FFBE}art/{name}' for name in art_bad) + ' 2>/dev/null', strict=False))
        remaining_art = sum(1 for name, src in art_bad.items() if after.get(name) != sha256_file(src))
    if mst_bad:
        after = parse_sha256sum(shell(args.serial, 'sha256sum ' + ' '.join(
            f'{DEVICE_FFBE}mst_ko/{name}' for name in mst_bad) + ' 2>/dev/null', strict=False))
        remaining_mst = sum(1 for name, src in mst_bad.items() if after.get(name) != sha256_file(src))
    print(f'남은 불일치: 그림 {remaining_art} / mst {remaining_mst}', flush=True)
    print('설치된 versionCode(확인):', installed_version(args.serial), flush=True)
    if remaining_art or remaining_mst:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
