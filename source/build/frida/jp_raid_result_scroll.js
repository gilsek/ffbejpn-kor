(function () {
  const TAG = 'RAIDSCROLL';
  function log(s) { try { note(TAG + ' ' + s); } catch (e) { console.log(TAG + ' ' + s); } }
  const RAID = '_ZN22RaidResultSummaryScene16getDropItemCountEv';
  const BASE = '_ZN18ResultSummaryScene16getDropItemCountEv';
  const wait = setInterval(() => {
    const m = Process.findModuleByName('libgame.so'); if (!m) return; clearInterval(wait);
    const raidP = m.findExportByName(RAID), baseP = m.findExportByName(BASE);
    if (!raidP || !baseP) { log('symbol missing, not installed'); return; }
    const raid = new NativeFunction(raidP, 'int', ['pointer']);
    const base = new NativeFunction(baseP, 'int', ['pointer']);
    let logged = 0;
    Interceptor.replace(raidP, new NativeCallback(function (self) {
      const r = raid(self);
      let b = r;
      try { b = base(self); } catch (e) { log('base ERR ' + e); }
      if (logged < 20 && (b !== r || logged < 3)) { logged++; log('raid=' + r + ' summary=' + b); }
      return b > r ? b : r;
    }, 'int', ['pointer']));
    log('installed');
  }, 50);
})();
