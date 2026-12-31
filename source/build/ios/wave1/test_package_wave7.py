"""Wave 7 packaging regressions that run without macOS tooling or devices."""
import datetime
import json
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import package_wave7 as pkg


class RedactTests(unittest.TestCase):
    def test_secret_patterns_and_variants(self):
        udid = '00008030-001A2B3C4D5E6F70'
        text = (f'udid={udid} lower={udid.lower()} bare={udid.replace("-", "")} '
                'sha=0123456789abcdef0123456789abcdef01234567 '
                'cert=Apple Development: Some Person (ABCDE12345) '
                'pass=Hunter2Secret')
        redacted = pkg._redact(text, ('Hunter2Secret', udid))
        self.assertNotIn('Hunter2Secret', redacted)
        self.assertNotIn('hunter2secret', redacted.lower())
        self.assertNotIn(udid, redacted)
        self.assertNotIn(udid.replace('-', ''), redacted)
        self.assertNotIn('0123456789abcdef0123456789abcdef01234567', redacted)
        self.assertNotIn('Some Person', redacted)
        self.assertIn('MASKED', redacted)

    def test_hex_secret_variants_hyphenated_standard_forms_masked(self):
        hex24 = '00112233445566778899AABB'
        hex32 = '00112233445566778899AABBCCDDEEFF'
        text24 = f'h24={hex24[:8]}-{hex24[8:]} bare24={hex24}'
        text32 = (f'h32={hex32[:8]}-{hex32[8:12]}-{hex32[12:16]}-'
                  f'{hex32[16:20]}-{hex32[20:]} bare32={hex32}')
        r24 = pkg._redact(text24, (hex24,))
        r32 = pkg._redact(text32, (hex32,))
        self.assertNotIn(hex24[:8], r24)
        self.assertNotIn(hex24[8:], r24)
        self.assertNotIn(hex32[:8], r32)
        self.assertNotIn(hex32[20:], r32)
        self.assertEqual(r24, f'h24=MASKED bare24=MASKED')
        self.assertEqual(r32, f'h32=MASKED bare32=MASKED')


class ZipVerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = self.root / 'Test.app'
        self.app.mkdir()
        (self.app / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': pkg.BUNDLE}))

    def _make_ipa(self, extra=()):
        ipa = self.root / 'out.ipa'
        extra = list(extra)
        if not any(name == 'Payload/Test.app/Info.plist' for name, _ in extra):
            extra.insert(0, ('Payload/Test.app/Info.plist',
                             plistlib.dumps({'CFBundleIdentifier': pkg.BUNDLE})))
        with zipfile.ZipFile(ipa, 'w') as zf:
            for name, data in extra:
                zf.writestr(name, data)
        return ipa

    def test_forbidden_directory_entry_rejected(self):
        ipa = self._make_ipa([('Payload/Test.app/__MACOSX/', b'')])
        with self.assertRaises(RuntimeError):
            pkg.verify_adhoc_ipa(ipa, self.app)

    def test_privacy_in_entry_and_info_plist_rejected(self):
        for extra in (
            [('Payload/Test.app/user@gmail.com', b'')],
            [('Payload/Test.app/Info.plist',
              plistlib.dumps({'CFBundleIdentifier': pkg.BUNDLE,
                              'Path': '/Users/USER/Library'}))],
            [('Payload/Test.app/embedded.mobileprovision', b'')],
        ):
            ipa = self._make_ipa(extra)
            with self.assertRaises(RuntimeError):
                pkg.verify_adhoc_ipa(ipa, self.app)

    def test_all_signables_checked(self):
        nested = self.app / 'Frameworks'
        nested.mkdir()
        dylib = nested / 'libexample.dylib'
        dylib.write_bytes(b'dex')
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            if cmd[:2] == ['codesign', '-dv']:
                out = b'Signature=adhoc\nTeamIdentifier=not set\n'
                return SimpleNamespace(returncode=0, stdout=b'', stderr=out)
            return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

        ipa = self._make_ipa([
            ('Payload/Test.app/engine_app/a.py', 'X = 1\n'),
            ('Payload/Test.app/engine_app/b.py', 'from a import X\n'),
        ])
        with patch.object(pkg, 'run', side_effect=fake_run):
            pkg.verify_adhoc_ipa(ipa, self.app)
        checked = [cmd[-1] for cmd in calls if cmd[:2] == ['codesign', '-dv']]
        self.assertEqual(set(checked), {str(self.app), str(dylib)})
        self.assertEqual(sum(1 for cmd in calls if '--entitlements' in cmd), 2)

        def bad_run(cmd, **kwargs):
            if cmd[-1] == str(dylib) and cmd[:2] == ['codesign', '-dv']:
                return SimpleNamespace(returncode=0, stdout=b'',
                                       stderr=b'Signature=adhoc\nTeamIdentifier=TEAM123456\n')
            return fake_run(cmd, **kwargs)

        with patch.object(pkg, 'run', side_effect=bad_run):
            with self.assertRaises(RuntimeError):
                pkg.verify_adhoc_ipa(ipa, self.app)

    def test_appex_requires_dedicated_entitlements(self):
        appex = self.app / 'PlugIns/Widget.appex'
        appex.mkdir(parents=True)
        with self.assertRaises(RuntimeError):
            pkg._collect_signables(self.app)


class DeviceAndProfileTests(unittest.TestCase):
    def test_selected_device_filters_non_ios_platform(self):
        devices = [
            {'identifier': 'tv', 'connectionProperties': {'pairingState': 'paired', 'tunnelState': 'connected'},
             'hardwareProperties': {'platform': 'tvOS', 'udid': 'UDID-TV'},
             'deviceProperties': {'name': 'Living Room'}},
            {'identifier': 'phone', 'connectionProperties': {'pairingState': 'paired', 'tunnelState': 'connected'},
             'hardwareProperties': {'platform': 'iOS', 'udid': 'UDID-IOS'},
             'deviceProperties': {'name': 'Phone'}},
        ]

        def fake_run(cmd, **kwargs):
            out = Path(cmd[cmd.index('--json-output') + 1])
            out.write_text(json.dumps({'result': {'devices': devices}}), encoding='utf8')
            return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

        with patch.object(pkg, 'run', side_effect=fake_run):
            self.assertEqual(pkg._selected_device(None), ('UDID-IOS', 'phone', 'Phone'))
            self.assertEqual(pkg._selected_device('Phone'), ('UDID-IOS', 'phone', 'Phone'))

    def test_selected_device_marketing_name_fallback_and_missing_name(self):
        devices = [
            {'identifier': 'phone1', 'connectionProperties': {'pairingState': 'paired', 'tunnelState': 'connected'},
             'hardwareProperties': {'platform': 'iOS', 'udid': 'UDID-1', 'marketingName': 'Owner Private iPhone'},
             'deviceProperties': {}},
        ]

        def fake_run(cmd, **kwargs):
            out = Path(cmd[cmd.index('--json-output') + 1])
            out.write_text(json.dumps({'result': {'devices': devices}}), encoding='utf8')
            return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

        with patch.object(pkg, 'run', side_effect=fake_run):
            self.assertEqual(pkg._selected_device('Owner Private iPhone'),
                             ('UDID-1', 'phone1', 'Owner Private iPhone'))

    def test_dev_sign_masks_device_name_in_run_secrets(self):
        seen = []
        orig_redact = pkg._redact

        def fake_run(cmd, **kwargs):
            seen.append((cmd, kwargs.get('secrets', ())))
            if cmd[0] == 'security':
                return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')
            return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / 'Test.app'
            app.mkdir()
            with patch.object(pkg, '_keychain_password', return_value='pw'), \
                    patch.object(pkg, '_valid_identities', return_value={'A' * 40: 'Apple Development: Test (TEAMGOOD12)'}), \
                    patch.object(pkg, '_selected_device', return_value=('UDID-1', 'phone1', 'Owner Private iPhone')), \
                    patch.object(pkg, '_select_profile', return_value=(Path(td) / 'p.mobileprovision', 'A' * 40, {'get-task-allow': True}, 'TEAMGOOD12')), \
                    patch.object(pkg, 'clean_payload'), \
                    patch.object(pkg, 'strip_mobileprovision'), \
                    patch.object(pkg, 'xattr_cr'), \
                    patch.object(pkg.shutil, 'copyfile'), \
                    patch.object(pkg, 'unlock_keychain'), \
                    patch.object(pkg, '_collect_signables', return_value=[]), \
                    patch.object(pkg, 'run', side_effect=fake_run):
                _, identifier, secrets = pkg.dev_sign(app, Path(td) / 'keychain', 'Owner Private iPhone')
        self.assertEqual(identifier, 'phone1')
        self.assertIn('Owner Private iPhone', secrets)
        self.assertIn('UDID-1', secrets)
        codesign_secrets = [s for cmd, s in seen if cmd[0] == 'codesign']
        self.assertTrue(codesign_secrets)
        for s in codesign_secrets:
            self.assertIn('Owner Private iPhone', s)
            self.assertEqual(orig_redact('error on Owner Private iPhone failed', s),
                             'error on MASKED failed')
        # install_once must mask the device name in printed log output
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with patch.object(pkg, 'run', return_value=SimpleNamespace(
                returncode=0, stdout=b'installed on Owner Private iPhone', stderr=b'')):
            with redirect_stdout(buf):
                pkg.install_once(Path('/tmp/App.app'), identifier, secrets=secrets)
        self.assertNotIn('Owner Private iPhone', buf.getvalue())
        self.assertIn('MASKED', buf.getvalue())

    def test_profile_skips_team_mismatch_and_bad_blob(self):
        now = datetime.datetime.now(datetime.timezone.utc)
        expires = now + datetime.timedelta(days=30)
        cert = b'fake-certificate'
        import hashlib
        digest = hashlib.sha1(cert).hexdigest().upper()
        identities = {digest: 'Apple Development: Test (TEAMGOOD12)'}
        with tempfile.TemporaryDirectory() as td:
            profiles = Path(td)
            bad = profiles / 'A.mobileprovision'
            bad.write_bytes(b'bad')
            mismatch = profiles / 'B.mobileprovision'
            mismatch.write_bytes(b'mismatch')
            good = profiles / 'C.mobileprovision'
            good.write_bytes(b'good')
            blobs = {
                str(bad): b'not a plist',
                str(mismatch): plistlib.dumps({
                    'ExpirationDate': expires,
                    'ProvisionedDevices': ['UDID-IOS'],
                    'TeamIdentifier': ['TEAMOTHER1'],
                    'DeveloperCertificates': [cert],
                    'Entitlements': {'application-identifier': 'TEAMGOOD12.*',
                                     'com.apple.developer.team-identifier': 'TEAMOTHER1'},
                }),
                str(good): plistlib.dumps({
                    'ExpirationDate': expires,
                    'ProvisionedDevices': ['UDID-IOS'],
                    'TeamIdentifier': ['TEAMGOOD12'],
                    'DeveloperCertificates': [cert],
                    'Entitlements': {'application-identifier': 'TEAMGOOD12.*',
                                     'com.apple.developer.team-identifier': 'TEAMGOOD12'},
                }),
            }

            def fake_run(cmd, **kwargs):
                path = cmd[cmd.index('-i') + 1]
                return SimpleNamespace(returncode=0, stdout=blobs[path], stderr=b'')

            with patch.object(pkg, 'run', side_effect=fake_run):
                profile, returned_digest, concrete, team = pkg._select_profile(
                    profiles, identities, 'UDID-IOS')
        self.assertEqual(profile, good)
        self.assertEqual(returned_digest, digest)
        self.assertEqual(concrete['application-identifier'], 'TEAMGOOD12.' + pkg.BUNDLE)
        self.assertEqual(team, 'TEAMGOOD12')


class RunAndInstallTests(unittest.TestCase):
    def test_run_defaults_and_redacts_failure(self):
        captured = {}

        def fake_subprocess(cmd, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(returncode=1, stdout=b'', stderr=b'token=secret-value')

        with patch.object(pkg.subprocess, 'run', side_effect=fake_subprocess):
            with self.assertRaises(RuntimeError) as ctx:
                pkg.run(['x'], secrets=('secret-value',))
        self.assertEqual(captured['timeout'], 120)
        self.assertNotIn('secret-value', str(ctx.exception))

    def test_run_timeout_chains_suppressed(self):
        timeout = pkg.subprocess.TimeoutExpired(['x', 'secret-arg'], 5)
        with patch.object(pkg.subprocess, 'run', side_effect=timeout):
            with self.assertRaises(RuntimeError) as ctx:
                pkg.run(['x'], timeout=5, secrets=('secret-arg',))
        self.assertIsNone(ctx.exception.__cause__)
        self.assertTrue(ctx.exception.__suppress_context__)
        self.assertNotIn('secret-arg', str(ctx.exception))

    def test_install_once_passes_timeout_and_never_launches(self):
        recorded = {}

        def fake_run(cmd, **kwargs):
            recorded['cmd'] = cmd
            recorded['timeout'] = kwargs.get('timeout')
            return SimpleNamespace(returncode=0, stdout=b'ok', stderr=b'')

        with patch.object(pkg, 'run', side_effect=fake_run):
            pkg.install_once(Path('/tmp/App.app'), 'device-id', secrets=('device-id',))
        self.assertEqual(recorded['timeout'], 300)
        self.assertNotIn('launch', recorded['cmd'])
        self.assertNotIn('--launch', recorded['cmd'])

    def test_package_adhoc_verify_failure_leaves_output_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = root / 'Test.app'
            app.mkdir()
            work = root / 'work'
            work.mkdir()
            output = root / 'out' / 'result.ipa'

            def fake_package_ipa(payload_root, staged, announce=True):
                self.assertFalse(announce)
                staged.write_bytes(b'staged-ipa')
                return staged

            common = [
                patch.object(pkg, 'strip_mobileprovision'),
                patch.object(pkg, 'clean_payload'),
                patch.object(pkg, 'xattr_cr'),
                patch.object(pkg, '_collect_signables', return_value=[]),
                patch.object(pkg, 'run'),
                patch.object(pkg, 'package_ipa', side_effect=fake_package_ipa),
            ]

            class _Ctx:
                def __enter__(self_inner):
                    for p in common:
                        p.start()
                    return self_inner

                def __exit__(self_inner, *exc):
                    for p in reversed(common):
                        p.stop()

            with _Ctx(), patch.object(pkg, 'verify_adhoc_ipa', side_effect=RuntimeError('verify failed')):
                with self.assertRaises(RuntimeError):
                    pkg.package_adhoc(app, output, work)
            self.assertFalse(output.exists())
            self.assertFalse(output.parent.exists())

            # Existing output must not be overwritten or polluted on verify failure.
            output.parent.mkdir(parents=True)
            output.write_bytes(b'previous-good-ipa')
            with _Ctx(), patch.object(pkg, 'verify_adhoc_ipa', side_effect=RuntimeError('verify failed')):
                with self.assertRaises(RuntimeError):
                    pkg.package_adhoc(app, output, work)
            self.assertEqual(output.read_bytes(), b'previous-good-ipa')
            self.assertEqual([p.name for p in output.parent.iterdir()], ['result.ipa'])

    def test_main_refuses_unexpected_probe_workdir(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / 'root'
            out = Path(td) / 'out'
            root.mkdir()
            out.mkdir()
            unsafe = Path(td) / 'notprobe' / 'Payload' / 'Test.app'
            unsafe.mkdir(parents=True)
            with patch.object(pkg, 'check_base_ipa'), \
                    patch.object(pkg, 'build', return_value=unsafe):
                with self.assertRaises(RuntimeError):
                    pkg.main([str(root), str(out), '--base-ipa', str(root)])
            self.assertTrue(unsafe.parent.parent.exists())


LEGACY_WAVE7_IPA = (Path(__file__).resolve().parents[3] / 'build' / 'out' / 'release_apk'
                    / 'v0.3.0' / 'ExviusKR-v0.3.0.ipa')


class EngineImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _engine_ipa(self, files):
        ipa = self.root / 'engine.ipa'
        with zipfile.ZipFile(ipa, 'w') as zf:
            for name, text in files.items():
                zf.writestr(f'Payload/Test.app/engine_app/{name}', text)
        return ipa

    def test_missing_local_import_rejected(self):
        ipa = self._engine_ipa({
            'jp_fast_index.py': 'def rows(path):\n    return []\n',
            'jp_korean.py': ('def digest():\n'
                             '    from jp_fast_index import module_code_digest\n'
                             '    return module_code_digest(__file__)\n'),
        })
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ipa)
        self.assertIn('Missing local engine_app imports:', str(ctx.exception))
        self.assertIn('module_code_digest', str(ctx.exception))

    def test_syntax_error_rejected(self):
        ipa = self._engine_ipa({'broken.py': 'def nope(:\n    pass\n'})
        with self.assertRaises(RuntimeError):
            pkg.verify_engine_imports(ipa)

    def test_star_reexport_satisfies_local_import(self):
        ipa = self._engine_ipa({
            'mod_a.py': 'X = 1\nclass Y:\n    pass\n',
            'mod_b.py': 'from mod_a import *\n',
            'mod_c.py': 'from mod_b import X, Y\n',
        })
        self.assertEqual(pkg.verify_engine_imports(ipa), 2)

    def test_reports_three_missing_imports(self):
        ipa = self._engine_ipa({
            'jp_fast_index.py': 'def rows(path):\n    return []\n',
            'a.py': 'from jp_fast_index import module_code_digest\n',
            'b.py': 'def f():\n    return __import__("jp_fast_index", fromlist=["x"])\n\nfrom jp_fast_index import module_code_digest\n',
            'c.py': 'if True:\n    from jp_fast_index import module_code_digest\n',
        })
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ipa)
        self.assertEqual(str(ctx.exception).count('jp_fast_index.module_code_digest'), 3)

    def test_empty_engine_app_rejected(self):
        ipa = self._engine_ipa({})
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ipa)
        self.assertIn('No Python modules found in engine_app', str(ctx.exception))

    def test_no_local_imports_checked_rejected(self):
        ipa = self._engine_ipa({'standalone.py': 'VALUE = 1\n'})
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ipa)
        self.assertIn('No local engine_app imports checked', str(ctx.exception))

    def test_package_submodule_import_allowed(self):
        ipa = self._engine_ipa({
            'pkg/__init__.py': '',
            'pkg/sub.py': 'def ok():\n    return 1\n',
            'use.py': 'from pkg import sub\n',
        })
        self.assertEqual(pkg.verify_engine_imports(ipa), 1)

    def test_relative_import_missing_rejected(self):
        ipa = self._engine_ipa({
            'pkg/__init__.py': 'from .sub import missing\n',
            'pkg/sub.py': 'VALUE = 1\n',
        })
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ipa)
        self.assertIn('pkg.sub.missing', str(ctx.exception))

    def test_relative_import_ok_passes(self):
        ipa = self._engine_ipa({
            'pkg/__init__.py': 'from .sub import ok\nfrom . import sub\n',
            'pkg/sub.py': 'def ok():\n    return 1\n',
        })
        self.assertEqual(pkg.verify_engine_imports(ipa), 2)

    def test_invalid_utf8_module_rejected(self):
        ipa = self._engine_ipa({'broken.py': b'\xff\xfe def f():\n    pass\n'})
        with self.assertRaises(RuntimeError):
            pkg.verify_engine_imports(ipa)

    def test_annotation_without_value_not_exported(self):
        ipa = self._engine_ipa({
            'a.py': 'x: int\n',
            'b.py': 'from a import x\n',
        })
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ipa)
        self.assertIn('a.x', str(ctx.exception))

    def test_for_with_bindings_exported(self):
        ipa = self._engine_ipa({
            'a.py': ('for item in []:\n    pass\n'
                     'with open("x") as handle:\n    pass\n'),
            'b.py': 'from a import item, handle\n',
        })
        self.assertEqual(pkg.verify_engine_imports(ipa), 2)

    def test_private_name_not_star_exported(self):
        ipa = self._engine_ipa({
            'a.py': '_hidden = 1\npublic = 2\n',
            'b.py': 'from a import *\n',
            'c.py': 'from b import _hidden\n',
        })
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ipa)
        self.assertIn('b._hidden', str(ctx.exception))

    def test_static_all_controls_star_export(self):
        ipa = self._engine_ipa({
            'a.py': 'value = 1\n_kept = 2\n__all__ = ["_kept"]\n',
            'b.py': 'from a import *\n',
            'c.py': 'from b import _kept\n',
        })
        self.assertEqual(pkg.verify_engine_imports(ipa), 1)

    def test_top_level_relative_import_rejected(self):
        ipa = self._engine_ipa({
            'other.py': 'x = 1\n',
            'consumer.py': 'from .other import x\n',
        })
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ipa)
        self.assertIn('.other', str(ctx.exception))

    def test_relative_import_beyond_package_rejected(self):
        for files in (
            {'other.py': 'x = 1\n',
             'pkg/__init__.py': '',
             'pkg/mod.py': 'from ..other import x\n'},
            {'pkg/__init__.py': 'from .nonexistent import x\n'},
        ):
            ipa = self._engine_ipa(files)
            with self.assertRaises(RuntimeError):
                pkg.verify_engine_imports(ipa)

    def test_package_submodule_star_not_propagated(self):
        direct = self._engine_ipa({
            'pkg/__init__.py': '',
            'pkg/sub.py': 'VALUE = 1\n',
            'use.py': 'from pkg import sub\n',
        })
        self.assertEqual(pkg.verify_engine_imports(direct), 1)
        indirect = self._engine_ipa({
            'pkg/__init__.py': '',
            'pkg/sub.py': 'VALUE = 1\n',
            'consumer.py': 'from pkg import *\n',
            'use.py': 'from consumer import sub\n',
        })
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(indirect)
        self.assertIn('consumer.sub', str(ctx.exception))

    def test_all_mutation_falls_back_and_ghost_filtered(self):
        augmented = self._engine_ipa({
            'a.py': 'a = 1\nb = 2\n__all__ = ["a"]\n__all__ += ["b"]\n',
            'consumer.py': 'from a import *\n',
            'use.py': 'from consumer import a, b\n',
        })
        self.assertEqual(pkg.verify_engine_imports(augmented), 2)
        ghost = self._engine_ipa({
            'a.py': 'a = 1\n__all__ = ["ghost"]\n',
            'consumer.py': 'from a import *\n',
            'use.py': 'from consumer import ghost\n',
        })
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(ghost)
        self.assertIn('consumer.ghost', str(ctx.exception))

    @unittest.skipUnless(LEGACY_WAVE7_IPA.exists(), 'legacy wave7 IPA not present')
    def test_legacy_wave7_ipa_reports_three_missing(self):
        with self.assertRaises(RuntimeError) as ctx:
            pkg.verify_engine_imports(LEGACY_WAVE7_IPA)
        message = str(ctx.exception)
        self.assertIn('Missing local engine_app imports:', message)
        self.assertEqual(message.count('jp_fast_index.module_code_digest'), 3)


if __name__ == '__main__':
    unittest.main()
