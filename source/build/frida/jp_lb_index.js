(function () {
  const TAG = 'LBINDEX';
  function log(s) { try { note(TAG + ' ' + s); } catch (e) { console.log(TAG + ' ' + s); } }
  const ANCHOR = ['_ZN19LimitBurstLvMstList10getMstNameEv', 0x1c5c54c];
  const PATCH = [
    [0x1c5cadc, 0x52800042, 0x52800082],
    [0x1c5cae8, 0x79002bff, 0xb90017ff],
    [0x1c5caf8, 0xf100091f, 0xf100111f],
    [0x1c5cb00, 0x79402be8, 0xb94017e8],
    [0x1c5cba8, 0x79402be8, 0xb94017e8],
    [0x1c5cbb0, 0x6b38211f, 0x6b18011f],
    [0x1c5cc24, 0x52800042, 0x52800082],
    [0x1c5cc30, 0x79000be8, 0xb90007e8],
  ];
  const wait = setInterval(() => {
    const m = Process.findModuleByName('libgame.so'); if (!m) return; clearInterval(wait);
    const a = m.findExportByName(ANCHOR[0]);
    if (!a || !a.equals(m.base.add(ANCHOR[1]))) { log('anchor mismatch, not patched'); return; }
    for (const [o, before] of PATCH) {
      const v = m.base.add(o).readU32();
      if (v !== before) { log('unexpected code at 0x' + o.toString(16) + ': 0x' + v.toString(16) + ', not patched'); return; }
    }
    for (const [o, , after] of PATCH) {
      Memory.patchCode(m.base.add(o), 4, (code) => { code.writeU32(after); });
    }
    log('u32 count patched (' + PATCH.length + ')');
  }, 50);
})();
