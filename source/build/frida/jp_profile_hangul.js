(function () {
  const TAG = 'HANGUL';
  function log(s) { try { note(TAG + ' ' + s); } catch (e) { console.log(TAG + ' ' + s); } }
  const ANCHOR = ['_ZN14TextInputUtils10filterTextENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiNS_9TEXT_MODEE', 0x14c3b74];
  const PATCH = [[0x14c3ef4, 0x7100193f, 0x7100293f]];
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
    log('filterText hangul range patched');
  }, 50);
})();
