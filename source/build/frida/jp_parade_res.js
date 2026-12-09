(function () {
  const TAG = 'JP_PARADE_RES';
  const FLAT = '/data/local/tmp/ffbe/';
  const APP_FILES = '/data/data/com.exvius.jpkorean.app/files/';
  const MAP_FILES = ['/data/data/com.exvius.jpkorean.app/files/exvius/area_resource_cpk.json',
                     '/data/local/tmp/ffbe/exvius/area_resource_cpk.json'];
  const OFF = { bindCpk: 0x15dc78c, mgrGet: 0x15a246c, isExist: 0x15ddafc, loaderSync: 0x15dc894 };
  const WORDS = {
    0x15dc78c: [0xd101c3ff, 0xf9001bf7, 0xa90457f6, 0xa9054ff4, 0xa9067bfd, 0x910183fd, 0xd53bd056],
    0x15a246c: [0xa9bf7bfd, 0x910003fd, 0xf000c6e8, 0x9118a108, 0x8dffd08, 0x360000a8, 0xf000c6e0],
    0x15ddafc: [0xa9be4ff4, 0xa9017bfd, 0x910043fd, 0xaa0103f3, 0xaa0003f4, 0x97ffe159],
    0x15dc894: [0xa9be4ff4, 0xa9017bfd, 0x910043fd, 0xf9401414, 0x9100c013, 0xeb13029f],
  };
  let hooks = 0, map = null, mapTried = false;
  function log(s) { try { note(TAG + ' ' + s); } catch (e) { console.log(TAG + ' ' + s); } }
  function stdstr(p) {
    try {
      if (!p || p.isNull()) return '';
      const b = p.readU8();
      if (b & 1) { const n = p.add(8).readU64().toNumber(); return n > 4096 ? '' : p.add(16).readPointer().readUtf8String(n); }
      return p.add(1).readUtf8String(b >> 1);
    } catch (e) { return ''; }
  }
  const c_access = new NativeFunction(Module.getGlobalExportByName('access'), 'int', ['pointer', 'int']);
  const c_open = new NativeFunction(Module.getGlobalExportByName('open'), 'int', ['pointer', 'int']);
  const c_read = new NativeFunction(Module.getGlobalExportByName('read'), 'long', ['int', 'pointer', 'long']);
  const c_close = new NativeFunction(Module.getGlobalExportByName('close'), 'int', ['int']);
  const cpkPathPool = {};
  function pooledCstr(str) {
    let p = cpkPathPool[str];
    if (!p) { p = Memory.allocUtf8String(str); cpkPathPool[str] = p; }
    return p;
  }
  function stdString(str) {
    const data = pooledCstr(str);
    const len = (function () { let i = 0; while (data.add(i).readU8() !== 0) i++; return i; })();
    const obj = Memory.alloc(24);
    if (len <= 22) {
      obj.writeU8(len << 1);
      Memory.copy(obj.add(1), data, len + 1);
    } else {
      obj.writeU64(uint64(len + 1).or(1));
      obj.add(8).writeU64(len);
      obj.add(16).writePointer(data);
    }
    return { obj: obj, data: data };
  }
  function exists(path) { try { return c_access(Memory.allocUtf8String(path), 0) === 0; } catch (e) { return false; } }
  function readText(path) {
    const fd = c_open(Memory.allocUtf8String(path), 0);
    if (fd < 0) return null;
    const parts = [];
    for (;;) {
      const buf = Memory.alloc(65536);
      const n = Number(c_read(fd, buf, 65536));
      if (n <= 0) break;
      parts.push(buf.readUtf8String(n));
    }
    c_close(fd);
    return parts.join('');
  }
  function stagedPath(name) {
    for (const dir of ['flat_ko/', 'flat/']) {
      const p = FLAT + dir + name;
      if (exists(p)) return p;
    }
    const installed = APP_FILES + name;
    if (exists(installed)) return installed;
    return null;
  }
  function loadMap() {
    if (map) return map;
    for (const path of MAP_FILES) {
      const text = readText(path);
      if (!text) continue;
      try { map = JSON.parse(text); log('map=' + Object.keys(map.areas || {}).length + ' areas from ' + path); return map; } catch (e) { log('map parse failed ' + path + ' ' + e); }
    }
    if (!mapTried) { mapTried = true; log('map file absent (' + MAP_FILES.join(' | ') + ') -> fallback AreaMapManager::bindAreaMapCpkAsync'); }
    return null;
  }

  const wait = setInterval(function () {
    const m = Process.findModuleByName('libgame.so');
    if (!m) return;
    clearInterval(wait);
    for (const off in WORDS) {
      const w = WORDS[off];
      try {
        for (let i = 0; i < w.length; i++) {
          if (m.base.add(Number(off)).add(i * 4).readU32() !== w[i]) { log('ANCHOR MISMATCH 0x' + Number(off).toString(16)); return; }
        }
      } catch (e) { log('ANCHOR read failed 0x' + Number(off).toString(16) + ' ' + e); return; }
    }
    const exp = n => m.findExportByName(n);
    const nGetNowArea = exp('_ZN10ParadeUtil13getNowAreaMstEv');
    const nBindAreaMap = exp('_ZN14AreaMapManager19bindAreaMapCpkAsyncEP7AreaMst');
    const nAreaMgr = exp('_ZN14AreaMapManager6sharedEv');
    if (!nGetNowArea) { log('ANCHOR MISSING ParadeUtil::getNowAreaMst'); return; }
    const getNowAreaMst = new NativeFunction(nGetNowArea, 'pointer', [], { exceptions: 'propagate' });
    const areaMapManager = nAreaMgr ? new NativeFunction(nAreaMgr, 'pointer', [], { exceptions: 'propagate' }) : null;
    const bindAreaMap = nBindAreaMap ? new NativeFunction(nBindAreaMap, 'void', ['pointer', 'pointer'], { exceptions: 'propagate' }) : null;
    const bindCpk = new NativeFunction(m.base.add(OFF.bindCpk), 'void', ['pointer', 'pointer', 'int'], { exceptions: 'propagate' });
    const mgrGet = new NativeFunction(m.base.add(OFF.mgrGet), 'pointer', [], { exceptions: 'propagate' });
    const isExist = new NativeFunction(m.base.add(OFF.isExist), 'bool', ['pointer', 'pointer'], { exceptions: 'propagate' });
    const loaderSync = new NativeFunction(m.base.add(OFF.loaderSync), 'void', ['pointer'], { exceptions: 'propagate' });
    const sync = function (loader) { try { loaderSync(loader); } catch (e) { log('sync failed ' + e); } };

    function mount(site) {
      try { mountInner(site); } catch (e) { log(site + ' mount failed ' + e); }
    }
    function mountInner(site) {
      let area = null;
      try { area = getNowAreaMst(); } catch (e) { log(site + ' getNowAreaMst failed ' + e); return; }
      if (!area || area.isNull()) { log(site + ' area mst=null (skip)'); return; }
      const areaId = area.add(0x88).readS32();
      const table = loadMap();
      const info = area.add(0x28).readPointer();
      const ids = stdstr(info).split(',').map(s => s.trim()).filter(s => s.length);
      const names = [];
      if (table) {
        const res = table.resources || {};
        for (const id of ids) { const n = res[id]; if (n && !names.includes(n)) names.push(n); }
        const byArea = (areaId > 0 && (table.areas || {})[String(areaId)]) || null;
        if (byArea) for (const n of byArea.cpks) if (!names.includes(n)) names.push(n);
      }
      const mapName = (table && (table.areas || {})[String(areaId)] || {}).map || '';
      if (!names.length) {
        if (bindAreaMap && areaMapManager) {
          try {
            bindAreaMap(areaMapManager(), area);
            let loader = null;
            try { const holder = mgrGet(); loader = holder.isNull() ? null : holder.readPointer(); } catch (e) {}
            if (loader && !loader.isNull()) sync(loader);
            log(site + ' area=' + areaId + ' fallback bindAreaMapCpkAsync done (ids=' + ids.join(',') + ')');
          } catch (e) { log(site + ' fallback bind failed ' + e); }
        } else log(site + ' area=' + areaId + ' ids=' + ids.join(',') + ' no cpk in map (and no fallback)');
        return;
      }
      let loader = null, bound = 0;
      try { const holder = mgrGet(); loader = holder.isNull() ? null : holder.readPointer(); } catch (e) { log(site + ' loader lookup failed ' + e); }
      if (!loader || loader.isNull()) { log(site + ' loader=null (skip)'); return; }
      if (mapName) {
        try { if (isExist(loader, Memory.allocUtf8String(mapName))) { log(site + ' area=' + areaId + ' already mounted (' + mapName + ')'); return; } } catch (e) {}
      }
      for (const name of names) {
        const src = stagedPath(name);
        if (!src) { log(site + ' MISSING staged ' + name); continue; }
        try { const ss = stdString(src); bindCpk(loader, ss.obj, 2); bound++; log(site + ' bind ' + name + ' <- ' + src); }
        catch (e) { log(site + ' bind failed ' + name + ' ' + e); }
      }
      if (bound) sync(loader);
      let seen = '', visible = false;
      const check = function () {
        if (!mapName) return '';
        try { visible = isExist(loader, Memory.allocUtf8String(mapName)); return ' isExist(' + mapName + ')=' + (visible ? 1 : 0); }
        catch (e) { return ' isExist failed'; }
      };
      seen = check();
      if (mapName && !visible && bindAreaMap && areaMapManager) {
        try {
          bindAreaMap(areaMapManager(), area);
          sync(loader);
          log(site + ' area=' + areaId + ' staged bind not visible -> bindAreaMapCpkAsync');
          seen = check();
        } catch (e) { log(site + ' fallback bind failed ' + e); }
      }
      log(site + ' area=' + areaId + ' ids=' + ids.join(',') + ' cpk=' + bound + '/' + names.length + seen);
    }

    for (const [sym, site] of [['_ZN15ParadeAreaScene10initializeEv', 'ParadeAreaScene::initialize'],
                               ['_ZN18ParadeDungeonScene9loadFilesEv', 'ParadeDungeonScene::loadFiles'],
                               ['_ZN18ParadeDungeonScene10initializeEv', 'ParadeDungeonScene::initialize']]) {
      const a = exp(sym);
      if (!a) { log('ANCHOR MISSING ' + sym); continue; }
      try { Interceptor.attach(a, { onEnter() { mount(site); } }); hooks++; } catch (e) { log('hook failed ' + site + ' ' + e); }
    }
    const AREA_EXTRA = { 5155: ['area_ex_mG73tpLd.cpk'], 725: ['area_ex_mG73tpLd.cpk'],
                         5220: ['area_ex2_4pIfNrj3.cpk'], 729: ['area_ex2_4pIfNrj3.cpk'],
                         866: ['area_ex15_Kgd7Ni5y.cpk'], 1599: ['area37_32IGc6S0.cpk'],
                         1000: ['area_bt1.cpk'], 1001: ['area_bt1.cpk'], 1002: ['area_bt1.cpk'], 1003: ['area_bt1.cpk'],
                         1004: ['area_bt1.cpk'], 1005: ['area_bt1.cpk'], 1006: ['area_bt1.cpk'], 1007: ['area_bt1.cpk'] };
    const AREA_EXTRA_MAP = { 5155: 'map725_1.jpg', 725: 'map725_1.jpg',
                             5220: 'map729_1.jpg', 729: 'map729_1.jpg',
                             866: 'map796_1.jpg', 1599: 'map99_1.jpg',
                             1000: 'map9850_1.jpg', 1001: 'map9850_1.jpg', 1002: 'map9850_1.jpg', 1003: 'map9850_1.jpg',
                             1004: 'map9850_1.jpg', 1005: 'map9850_1.jpg', 1006: 'map9850_1.jpg', 1007: 'map9850_1.jpg' };
    function ensureAreaMounted(site, areaId, areaPtr, syncFirst) {
      try {
        if (!areaId || areaId <= 0) return;
        const table = loadMap();
        const byArea = (table && (table.areas || {})[String(areaId)]) || null;
        const names = [];
        if (AREA_EXTRA[areaId]) for (const n of AREA_EXTRA[areaId]) if (!names.includes(n)) names.push(n);
        if (byArea && byArea.cpks) for (const n of byArea.cpks) if (!names.includes(n)) names.push(n);
        if (areaPtr && !areaPtr.isNull() && table && table.resources) {
          const ids = stdstr(areaPtr.add(0x28).readPointer()).split(',').map(s => s.trim()).filter(s => s.length);
          for (const id of ids) { const n = table.resources[id]; if (n && !names.includes(n)) names.push(n); }
        }
        if (!names.length) return;
        const holder = mgrGet();
        const loader = holder.isNull() ? null : holder.readPointer();
        if (!loader || loader.isNull()) return;
        if (syncFirst) sync(loader);
        const rawMap = AREA_EXTRA_MAP[areaId] || (byArea && byArea.map) || '';
        const firstMap = rawMap.split(',')[0].trim();
        if (firstMap) {
          try { if (isExist(loader, pooledCstr(firstMap))) return; } catch (e) {}
        }
        let bound = 0;
        for (const name of names) {
          const src = stagedPath(name);
          if (!src) { log(site + ' MISSING staged ' + name); continue; }
          const ss = stdString(src); bindCpk(loader, ss.obj, 2); bound++;
          log(site + ' area=' + areaId + ' bind ' + name + ' <- ' + src);
        }
        if (bound) sync(loader);
      } catch (e) { log(site + ' ensureAreaMounted failed ' + e); }
    }
    if (nBindAreaMap) {
      try {
        Interceptor.attach(nBindAreaMap, {
          onEnter(args) { this.area = args[1]; },
          onLeave() {
            const area = this.area;
            if (!area || area.isNull()) return;
            ensureAreaMounted('bindAreaMapCpkAsync', area.add(0x88).readS32(), area, true);
          }
        });
        hooks++;
      } catch (e) { log('hook failed bindAreaMapCpkAsync ' + e); }
    }
    const nSetLayoutAreaMap = exp('_ZN14AreaMapManager16setLayoutAreaMapEP9GameScene');
    if (nSetLayoutAreaMap) {
      try {
        Interceptor.attach(nSetLayoutAreaMap, {
          onEnter(args) {
            const mgr = args[0];
            if (!mgr || mgr.isNull() || mgr.add(0x50).readU8() !== 0) return;
            ensureAreaMounted('setLayoutAreaMap', mgr.add(0x9c).readS32(), null, false);
          }
        });
        hooks++;
      } catch (e) { log('hook failed setLayoutAreaMap ' + e); }
    }
    const nCriBindCpk = exp('criFsBinder_BindCpk');
    if (nCriBindCpk) {
      try {
        Interceptor.attach(nCriBindCpk, {
          onEnter(args) {
            try {
              const p = args[2];
              if (!p || p.isNull()) return;
              const orig = p.readUtf8String();
              if (!orig) return;
              const slash = orig.lastIndexOf('/');
              const base = slash >= 0 ? orig.substring(slash + 1) : orig;
              if (!base.endsWith('.cpk')) return;
              const ko = FLAT + 'flat_ko/' + base;
              let target = null;
              if (exists(ko)) target = ko;
              else if (!exists(orig)) {
                const fl = FLAT + 'flat/' + base;
                if (exists(fl)) target = fl;
              }
              if (target && target !== orig) {
                args[2] = pooledCstr(target);
                log('criFsBinder_BindCpk ' + base + ' -> ' + target);
              }
            } catch (e) {}
          }
        });
        hooks++;
      } catch (e) { log('hook failed criFsBinder_BindCpk ' + e); }
    }
    const nGetCpkPath = exp('_ZN8CriUtils22getCpkPathWithFileNameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE');
    const nStrAssign = exp('_ZNSt6__ndk112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKcm');
    if (nGetCpkPath && nStrAssign) {
      const strAssign = new NativeFunction(nStrAssign, 'pointer', ['pointer', 'pointer', 'ulong'], { exceptions: 'propagate' });
      try {
        Interceptor.attach(nGetCpkPath, {
          onEnter(args) { this.sret = this.context.x8; this.name = stdstr(args[0]); },
          onLeave() {
            try {
              if (!this.sret || this.sret.isNull() || !this.name) return;
              if (stdstr(this.sret).length > 0) return;
              const src = stagedPath(this.name);
              if (!src) return;
              strAssign(this.sret, pooledCstr(src), src.length);
              log('getCpkPathWithFileName ' + this.name + ' -> ' + src);
            } catch (e) {}
          }
        });
        hooks++;
      } catch (e) { log('hook failed getCpkPathWithFileName ' + e); }
    }
    const nListShared = exp('_ZN19ParadeEventInfoList6sharedEv');
    const nEntryArea = exp('_ZN16ParadeEntryScene10setAreaMstEP7AreaMst');
    if (nListShared && nEntryArea) {
      const listShared = new NativeFunction(nListShared, 'pointer', [], { exceptions: 'propagate' });
      Interceptor.attach(nEntryArea, {
        onEnter(args) {
          try {
            const area = args[1];
            if (area.isNull()) return;
            const areaId = area.add(0x88).readS32();
            const arr = listShared().add(0x30).readPointer();
            if (arr.isNull()) return;
            const num = arr.readS64().toNumber ? arr.readS64().toNumber() : Number(arr.readS64());
            const items = arr.add(0x10).readPointer();
            for (let i = 0; i < num; i++) {
              const row = items.add(i * 8).readPointer();
              if (row.isNull() || row.add(0xf4).readS32() !== areaId) continue;
              if (i > 0) { items.add(i * 8).writePointer(items.readPointer()); items.writePointer(row); }
              log('entry area=' + areaId + ' row ' + i + '->0 of ' + num + ' subtype=' + row.add(0xf8).readS32());
              return;
            }
            log('entry area=' + areaId + ' no row in ' + num);
          } catch (e) { log('entry reorder failed ' + e); }
        }
      });
      hooks++;
    } else log('ANCHOR MISSING ParadeEventInfoList::shared / ParadeEntryScene::setAreaMst');
    log('ready hooks=' + hooks + ' base=' + m.base);
  }, 50);
})();
