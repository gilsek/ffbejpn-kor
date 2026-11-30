"""Unit tests for jp_webviews.py covering all internal MST WebView URLs."""
import io
import json
import os
import re
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
OVERLAY_DIR = os.path.join(HERE, 'engine_overlay')
if OVERLAY_DIR not in sys.path:
    sys.path.insert(0, OVERLAY_DIR)
MST_DIR = os.path.join(HERE, 'out', 'jp_offline', 'engine', 'static', 'mst_decoded')


class _DummyHandler:
    _orig_calls = []

    def __init__(self, path, command='GET', body=b''):
        self.path = path
        self.command = command
        self.headers = {'Content-Length': str(len(body))}
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.status = None
        self.resp_headers = {}

    def send_response(self, code):
        self.status = code

    def send_header(self, k, v):
        self.resp_headers[k] = v

    def end_headers(self):
        pass

    def _cdn_fetch(self):
        self._orig_calls.append(self.path)


class TestJpWebviews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import jp_webviews
        cls.wv = jp_webviews

    def _collect_mst_internal_urls(self):
        pat = re.compile(r'(?:<NOTICE>|<WEB>)[^"\'\s,]+')
        urls = set()
        for fn in ('F_URL_MST.ndjson', 'F_BANNER_MST.ndjson'):
            path = os.path.join(MST_DIR, fn)
            if not os.path.isfile(path):
                continue
            with open(path, encoding='utf-8', errors='ignore') as fh:
                for line in fh:
                    for m in pat.findall(line):
                        urls.add(m)
        return sorted(urls)

    def _to_path(self, raw_url):
        if raw_url.startswith('<NOTICE>'):
            return raw_url[len('<NOTICE>'):]
        if raw_url.startswith('<WEB>'):
            return raw_url[len('<WEB>'):]
        return raw_url

    def test_all_mst_internal_urls_served_or_explicitly_passed_through(self):
        urls = self._collect_mst_internal_urls()
        self.assertGreater(len(urls), 20, 'Expected internal MST URLs')

        passthrough_suffixes = self.wv.PASSTHROUGH_SUFFIXES
        player = types.SimpleNamespace(data={
            'currencies': {'lapis_free': 1234, 'lapis_paid': 56},
            'exvius_parade': {'best_scores': {'1': 50000}, 'cleared': {'1': True}},
        })

        for raw in urls:
            path_q = self._to_path(raw)
            clean, _, query = path_q.partition('?')
            html = self.wv.render_webview(clean, query, player=player)
            if clean.endswith(passthrough_suffixes):
                self.assertIsNone(html, f'Passthrough URL should not be intercepted: {raw}')
            else:
                self.assertIsNotNone(html, f'Missing WebView handler for MST URL: {raw}')
                self.assertIn('<html', html)
                self.assertRegex(html, r'[가-힣]', f'Expected Korean content for {raw}')

    def test_lapis_and_parade_dynamic_values(self):
        player = types.SimpleNamespace(data={
            'currencies': {'lapis_free': 4321, 'lapis_paid': 89},
            'exvius_parade': {'best_scores': {'m1': 75000}, 'cleared': {'m1': True, 'm2': True}},
        })
        lapis_html = self.wv.render_webview('/lapis/app/php/web/statics/lapis_possessions.php', '', player=player)
        self.assertIn('4,321', lapis_html)
        self.assertIn('4,410', lapis_html)

        parade_html = self.wv.render_webview('/lapis/app/php/web/statics/parade_top.php', '', player=player)
        self.assertIn('75,000', parade_html)

    def test_handler_wrapper_get_post_passthrough_and_fallback(self):
        class LocalHandler(_DummyHandler):
            pass

        LocalHandler._orig_calls = []
        srv = types.SimpleNamespace(Handler=LocalHandler, STATE_LOCK=None, State=types.SimpleNamespace(player=None))
        self.wv.install(srv)
        # Idempotent second install
        self.wv.install(srv)

        # GET How-to-Play
        h_get = LocalHandler('/lapis/content/howtoplay/howtoplay_vw.html', 'GET')
        h_get._cdn_fetch()
        self.assertEqual(h_get.status, 200)
        self.assertEqual(h_get.resp_headers.get('Content-Type'), 'text/html; charset=utf-8')
        self.assertIn('비전즈 월드', h_get.wfile.getvalue().decode('utf-8'))

        # POST drains body and returns 200
        h_post = LocalHandler('/lapis/app/php/web/statics/parade_top.php', 'POST', body=b'userId=1&areaId=961')
        h_post._cdn_fetch()
        self.assertEqual(h_post.status, 200)
        self.assertEqual(h_post.rfile.read(), b'')
        self.assertIn('다크 비전즈', h_post.wfile.getvalue().decode('utf-8'))

        # Fallback catches unknown internal HTML page
        h_fb = LocalHandler('/lapis/content/howtoplay/howtoplay_future.html', 'GET')
        h_fb._cdn_fetch()
        self.assertEqual(h_fb.status, 200)
        self.assertIn('/lapis/content/howtoplay/howtoplay_future.html', h_fb.wfile.getvalue().decode('utf-8'))

        # EquipGrow notice 1294
        h_eg_notice = LocalHandler('/archives/1294', 'GET')
        h_eg_notice._cdn_fetch()
        self.assertEqual(h_eg_notice.status, 200)
        self.assertIn('46개 시즌', h_eg_notice.wfile.getvalue().decode('utf-8'))

        # Passthroughs and assets MUST reach _orig
        for pt in (
            '/lapis/app/php/web/statics/summons_list.php?SummonsId=1',
            '/lapis/app/php/web/statics/arms_reward.php?EventId=70001',
            '/lapis/content/howtoplay/howtoplay_bugukyouka.html',
            '/lapis/app/php/web/statics/spChallenge.php',
            '/exvius/gacha-rates/1.html',
            '/mst/Ver1_i5QEJpua.dat',
            '/en/sd/area/banner.png',
        ):
            h_pt = LocalHandler(pt, 'GET')
            h_pt._cdn_fetch()
            self.assertIsNone(h_pt.status, f'Passthrough should not send 200 directly: {pt}')
        self.assertEqual(len(LocalHandler._orig_calls), 7)


if __name__ == '__main__':
    unittest.main()
