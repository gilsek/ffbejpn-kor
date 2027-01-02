"""Regression tests for the iOS 268 pre-title experiment."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import analyze
import instrument


class StartupTraceTest(unittest.TestCase):
    def test_untouched_title_is_not_a_login(self):
        data = [
            (0, 0, 'boot', 271, 0, 2), (1, 0, 'wave2', 0, 0, 0),
            (2, 0, 'fast_startup', 0, 0, 0), (100, 0, 'startup_frame', 0, 0, 0),
            (200, 0, 'logo_begin', 2, 0, 0), (16200, 0, 'logo_stop', 2, 16000, 0),
            (20000, 1, 'forward', 15000000, 0, 0), (90000, 1, 'response', 200, 250, 0),
            (91000, 1, 'delivered', 0, 0, 0), (93000, 0, 'title_frame', 0, 0, 0),
        ]
        report = analyze.summarize([analyze.Event(i, t, 1, req, tag, a, b, c)
                                    for i, (t, req, tag, a, b, c) in enumerate(data, 1)])
        self.assertTrue(report['fast_startup'])
        self.assertEqual(report['wave'], 2)
        self.assertEqual(report['logo_stops'], [{'state': 2, 'elapsed_us': 16000}])
        self.assertEqual(report['startup_to_request1_us'], 19900)
        self.assertEqual(report['to_title_frame_us'], 93000)
        self.assertEqual(report['first_response_to_title_us'], 3000)
        self.assertEqual(report['touches'], 0)
        self.assertIsNone(report['to_footer_us'])
        self.assertEqual(report['kind'], 'incomplete')


@unittest.skipUnless(os.getenv('W1_FIXTURE'), 'W1_FIXTURE not set')
class StartupStageTest(unittest.TestCase):
    def test_delta_is_confined_to_startup(self):
        root = Path(os.environ['W1_FIXTURE'])
        for name in instrument.PINS:
            folder = 'engine_app' if name.endswith('.py') else 'src'
            source = (root / folder / name).read_text(encoding='utf-8')
            original = instrument.instrument(name, source, wave2=True)
            fast = instrument.instrument(name, source, fast_startup=True)
            if name == 'core.c':
                self.assertIn('W1("wave2");', fast)
                self.assertEqual(fast.replace('  w1_configure_startup();\n', ''), original)
            elif name == 'ios_runtime.m':
                self.assertEqual(fast.replace('    if (w1_needs_window()) w1_watch_window(exv_active_window());\n', ''), original)
            elif name == 'capture_server.py':
                self.assertEqual(fast.replace('    _w1.startup_state(st.STATE_FILE)\n', ''), original)
            elif name == 'jp_ui_override_art.c':
                start = 'int exvkr_h_uiovr_startup_update('
                self.assertEqual(original.split(start)[0], fast.split('_Static_assert(EXVKR_SCENE_OFF')[0])
                self.assertEqual(original.split(start)[1].split('\n}', 1)[1],
                                 fast.split(start)[1].split('\n}', 1)[1])
            else:
                self.assertEqual(original, fast, name)

    @unittest.skipUnless(shutil.which('clang'), 'requires clang')
    def test_c_handler_on_synthetic_ios_scene(self):
        name = 'jp_ui_override_art.c'
        source = (Path(os.environ['W1_FIXTURE']) / 'src' / name).read_text(encoding='utf-8')
        staged = instrument.instrument(name, source, fast_startup=True)
        start = staged.index('_Static_assert(EXVKR_SCENE_OFF')
        body = staged[start:staged.index('\n}', start) + 2]
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / 'test_startup'
            subprocess.run(['clang', '-std=c11', '-Wall', '-Werror', '-x', 'c', '-', '-o', exe],
                           input=PRELUDE + body + DRIVER, text=True, check=True)
            for arm in ('A', 'B'):
                subprocess.run([exe, arm], check=True)


PRELUDE = r"""
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define EXVKR_SCENE_OFF(off) ((off) - 0x68)
#define W1(tag) ((void)0)
#define EXVKR_LOG(...) ((void)0)
#define w1_emit(tag, a, b, c) ((void)0)
#define CLOCK_MONOTONIC 0
typedef struct { uintptr_t x[1]; } exvkr_ctx;
struct timespec { long tv_sec, tv_nsec; };
static long now_ns_test;
static void clock_gettime(int id, struct timespec *t) {
    t->tv_sec = 0; t->tv_nsec = now_ns_test;
}
static void *expected;
static unsigned calls;
static int fast;
static int w1_shorten_logos(void) { return fast; }
static int readable = 1;
static void stop_node(void *node) { assert(node == expected); ++calls; }
static void (*exvkr_sym(const char *name))(void *) {
    assert(strcmp(name, "_ZN7cocos2d4Node14stopAllActionsEv") == 0);
    return stop_node;
}
static int mem_ok(const void *p, size_t n) { return p && (n != 0xd0 || readable); }
"""

DRIVER = r"""
int main(int argc, char **argv) {
    assert(argc == 2);
    fast = argv[1][0] == 'B';
    exvkr_ctx ctx = {0};
    assert(exvkr_h_uiovr_startup_update(&ctx) == 0 && calls == 0);
    _Alignas(8) unsigned char scene[0x600] = {0}, saved[sizeof scene];
    ctx.x[0] = (uintptr_t)scene;
    unsigned char nodes[4][0xd0] = {{0}};
    const int fields[] = {0x4e8, 0x4f0, 0x500, 0x508};
    for (int i = 0; i < 4; ++i) {
        void *p = nodes[i];
        memcpy(scene + fields[i], &p, sizeof p);
    }
    for (uint32_t st = 0; st <= 7; ++st) {
        memcpy(scene + 0x4e0, &st, sizeof st);
        memcpy(saved, scene, sizeof scene);
        unsigned before = calls;
        int active = fast && st >= 2 && st <= 5;
        expected = active ? nodes[st - 2] : NULL;
        assert(exvkr_h_uiovr_startup_update(&ctx) == 0);
        now_ns_test += 15999999;
        assert(exvkr_h_uiovr_startup_update(&ctx) == 0 && calls == before);
        ++now_ns_test;
        readable = 0;
        assert(exvkr_h_uiovr_startup_update(&ctx) == 0 && calls == before);
        readable = 1;
        assert(exvkr_h_uiovr_startup_update(&ctx) == 0 && calls == before + active);
        assert(exvkr_h_uiovr_startup_update(&ctx) == 0 && calls == before + active);
        assert(memcmp(scene, saved, sizeof scene) == 0);
    }
    assert(calls == (fast ? 4 : 0));
    return 0;
}
"""
