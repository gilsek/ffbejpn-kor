from __future__ import annotations

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import jp_account_sync as sync  # noqa: E402

PIN = '1234'
SYNC_KEY = 'EXV-TEST-KEY1'
BUNDLE = json.dumps(
    {'accounts': [{'id': 1, 'name': '테스트'}], 'slot': 'slot1'},
    ensure_ascii=False,
).encode('utf-8')


class JpAccountSyncTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.state_dir = Path(self._tmp.name)
        sync.save_config(self.state_dir, {
            'server_url': sync.DEFAULT_SERVER_URL,
            'sync_key': SYNC_KEY,
            'pin': PIN,
            'device_name': 'test-device',
        })

    def _set_pin(self, pin: str):
        cfg = sync.load_config(self.state_dir)
        cfg['pin'] = pin
        sync.save_config(self.state_dir, cfg)

    def test_push_sends_plain_gzip_not_encrypted(self):
        captured = {}

        def fake_http(url, method='GET', headers=None, body=None, timeout=20):
            captured.update(url=url, method=method, headers=headers, body=body)
            return 200, {}, json.dumps({'slot': {'id': 'slot1'}}).encode('utf-8')

        with mock.patch.object(sync, '_http_request', side_effect=fake_http):
            result = sync.push_slot(self.state_dir, 'slot1', {'title': 't'}, BUNDLE)

        self.assertTrue(result['ok'])
        body = captured['body']
        self.assertEqual(captured['method'], 'PUT')
        self.assertTrue(body.startswith(b'\x1f\x8b'), body[:4])
        self.assertFalse(body.startswith(sync.ENC_MAGIC))
        self.assertEqual(gzip.decompress(body), BUNDLE)
        # PIN 인증 헤더는 기존대로 유지된다.
        self.assertIn('X-Pin-Hash', captured['headers'])
        self.assertIn('X-Sync-Key', captured['headers'])

    def _pull(self, raw: bytes):
        def fake_http(url, method='GET', headers=None, body=None, timeout=20):
            return 200, {}, raw

        with mock.patch.object(sync, '_http_request', side_effect=fake_http):
            return sync.pull_slot(self.state_dir, 'slot1')

    def test_pull_plain_gzip(self):
        _, bundle = self._pull(gzip.compress(BUNDLE, compresslevel=6))
        self.assertEqual(bundle, BUNDLE)

    def test_pull_plain_gzip_ignores_pin(self):
        self._set_pin('9999')
        _, bundle = self._pull(gzip.compress(BUNDLE, compresslevel=6))
        self.assertEqual(bundle, BUNDLE)

    def test_pull_legacy_encrypted(self):
        raw = sync.encrypt_blob(gzip.compress(BUNDLE, compresslevel=6), PIN)
        _, bundle = self._pull(raw)
        self.assertEqual(bundle, BUNDLE)

    def test_pull_legacy_encrypted_wrong_pin_fails(self):
        raw = sync.encrypt_blob(gzip.compress(BUNDLE, compresslevel=6), PIN)
        self._set_pin('9999')
        with self.assertRaises(ValueError):
            self._pull(raw)

    def test_pull_plain_json(self):
        _, bundle = self._pull(BUNDLE)
        self.assertEqual(bundle, BUNDLE)

    def test_pull_plain_json_oversize_rejected(self):
        with mock.patch.object(sync, 'MAX_SYNC_UNCOMPRESSED_BYTES', 16):
            with self.assertRaises(ValueError):
                self._pull(BUNDLE)

    def test_pull_gzip_bomb_rejected(self):
        bomb = gzip.compress(b'x' * 100_000, compresslevel=6)
        with mock.patch.object(sync, 'MAX_SYNC_UNCOMPRESSED_BYTES', 1024):
            with self.assertRaises(ValueError):
                self._pull(bomb)

    def test_pull_corrupt_gzip_rejected(self):
        with self.assertRaises((OSError, EOFError, ValueError)):
            self._pull(b'\x1f\x8bcorrupt-data')

    def test_pairing_blob_roundtrip(self):
        blob = sync.encrypt_blob(SYNC_KEY.encode('utf-8'), PIN)
        self.assertTrue(blob.startswith(sync.ENC_MAGIC))
        self.assertEqual(sync.decrypt_blob(blob, PIN).decode('utf-8'), SYNC_KEY)
        with self.assertRaises(ValueError):
            sync.decrypt_blob(blob, '9999')


class CrashSyncTargetTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.state_dir = Path(self._tmp.name)
        sync.save_config(self.state_dir, {
            'server_url': sync.DEFAULT_SERVER_URL, 'sync_key': SYNC_KEY, 'pin': PIN,
            'device_name': 'test-device', 'crash_report': True,
        })
        acc_dir = self.state_dir / 'accounts'
        acc_dir.mkdir()
        (acc_dir / 'index.json').write_text(json.dumps(
            {'active_id': 'acc1', 'accounts': [{'id': 'acc1', 'sync_slot_id': 'slot-1'}]}), encoding='utf-8')
        self.expected_hash = sync.sync_key_hash(self.state_dir)
        self.server = type('Srv', (), {'st': type('St', (), {'STATE_FILE': str(self.state_dir / 'state.json')})})()

    def _assert_no_secrets(self, payload):
        text = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn(SYNC_KEY, text)
        self.assertNotIn(PIN, text)
        self.assertNotIn('pin', {str(k).lower() for k in payload})
        self.assertEqual(payload.get('sync_key_hash'), self.expected_hash)
        self.assertEqual(payload.get('slot_id'), 'slot-1')

    def test_sync_key_hash_and_target(self):
        import hashlib
        import jp_crash_report as crash
        self.assertEqual(self.expected_hash, hashlib.sha256(sync.normalize_sync_key(SYNC_KEY).encode()).hexdigest())
        self.assertEqual(crash._sync_target(self.state_dir), (self.expected_hash, 'slot-1'))
        self.assertEqual(sync.sync_key_hash(Path(self._tmp.name) / 'empty'), '')

    def test_sync_target_invalid_slot(self):
        import jp_crash_report as crash
        (self.state_dir / 'accounts' / 'index.json').write_text(json.dumps(
            {'active_id': 'acc1', 'accounts': [{'id': 'acc1', 'sync_slot_id': '../bad'}]}), encoding='utf-8')
        self.assertEqual(crash._sync_target(self.state_dir)[1], '')

    def _capture_threaded(self, fn):
        import os
        import jp_crash_report as crash
        captured = {}
        real_thread = crash.threading.Thread
        def fake_send(url, payload, timeout=8):
            captured.update(json.loads(json.dumps(payload)))
            return True
        with mock.patch.dict(os.environ, {'EXVKR_ALLOW_WIN_CRASH_REPORT': '1'}), \
                mock.patch.object(crash, '_send_payload', side_effect=fake_send):
            fn()
            for _ in range(100):
                if captured:
                    break
                import time
                time.sleep(0.02)
            _ = real_thread
        return captured

    def test_python_exception_payload_injects_target(self):
        import jp_crash_report as crash
        try:
            raise RuntimeError('boom')
        except RuntimeError as exc:
            payload = self._capture_threaded(lambda: crash.report_python_exception(self.server, exc))
        self._assert_no_secrets(payload)

    def test_local_load_payload_injects_target(self):
        import jp_crash_report as crash
        payload = self._capture_threaded(
            lambda: crash.report_local_load_error(self.server, 'asset_404', target='a.dat'))
        self._assert_no_secrets(payload)

    def test_upload_pending_injects_target_and_clamp_keeps_it(self):
        import os
        import jp_crash_report as crash
        crash.clear_pending(self.state_dir)
        dump = self.state_dir / crash.PENDING_FILENAME
        dump.write_text('sig=SIGSEGV\npc=other+0x10\nlr=other+0x20\nf0=other+0x30\n', encoding='utf-8')
        captured = {}
        def fake_send(url, payload, timeout=10):
            captured.update(json.loads(json.dumps(payload)))
            return True
        with mock.patch.dict(os.environ, {'EXVKR_ALLOW_WIN_CRASH_REPORT': '1'}), \
                mock.patch.object(crash, '_send_payload', side_effect=fake_send):
            crash._upload_pending_once(self.state_dir)
        self._assert_no_secrets(captured)
        big = dict(captured)
        big['detail'] = {'frames': ['x' * 4000] * 20, 'recent_reqs': ['y' * 1000] * 10}
        decoded = json.loads(crash._clamp_json_payload(big).decode('utf-8'))
        self.assertEqual(decoded.get('sync_key_hash'), self.expected_hash)
        self.assertEqual(decoded.get('slot_id'), 'slot-1')


class LegacyPlainMigrationTests(unittest.TestCase):
    def setUp(self):
        import jp_accounts as accounts
        self.accounts = accounts
        accounts._LOGIN_STARTED = False
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.state_dir = Path(self._tmp.name)

    def _setup(self, *, rank=10, cleared=3, synced='', label='내 계정',
               sync_key=SYNC_KEY, pin=PIN, last_sync_at='', auto_sync=True):
        import threading
        sync.save_config(self.state_dir, {
            'server_url': sync.DEFAULT_SERVER_URL, 'sync_key': sync_key, 'pin': pin,
            'device_name': 'test-device', 'last_sync_at': last_sync_at,
            'auto_sync': auto_sync,
        })
        campaign = {
            'identity': {'user_id': '500000001', 'handle_name': '테스터'},
            'rank': {'level': rank, 'exp': 0},
            'currencies': {'lapis_free': 100, 'gil': 10},
            'roster': [{'master_id': '1'}],
            'progress': {'cleared_missions': [str(i) for i in range(cleared)]},
        }
        text = json.dumps(campaign, ensure_ascii=False)
        acc_dir = self.state_dir / 'accounts' / 'acc1'
        acc_dir.mkdir(parents=True)
        (acc_dir / 'campaign.json').write_text(text, encoding='utf-8')
        (self.state_dir / 'campaign.json').write_text(text, encoding='utf-8')
        acc = {
            'id': 'acc1', 'label': label, 'sync_slot_id': 'slot-1',
            'created_at': '2026-01-01T00:00:00Z', 'updated_at': '2026-01-02T00:00:00Z',
        }
        if synced:
            acc['synced_remote_at'] = synced
        (self.state_dir / 'accounts' / 'index.json').write_text(
            json.dumps({'active_id': 'acc1', 'accounts': [acc]}), encoding='utf-8')
        self.server = type('Srv', (), {
            'st': type('St', (), {'STATE_FILE': str(self.state_dir / 'campaign.json'), 'STATE_SLOT': 0})(),
            'State': type('State', (), {'player': None})(),
            'STATE_LOCK': threading.Lock(),
        })()

    def _remote_bundle(self, *, rank=200, label='원격 라벨'):
        campaign = {
            'identity': {'user_id': '500000999', 'handle_name': '원격유저'},
            'rank': {'level': rank, 'exp': 0},
            'currencies': {'lapis_free': 9999, 'gil': 10},
            'roster': [{'master_id': '1'}] * 5,
            'progress': {'cleared_missions': [str(i) for i in range(50)]},
        }
        return json.dumps({
            'format': 'exvius-kr-account-v1', 'label': label,
            'campaign': campaign, 'sidecars': {},
        }, ensure_ascii=False).encode('utf-8')

    def _run(self, remote_raw=None, remote_meta=None, fail_get=False):
        import base64
        puts = []
        meta_headers = {}
        if remote_meta is not None:
            meta_headers = {'x-slot-meta': base64.b64encode(
                json.dumps(remote_meta, ensure_ascii=False).encode('utf-8')).decode('ascii')}

        def fake_http(url, method='GET', headers=None, body=None, timeout=20):
            if method == 'GET':
                if fail_get:
                    raise RuntimeError('network down')
                if remote_raw is None:
                    raise RuntimeError('서버 오류 (404): HTTP 404')
                return 200, meta_headers, remote_raw
            if method == 'PUT':
                meta = json.loads(base64.b64decode(headers['X-Slot-Meta']).decode('utf-8'))
                puts.append({'url': url, 'body': body, 'meta': meta})
                return 200, {}, json.dumps(
                    {'slot': {'slot_id': 'slot-1', 'updated_at': '2026-01-03T00:00:00Z'}}).encode('utf-8')
            raise AssertionError(method)

        with mock.patch.object(sync, '_http_request', side_effect=fake_http):
            result = self.accounts.maybe_migrate_legacy_plain_sync(self.server)
        return result, puts

    def _marker(self):
        return sync.load_config(self.state_dir).get('plain_migrated_v1')

    def test_a_new_device_empty_local_remote_rank200_preserved(self):
        self._setup(rank=1, cleared=0, label='새 기기 로컬')
        remote_bundle = self._remote_bundle(rank=200)
        remote_raw = sync.encrypt_blob(gzip.compress(remote_bundle, compresslevel=6), PIN)
        remote_meta = {'label': '원격 서버 라벨', 'rank': 200, 'units': 5,
                       'user_id': '500000999', 'handle_name': '원격유저'}
        result, puts = self._run(remote_raw, remote_meta)
        self.assertTrue(result)
        self.assertEqual(len(puts), 1)
        self.assertTrue(puts[0]['body'].startswith(b'\x1f\x8b'), puts[0]['body'][:4])
        self.assertFalse(puts[0]['body'].startswith(sync.ENC_MAGIC))
        # 원격 정본 바이트 그대로이며 로컬 랭크 1이 서버를 덮어쓰지 않는다.
        self.assertEqual(gzip.decompress(puts[0]['body']), remote_bundle)
        bundle = json.loads(remote_bundle.decode('utf-8'))
        self.assertEqual(bundle['campaign']['rank']['level'], 200)
        self.assertEqual(puts[0]['meta']['label'], '원격 서버 라벨')
        self.assertEqual(puts[0]['meta']['rank'], 200)
        self.assertEqual(puts[0]['meta']['migration'], 'legacy-plain-migration')
        self.assertTrue(self._marker())

    def test_b_old_local_remote_latest_reuploaded_label_kept_second_skip(self):
        self._setup(rank=10, cleared=3, label='내 계정', synced='2026-01-01T00:00:00Z')
        remote_bundle = self._remote_bundle(rank=120)
        remote_raw = sync.encrypt_blob(gzip.compress(remote_bundle, compresslevel=6), PIN)
        remote_meta = {'label': '서버 최신 라벨', 'rank': 120, 'units': 5}
        result, puts = self._run(remote_raw, remote_meta)
        self.assertTrue(result)
        self.assertEqual(len(puts), 1)
        self.assertEqual(gzip.decompress(puts[0]['body']), remote_bundle)
        self.assertEqual(puts[0]['meta']['label'], '서버 최신 라벨')
        self.assertTrue(self._marker())
        idx = json.loads((self.state_dir / 'accounts' / 'index.json').read_text(encoding='utf-8'))
        self.assertEqual(idx['accounts'][0]['label'], '내 계정')
        # 2회차는 마커로 스킵한다.
        result2, puts2 = self._run(remote_raw, remote_meta)
        self.assertFalse(result2)
        self.assertEqual(puts2, [])

    def test_c_remote_already_plain_gzip_marker_only(self):
        self._setup(rank=10, cleared=3)
        remote_bundle = self._remote_bundle(rank=80)
        remote_raw = gzip.compress(remote_bundle, compresslevel=6)
        result, puts = self._run(remote_raw, {'label': '서버 라벨', 'rank': 80})
        self.assertTrue(result)
        self.assertEqual(puts, [])
        self.assertTrue(self._marker())

    def test_d_remote_404_empty_local_with_last_sync_skipped(self):
        self._setup(rank=1, cleared=0, synced='2026-01-01T00:00:00Z',
                    last_sync_at='2026-01-01T00:00:00Z')
        result, puts = self._run(None)
        self.assertFalse(result)
        self.assertEqual(puts, [])
        self.assertFalse(self._marker())

    def test_e_remote_404_local_progress_uploaded_once(self):
        self._setup(rank=5, cleared=2, label='내 계정')
        result, puts = self._run(None)
        self.assertTrue(result)
        self.assertEqual(len(puts), 1)
        self.assertTrue(puts[0]['body'].startswith(b'\x1f\x8b'), puts[0]['body'][:4])
        bundle = json.loads(gzip.decompress(puts[0]['body']).decode('utf-8'))
        self.assertEqual(bundle['campaign']['rank']['level'], 5)
        self.assertEqual(puts[0]['meta']['label'], '내 계정')
        self.assertEqual(puts[0]['meta']['migration'], 'legacy-plain-migration')
        self.assertTrue(self._marker())

    def test_f_auto_sync_off_skips_pull_and_migration(self):
        self._setup(rank=5, cleared=2, auto_sync=False)
        result, puts = self._run(None)
        self.assertFalse(result)
        self.assertEqual(puts, [])
        self.assertFalse(self._marker())
        order = []

        def fake_migration(server):
            order.append('migration')
            return True

        def fake_pull(server, list_timeout=4, pull_timeout=6, abort_if_logged_in=False):
            order.append('pull')
            return True

        with mock.patch.object(self.accounts, '_auto_pull_on_startup_sync_inner', side_effect=fake_pull), \
                mock.patch.object(self.accounts, 'maybe_migrate_legacy_plain_sync', side_effect=fake_migration):
            pulled = self.accounts.auto_pull_on_startup(self.server, background=False)
        self.assertFalse(pulled)
        self.assertEqual(order, [])

    def test_g_network_failure_no_raise_no_marker(self):
        self._setup(rank=5, cleared=2)
        result, puts = self._run(None, fail_get=True)
        self.assertFalse(result)
        self.assertEqual(puts, [])
        self.assertFalse(self._marker())

    def test_g2_wrong_pin_no_raise_no_marker(self):
        self._setup(rank=5, cleared=2, pin='9999')
        remote_bundle = self._remote_bundle(rank=200)
        remote_raw = sync.encrypt_blob(gzip.compress(remote_bundle, compresslevel=6), PIN)
        result, puts = self._run(remote_raw, {'label': '원격 라벨', 'rank': 200})
        self.assertFalse(result)
        self.assertEqual(puts, [])
        self.assertFalse(self._marker())


if __name__ == '__main__':
    unittest.main()
