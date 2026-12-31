"""Wave 5 analyzer uses explicit evidence, including cancellations and partial TSVs."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import analyze


def summarize(rows):
    lines = []
    for seq, row in enumerate(rows, 1):
        req, tag, *values = row
        a, b, c = (values + [0] * 3)[:3]
        lines.append(f'W1\t999-1\t{seq}\t{seq * 10}\t7\t{req}\t{tag}\t{a}\t{b}\t{c}\n')
    return analyze.summarize(analyze.parse(lines)[0])


class Report(unittest.TestCase):
    @unittest.skipUnless(shutil.which('clang'), 'requires clang')
    def test_trace_reserves_one_last_row_and_marks_only_that_session(self):
        # Compile the exact production writer with a synthetic clock and sink.
        source = Path(__file__).with_name('ios_wave1.m').read_text(encoding='utf-8')
        body = source[source.index('static void record_event('):source.index('void w1_emit(')]
        code = r'''
#include <stdint.h>
#include <stdio.h>
static int fd = 1;
static unsigned lines;
static uint64_t epoch = 99;
static uint64_t w1_now(void) { return epoch + lines; }
#define getpid() 1
#define pthread_once(a,b) ((void)0)
#define pthread_threadid_np(a,b) ((void)0)
#define pthread_mutex_lock(a) ((void)0)
#define pthread_mutex_unlock(a) ((void)0)
#define write(fd,s,n) fwrite(s,1,n,stdout)
''' + body + r'''
int main(void) {
    for (int i = 0; i < 4096; ++i) {
        record_event(25, "ignored", 0, 0, 0);
        record_event(9, "event", i, 1, 2);
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'trace'
            subprocess.run(['clang', '-std=c11', '-Wall', '-Werror', '-x', 'c', '-', '-o', exe],
                           input=code, text=True, check=True)
            lines = subprocess.check_output([exe], text=True, timeout=20).splitlines()
        self.assertEqual(len(lines), 2048)
        self.assertEqual(sum('trace_truncated' in row for row in lines), 1)
        first, second = analyze.parse(lines + ['W1\t100-2\t1\t0\t1\t0\tboot\t270\t0\t2'])
        self.assertEqual(first[-2].tag, 'event')
        self.assertEqual(first[-1], analyze.Event(2048, 2047, 0, 0, 'trace_truncated', 0, 0, 0))
        self.assertIs(analyze.summarize(first[:-1])['truncated'], False)
        self.assertIs(analyze.summarize(first)['truncated'], True)
        self.assertIs(analyze.summarize(second)['truncated'], False)

    def test_request_cap_and_login_completion_are_independent(self):
        rows = [(0, 'boot', 270, 0, 2), (0, 'wave5'), (0, 'current', 25, 14), (0, 'py_ready'),
                (0, 'title_frame'), (0, 'title_touch')]
        for i in range(1, 25):
            rows.extend([(i, 'forward'), (i, 'response', 200), (i, 'delivered')])
            if i == 7:
                rows.extend([(0, 'login_exit'), (0, 'footer')])
        info = summarize(rows)
        self.assertEqual(info['kind'], 'request_after_ready')
        self.assertTrue(info['extended_requests_complete'])
        self.assertEqual(len(info['requests']), 24)
        self.assertEqual(info['requests'][15]['request'], 16)
        self.assertFalse(summarize(rows[:-1])['extended_requests_complete'])
        self.assertEqual(summarize(rows[:-1])['kind'], info['kind'])
        self.assertEqual(summarize([r for r in rows if r[0] != 3])['kind'], 'incomplete')
        self.assertFalse(summarize([r for r in rows if r[0] != 9])['extended_requests_complete'])
        with self.assertRaises(ValueError):
            summarize(rows + [(25, 'forward')])

    def test_aggregates_and_early_returns(self):
        rows = [(0, 'wave5'), (0, 'logo_begin', 2), (0, 'logo_end', 2, 1125000, 1),
                (0, 'login_exit'), (0, 'footer'), (0, 'w5_home_first'), (0, 'w5_home_exit', 4, 18),
                (0, 'w5_home_exit', 9, 5), (0, 'w5_home', 24, 23, 25), (0, 'home_check')]
        report = summarize(rows)
        self.assertEqual(report['logo_observations'], [dict(state=2, elapsed_us=1125000, had_node=True)])
        self.assertEqual(report['logo_stops'], [])
        self.assertEqual(report['footer_to_home_check_us'], 50)
        home = report['wave5_home']
        self.assertEqual((home['calls'], home['early_returns'], home['status']), (24, 23, 'complete'))
        self.assertEqual(home['exits'][0]['rva'], '0x6c8078')
        for dropped in range(5, len(rows)):
            self.assertEqual(summarize(rows[:dropped] + rows[dropped+1:])['wave5_home']['status'], 'incomplete')
        for bad in ((0, 'w5_home_exit', 16, 5), (0, 'w5_home_exit', 4, 5), (0, 'w5_home_exit', 3, -1)):
            self.assertEqual(summarize(rows[:7] + [bad] + rows[8:])['wave5_home']['status'], 'incomplete')

    def test_pipeline_save_and_proof_verdicts(self):
        rows = [(0, 'wave5'), (0, 'w5_stamp_signature'), (0, 'patch_stamp', 0, 302, 43),
                (0, 'w5_patch', 43, 41, 2), (0, 'w5_patch_types', 3, 2, 18), (0, 'w5_stamp_incomplete'),
                (0, 'kyros_missing_package'), (0, 'w5_outside', 5, 1),
                (0, 'scan_begin'), (0, 'w5_proofs', 1, 62, 1), (0, 'scan_reuse', 88, 120000000, 1),
                (0, 'scan_result', 88, 0, 0), (0, 'scan_end'), (8, 'forward'),
                (8, 'w5_pipeline', 2, 3100, 1), (8, 'w5_step_save_state', 1, 3050),
                (8, 'w5_step_team', 0, 50), (8, 'w5_groups', 5, 4, 761), (8, 'w5_save', 2, 1, 1)]
        result = summarize(rows)
        self.assertEqual(result['wave5_python']['stamp_events'], ['signature', 'incomplete'])
        self.assertFalse(result['wave5_python']['stamp_complete'])
        self.assertTrue(result['wave5_python']['patch']['valid'])
        self.assertEqual(result['wave5_python']['kyros'], ['missing_package'])
        self.assertEqual(result['wave5_python']['outside_requests'], {'writes': 1})
        self.assertEqual(result['scans'][0]['proofs'], dict(valid=True, source='loaded', from_disk=62, saved=True))
        req = result['requests'][0]
        self.assertEqual(req['groups'], dict(valid=True, calls=5, hits=4, elapsed_us=761))
        self.assertEqual(req['save_state'], dict(valid=True, calls=2, attempts=1, writes=1))
        pipeline = req['pipelines'][0]
        self.assertTrue(pipeline['complete'])
        self.assertEqual(pipeline['top'][0]['key'], 'save_state')
        rows[5] = (0, 'w5_stamp_written')
        rows[9] = (0, 'w5_proofs', 0, 1, 1)
        rows[15] = (8, 'w5_step_save_state', 1, 3101)
        rows[17] = (8, 'w5_groups', 4, 5, 10)
        invalid = summarize(rows)
        self.assertFalse(invalid['wave5_python']['stamp_complete'])
        self.assertFalse(invalid['scans'][0]['proofs']['valid'])
        self.assertFalse(invalid['requests'][0]['groups']['valid'])
        self.assertFalse(invalid['requests'][0]['pipelines'][0]['complete'])

    @staticmethod
    def native():
        return [(0, 'wave4', 1), (0, 'wave5'), (0, 'w5_snapshot', 2, 900, 60 * 1024**2),
                (0, 'w4_wait', 30, 2, 1), (0, 'w5_prefetch', 1, 1, 14), (0, 'w5_window', 131072, 1, 1),
                (0, 'w5_transfer', 1024, 1, 0), (0, 'w5_original', 1, 100), (0, 'w5_slices', 8, 1000),
                (0, 'w5_json', 10, 40), (0, 'w5_apply', 10, 42), (0, 'w5_mission_cache', 1, 0, 5),
                (0, 'w5_mission_row', 25, 28), (0, 'w5_mission_write', 1, 20),
                *((0, 'w5_post', i, 1, 15) for i in range(6)), (0, 'w5_convert', 2, 27),
                (0, 'w4_tables', 3, 400, 180), (0, 'w4_split', 2, 120, 100), (0, 'w4_errors'),
                (0, 'w4_rows'), (0, 'w4_table', 0x1361e40, 200, 160), (0, 'w4_table', 0x1295e08, 100, -1),
                (0, 'w4_table', 0, 100, 20), (0, 'master', 2, 550, 570)]

    def test_no_success_from_mode_missing_data_or_inconsistent_totals(self):
        rows = self.native()
        info = summarize(rows)
        self.assertEqual((info['wave'], info['variant']), (5, 'wave5'))
        self.assertEqual(info['wave5_native']['status'], 'complete')
        self.assertTrue(info['fast_path_engaged'])
        self.assertEqual(info['wave5_native']['prefetch']['wait_us'], 0)
        self.assertEqual(info['wave5_native']['post'][-1]['rva'], '0x201d9c')
        self.assertEqual(info['wave5_native']['json']['calls'], 10)
        self.assertFalse(summarize(rows[:2])['fast_path_engaged'])
        for i in range(2, len(rows)):
            report = summarize(rows[:i] + rows[i+1:])
            self.assertFalse(report['fast_path_engaged'], i)
            self.assertNotEqual(report['wave5_native']['status'], 'complete', i)
        for i, bad in ((4, ('w5_prefetch', 2, 1, 5)), (5, ('w5_window', 64 * 1024**2, 2, 1)),
                       (6, ('w5_transfer', 1200, 2, 0)), (6, ('w5_transfer', 1200, 1, 4)),
                       (9, ('w5_json', 11, 40)), (11, ('w5_mission_cache', 1, 2, 5)),
                       (14, ('w5_post', 2, 1, 15)), (20, ('w5_convert', 2, 20, 1))):
            report = summarize(rows[:i] + [(0, *bad)] + rows[i+1:])
            self.assertFalse(report['fast_path_engaged'], i)
        older = [r for r in rows if r[1] != 'wave5' and not r[1].startswith('w5_')]
        self.assertFalse(summarize(older)['fast_path_engaged'])
        older[5] = (0, 'w4_rows', 10, 9, 500)
        self.assertTrue(summarize(older)['fast_path_engaged'])


if __name__ == '__main__':
    unittest.main()
