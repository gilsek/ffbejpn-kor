"""No live game state needed. Set W1_FIXTURE to a disposable 268 source mirror for integration."""
import ast
import hashlib
import importlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import analyze
import instrument


def row(seq, us, req, name, a=0, b=0, c=0, session='10-3'):
    return f'W1\t{session}\t{seq}\t{us}\t111\t{req}\t{name}\t{a}\t{b}\t{c}\n'


class ReportTest(unittest.TestCase):
    def test_cancellation_is_not_success(self):
        trace = [row(1, 0, 0, 'boot', 270, 0, 2), row(2, 50, 1, 'forward', 15_000_000),
                 row(3, 100, 1, 'lock_wait'), row(4, 13_000_100, 1, 'lock_acquired'),
                 row(5, 15_000_050, 1, 'stop'), row(6, 15_450_000, 1, 'result', 200, 100, 1)]
        result = analyze.summarize(analyze.parse(trace)[0])
        self.assertEqual(result['kind'], 'incomplete')
        request, = result['requests']
        self.assertEqual(request['init_lock_us'], 13_000_000)
        self.assertTrue(request['cancelled_before_result'])
        self.assertEqual(request['timeout_us'], request['stop_us'])
        self.assertIsNone(request['delivery_us'])
        self.assertIsNone(request['status'])

    def test_process_boundaries_and_bad_records(self):
        a = row(1, 10, 0, 'boot')
        b = row(1, 20, 0, 'boot', session='12-4')
        self.assertEqual(len(analyze.parse([a, b])), 2)
        for invalid in ([a, a], [a, row(3, 20, 0, 'footer')], ['partial\n'], [row(1, 0, 0, '/user')]):
            with self.assertRaises(ValueError):
                analyze.parse(invalid)

    def test_post_delivery_stop_and_time_bases(self):
        points = [(10, 0, 'boot', 270, 0, 2), (20, 0, 'current', 25), (30, 0, 'py_ready'),
                  (40, 1, 'forward'), (50, 1, 'response', 200), (60, 1, 'delivered'),
                  (61, 1, 'stop'), (69, 0, 'title_touch'), (70, 0, 'title_frame'), (75, 0, 'title_touch'),
                  (80, 0, 'title_touch')]
        for req in range(2, 8):
            start = 100 * req
            points.extend([(start, req, 'forward'), (start + 2, req, 'response', 200),
                           (start + 3, req, 'delivered')])
        points.extend([(710, 0, 'master', 30, 70, 90), (720, 0, 'login_exit'),
                       (735, 0, 'footer'), (742, 0, 'footer_frame')])
        trace = [row(i, *args) for i, args in enumerate(points, 1)]
        res = analyze.summarize(analyze.parse(trace)[0])
        self.assertEqual(res['kind'], 'request_after_ready')
        self.assertIsNone(res['request1_to_ready_us'])
        self.assertEqual(res['ready_to_request1_us'], 10)
        self.assertEqual(res['to_footer_us'], 725)
        self.assertEqual(res['touch_to_login_us'], 120)
        self.assertEqual(res['touches'], 3)
        self.assertEqual(res['touches_before_title_frame'], 1)
        self.assertEqual(res['master']['gaps_us'], 20)
        self.assertEqual(res['footer_to_frame_us'], 7)


class CounterTest(unittest.TestCase):
    def setUp(self):
        self.records = []
        native = SimpleNamespace(_wave1=lambda *args: self.records.append(args))
        with patch.dict(sys.modules, {'_exv_cc': native}):
            self.probe = importlib.import_module('_ios_wave1')

    def test_preserve_errors_and_restore_scope(self):
        @self.probe.scan
        def scan(fail=False):
            self.probe.hashed(7, self.probe.now())
            if fail:
                raise OSError('fixture')
            return {'scanned': 3, 'invalidated': 0}

        with self.assertRaises(OSError):
            scan(True)
        self.assertEqual(scan()['scanned'], 3)
        self.assertEqual([e[1:3] for e in self.records if e[0] == 'scan_end'], [(1, 7), (1, 7)])

    def test_table_scope(self):
        @self.probe.tables('game')
        def work():
            self.probe.table(True, self.probe.now())
            self.probe.table(False, self.probe.now())
            return 42

        self.assertEqual(work(), 42)
        self.assertEqual(self.records[-1][:3], ('tables', 2, 1))

    def test_wave2_only_skips_a_confirmed_missing_package(self):
        for spec, expected in [(None, True), (object(), False)]:
            with patch('importlib.util.find_spec', return_value=spec) as lookup:
                self.assertEqual(self.probe.cow_package_missing(), expected)
                lookup.assert_called_once_with('cryptography')
        for error in [ValueError(), ImportError(), OSError()]:
            with patch('importlib.util.find_spec', side_effect=error):
                self.assertFalse(self.probe.cow_package_missing())


class StripProbe(ast.NodeTransformer):
    def visit_Import(self, node):
        return None if node.names[0].name == '_ios_wave1' else node

    def visit_Expr(self, node):
        return None if ast.unparse(node).startswith('_w1.') else node

    def visit_Assign(self, node):
        return None if ast.unparse(node).startswith('_w1') else node

    visit_AugAssign = visit_Assign

    def visit_FunctionDef(self, node):
        node.decorator_list = [x for x in node.decorator_list if not ast.unparse(x).startswith('_w1.')]
        return self.generic_visit(node)


@unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
class StageTest(unittest.TestCase):
    def test_wave2_delta_and_exit(self):
        ref = Path(os.environ['W1_FIXTURE'])
        name = 'jp_compat.py'
        src = (ref / 'engine_app' / name).read_text(encoding='utf-8')
        baseline = ast.parse(instrument.instrument(name, src))
        candidate = ast.parse(instrument.instrument(name, src, wave2=True))
        fn = next(n for n in candidate.body if getattr(n, 'name', '') == 'install_cow_gambit_ai_master')
        guards = [n for n in fn.body if isinstance(n, ast.If)
                  and ast.unparse(n.test) == '_w1.cow_package_missing()']
        self.assertEqual(len(guards), 1)
        guard, = guards
        position = fn.body.index(guard)
        self.assertIn('current_stats', ast.unparse(fn.body[position - 1]))
        self.assertEqual(ast.unparse(fn.body[position + 1]), 'total = 0')
        fn.body.remove(guard)
        self.assertEqual(ast.dump(candidate), ast.dump(baseline))

    def test_wave2_master_files_and_cache_hit(self):
        src = (Path(os.environ['W1_FIXTURE']) / 'engine_app/jp_compat.py').read_text(encoding='utf-8')
        tree = ast.parse(instrument.instrument('jp_compat.py', src, wave2=True))
        fn = next(n for n in tree.body if getattr(n, 'name', '') == 'install_cow_gambit_ai_master')
        marks = []
        payload = {'test_rows': [{'id': '1'}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target = root / 'Ver1_fixture.dat'
            target.write_bytes(b'test')
            stamp = root / '.cow_gambit_ai_stamp.json'
            source = SimpleNamespace(_load_cow_gambit_ai=lambda: payload)
            korean = SimpleNamespace(_resolve_native_files=lambda server: root)
            probe = SimpleNamespace(mark=lambda tag, *args: marks.append(tag), now=lambda: 0,
                                    cow_package_missing=lambda: True)
            scope = {'_w1': probe, '_COW_GAMBIT_MASTER_SPECS': [('fixture', None, 'test_rows', 'id')]}
            exec(compile(ast.Module(body=[fn], type_ignores=[]), '<fixture>', 'exec'), scope)
            run = scope[fn.name]
            with patch.dict(sys.modules, {'jp_battle_source': source, 'jp_korean': korean}):
                with patch.object(Path, 'read_bytes', side_effect=AssertionError('original read')) as read:
                    self.assertEqual(run(None), 0)
                    self.assertIn('cow_missing_package', marks)
                    self.assertFalse(stamp.exists())
                    read.assert_not_called()
                    probe.cow_package_missing = lambda: False
                    with self.assertRaisesRegex(AssertionError, 'original read'):
                        run(None)
                    read.assert_called_once()
                self.assertEqual(target.read_bytes(), b'test')
                data = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
                meta = target.stat()
                stamp.write_text(json.dumps({
                    'bundle_sha256': hashlib.sha256(data).hexdigest(),
                    'files': {str(target): [meta.st_size, meta.st_mtime_ns]},
                }), encoding='utf-8')
                marks.clear()
                with patch.object(probe, 'cow_package_missing', side_effect=AssertionError('unexpected lookup')):
                    self.assertEqual(run(None), 0)
                self.assertIn('cow_hit', marks)

    def test_pinned_input_and_ast_equivalence(self):
        ref = Path(os.environ['W1_FIXTURE'])
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'src'
            engine = Path(tmp) / 'engine_app'
            src.mkdir()
            engine.mkdir()
            for name in instrument.PINS:
                directory = engine if name.endswith('.py') else src
                shutil.copyfile(ref / directory.name / name, directory / name)
            original = (engine / 'player_state.py').read_bytes()
            (engine / 'player_state.py').write_bytes(original + b'\n')
            with self.assertRaises(ValueError):
                instrument.prepare(src, engine)
            self.assertFalse((src / 'ios_wave1.m').exists())
            (engine / 'player_state.py').write_bytes(original)
            instrument.prepare(src, engine)
            for filename in engine.glob('*.py'):
                if filename.name == '_ios_wave1.py':
                    continue
                old = ast.parse((ref / 'engine_app' / filename.name).read_text(encoding='utf-8'))
                new = ast.parse(filename.read_text(encoding='utf-8'))
                self.assertEqual(ast.dump(old), ast.dump(StripProbe().visit(new)), filename.name)
            with self.assertRaises(ValueError):
                instrument.prepare(src, engine)


if __name__ == '__main__':
    unittest.main()
