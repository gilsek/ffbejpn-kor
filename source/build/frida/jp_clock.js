(function () {
  const TAG = 'CLOCK';
  function log(s) { try { note(TAG + ' ' + s); } catch (e) { console.log(TAG + ' ' + s); } }
  const wait = setInterval(() => {
    const m = Process.findModuleByName('libgame.so'); if (!m) return; clearInterval(wait);
    try {
    const read = m.findExportByName('_ZN14HeaderResponse9readParamEiiPKcS1_b');
    if (!read) { log('missing HeaderResponse::readParam'); return; }
    const instance = new NativeFunction(m.base.add(0x15e5bec), 'pointer', []);
    const now = new NativeFunction(m.base.add(0x15e61bc), 'int64', ['pointer']);
    const clockGettime = new NativeFunction(Process.getModuleByName('libc.so').getExportByName('clock_gettime'), 'int', ['int', 'pointer']);
    const ts = Memory.alloc(16);
    let fixes = 0;
    Interceptor.attach(read, {
      onEnter(args) { this.isTime = !args[3].isNull() && args[3].readCString() === 'dNrSy63V'; },
      onLeave() {
        if (!this.isTime) return;
        if (clockGettime(7, ts) !== 0) return;
        const inst = instance();
        inst.add(0x28).writeS64(ts.readS64());
        if (++fixes <= 3) log('server clock synced: client now=' + now(inst) + ' device=' + Math.floor(Date.now() / 1000));
      }
    });
    log('hook installed');
    } catch (e) { log('install failed ' + e); }
  }, 50);
})();
