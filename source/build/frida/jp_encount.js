(function () {
  const TAG = 'ENCOUNT';
  function log(s) { try { note(TAG + ' ' + s); } catch (e) { console.log(TAG + ' ' + s); } }
  const wait = setInterval(() => {
    const m = Process.findModuleByName('libgame.so'); if (!m) return; clearInterval(wait);
    const p = m.findExportByName('_ZN14EncountLogList13getEncountNumEii');
    if (!p) { log('missing EncountLogList::getEncountNum'); return; }
    let calls = 0;
    Interceptor.replace(p, new NativeCallback(function (self, field, group) {
      if (++calls <= 3) log('getEncountNum(' + field + ',' + group + ') -> 0');
      return 0;
    }, 'int', ['pointer', 'int', 'int']));
    log('hook installed');
  }, 50);
})();
