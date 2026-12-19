import hashlib
import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

repo = Path.cwd()
sys.path.insert(0, str(repo / 'build/static_patch'))
sys.path.insert(0, str(repo / 'build'))
import build_static_patch as bsp
import rename_package as rp

OVERLAY = ('jp_cow_ui.py', 'jp_equip_grow.py', 'jp_unit_fixes.py', 'fortuna_rewards.json',
           # r7u60: jp_cow_ui reads both at runtime (season names / tier-5
           # true names); pin the repo copies instead of inheriting stale
           # base-APK entries (the base app.imy already carries both files).
           'gl_cow_rewards.json', 'gl_battle_text_ko.json')
STAMP = tuple(time.gmtime()[:6])


def sha(b):
    return hashlib.sha256(b).hexdigest()


def verify(apk, libgame, shim):
    z = zipfile.ZipFile(apk)
    bad = []
    for name, want in (('lib/arm64-v8a/libgame.so', sha(libgame)), ('lib/arm64-v8a/libexvkr.so', sha(shim))):
        got = sha(z.read(name))
        if got != want:
            bad.append(name + ' ' + got + ' != ' + want)
    imy_raw = z.read('assets/chaquopy/app.imy')
    if json.loads(z.read('assets/chaquopy/build.json'))['assets']['app.imy'] != hashlib.sha1(imy_raw).hexdigest():
        bad.append('assets/chaquopy/build.json app.imy sha1 mismatch')
    imy = zipfile.ZipFile(io.BytesIO(imy_raw))
    for name in OVERLAY:
        want = sha((repo / 'build/engine_overlay' / name).read_bytes())
        got = sha(imy.read(name)) if name in imy.namelist() else 'missing'
        if got != want:
            bad.append('app.imy:' + name + ' ' + got + ' != ' + want)
    if bad:
        raise SystemExit('VERIFY FAILED ' + str(apk) + '\n' + '\n'.join(bad))
    print('VERIFIED', apk.name, 'libgame', sha(libgame)[:16], 'libexvkr', sha(shim)[:16],
          'overlay', ' '.join(n + '=' + sha(imy.read(n))[:16] for n in OVERLAY))


if len(sys.argv) > 1 and sys.argv[1] == '--verify':
    verify(Path(sys.argv[2]), (repo / 'build/out/static_patch/libgame.so').read_bytes(),
           (repo / 'build/out/static_patch/libexvkr.so').read_bytes())
    raise SystemExit(0)

src_apk = Path(sys.argv[1])
dst_apk = Path(sys.argv[2])
libgame = Path(sys.argv[3]).read_bytes()
shim = Path(sys.argv[4]).read_bytes()

zin = zipfile.ZipFile(src_apk)
imy_in = zipfile.ZipFile(io.BytesIO(zin.read('assets/chaquopy/app.imy')))
present = set(imy_in.namelist())
buf = io.BytesIO()
with zipfile.ZipFile(buf, 'w') as imy_out:
    for info in imy_in.infolist():
        if info.filename in OVERLAY:
            continue
        imy_out.writestr(info, imy_in.read(info.filename))
    for name in OVERLAY:
        if name not in present and name != 'fortuna_rewards.json':
            raise SystemExit('base APK app.imy lacks ' + name)
        imy_out.writestr(zipfile.ZipInfo(name, date_time=STAMP), (repo / 'build/engine_overlay' / name).read_bytes(),
                         compress_type=zipfile.ZIP_DEFLATED)
imy = buf.getvalue()
bj = json.loads(zin.read('assets/chaquopy/build.json'))
bj['assets']['app.imy'] = hashlib.sha1(imy).hexdigest()

unsigned = dst_apk.with_suffix('.unsigned.apk')
aligned = dst_apk.with_suffix('.aligned.apk')
with zipfile.ZipFile(unsigned, 'w') as zout:
    for info in zin.infolist():
        if info.filename.startswith('META-INF/') or info.filename == 'stamp-cert-sha256':
            continue
        data = zin.read(info.filename)
        if info.filename == 'assets/chaquopy/app.imy':
            data = imy
        elif info.filename == 'assets/chaquopy/build.json':
            data = json.dumps(bj, indent=4).encode('utf-8')
        elif info.filename == 'AndroidManifest.xml':
            data = bytes(rp.set_version_code(data, 999))
        elif info.filename == 'lib/arm64-v8a/libgame.so':
            data = libgame
        elif info.filename == 'lib/arm64-v8a/libexvkr.so':
            data = shim
        zout.writestr(info, data)
subprocess.run([str(bsp.BUILD_TOOLS / 'zipalign.exe'), '-f', '-P', '16', '4', str(unsigned), str(aligned)], check=True)
if not os.environ.get('EXVIUS_KR_KS_PASS'):
    raise SystemExit('EXVIUS_KR_KS_PASS is not set')
subprocess.run([str(bsp.BUILD_TOOLS / 'apksigner.bat'), 'sign', '--ks', str(bsp.RELEASE_KS), '--ks-key-alias',
                bsp.RELEASE_ALIAS, '--ks-pass', 'env:EXVIUS_KR_KS_PASS', '--out', str(dst_apk), str(aligned)],
               check=True)
unsigned.unlink()
aligned.unlink()
verify(dst_apk, libgame, shim)
print('APK', dst_apk, 'versionCode', rp.get_version_code(zipfile.ZipFile(dst_apk).read('AndroidManifest.xml')),
      'imy', bj['assets']['app.imy'][:12])
