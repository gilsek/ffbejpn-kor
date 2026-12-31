"""Optional on-disk 267 differential check. No table contents in results."""
import ast
import base64
import ctypes as c
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from contextlib import nullcontext
from zipfile import ZipFile

import master267 as m
from wave7_instrument import HERE


def literal(raw, table, slot):
    getter = struct.unpack_from('<Q', raw, table+slot)[0]-m.BASE
    p, q, ret = struct.unpack_from('<III',raw,getter)
    assert (p & 0x9f00001f, q & 0xffc003ff, ret) == (0x90000000,0x91000000,0xd65f03c0)
    pages = ((p >> 5 & 0x7ffff)*4 + (p>>29 & 3))
    adr = (getter & ~4095) + (pages - (0x200000 if pages & 0x100000 else 0))*4096 + (q>>10 & 4095)
    assert 0x10a1c30 <= adr < 0x1163970
    return raw[adr:adr+96].split(b'\0')[0].decode('ascii')


def verify(lib, archive):
    notify = c.CFUNCTYPE(None,c.c_void_p)
    field = c.CFUNCTYPE(c.c_uint8,c.c_void_p,c.c_int,c.c_int,c.c_char_p,c.c_char_p,c.c_bool)
    class Reply(c.Structure):
        _fields_ = [('self',c.c_void_p),('method',c.c_size_t),('expected',c.c_size_t),
                    ('start',notify),('field',field),('finish',notify)]
    lib.mst_read_rows.argtypes = [c.POINTER(Reply),c.c_char_p,c.c_size_t]
    lib.mst_read_rows.restype = c.c_int
    calls, reference = [], []
    @field
    def emit(_,n,i,k,v,last):
        calls.append((n,i,k,v,last))
        return 1
    r = Reply(1,0x1da2cc,0x1da2cc,notify(lambda _: calls.append('begin')),emit,
              notify(lambda _: calls.append('end')))
    # Use the project's original DAT reader and table getters, in memory.
    scope = dict(json=json,base64=base64)
    module = Path(os.environ['W1_FIXTURE'])/'engine_app/jp_korean.py'
    for node in ast.parse(module.read_text(encoding='utf8')).body:
        if ((isinstance(node,ast.Assign) and getattr(node.targets[0],'id','') in ('_DAT_KEYS','_DAT_IV'))
                or (isinstance(node,ast.FunctionDef) and node.name in
                    ('_make_dat_decryptor','_decrypt_dat_line_with_cipher','_decrypt_dat_line'))):
            exec(compile(ast.Module([node],type_ignores=[]),'<DAT reader>','exec'),scope)
    if sys.platform == 'darwin':
        # The host has no embedded game extension. Exercise the same libSystem
        # fallback that the staged JP module uses if _exv_cc is unavailable.
        from _ios_wave7 import common_crypto
        def provider(token):
            arg = scope['_DAT_KEYS'][token].encode()[:16].ljust(16,b'\0')
            return common_crypto(arg,scope['_DAT_IV'])
        scope['_make_dat_decryptor'] = provider
    files = [p for p in archive.namelist() if p.startswith('res/mst/') and p.endswith('.dat')] if archive else []
    def sample(name):
        if archive is None:
            return sys.stdin.buffer.readline().strip()
        with archive.open(next(p for p in files if name in p)) as f:
            return f.readline().strip()
    original = scope['_DAT_KEYS']
    for token in original:
        assert scope['_decrypt_dat_line'](sample(token),token) is not None
    path = Path(os.environ['W1_MACHO'])
    raw = path.read_bytes()
    tables = m.table_names(path)
    fixture = json.loads((HERE/'wave7_schema_order.json').read_bytes())
    count = fallback = missing = fields = 0
    for table,name in tables.items():
        if struct.unpack_from('<Q',raw,table+16)[0] != m.BASE + 0x1d5720:
            continue
        token = literal(raw,table,56)
        scope['_DAT_KEYS'] = {token:literal(raw,table,64)}
        line = sample(token)
        obj = scope['_decrypt_dat_line'](line,token)
        assert obj and fixture[name] == [sorted(obj).index(k) for k in obj]
        if table in (0x120b410,0x1353f30,0x14235d0,0x1438298):
            assert token not in original
            missing += 1
        # Pass the original UTF-8 bytes to the C parser, including JSON escapes.
        data = scope['_make_dat_decryptor'](token)(base64.b64decode(line,validate=True))
        for _ in range(3):
            data = data[:-data[-1]]
            try:
                if json.loads(data)==obj:
                    break
            except ValueError:
                pass
        assert json.loads(data)==obj
        calls.clear()
        result = lib.mst_read_rows(c.byref(r),data,len(data))
        if result == -1:
            assert not calls
            fallback += 1
        else:
            reference = [(0,i,k.encode(),v.encode(),i+1==len(obj)) for i,(k,v) in enumerate(sorted(obj.items()))]
            assert result==1 and calls==['begin',*reference,'end']
            fields += len(obj)
        count += 1
    assert count==123 and len(original)==26 and missing==4
    print(f'W7_DATA_OK tables={count} fast={count-fallback} fallback={fallback} fields={fields} known=26 added=4')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temp, (nullcontext() if sys.argv[1]=='-' else ZipFile(sys.argv[1])) as archive:
        lib = Path(temp)/('rows.dll' if os.name == 'nt' else 'rows.dylib')
        subprocess.run(['clang','-O2','-shared',HERE/'shared/mst_rows.c','-o',lib],check=True,cwd=temp)
        loaded = c.CDLL(str(lib))
        try:
            verify(loaded,archive)
        finally:
            if os.name == 'nt':
                import _ctypes
                _ctypes.FreeLibrary(loaded._handle)
