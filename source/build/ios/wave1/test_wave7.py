"""Wave 7 regressions. Neither a device nor a running client is used."""
import ast
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import threading
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import _ios_wave7 as w7
import jp_fast_index as index
import master267 as m
import wave7_sites as sites
import wave7_instrument as instrument
import verify_wave7_native
import verify_wave7_arm64


class Native(unittest.TestCase):
    def test_schema_frames_pool_barrier_cancel(self):
        verify_wave7_native.run()

    def test_instrumented_image(self):
        image, groups = verify_wave7_arm64.inspect()
        self.assertEqual(len(groups), 12)
        self.assertEqual(len(set(pc for _,pc,_,_,_ in groups)), 12)
        self.assertEqual(struct.unpack_from('<I', image, 0x888d30)[0], m.branch(0x888d30,0x216f1c,True))
        self.assertEqual(struct.unpack_from('<I', image, 0xd536bc)[0], 0xb9000808)

    def test_response_tables_and_getters(self):
        import test_wave6 as t
        t.Reload267.setUpClass()
        model = t.Reload267()
        common = {name for vt,name in model.tables.items()
                  if model.pointer(vt+16)==0x1d5720 and model.pointer(model.response_vtable(vt)+16)==0x1da2cc}
        fixture = json.loads((instrument.HERE/'wave7_schema_order.json').read_bytes())
        self.assertEqual(set(fixture), common)
        self.assertEqual(sum(map(len, fixture.values())), 994)
        for vt in (0x120b410, 0x1353f30, 0x14235d0, 0x1438298):
            for offset in (56,64):
                pc = model.pointer(vt+offset)
                self.assertEqual(model.word(pc) & 0x9f00001f,0x90000000)
                self.assertEqual(model.word(pc+4) & 0xffc003ff,0x91000000)
                self.assertEqual(model.word(pc+8),0xd65f03c0)

    def test_pinned_getter_and_red_zone(self):
        raw=bytearray(Path(os.environ['W1_MACHO']).read_bytes())
        pcs=list(sites.getter_sites(raw))
        self.assertEqual(len(pcs),8)
        for pc in pcs:
            old=raw[pc:pc+4]
            struct.pack_into('<I',raw,pc,0xf9400000)
            with self.assertRaises(ValueError):
                list(sites.getter_sites(raw))
            raw[pc:pc+4]=old
        stub=sites.stub(8)
        self.assertLessEqual(len(stub),96)
        self.assertEqual(struct.unpack_from('<II',stub),(0xd10243ff,0xa90047f0))
        self.assertEqual(struct.unpack_from('<II',stub,len(stub)-12),(0xa94047f0,0x910243ff))

    def test_startup_policy(self):
        android = sites.timing('android')
        ios = sites.timing('ios267')
        self.assertEqual((len(android),len(ios)),(11,13))
        self.assertEqual(sum(v*(2 if reg else 1) for _,reg,v in android),4.375)
        self.assertEqual([sum(x[2] for x in ios[i:j]) for i,j in ((0,4),(4,7),(7,10),(10,13))],
                         [1.125,1,1,1.25])
        for source in (instrument.HERE/'shared').glob('*.[ch]'):
            self.assertNotIn('__APPLE__',source.read_text(encoding='utf8'))


def function(source, name, scope):
    matches = [x for x in ast.walk(ast.parse(source)) if isinstance(x,ast.FunctionDef) and x.name==name]
    fn, = matches
    fn.decorator_list = []
    exec(compile(ast.Module([fn],type_ignores=[]),'<staged>', 'exec'), scope)
    return scope[name]


class Hooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        p = Path(cls.temp.name)/'copy'
        for folder in ('src','engine_app'):
            shutil.copytree(Path(os.environ['W1_FIXTURE'])/folder,p/folder)
        instrument.prepare(p/'src',p/'engine_app',wave6=True)
        cls.engine, cls.src = p/'engine_app',p/'src'

    def test_270_boot_and_disk_generation(self):
        self.assertIn('w1_emit("boot", 270,', (self.src/'ios_wave1.m').read_text(encoding='utf8'))
        self.assertIn("return [270, data['revision'],", (self.engine/'_ios_wave5_digest.py').read_text(encoding='utf8'))

    def test_login_bonus_source_unchanged(self):
        original = Path(os.environ['W1_FIXTURE']) / 'src' / 'jp_qol.c'
        staged = (self.src / 'jp_qol.c').read_bytes()
        self.assertEqual(staged, original.read_bytes())
        self.assertNotIn(b'EXVKR_LB_WAIT_MS', staged)
        self.assertIn(b'#define QOL_LB_WAIT_NS       650000000LL', staged)
        self.assertIn(b'#define QOL_LB_RETRY_NS      400000000LL', staged)
        self.assertIn(b'#define QOL_LB_TOTAL_RETRY_NS 500000000LL', staged)

    def test_gate_cbc(self):
        gate=(self.src/'ios_wave5.mm').read_text(encoding='utf8')
        self.assertIn('constexpr int prefetch_gate = 2;',gate)
        self.assertNotIn('prefetch_gate.',gate)
        self.assertIn('void w5_frame(void) {\n    return;',gate)
        self.assertIn('void w5_title(uintptr_t base) {\n    return;',gate)
        py=(self.src/'ios_python_engine.m').read_text(encoding='utf8')
        self.assertLess(py.index('#define PY_SSIZE_T_CLEAN'),py.index('#include <Python.h>'))
        cbc=(self.src/'ios_wave7_cbc.inc').read_text(encoding='utf8')
        self.assertIn('if (!tname || strcmp(tname, name))',cbc)
        self.assertIn('if (!arg) break;',cbc)
        self.assertIn('Py_ssize_t ivlen = 0, n = 0;',cbc)
        for table in sites.CBC_TABLES:
            self.assertIn(hex(table),cbc)

    def test_prewarm_precedes_index_and_inventory_is_live(self):
        source=(self.engine/'jp_compat.py').read_text(encoding='utf8')
        self.assertIn("target=_run_then_index, name='jp-home-prewarm'",source)
        self.assertIn('_w3b.check_inventory(ps, player.data,',source)
        self.assertNotIn('_w7.inventory(',source)
        self.assertIn('if _disk is not None and _w7.valid_currency_ids(list(frozen)):',source)
        order=[]
        ps=SimpleNamespace(MST_DIR=self.engine)
        with patch.dict(sys.modules,player_state=ps), patch.dict(index._db,{}), \
                patch.object(index,'ensure_sqlite_index_background',side_effect=lambda *a:order.append('index')):
            index.install_sqlite_ndjson_hook(ps,self.engine/'test.db')
            self.assertEqual(order,[])
            function(source,'_run_then_index',dict(_run=lambda:order.append('done'),_w7=w7))()
            self.assertEqual(order,['done','index'])

    def test_ndjson_original_contract(self):
        original=(Path(os.environ['W1_FIXTURE'])/'engine_app/player_state.py').read_text(encoding='utf8')
        staged=(self.engine/'player_state.py').read_text(encoding='utf8')
        def result(text,key):
            g=dict(os=os,json=json,MST_DIR=self.engine,_TABLES={},
                   _w1=SimpleNamespace(now=lambda:0,table=lambda *a:None))
            try:
                return function(text,'_load_ndjson',g)('test.ndjson',key)
            except (json.JSONDecodeError,AttributeError) as exc:
                return type(exc),str(exc)
        for sample in ('','\r\n','{}\n{"id":1}\n{"id":1,"a":3}\n','[1]\n','null\n','  bad json\n'):
            (self.engine/'test.ndjson').write_bytes(sample.encode())
            for key in (None,'id',''):
                self.assertEqual(result(staged,key),result(original,key))

    def test_repair_and_invalidation_on_install(self):
        from contextlib import redirect_stdout
        import io
        data=self.engine.parent/'native'
        state=data/'exvius/slot/save.json'
        state.parent.mkdir(parents=True)
        server=SimpleNamespace(st=SimpleNamespace(STATE_FILE=str(state)),reply_pipeline=lambda *_:{})
        for kind in ('names','skills'):
            (self.engine/f'jp_monster_{kind}_ko.json').write_bytes(b'{}')
        module=self.engine/'jp_korean.py'
        ns={'__file__':str(module)}
        self.enterContext(patch.dict(sys.modules,_exv_cc=SimpleNamespace(
            _wave1=lambda *a:None,_wave5_current=lambda:False,
            _wave6_request=lambda:0,_wave6_mission=lambda *a:False)))
        exec(module.read_bytes(),ns)
        target=data/'Ver1_fixture1.dat'
        target.write_bytes(b'fixture\n')
        spec=dict(sha256=hashlib.sha256(target.read_bytes()).hexdigest(), total_lines=1, eol='\n',lines={})
        (self.engine/'jp_mst_ko_patch.json').write_text(json.dumps(dict(version='v',files={target.name:spec})))
        dummy=SimpleNamespace(apply_to_server=lambda s:None,apply_story_ko_patch=lambda s:None)
        scan,unlink=Mock(),Mock(return_value=(0,0))
        ns.update(_resolve_native_files=lambda s:data,install_mst_cdn_fallback=lambda s:True,
                  prune_removed_dungeons=lambda n:None,invalidate_stale_mst_indexes=scan,
                  _unlink_index_files=unlink)
        def install():
            ns['_INSTALLED']=False
            ns['install'](server)
        with patch.dict(sys.modules,jp_area_names=dummy,jp_story_patch=dummy), \
                patch.object(w7,'__file__',str(self.engine/'_ios_wave7.py')),redirect_stdout(io.StringIO()):
            install()
            self.assertTrue((state.parent.parent/'mst_ko_patch.fast.json').exists())
            with patch.dict(ns,_patch_one_dat=Mock(side_effect=AssertionError)):
                install()
            self.assertEqual(scan.call_count,2)
            (state.parent.parent/'mst_ko_patch.stamp').write_text('v:ios_mst')
            unlink.reset_mock()
            install()
            self.assertTrue(unlink.called)
            self.assertEqual(scan.call_count,3)
            target.unlink()
            with patch.dict(ns,_patch_one_dat=Mock(wraps=ns['_patch_one_dat'])):
                install()
                self.assertTrue(ns['_patch_one_dat'].called)
            self.assertEqual(scan.call_count,4)

    def test_pool_and_post(self):
        self.assertIn('void *pm = mst_pool_manager()', (self.src/'jp_ui_override_art.c').read_text())
        s = (self.src/'ios_wave6.cpp').read_text(encoding='utf8')
        self.assertIn('preparePost(base); if (aborted()) break; post(0);',s)
        for n in range(8):
            self.assertIn(f'return unknownList({n})',s)
        self.assertIn('if (workers) break;',s)
        self.assertIn('w7_dispatch', (self.src/'core.c').read_text(encoding='utf8'))

    def test_seal_carriers(self):
        seen = []
        g = dict(inner=lambda spec,*a,**kw:spec, _reply_id=lambda a,kw:a[0],
                 _state={'carriers':{1}},server=None,ensure_test_keys=lambda s:seen.append(s),
                 build_rows=lambda:2,parade_rows=lambda:4,add_rows=lambda a,b:a+b)
        wrapper = function((self.engine/'jp_seal_room.py').read_text(encoding='utf8'),'reply_pipeline',g)
        self.assertEqual(wrapper(0,0),0)
        self.assertEqual(seen,[None])
        g['_state']['keys_done'] = True
        self.assertEqual(wrapper(0,1),6)
        self.assertEqual(seen,[None])
        g['_state']['keys_done'] = False
        self.assertEqual(wrapper(0,1),6)
        self.assertEqual(seen,[None,None])

    def test_bonus_exclusive(self):
        source=(self.engine/'jp_login_bonus.py').read_text(encoding='utf8')
        module=ast.parse(source)
        ids={n.targets[0].id:n.value.value for n in module.body if isinstance(n,ast.Assign)
             and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('HOME_REQUEST','LOGIN_REQUEST')}
        self.assertNotEqual(ids['HOME_REQUEST'],ids['LOGIN_REQUEST'])
        for fn,const in (('_home','HOME_REQUEST'),('_serve_login','LOGIN_REQUEST')):
            f=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name==fn)
            self.assertIn('reply_id != '+const,ast.unparse(f.body[0]))
        calls = []
        def mocked(action):
            def do(server,out,rid):
                calls.append(action)
                return out
            return do
        g = dict(inner=lambda s,*a,**kw:s, server=None, _note_login_flow=lambda x:None,
                 HOME_REQUEST=3, LOGIN_REQUEST=5,_serve_login=mocked('L'), _home=mocked('H'),
                 fp=SimpleNamespace(State=SimpleNamespace(player=None)),_log=lambda *a:None)
        wrapper = function((self.engine/'jp_login_bonus.py').read_text(encoding='utf8'),'reply_pipeline',g)
        with patch.dict(sys.modules,jp_compat=SimpleNamespace(_backfill_empress_recipe=lambda player:False)):
            for i in range(10):
                self.assertEqual(wrapper(i,i),i)
        self.assertEqual(calls,['H','L'])

    def test_table_provider_and_force(self):
        s = (self.engine/'jp_korean.py').read_text(encoding='utf8')
        fn = function(s,'_make_dat_decryptor',{'_w7':w7,'_DAT_IV':bytes(16),'_DAT_KEYS':{}})
        with patch.dict(sys.modules,_exv_cc=SimpleNamespace(_wave7_table_cbc=lambda name,iv,data:data)):
            self.assertIsNone(fn('fixture'))
            for token in ('jTGeKc87','Nny6xD90','94diC1bt','Y9yix20c'):
                self.assertEqual(fn(token)(b'data'),b'data')
        self.assertIn('not _w7.forced() and isinstance',s)
        self.assertIn('force_hash=_w7.forced()',s)
        self.assertIn('return _w7.common_crypto(key, _DAT_IV)',s)
        self.assertIn('_w7.install(server)', (self.engine/'jp_compat.py').read_text(encoding='utf8'))

    def test_table_decryptor_rejects_invalid_inputs_before_native_call(self):
        native = Mock()
        with patch.dict(sys.modules, _exv_cc=SimpleNamespace(_wave7_table_cbc=native)):
            for iv in (None, '0'*16, bytearray(16), bytes(15), bytes(17)):
                with self.assertRaises(ValueError):
                    w7.table_decryptor('jTGeKc87', iv)
            decrypt = w7.table_decryptor('jTGeKc87', bytes(16))
            for value in (None, 'data', bytearray(16), memoryview(bytes(16))):
                with self.assertRaises(TypeError):
                    decrypt(value)
            native.assert_not_called()

    def test_cccrypt(self):
        # Test-only all-zero AES-CBC vector. The Windows test exercises
        # the same ctypes call through a reference provider.
        cipher = bytes.fromhex('66e94bd4ef8a2c3b884cfa59ca342b2e')
        def cbc(op,alg,opts,key,k,iv,data,n,out,size,moved):
            self.assertEqual((op,alg,opts,k,n,size),(1,0,0,16,16,16))
            self.assertEqual(data,cipher)
            ctypes.memset(out,0,n)
            ctypes.cast(moved,ctypes.POINTER(ctypes.c_size_t))[0] = n
            return 0
        if sys.platform=='darwin':
            fn = w7.common_crypto(bytes(16),bytes(16))
        else:
            with patch.object(w7,'_cccrypt',return_value=cbc):
                fn = w7.common_crypto(bytes(16),bytes(16))
        self.assertEqual(fn(cipher),bytes(16))
        for key,iv in ((bytearray(16),bytes(16)),(bytes(16),'0'*16)):
            with self.assertRaises(TypeError):
                w7.common_crypto(key,iv)
        with self.assertRaises(TypeError):
            fn(bytearray(cipher))
        with self.assertRaises(ValueError):
            fn(b'bad')
        with patch.object(w7,'_cccrypt',return_value=lambda *args:0):
            with self.assertRaises(ValueError):
                w7.common_crypto(bytes(16),bytes(16))(cipher)


class FastIndex(unittest.TestCase):
    def test_module_code_digest_exported(self):
        self.assertTrue(callable(index.module_code_digest))
        self.assertTrue(callable(index._code_digest))
        self.assertIn('def module_code_digest', (instrument.HERE/'jp_fast_index.py').read_text(encoding='utf8'))

    def test_install_hook_registers_db_without_replacing_loader(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loader = lambda *args: None
            ps = SimpleNamespace(MST_DIR=root, _load_ndjson=loader)
            with patch.dict(index._db, {}, clear=True):
                self.assertTrue(index.install_sqlite_ndjson_hook(ps, root/'x.db'))
                self.assertIs(ps._load_ndjson, loader)
                self.assertEqual(index._db[root.resolve()], (root/'x.db').resolve())

    def test_prepare_rejects_bad_jp_fast_index_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root/'src'
            engine = root/'engine'
            src.mkdir()
            engine.mkdir()
            (src/'jp_qol.c').write_text('', encoding='utf8')
            (engine/'jp_fast_index.py').write_text('def rows(p):\n    return []\n', encoding='utf8')
            with patch.object(instrument.instrument, 'prepare'):
                with self.assertRaisesRegex(ValueError, 'Unexpected 270 jp_fast_index.py hash'):
                    instrument.prepare(src, engine, wave6=True)


class Disk(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Path(temp.name).resolve()
        self.addCleanup(index._close_reader)
        self.enterContext(patch.object(w7,'__file__',str(self.p/'_ios_wave7.py')))
        (self.p/'jp_korean.py').write_bytes(b'# fixture')
        self.root = self.p/'root'
        self.root.mkdir()

    def test_fast_stamp(self):
        spec = self.root/'patch'
        spec.write_bytes(b'{}')
        normal = self.root/'mst_ko_patch.stamp'
        normal.write_bytes(b'v7')
        f = self.p/'fixture.dat'
        f.write_bytes(b'abcd')
        def publish():
            w7.write_stamp(spec,self.root,[f.name],'v7',index.file_sig(spec))
            self.assertTrue(w7.stamp_hit(spec,self.root,[f.name]))
        publish()
        with patch.dict(os.environ, EXVKR_FORCE_MST_VERIFY='1'):
            self.assertFalse(w7.stamp_hit(spec,self.root,[f.name]))
        os.utime(f,ns=(f.stat().st_atime_ns,f.stat().st_mtime_ns+10000000))
        self.assertFalse(w7.stamp_hit(spec,self.root,[f.name]))
        publish()
        f.write_bytes(b'xyz')
        self.assertFalse(w7.stamp_hit(spec,self.root,[f.name]))
        publish()
        f.write_bytes(b'abc')
        self.assertFalse(w7.stamp_hit(spec,self.root,[f.name]))
        publish()
        stamp=self.root/'mst_ko_patch.fast.json'
        stamp.write_bytes(stamp.read_bytes().replace(b'fixture',b'altered'))
        self.assertFalse(w7.stamp_hit(spec,self.root,[f.name]))
        publish()
        normal.write_bytes(b'broken')
        self.assertFalse(w7.stamp_hit(spec,self.root,[f.name]))
        normal.write_bytes(b'v7')
        publish()
        spec.write_bytes(b'changed')
        self.assertFalse(w7.stamp_hit(spec,self.root,[f.name]))

    def test_sqlite_rebuild_and_fallback(self):
        self.enterContext(patch.object(index,'MIN_INDEX_BYTES',1))
        p = self.root/'table.ndjson'
        db = self.p/index.DEFAULT_DB_NAME
        p.write_bytes(b'{"a":2}\n{"a":1}\n{"a":2}\n')
        self.assertTrue(index.build_sqlite_index(self.root,db))
        with patch.dict(index._db,{self.root.resolve():db}):
            with patch.object(index,'_source',side_effect=AssertionError):
                self.assertEqual(list(index.rows(p)),[{'a':2},{'a':1},{'a':2}])
            p.write_bytes(b'{"b":0}\n')
            self.assertEqual(list(index.rows(p)),[{'b':0}])
            index._close_reader()
            self.assertTrue(index.ensure_sqlite_index_background(self.root,db))
            deadline = time.monotonic()+10
            while db in index._building and time.monotonic()<deadline:
                time.sleep(.01)
            self.assertNotIn(db,index._building)
            with patch.object(index,'_source',side_effect=AssertionError):
                self.assertEqual(list(index.rows(p)),[{'b':0}])
            index._close_reader()
            db.write_bytes(b'broken')
            self.assertEqual(list(index.rows(p)),[{'b':0}])

    def test_save_policy(self):
        class Player:
            mode='live'
            dirty=True
            value='가'
            def save(self,*a,**kw):
                raise AssertionError('unexpected fallback')
            def _persist_view(self,force=False):
                return {'value':self.value,'debug':force}
        m=SimpleNamespace(PlayerState=Player,_serialise=lambda obj:obj)
        w7.install_fast_save_state(m)
        w7.install_fast_save_state(m)
        player=Player()
        p=self.root/'save'
        self.assertTrue(player.save(p))
        self.assertFalse(player.save(p))
        self.assertNotIn(b' ',p.read_bytes())
        player.value='나'
        self.assertTrue(player.save(p))
        p.write_bytes(b'outside')
        self.assertTrue(player.save(p))
        self.assertEqual(json.loads(p.read_bytes())['value'],'나')
        player.mode='frozen'
        self.assertFalse(player.save(p))
        self.assertTrue(player.save(p,force=True))
        self.assertTrue(json.loads(p.read_bytes())['debug'])

    def test_exchange_validation(self):
        ps=SimpleNamespace(MST_DIR=self.root)
        source=self.root/'jp_compat.py'
        for ids in ([],[''],['1',2],['１'],['+2'],['1.0']):
            self.assertFalse(w7.valid_currency_ids(ids))
        self.assertTrue(w7.valid_currency_ids(['125']))
        path,sig,_=w7.currency_cache(ps,source)
        self.assertTrue(index.save_json_cache(path,sig,['125']))
        self.assertEqual(w7.currency_cache(ps,source)[2],frozenset(['125']))
        (self.root/'F_TICKET_MST.ndjson').write_bytes(b'{}')
        self.assertIsNone(w7.currency_cache(ps,source)[2])

    def test_atomic_and_dirty_race(self):
        class Player:
            mode='live'
            dirty=True
            value=10
            def _persist_view(self,force=False):
                return {'value':self.value}
            def save(self,*a,**kw):
                raise AssertionError('legacy fallback')
        p=Player()
        w7.install_fast_save_state(SimpleNamespace(PlayerState=Player,_serialise=lambda v:v))
        dest=self.p/'save'
        fsync, replace = os.fsync,os.replace
        steps=[]
        def flush(fd):
            self.assertGreater(os.fstat(fd).st_size,0)
            steps.append('fsync')
            fsync(fd)
        def race(*args):
            def mutate():
                p.value += 1
                p.dirty = True
            t = threading.Thread(target=mutate)
            t.start(); t.join()
            steps.append('replace')
            replace(*args)
        with patch.object(os,'fsync',flush),patch.object(os,'replace',race):
            self.assertTrue(p.save(dest))
        self.assertEqual(steps,['fsync','replace'])
        self.assertTrue(p.dirty)
        self.assertEqual(json.loads(dest.read_bytes()),{'value':10})
        with patch.object(os,'fsync',side_effect=OSError):
            self.assertFalse(p.save(dest))
        self.assertTrue(p.dirty)
        self.assertEqual(json.loads(dest.read_bytes()),{'value':10})
        self.assertTrue(p.save(dest))
        self.assertFalse(p.dirty)
        self.assertFalse(p.save(None))
        self.assertTrue(p.dirty)
        if os.name != 'nt':
            link=self.p/'link'
            link.symlink_to(dest)
            self.assertFalse(p.save(link))
            p.value += 1
            self.assertTrue(p.save(link))
            self.assertTrue(link.is_symlink())
            self.assertEqual(json.loads(dest.read_bytes())['value'],12)

    def test_stamp_alias_and_missing_input(self):
        spec=self.p/'spec'
        spec.write_bytes(b'{}')
        normal=self.root/'mst_ko_patch.stamp'
        normal.write_bytes(b'v7')
        target=self.p/'t.dat'
        names=[target.name]
        before=index.file_sig(spec.resolve())
        w7.write_stamp(spec,self.root,names,'v7',before)
        self.assertFalse((self.root/'mst_ko_patch.fast.json').exists())
        target.write_bytes(b'ready')
        if os.name != 'nt':
            alias=self.p/'alias'
            alias.symlink_to(self.p,target_is_directory=True)
        else:
            alias=self.root/'..'
        w7.write_stamp(alias/spec.name,alias/'root',names,'v7',before)
        self.assertTrue(w7.stamp_hit(spec,self.root,names))
        self.assertTrue(w7.stamp_hit(alias/spec.name,alias/'root',names))
        self.assertFalse(w7.stamp_hit(spec,self.root,names+['missing.dat']))
        target.unlink()
        self.assertFalse(w7.stamp_hit(spec,self.root,names))
        spec.unlink()
        self.assertFalse(w7.stamp_hit(spec,self.root,names))

    def test_large_only_and_thread_local_reader(self):
        p=self.root/'large.ndjson'
        p.write_bytes(b'{"k":1}\n'+b' '*index.MIN_INDEX_BYTES)
        small=self.root/'small.ndjson'
        small.write_bytes(b'{"k":2}\n')
        db=self.p/'catalog.sqlite'
        self.assertTrue(index.build_sqlite_index(self.root,db))
        self.assertEqual([Path(s[0]).name for s in index._files(self.root)],[p.name])
        with patch.dict(index._db,{self.root:db}),patch.object(index,'_open',wraps=index._open) as op:
            self.assertEqual(list(index.rows(small)),[{'k':2}])
            self.assertFalse(op.called)
            for _ in range(2):
                self.assertEqual(index.rows(p),[{'k':1}])
            self.assertEqual(op.call_count,1)
            results=[]
            def read():
                results.append(index.rows(p))
                index._close_reader()
            thread=threading.Thread(target=read)
            thread.start(); thread.join()
            self.assertEqual(results,[[{'k':1}]])
            self.assertEqual(op.call_count,2)
            st=db.stat()
            os.utime(db,ns=(st.st_atime_ns,st.st_mtime_ns+1000000000))
            self.assertEqual(index.rows(p),[{'k':1}])
            self.assertEqual(op.call_count,3)
