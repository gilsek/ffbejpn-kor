from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request

HERE = Path(__file__).resolve().parent
OVERLAY_DIR = HERE / 'engine_overlay'
ENGINE_APP = HERE / 'out' / 'ios_engine_runtime' / 'app'
if ENGINE_APP.is_dir() and str(ENGINE_APP) not in sys.path:
    sys.path.insert(0, str(ENGINE_APP))
if str(OVERLAY_DIR) not in sys.path:
    sys.path.insert(0, str(OVERLAY_DIR))
os.environ.setdefault('MST_DIR', str(HERE / 'out' / 'jp_offline' / 'engine' / 'static' / 'mst_decoded'))

import jp_accounts
import jp_account_sync
from player_state import PlayerState, switch_position


class _FakeState:
    def __init__(self, player):
        self.player = player
        self.state_dirty = False


class _FakeSt:
    def __init__(self, state_file):
        self.STATE_FILE = str(state_file)
        self.STATE_SLOT = 0


class _FakeServer:
    def __init__(self, state_file):
        self.STATE_LOCK = threading.RLock()
        self.st = _FakeSt(state_file)
        player = PlayerState.load(str(state_file), slot=0, mode='live')
        self.State = _FakeState(player)


class _FakeGame:
    def __init__(self, state_file):
        self.server = _FakeServer(state_file)


class _MockSyncHandler(BaseHTTPRequestHandler):
    store = {'groups': {}, 'slots': {}}

    def log_message(self, fmt, *args):
        return

    def _send_json(self, status, obj):
        body = json.dumps(obj).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth(self):
        k = (self.headers.get('X-Sync-Key') or '').lower()
        p = (self.headers.get('X-Pin-Hash') or '').lower()
        if k not in self.store['groups']:
            self._send_json(404, {'ok': False, 'error': 'not found'})
            return None
        if self.store['groups'][k] != p:
            self._send_json(401, {'ok': False, 'error': 'bad pin'})
            return None
        return k

    def do_POST(self):
        if self.path == '/v1/sync/register':
            k = (self.headers.get('X-Sync-Key') or '').lower()
            p = (self.headers.get('X-Pin-Hash') or '').lower()
            if k in self.store['groups']:
                return self._send_json(409, {'ok': False, 'error': 'exists'})
            self.store['groups'][k] = p
            self.store['slots'][k] = {}
            return self._send_json(201, {'ok': True})
        if self.path == '/v1/sync/pair':
            k = self._auth()
            if not k:
                return
            length = int(self.headers.get('Content-Length') or '0')
            body = json.loads(self.rfile.read(length).decode('utf-8'))
            code = '482917'
            self.store.setdefault('pairs', {})[code] = {
                'sync_key_hash': k,
                'encrypted_key': body['encrypted_key'],
                'attempts': 0,
                'expires_at': '2099-01-01T00:00:00Z',
            }
            return self._send_json(201, {'ok': True, 'code': code, 'expires_at': '2099-01-01T00:00:00Z', 'ttl_seconds': 600})
        if self.path == '/v1/sync/pair/claim':
            length = int(self.headers.get('Content-Length') or '0')
            body = json.loads(self.rfile.read(length).decode('utf-8'))
            code = ''.join(ch for ch in str(body.get('code') or '') if ch.isdigit())
            pairs = self.store.setdefault('pairs', {})
            row = pairs.get(code)
            if not row:
                return self._send_json(404, {'ok': False, 'error': '연결 코드가 없거나 만료되었습니다.'})
            if row['attempts'] >= 5:
                del pairs[code]
                return self._send_json(410, {'ok': False, 'error': 'too many attempts'})
            row['attempts'] += 1
            return self._send_json(200, {
                'ok': True,
                'encrypted_key': row['encrypted_key'],
                'expires_at': row['expires_at'],
                'remaining_attempts': 5 - row['attempts'],
            })
        self._send_json(404, {'ok': False, 'error': 'not found'})

    def do_GET(self):
        k = self._auth()
        if not k:
            return
        if self.path == '/v1/sync/slots':
            slots = [v['meta'] for v in self.store['slots'][k].values()]
            return self._send_json(200, {'ok': True, 'slots': slots})
        if self.path.startswith('/v1/sync/slots/'):
            sid = self.path.split('/')[-1]
            item = self.store['slots'][k].get(sid)
            if not item:
                return self._send_json(404, {'ok': False, 'error': 'missing'})
            import base64
            meta_b64 = base64.b64encode(json.dumps(item['meta']).encode('utf-8')).decode('ascii')
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('X-Slot-Meta', meta_b64)
            self.send_header('Content-Length', str(len(item['blob'])))
            self.end_headers()
            self.wfile.write(item['blob'])
            return
        self._send_json(404, {'ok': False, 'error': 'not found'})

    def do_PUT(self):
        k = self._auth()
        if not k:
            return
        if self.path.startswith('/v1/sync/slots/'):
            import base64
            sid = self.path.split('/')[-1]
            length = int(self.headers.get('Content-Length') or '0')
            blob = self.rfile.read(length)
            meta = json.loads(base64.b64decode(self.headers.get('X-Slot-Meta') or '').decode('utf-8'))
            meta['slot_id'] = sid
            meta['size_bytes'] = len(blob)
            meta['updated_at'] = '2026-11-22T00:00:00Z'
            self.store['slots'][k][sid] = {'meta': meta, 'blob': blob}
            return self._send_json(200, {'ok': True, 'slot': meta})
        self._send_json(404, {'ok': False, 'error': 'not found'})

    def do_DELETE(self):
        k = self._auth()
        if not k:
            return
        if self.path.startswith('/v1/sync/slots/'):
            sid = self.path.split('/')[-1]
            if sid not in self.store['slots'][k]:
                return self._send_json(404, {'ok': False, 'error': 'missing'})
            del self.store['slots'][k][sid]
            return self._send_json(200, {'ok': True, 'deleted': sid})
        if self.path.startswith('/v1/sync/pair/'):
            code = self.path.split('/')[-1]
            pairs = self.store.setdefault('pairs', {})
            if code in pairs and pairs[code]['sync_key_hash'] == k:
                del pairs[code]
            return self._send_json(200, {'ok': True, 'deleted': code})
        self._send_json(404, {'ok': False, 'error': 'not found'})


class TestJpAccounts(unittest.TestCase):
    def setUp(self):
        jp_accounts._LOGIN_STARTED = False
        self.tmp = Path(tempfile.mkdtemp(prefix='exv_acc_test_'))
        self.state_dir = self.tmp / 'state'
        self.state_dir.mkdir(parents=True)
        self.state_file = self.state_dir / 'campaign.json'
        p = PlayerState.load('', slot=0, mode='live')
        p.data['identity']['handle_name'] = '테스트유저'
        p.data['currencies']['lapis_free'] = 12345
        p.save(str(self.state_file), force=True)
        self.game = _FakeGame(self.state_file)

    def tearDown(self):
        jp_accounts._LOGIN_STARTED = False
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _call(self, payload):
        return json.loads(jp_accounts.handle_action(self.game, json.dumps(payload)))

    def test_ui_renders(self):
        res = self._call({'op': 'get_ui'})
        self.assertTrue(res['ok'])
        self.assertIn('계정 관리', res['html'])
        self.assertIn('https://ffbekr.gilsek.me', res['html'])

    def test_migration_create_clone_rename_switch_delete(self):
        backups = self.state_dir / 'backups'
        backups.mkdir()
        shutil.copyfile(self.state_file, backups / 'campaign-1000.json')

        lst = self._call({'op': 'list'})
        self.assertTrue(lst['ok'])
        self.assertEqual(len(lst['accounts']), 1)
        self.assertEqual(lst['accounts'][0]['handle_name'], '테스트유저')
        self.assertEqual(lst['accounts'][0]['lapis'], 12345)
        self.assertEqual(len(lst['backups']), 1)

        created = self._call({'op': 'create', 'label': '부계정'})
        self.assertTrue(created['ok'])
        self.assertEqual(len(created['accounts']), 2)
        second_id = created['created_id']

        renamed = self._call({'op': 'rename', 'id': second_id, 'label': '부계정2'})
        self.assertTrue(renamed['ok'])
        self.assertEqual([a['label'] for a in renamed['accounts'] if a['id'] == second_id][0], '부계정2')

        cloned = self._call({'op': 'clone', 'id': 'acc_default', 'label': '복제계정'})
        self.assertTrue(cloned['ok'])
        self.assertEqual(len(cloned['accounts']), 3)

        del_active = self._call({'op': 'delete', 'id': 'acc_default'})
        self.assertFalse(del_active['ok'])

        switched = self._call({'op': 'switch', 'id': second_id})
        self.assertTrue(switched['ok'])
        self.assertTrue(switched['restart_required'])
        self.assertEqual(switched['active_id'], second_id)
        for sid in (10003001, 10000826):
            pos = switch_position(sid)
            if pos:
                self.assertIn(pos[1], self.game.server.State.player.switches.get(pos[0], set()))

        deleted = self._call({'op': 'delete', 'id': 'acc_default'})
        self.assertTrue(deleted['ok'])
        self.assertEqual(len(deleted['accounts']), 2)

        restored = self._call({'op': 'switch', 'backup_file': 'campaign-1000.json'})
        self.assertTrue(restored['ok'])
        self.assertTrue(restored['restart_required'])
        self.assertEqual(len(restored['accounts']), 3)

    def test_export_import_and_validation(self):
        exp = self._call({'op': 'export', 'id': 'acc_default'})
        self.assertTrue(exp['ok'])
        self.assertTrue(exp['filename'].endswith('.json'))

        imp = self._call({'op': 'import', 'content': exp['content'], 'label': '가져온슬롯'})
        self.assertTrue(imp['ok'])
        self.assertEqual(len(imp['accounts']), 2)

        raw_imp = self._call({'op': 'import', 'content': self.state_file.read_text(encoding='utf-8')})
        self.assertTrue(raw_imp['ok'])
        self.assertEqual(len(raw_imp['accounts']), 3)

        bad = self._call({'op': 'import', 'content': '{"not": "a save"}'})
        self.assertFalse(bad['ok'])

    def test_encryption_roundtrip_and_wrong_pin(self):
        pt = b'{"hello":"world"}' * 10
        blob = jp_account_sync.encrypt_blob(pt, '1234')
        self.assertEqual(jp_account_sync.decrypt_blob(blob, '1234'), pt)
        with self.assertRaises(ValueError):
            jp_account_sync.decrypt_blob(blob, '9999')

    def test_sync_mock_server_roundtrip(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'UnitTest',
            })
            self.assertTrue(cfg['ok'])
            self.assertTrue(cfg['sync']['sync_key'].startswith('EXV-'))

            push = self._call({'op': 'sync_push', 'id': 'acc_default'})
            self.assertTrue(push['ok'])
            self.assertEqual(len(push['remote_slots']), 1)

            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_test2_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                p2 = PlayerState.load('', slot=0, mode='live')
                p2.save(str(sf2), force=True)
                g2 = _FakeGame(sf2)
                c2 = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_configure',
                    'mode': 'connect',
                    'server_url': base,
                    'sync_key': cfg['sync']['sync_key'],
                    'pin': '4321',
                })))
                self.assertTrue(c2['ok'])
                pulled = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_pull',
                    'slot_id': 'acc_default',
                })))
                self.assertTrue(pulled['ok'])
                self.assertEqual(pulled['accounts'][-1]['lapis'], 12345)
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)

            deleted = self._call({'op': 'sync_delete_remote', 'slot_id': 'acc_default'})
            self.assertTrue(deleted['ok'])
            self.assertEqual(len(deleted['remote_slots']), 0)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_sync_pair_code_roundtrip(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}, 'pairs': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])

            pair = self._call({'op': 'sync_pair_create'})
            self.assertTrue(pair['ok'])
            self.assertRegex(pair['code'], r'^\d{6}$')

            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_pair_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                p2 = PlayerState.load('', slot=0, mode='live')
                p2.save(str(sf2), force=True)
                g2 = _FakeGame(sf2)

                bad = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_pair_claim',
                    'server_url': base,
                    'code': pair['code'],
                    'pin': '9999',
                    'device_name': 'DeviceB',
                })))
                self.assertFalse(bad['ok'])

                ok = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_pair_claim',
                    'server_url': base,
                    'code': pair['code'],
                    'pin': '4321',
                    'device_name': 'DeviceB',
                })))
                self.assertTrue(ok['ok'])
                self.assertEqual(ok['sync']['sync_key'], cfg['sync']['sync_key'])

                again = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_pair_claim',
                    'server_url': base,
                    'code': pair['code'],
                    'pin': '4321',
                    'device_name': 'DeviceB',
                })))
                self.assertFalse(again['ok'])
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_auto_sync_startup_pull_and_background_push(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])
            self.assertTrue(cfg['sync']['auto_sync'])

            bg1 = self._call({'op': 'sync_background_push'})
            self.assertTrue(bg1['ok'] and bg1['pushed'])
            bg2 = self._call({'op': 'sync_background_push'})
            self.assertTrue(bg2['ok'] and not bg2['pushed'])

            off = self._call({'op': 'sync_set_auto', 'enabled': False})
            self.assertTrue(off['ok'] and not off['sync']['auto_sync'])
            self.game.server.State.player.data['currencies']['lapis_free'] = 55555
            self.game.server.State.player.save(str(self.state_file), force=True)
            bg_off = self._call({'op': 'sync_background_push'})
            self.assertTrue(bg_off['ok'] and not bg_off['pushed'])

            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_auto_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                p2 = PlayerState.load('', slot=0, mode='live')
                p2.save(str(sf2), force=True)
                g2 = _FakeGame(sf2)
                c2 = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_configure',
                    'mode': 'connect',
                    'server_url': base,
                    'sync_key': cfg['sync']['sync_key'],
                    'pin': '4321',
                })))
                self.assertTrue(c2['ok'])
                idx = jp_accounts.ensure_initialized(g2.server)
                idx['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
                jp_accounts._save_index(tmp2 / 'state', idx)
                os.utime(sf2, (1577836800, 1577836800))

                self.assertTrue(jp_accounts.auto_pull_on_startup(g2.server))
                self.assertEqual(g2.server.State.player.data['currencies']['lapis_free'], 12345)
                self.assertFalse(jp_accounts.auto_pull_on_startup(g2.server))
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_backup_dedup_cap_and_unique_user_ids(self):
        state_dir = self.state_file.parent
        res_list = self._call({'op': 'list'})
        self.assertTrue(res_list['ok'])
        uid1 = res_list['accounts'][0]['user_id']
        self.assertRegex(uid1, r'^[5-9]\d{8}$')

        res_create = self._call({'op': 'create', 'label': 'Slot2'})
        self.assertTrue(res_create['ok'])
        uid2 = next(a['user_id'] for a in res_create['accounts'] if a['id'] == res_create['created_id'])
        self.assertRegex(uid2, r'^[5-9]\d{8}$')
        self.assertNotEqual(uid1, uid2)

        res_clone = self._call({'op': 'clone', 'id': res_create['created_id'], 'label': 'Slot3'})
        self.assertTrue(res_clone['ok'])
        uids = [a['user_id'] for a in res_clone['accounts']]
        self.assertEqual(len(uids), 3)
        self.assertEqual(len(set(uids)), 3)

        b1 = jp_accounts._backup_current_save(state_dir)
        self.assertIsNotNone(b1)
        b2 = jp_accounts._backup_current_save(state_dir)
        self.assertIsNone(b2)

        for i in range(jp_accounts.MAX_BACKUPS + 5):
            self.game.server.State.player.data['currencies']['lapis_free'] = 1000 + i
            self.game.server.State.player.save(str(self.state_file), force=True)
            jp_accounts._backup_current_save(state_dir)
        backups = list((state_dir / 'backups').glob('*.json'))
        self.assertLessEqual(len(backups), jp_accounts.MAX_BACKUPS)

    def test_auto_pull_aborts_when_login_already_started(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'UnitTest',
            })
            self.assertTrue(cfg['ok'])
            self.assertTrue(self._call({'op': 'sync_push', 'id': 'acc_default'})['ok'])

            self.game.server.State.player.data['currencies']['lapis_free'] = 777
            self.game.server.State.player.save(str(self.state_file), force=True)
            idx = jp_accounts.ensure_initialized(self.game.server)
            idx['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
            jp_accounts._save_index(self.state_dir, idx)

            jp_accounts.maybe_auto_push_for_request(self.game.server, '/action/4kA1Ne05')
            self.assertTrue(jp_accounts._LOGIN_STARTED)
            self.assertFalse(
                jp_accounts._auto_pull_on_startup_sync(
                    self.game.server, list_timeout=2, pull_timeout=4, abort_if_logged_in=True
                )
            )
            self.assertEqual(self.game.server.State.player.data['currencies']['lapis_free'], 777)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_auto_pull_aborts_when_active_slot_switched_mid_pull(self):
        state_dir = self.state_dir
        idx = jp_accounts.ensure_initialized(self.game.server)
        created = self._call({'op': 'create', 'label': 'Slot2'})
        self.assertTrue(created['ok'])
        second_id = created['created_id']

        remote_campaign = json.loads(self.state_file.read_text(encoding='utf-8'))
        remote_campaign['currencies']['lapis_free'] = 99999
        bundle_bytes = json.dumps({
            'format': jp_accounts.BUNDLE_FORMAT,
            'label': 'RemoteAcc1',
            'campaign': remote_campaign,
            'sidecars': {},
        }, ensure_ascii=False).encode('utf-8')

        jp_account_sync.save_config(state_dir, {
            'auto_sync': True,
            'sync_key': 'EXV-TEST-0001',
            'pin': '4321',
            'server_url': 'http://127.0.0.1:1',
        })
        idx = jp_accounts.ensure_initialized(self.game.server)
        idx['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
        jp_accounts._save_index(state_dir, idx)
        os.utime(self.state_file, (1577836800, 1577836800))

        orig_list = jp_account_sync.list_remote
        orig_pull = jp_account_sync.pull_slot
        try:
            jp_account_sync.list_remote = lambda sd, timeout=4: {
                'slots': [{'slot_id': 'acc_default', 'updated_at': '2026-11-22T09:00:00Z'}]
            }

            def _pull_and_switch(sd, slot_id, timeout=6):
                self._call({'op': 'switch', 'id': second_id})
                return {'label': 'RemoteAcc1'}, bundle_bytes

            jp_account_sync.pull_slot = _pull_and_switch
            self.assertFalse(
                jp_accounts._auto_pull_on_startup_sync(
                    self.game.server, list_timeout=2, pull_timeout=4, abort_if_logged_in=True
                )
            )
            cur_idx = jp_accounts.ensure_initialized(self.game.server)
            self.assertEqual(cur_idx['active_id'], second_id)
            self.assertNotEqual(self.game.server.State.player.data['currencies']['lapis_free'], 99999)
        finally:
            jp_account_sync.list_remote = orig_list
            jp_account_sync.pull_slot = orig_pull

    def test_ios_native_http_request_bridge(self):
        import types

        captured = {}

        def _ok_http_request(url, method, headers, body, timeout):
            captured['args'] = (url, method, dict(headers), body, timeout)
            return (200, {'Content-Type': 'application/json', 'X-Test': 'ok'}, b'{"ok":true}')

        fake_cc = types.SimpleNamespace(http_request=_ok_http_request)
        prev = sys.modules.get('_exv_cc')
        sys.modules['_exv_cc'] = fake_cc
        try:
            status, headers, raw = jp_account_sync._http_request(
                'https://ffbekr.gilsek.me/health',
                method='POST',
                headers={'X-Custom': '1'},
                body=b'abc',
                timeout=15,
            )
            self.assertEqual(status, 200)
            self.assertEqual(headers, {'content-type': 'application/json', 'x-test': 'ok'})
            self.assertEqual(raw, b'{"ok":true}')
            self.assertEqual(captured['args'][0], 'https://ffbekr.gilsek.me/health')
            self.assertEqual(captured['args'][1], 'POST')
            self.assertEqual(captured['args'][2]['User-Agent'], jp_account_sync.USER_AGENT)
            self.assertEqual(captured['args'][2]['X-Custom'], '1')
            self.assertEqual(captured['args'][3], b'abc')
            self.assertEqual(captured['args'][4], 15.0)

            def _err_http_request(url, method, headers, body, timeout):
                return (401, {}, b'{"error":"bad pin"}')

            fake_cc.http_request = _err_http_request
            with self.assertRaises(RuntimeError) as ctx401:
                jp_account_sync._http_request('https://ffbekr.gilsek.me/v1/sync/slots')
            self.assertEqual(str(ctx401.exception), '서버 오류 (401): bad pin')

            def _net_err_http_request(url, method, headers, body, timeout):
                raise OSError('The Internet connection appears to be offline.')

            fake_cc.http_request = _net_err_http_request
            with self.assertRaises(RuntimeError) as ctx_net:
                jp_account_sync._http_request('https://ffbekr.gilsek.me/v1/sync/slots')
            self.assertIn('네트워크 연결 실패:', str(ctx_net.exception))
            self.assertIn('offline', str(ctx_net.exception))
        finally:
            if prev is None:
                sys.modules.pop('_exv_cc', None)
            else:
                sys.modules['_exv_cc'] = prev

    def test_battle_end_triggers_immediate_auto_push_bypassing_cooldown(self):
        import time
        from unittest import mock

        jp_account_sync.save_config(self.state_dir, {
            'auto_sync': True,
            'sync_key': 'EXV-TEST-0001',
            'pin': '4321',
            'server_url': 'http://127.0.0.1:1',
        })
        jp_accounts._LAST_AUTO_PUSH_AT = time.monotonic()
        jp_accounts._AUTO_PUSH_TIMER = None

        created_timers = []

        class _FakeTimer:
            def __init__(self, delay, fn):
                self.delay = delay
                self.fn = fn
                self.daemon = False
                self.cancelled = False
                self.started = False
                created_timers.append(self)

            def start(self):
                self.started = True

            def cancel(self):
                self.cancelled = True

        with mock.patch.object(jp_accounts.threading, 'Timer', side_effect=_FakeTimer):
            jp_accounts._LAST_AUTO_PUSH_AT = 0.0
            jp_accounts.maybe_auto_push_for_request(self.game.server, '/action/4kA1Ne05')
            self.assertEqual(len(created_timers), 0)
            jp_accounts._LAST_AUTO_PUSH_AT = time.monotonic()

            jp_accounts.maybe_auto_push_for_request(self.game.server, '/action/x5Unqg2d')
            self.assertEqual(len(created_timers), 1)
            self.assertEqual(created_timers[0].delay, 2.0)
            self.assertTrue(created_timers[0].started)

            jp_accounts.maybe_auto_push_for_request(self.game.server, '/action/x5Unqg2d')
            self.assertEqual(len(created_timers), 2)
            self.assertTrue(created_timers[0].cancelled)
            self.assertFalse(created_timers[1].cancelled)

            for tok in ('JiglLZx6', 'os4k7C0b', 'BQG1rm3y'):
                before = len(created_timers)
                jp_accounts.maybe_auto_push_for_request(self.game.server, f'/action/{tok}')
                self.assertEqual(len(created_timers), before + 1)
                self.assertEqual(created_timers[-1].delay, 2.0)

        jp_accounts._AUTO_PUSH_TIMER = None
        jp_accounts._LAST_AUTO_PUSH_AT = 0.0

    def test_auto_pull_guards_mtime_dirty_and_progress(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])
            bg1 = self._call({'op': 'sync_background_push'})
            self.assertTrue(bg1['ok'] and bg1['pushed'])

            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_guard_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                p2 = PlayerState.load('', slot=0, mode='live')
                p2.data['currencies']['lapis_free'] = 99999
                p2.data['rank'] = {'level': 6, 'exp': 190}
                p2.save(str(sf2), force=True)
                g2 = _FakeGame(sf2)
                c2 = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_configure',
                    'mode': 'connect',
                    'server_url': base,
                    'sync_key': cfg['sync']['sync_key'],
                    'pin': '4321',
                })))
                self.assertTrue(c2['ok'])
                idx = jp_accounts.ensure_initialized(g2.server)
                idx['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
                jp_accounts._save_index(tmp2 / 'state', idx)

                self.assertFalse(jp_accounts.auto_pull_on_startup(g2.server))
                self.assertEqual(g2.server.State.player.data['currencies']['lapis_free'], 99999)

                os.utime(sf2, (1577836800, 1577836800))
                self.assertFalse(jp_accounts.auto_pull_on_startup(g2.server))
                self.assertEqual(g2.server.State.player.data['currencies']['lapis_free'], 99999)

                p2.data['rank'] = {'level': 1, 'exp': 0}
                p2.save(str(sf2), force=True)
                os.utime(sf2, (1577836800, 1577836800))
                scfg = jp_account_sync.load_config(tmp2 / 'state')
                scfg['last_pushed_sha256'] = 'deadbeef'
                jp_account_sync.save_config(tmp2 / 'state', scfg)
                self.assertFalse(jp_accounts.auto_pull_on_startup(g2.server))
                self.assertEqual(g2.server.State.player.data['currencies']['lapis_free'], 99999)
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_parse_iso_ts_manual_push_sha_and_auto_push_conflict_guard(self):
        self.assertGreater(
            jp_accounts._parse_iso_ts('2026-11-24T12:19:59.362Z'),
            jp_accounts._parse_iso_ts('2026-11-24T12:19:59Z'),
        )

        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])

            p = self._call({'op': 'sync_push'})
            self.assertTrue(p['ok'])
            idx = jp_accounts.ensure_initialized(self.game.server)
            acc = jp_accounts._find_account(idx, idx['active_id'])
            scfg = jp_account_sync.load_config(self.state_dir)
            self.assertEqual(scfg['last_pushed_sha256'], jp_accounts._active_bundle_sha256(self.state_dir, acc))

            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_ms_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                PlayerState.load('', slot=0, mode='live').save(str(sf2), force=True)
                g2 = _FakeGame(sf2)
                json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_configure',
                    'mode': 'connect',
                    'server_url': base,
                    'sync_key': cfg['sync']['sync_key'],
                    'pin': '4321',
                })))
                pulled = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_pull',
                    'slot_id': 'acc_default',
                })))
                self.assertTrue(pulled['ok'])
                idx2 = jp_accounts.ensure_initialized(g2.server)
                idx2['accounts'][0]['updated_at'] = '2026-11-20T00:00:00Z'
                idx2['accounts'][0]['synced_remote_at'] = '2026-11-20T00:00:00Z'
                jp_accounts._save_index(tmp2 / 'state', idx2)
                os.utime(sf2, (1795132800, 1795132800))

                self.game.server.State.player.data['currencies']['lapis_free'] = 77777
                self.game.server.State.player.save(str(self.state_file), force=True)
                self._call({'op': 'sync_push'})

                self.assertTrue(jp_accounts.auto_pull_on_startup(g2.server))
                self.assertEqual(g2.server.State.player.data['currencies']['lapis_free'], 77777)

                idx2 = jp_accounts.ensure_initialized(g2.server)
                idx2['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
                idx2['accounts'][0]['synced_remote_at'] = '2020-01-01T00:00:00Z'
                jp_accounts._save_index(tmp2 / 'state', idx2)
                g2.server.State.player.data['currencies']['lapis_free'] = 11111
                g2.server.State.player.save(str(sf2), force=True)
                self.assertFalse(jp_accounts._run_auto_push_now(g2.server, reason='battle_end'))
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_auto_push_then_auto_pull_hash_consistency(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])
            self.assertTrue(jp_accounts._run_auto_push_now(self.game.server, reason='battle_end'))
            scfg = jp_account_sync.load_config(self.state_dir)
            idx = jp_accounts.ensure_initialized(self.game.server)
            active_acc = jp_accounts._find_account(idx, idx['active_id'])
            expected_sha = jp_accounts._active_bundle_sha256(self.state_dir, active_acc)
            self.assertEqual(scfg['last_pushed_sha256'], expected_sha)

            self.game.server.State.player.data['currencies']['lapis_free'] = 55555
            self.game.server.State.player.save(str(self.state_file), force=True)
            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_h1_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                p2 = PlayerState.load('', slot=0, mode='live')
                p2.data['currencies']['lapis_free'] = 88888
                p2.save(str(sf2), force=True)
                g2 = _FakeGame(sf2)
                json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_configure',
                    'mode': 'connect',
                    'server_url': base,
                    'sync_key': cfg['sync']['sync_key'],
                    'pin': '4321',
                })))
                self.assertTrue(jp_accounts._run_auto_push_now(g2.server, reason='battle_end'))
                idx_a = jp_accounts.ensure_initialized(self.game.server)
                idx_a['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
                idx_a['accounts'][0]['synced_remote_at'] = '2020-01-01T00:00:00Z'
                jp_accounts._save_index(self.state_dir, idx_a)
                os.utime(self.state_file, (1577836800, 1577836800))
                scfg['last_pushed_sha256'] = jp_accounts._active_bundle_sha256(self.state_dir, idx_a['accounts'][0])
                jp_account_sync.save_config(self.state_dir, scfg)
                self.assertTrue(jp_accounts.auto_pull_on_startup(self.game.server))
                self.assertEqual(self.game.server.State.player.data['currencies']['lapis_free'], 88888)
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_skipped_auto_push_does_not_bump_updated_at(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
            })
            self.assertTrue(self._call({'op': 'sync_push'})['ok'])

            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_h2_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                PlayerState.load('', slot=0, mode='live').save(str(sf2), force=True)
                g2 = _FakeGame(sf2)
                json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_configure',
                    'mode': 'connect',
                    'server_url': base,
                    'sync_key': cfg['sync']['sync_key'],
                    'pin': '4321',
                })))
                idx2 = jp_accounts.ensure_initialized(g2.server)
                idx2['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
                jp_accounts._save_index(tmp2 / 'state', idx2)
                jp_accounts.sync_active_to_slot(g2.server)
                g2.server.State.player.data['currencies']['lapis_free'] = 22222
                g2.server.State.player.save(str(sf2), force=True)
                jp_accounts.sync_active_to_slot(g2.server)
                idx2 = jp_accounts.ensure_initialized(g2.server)
                idx2['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
                jp_accounts._save_index(tmp2 / 'state', idx2)
                json.loads(jp_accounts.handle_action(g2, json.dumps({'op': 'list'})))
                idx2_after = jp_accounts.ensure_initialized(g2.server)
                self.assertEqual(idx2_after['accounts'][0]['updated_at'], '2020-01-01T00:00:00Z')
                self.assertFalse(jp_accounts._run_auto_push_now(g2.server, reason='battle_end'))
                self.assertFalse(jp_accounts._run_auto_push_now(g2.server, reason='battle_end'))
                self.assertEqual(jp_accounts.ensure_initialized(g2.server)['accounts'][0]['updated_at'], '2020-01-01T00:00:00Z')
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_inactive_slot_pull_does_not_clobber_active_sha(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
            })
            created = self._call({'op': 'create', 'label': 'SubSlot'})
            sub_id = created['created_id']
            self.assertTrue(self._call({'op': 'sync_push', 'id': 'all'})['ok'])
            active_sha = jp_account_sync.load_config(self.state_dir)['last_pushed_sha256']
            self.assertTrue(active_sha)

            pulled = self._call({'op': 'sync_pull', 'slot_id': sub_id})
            self.assertTrue(pulled['ok'])
            self.assertFalse(pulled['restart_required'])
            self.assertEqual(jp_account_sync.load_config(self.state_dir)['last_pushed_sha256'], active_sha)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_account_ui_no_inline_label_onclick(self):
        import jp_account_ui
        html = jp_account_ui.render_html()
        self.assertNotIn('onclick="renameSlot', html)
        self.assertNotIn('onclick="switchSlot', html)
        self.assertIn("data-action=\"rename\"", html)
        self.assertIn("addEventListener('click'", html)

    def test_non_battle_request_schedules_debounced_auto_push(self):
        jp_accounts._LOGIN_STARTED = False
        jp_accounts._LAST_AUTO_PUSH_AT = 0.0
        jp_account_sync.configure_res = None
        state_dir = self.state_dir
        jp_account_sync.save_config(state_dir, {
            'server_url': 'https://ffbekr.gilsek.me',
            'sync_key': 'EXV-TEST-KEY1-ABCD',
            'pin': '4321',
            'auto_sync': True,
        })
        scheduled = []
        orig_sched = jp_accounts.schedule_auto_push
        jp_accounts.schedule_auto_push = lambda srv, reason='checkpoint', immediate=False: scheduled.append((reason, immediate))
        try:
            jp_accounts.maybe_auto_push_for_request(self.game.server, '/lapis/app/php/gme/actionSymbol/4kA1Ne05.php')
            jp_accounts.maybe_auto_push_for_request(self.game.server, '/lapis/app/php/gme/actionSymbol/MissionClaimDummy.php')
            self.assertEqual(scheduled, [('save', False)])
        finally:
            jp_accounts.schedule_auto_push = orig_sched
            if jp_accounts._AUTO_PUSH_TIMER is not None:
                jp_accounts._AUTO_PUSH_TIMER.cancel()
                jp_accounts._AUTO_PUSH_TIMER = None

    def test_auto_pull_succeeds_when_remote_ahead_despite_unpushed_and_newer_mtime(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])
            self.game.server.State.player.data['rank'] = {'level': 10, 'exp': 500}
            self.game.server.State.player.data['currencies']['lapis_free'] = 77777
            self.game.server.State.player.save(str(self.state_file), force=True)
            bg1 = self._call({'op': 'sync_background_push'})
            self.assertTrue(bg1['ok'] and bg1['pushed'])

            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_ahead_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                p2 = PlayerState.load('', slot=0, mode='live')
                p2.data['rank'] = {'level': 2, 'exp': 10}
                p2.data['currencies']['lapis_free'] = 11111
                p2.save(str(sf2), force=True)
                g2 = _FakeGame(sf2)
                c2 = json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_configure',
                    'mode': 'connect',
                    'server_url': base,
                    'sync_key': cfg['sync']['sync_key'],
                    'pin': '4321',
                })))
                self.assertTrue(c2['ok'])
                idx = jp_accounts.ensure_initialized(g2.server)
                idx['accounts'][0]['updated_at'] = '2020-01-01T00:00:00Z'
                jp_accounts._save_index(tmp2 / 'state', idx)
                scfg = jp_account_sync.load_config(tmp2 / 'state')
                scfg['last_pushed_sha256'] = 'deadbeef'
                jp_account_sync.save_config(tmp2 / 'state', scfg)

                self.assertTrue(jp_accounts.auto_pull_on_startup(g2.server))
                self.assertEqual(g2.server.State.player.data['currencies']['lapis_free'], 77777)
                self.assertEqual(g2.server.State.player.data['rank']['level'], 10)
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_sync_active_to_slot_does_not_pollute_synced_remote_at(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])
            self.assertTrue(jp_accounts._run_auto_push_now(self.game.server, reason='battle_end'))

            idx = jp_accounts.ensure_initialized(self.game.server)
            idx['accounts'][0]['synced_remote_at'] = '2020-01-01T00:00:00Z'
            jp_accounts._save_index(self.state_dir, idx)
            self.game.server.State.player.data['currencies']['lapis_free'] = 33333
            self.game.server.State.player.save(str(self.state_file), force=True)
            jp_accounts.sync_active_to_slot(self.game.server)
            idx_after = jp_accounts.ensure_initialized(self.game.server)
            self.assertEqual(idx_after['accounts'][0]['synced_remote_at'], '2020-01-01T00:00:00Z')
            self.assertFalse(jp_accounts._run_auto_push_now(self.game.server, reason='save'))
            scfg = jp_account_sync.load_config(self.state_dir)
            scfg['last_pushed_sha256'] = jp_accounts._active_bundle_sha256(self.state_dir, idx_after['accounts'][0])
            jp_account_sync.save_config(self.state_dir, scfg)
            self.assertTrue(jp_accounts.auto_pull_on_startup(self.game.server))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_action_symbol_login_chain_resolved_via_by_token(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.game.server.State.by_token = {
                'fSG1eXI9': [{'request_id': '75fYdNxq', 'class': 'InitializeRequest'}],
                '1YWTzU9h': [{'request_id': 'Daud71Hn', 'class': 'RoutineHomeUpdateRequest'}],
                'iP9ogKy6': [{'request_id': 'vw9RP3i4', 'class': 'LoginBonusRequest'}],
                'WCK5tvr0': [{'request_id': '4kA1Ne05', 'class': 'RoutineEventUpdateRequest'}],
            }
            jp_accounts._LOGIN_STARTED = False
            with jp_accounts._AUTO_SYNC_LOCK:
                if jp_accounts._AUTO_PUSH_TIMER is not None:
                    jp_accounts._AUTO_PUSH_TIMER.cancel()
                    jp_accounts._AUTO_PUSH_TIMER = None
                jp_accounts._LAST_AUTO_PUSH_AT = 0.0

            for sym in ('fSG1eXI9', '1YWTzU9h', 'iP9ogKy6', 'WCK5tvr0'):
                jp_accounts.maybe_auto_push_for_request(
                    self.game.server, f'/lapis/app/php/gme/actionSymbol/{sym}.php'
                )
            self.assertTrue(jp_accounts._LOGIN_STARTED)
            with jp_accounts._AUTO_SYNC_LOCK:
                self.assertIsNone(jp_accounts._AUTO_PUSH_TIMER)
        finally:
            if hasattr(self.game.server.State, 'by_token'):
                delattr(self.game.server.State, 'by_token')
            srv.shutdown()
            srv.server_close()

    def test_title_init_does_not_block_startup_pull_and_login_waits(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])
            self.game.server.State.player.data['currencies']['lapis_free'] = 99999
            self.game.server.State.player.save(str(self.state_file), force=True)
            self.assertTrue(jp_accounts._run_auto_push_now(self.game.server, reason='gacha'))

            tmp2 = Path(tempfile.mkdtemp(prefix='exv_acc_init_'))
            try:
                sf2 = tmp2 / 'state' / 'campaign.json'
                sf2.parent.mkdir(parents=True)
                p2 = PlayerState.load('', slot=0, mode='live')
                p2.data['currencies']['lapis_free'] = 1000
                p2.save(str(sf2), force=True)
                g2 = _FakeGame(sf2)
                json.loads(jp_accounts.handle_action(g2, json.dumps({
                    'op': 'sync_configure',
                    'mode': 'connect',
                    'server_url': base,
                    'sync_key': cfg['sync']['sync_key'],
                    'pin': '4321',
                })))
                g2.server.State.by_token = {
                    'fSG1eXI9': [{'request_id': '75fYdNxq', 'class': 'InitializeRequest'}],
                    'u7sHDCg4': [{'request_id': 'X07iYtp5', 'class': 'GetUserInfoRequest'}],
                }
                jp_accounts._LOGIN_STARTED = False
                jp_accounts.maybe_auto_push_for_request(g2.server, '/lapis/app/php/gme/actionSymbol/fSG1eXI9.php')
                self.assertFalse(jp_accounts._LOGIN_STARTED)

                self.assertTrue(jp_accounts.auto_pull_on_startup(g2.server, background=True))
                jp_accounts.wait_for_startup_pull_if_login(g2.server, '/lapis/app/php/gme/actionSymbol/u7sHDCg4.php')
                self.assertEqual(g2.server.State.player.data['currencies']['lapis_free'], 99999)
            finally:
                jp_accounts._STARTUP_PULL_THREAD = None
                shutil.rmtree(tmp2, ignore_errors=True)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_auto_push_fail_closed_and_remote_rank_guard(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])
            self.game.server.State.player.data['rank'] = {'level': 20, 'exp': 0}
            self.game.server.State.player.save(str(self.state_file), force=True)
            self.assertTrue(jp_accounts._run_auto_push_now(self.game.server, reason='battle_end'))

            self.game.server.State.player.data['rank'] = {'level': 1, 'exp': 0}
            self.game.server.State.player.save(str(self.state_file), force=True)
            idx = jp_accounts.ensure_initialized(self.game.server)
            idx['accounts'][0]['synced_remote_at'] = ''
            jp_accounts._save_index(self.state_dir, idx)
            self.assertFalse(jp_accounts._run_auto_push_now(self.game.server, reason='save'))

            orig_list = jp_account_sync.list_remote
            try:
                def _boom(*a, **kw):
                    raise OSError('network down')
                jp_account_sync.list_remote = _boom
                self.assertFalse(jp_accounts._run_auto_push_now(self.game.server, reason='save'))
            finally:
                jp_account_sync.list_remote = orig_list
        finally:
            srv.shutdown()
            srv.server_close()

    def test_manual_sync_push_and_pull_update_synced_remote_at(self):
        _MockSyncHandler.store = {'groups': {}, 'slots': {}}
        srv = HTTPServer(('127.0.0.1', 0), _MockSyncHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f'http://127.0.0.1:{srv.server_address[1]}'
            cfg = self._call({
                'op': 'sync_configure',
                'mode': 'register',
                'server_url': base,
                'sync_key': '',
                'pin': '4321',
                'device_name': 'DeviceA',
            })
            self.assertTrue(cfg['ok'])
            pushed = self._call({'op': 'sync_push'})
            self.assertTrue(pushed['ok'])
            idx = jp_accounts.ensure_initialized(self.game.server)
            self.assertTrue(idx['accounts'][0].get('synced_remote_at'))

            pulled = self._call({'op': 'sync_pull', 'slot_id': 'acc_default'})
            self.assertTrue(pulled['ok'])
            idx2 = jp_accounts.ensure_initialized(self.game.server)
            self.assertTrue(idx2['accounts'][0].get('synced_remote_at'))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_live_health(self):
        req = urllib.request.Request(
            'https://ffbekr.gilsek.me/health',
            headers={'User-Agent': jp_account_sync.USER_AGENT},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertEqual(r.status, 200)
            body = json.loads(r.read().decode('utf-8'))
            self.assertTrue(body.get('ok'))


if __name__ == '__main__':
    unittest.main()
