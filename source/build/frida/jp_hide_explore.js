(function () {
  const TAG = 'EXPLORE';
  function log(s) { try { note(TAG + ' ' + s); } catch (e) { console.log(TAG + ' ' + s); } }
  const wait = setInterval(() => {
    const m = Process.findModuleByName('libgame.so'); if (!m) return; clearInterval(wait);
    const p = m.findExportByName('_ZN9HomeScene17isDispExploreIconEv');
    if (!p) { log('missing isDispExploreIcon'); return; }
    let calls = 0;
    Interceptor.replace(p, new NativeCallback(function () {
      if (++calls <= 3) log('isDispExploreIcon -> 0 (hidden)');
      return 0;
    }, 'bool', ['pointer']));
    log('hook installed');
  }, 50);
})();
