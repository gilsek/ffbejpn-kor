"""Android fresh-install CoW CPK fix: build asset bundling, boot seeding, native guard."""
from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / 'build'
SRC = ROOT / 'build/static_patch/src'
COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'
ORIG_COW_CPK_SHA256 = '8ba3e42c56f2a18144028be189bc537ee293a4fe92cab30d129833c3677813b1'
COW_CPK_SIZE = 24526848
COW_CPK_SHA256 = '47c4d07bb50dbc6f534008c07e9fda56303fe817053fc452b2034afa65287fa0'


def _load_build():
    if str(BUILD) not in sys.path:
        sys.path.insert(0, str(BUILD))
    import jp_offline_build as B
    return B


def _main_repo():
    import os
    common = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--git-common-dir'],
                            capture_output=True, text=True, check=True).stdout.strip()
    return Path(common if os.path.isabs(common) else ROOT / common).resolve().parent


def test_tfa_cow_cpk_ko_patched_384_entries():
    assert COW_CPK.is_file()
    raw = COW_CPK.read_bytes()
    assert len(raw) == COW_CPK_SIZE
    assert hashlib.sha256(raw).hexdigest() == COW_CPK_SHA256
    if str(BUILD) not in sys.path:
        sys.path.insert(0, str(BUILD))
    import port_gl_units as pgu
    _hdr, members, _body = pgu.read_cpk(raw)
    assert len(members) == 384


def test_bundle_cow_cpk_copies_asset_and_marks_stored():
    B = _load_build()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / 'apktool.yml').write_text(
            'version: 3.0.3\ndoNotCompress:\n- png\n- assets/cpk/common.cpk\n', encoding='utf-8')
        src = work / 'src_tfa_cow.cpk'
        src.write_bytes(b'CPK test payload')
        dst = B.bundle_cow_cpk(work, src)
        assert dst == work / 'assets/cpk/tfa_cow.cpk'
        assert dst.read_bytes() == b'CPK test payload'
        text = (work / 'apktool.yml').read_text(encoding='utf-8')
        assert text.count('- assets/cpk/tfa_cow.cpk') == 1
        B.bundle_cow_cpk(work, src)
        text = (work / 'apktool.yml').read_text(encoding='utf-8')
        assert text.count('- assets/cpk/tfa_cow.cpk') == 1


def test_android_boot_seeds_cow_cpk_gated_and_atomic():
    du = (ROOT / 'build/android_runtime/src/com/exvius/local/DataUpdates.java').read_text(encoding='utf-8')
    assert 'private static final String COW_CPK_ASSET = "cpk/tfa_cow.cpk";' in du
    assert 'private static final String COW_CPK_NAME = "tfa_cow.cpk";' in du
    assert 'try { seedCowCpk(appContext); } catch (Throwable ignored) {}' in du
    init = du.split('static synchronized void initialize(Context context) {', 1)[1][:1200]
    assert 'seedCowCpk(appContext)' in init
    seed = du.split('public static boolean seedCowCpk(Context context) {', 1)[1].split('\n    }', 1)[0]
    assert 'openFd(COW_CPK_ASSET)' in seed
    assert 'target.length() == length' in seed
    assert 'CowCpkSeed.copyIfChanged' in seed
    assert 'COW_CPK_NAME + ".ver"' in seed
    assert 'haveStamp.equals(stamp)' in seed
    assert 'versionCode + ":" + info.lastUpdateTime' in seed
    assert 'write(stampFile, stamp)' in seed

    B = _load_build()
    assert 'CowCpkSeed.java' in B.RUNTIME_CLASSES
    b = (BUILD / 'build_release_apk.py').read_text(encoding='utf-8')
    assert "assets/cpk/tfa_cow.cpk" in b
    assert 'ZIP_STORED' in b

    # Move the pure copy/rename helper into a temporary JVM harness and exercise it.
    src = ROOT / 'build/android_runtime/src/com/exvius/local/CowCpkSeed.java'
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        pkg = tmp / 'src/com/exvius/local'
        pkg.mkdir(parents=True)
        (pkg / 'CowCpkSeed.java').write_text(src.read_text(encoding='utf-8'), encoding='utf-8')
        (pkg / 'SeedCheck.java').write_text('''package com.exvius.local;
import java.io.*;
import java.nio.file.*;
public final class SeedCheck {
  static void check(boolean v, String m) { if (!v) throw new AssertionError(m); }
  public static void main(String[] a) throws Exception {
    File dir = new File(a[0]);
    check(CowCpkSeed.copyIfChanged(new ByteArrayInputStream("BBBB".getBytes()), 4, dir, "tfa_cow.cpk"), "first copy");
    check(new String(Files.readAllBytes(new File(dir, "tfa_cow.cpk").toPath())).equals("BBBB"), "content");
    check(!CowCpkSeed.copyIfChanged(new ByteArrayInputStream("CCCC".getBytes()), 4, dir, "tfa_cow.cpk"), "same-size skip");
    check(new String(Files.readAllBytes(new File(dir, "tfa_cow.cpk").toPath())).equals("BBBB"), "kept existing");
    check(CowCpkSeed.copyIfChanged(new ByteArrayInputStream("EEEE".getBytes()), 4, dir, "tfa_cow.cpk", true), "stamp change same-size reseed");
    check(new String(Files.readAllBytes(new File(dir, "tfa_cow.cpk").toPath())).equals("EEEE"), "reseeded same size");
    Files.write(new File(dir, "tfa_cow.cpk.123.tmp").toPath(), "XXXX".getBytes());
    Files.write(new File(dir, "tfa_cow.cpk.456.tmp").toPath(), "YYYY".getBytes());
    Files.write(new File(dir, "tfa_cow.cpk.part").toPath(), "ZZZZZZ".getBytes());
    check(CowCpkSeed.copyIfChanged(new ByteArrayInputStream("FF".getBytes()), 2, dir, "tfa_cow.cpk"), "copy cleans leftovers");
    check(!new File(dir, "tfa_cow.cpk.123.tmp").exists(), "tmp1 cleaned");
    check(!new File(dir, "tfa_cow.cpk.456.tmp").exists(), "tmp2 cleaned");
    check(!new File(dir, "tfa_cow.cpk.part").exists(), "fixed part cleaned");
    check(new String(Files.readAllBytes(new File(dir, "tfa_cow.cpk").toPath())).equals("FF"), "new content");
    check(CowCpkSeed.copyIfChanged(new ByteArrayInputStream("DDDDDD".getBytes()), 6, dir, "tfa_cow.cpk"), "size change overwrite");
    check(new String(Files.readAllBytes(new File(dir, "tfa_cow.cpk").toPath())).equals("DDDDDD"), "overwritten");
    boolean threw = false;
    try { CowCpkSeed.copyIfChanged(new ByteArrayInputStream("XYZ".getBytes()), 7, dir, "tfa_cow.cpk"); }
    catch (IOException e) { threw = true; }
    check(threw, "truncated stream rejected");
    check(new String(Files.readAllBytes(new File(dir, "tfa_cow.cpk").toPath())).equals("DDDDDD"), "old intact");
    check(!new File(dir, "tfa_cow.cpk.tmp").exists(), "tmp cleaned");
  }
}''', encoding='utf-8')
        cls = tmp / 'cls'
        cls.mkdir()
        subprocess.run(['javac', '-encoding', 'UTF-8', '-d', str(cls),
                        str(pkg / 'CowCpkSeed.java'), str(pkg / 'SeedCheck.java')], check=True)
        files = tmp / 'files'
        files.mkdir()
        subprocess.run(['java', '-cp', str(cls), 'com.exvius.local.SeedCheck', str(files)], check=True)


def test_native_cow_cpk_ready_guard():
    cow = (SRC / 'jp_cow.c').read_text(encoding='utf-8')
    assert 'static int g_cow_cpk_ready;' in cow
    assert 'g_cow_bound_loader' not in cow
    assert 'name + ".part"' in (ROOT / 'build/android_runtime/src/com/exvius/local/CowCpkSeed.java').read_text(encoding='utf-8')
    bind = cow.split('void *exvkr_cow_bind_res(void) {', 1)[1].split('\n}', 1)[0]
    assert 'bind_res: tfa_cow.cpk missing at %s' in bind
    assert bind.index('!exvkr_file_exists(cpk_path)') < bind.index('cow_bind_cpk(loader, cpk_path)')
    assert 'g_cow_cpk_ready = 1;' in bind
    load = cow.split('static void cow_top_load_files(void *self) {', 1)[1].split('\n}\n', 1)[0]
    assert load.index('exvkr_cow_bind_res()') < load.index('if (!g_cow_cpk_ready)')
    assert 'loadFiles: tfa_cow.cpk missing -> skip tfa layout to avoid NULL loadLayout crash' in load

    rfm = (SRC / 'jp_cow_rfm.inc').read_text(encoding='utf-8')
    import re
    for fn in ('cow_rfm_load_files', 'cow_rfm_rwd_load', 'cow_rfm_fortuna_load', 'cow_rfm_result_load',
               'cow_dvr_tfa_atlas_load', 'cow_rfm_morale_load'):
        m = re.search(r'static void ' + fn + r'\([^)]*\)\s*\{', rfm)
        assert m, fn
        body = rfm[m.end():].split('\n}\n', 1)[0]
        assert 'exvkr_cow_bind_res();' in body, fn
        assert body.index('exvkr_cow_bind_res();') < body.index('if (!g_cow_cpk_ready)'), fn
    mdc = (SRC / 'jp_cow_md_c.inc').read_text(encoding='utf-8')
    for fn in ('cow_mdc_load_files', 'cow_mdc_popup_load'):
        body = mdc.split('static void ' + fn + '(void *self) {', 1)[1].split('\n}\n', 1)[0]
        assert body.index('exvkr_cow_bind_res();') < body.index('if (!g_cow_cpk_ready)')
