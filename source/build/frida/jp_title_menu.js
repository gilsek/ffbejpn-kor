function installJpTitleMenu(m, note, bridge) {
  const exp = n => m.getExportByName(n);
  const fn = (n, r, a) => new NativeFunction(exp(n), r, a, {exceptions: 'propagate'});
  const CONFIRM_EXIT = 102, INFO_TAG = 100, DUMP_TITLE_IMAGES = false;
  const MESSAGE = '처음부터 새로 시작할까요?<br>지금 데이터는 백업되고 게임이 종료됩니다.<br>다시 실행해 주세요.';

  const stringData = [];
  function stdString(text) {
    const data = Memory.allocUtf8String(text); stringData.push(data);
    const size = (() => { let n = 0; while (data.add(n).readU8() !== 0) n++; return n; })();
    const s = Memory.alloc(24);
    if (size <= 22) { s.writeU8(size << 1); Memory.copy(s.add(1), data, size + 1); }
    else { s.writeU64(uint64(((size + 16) & ~15) | 1)); s.add(8).writeU64(uint64(size)); s.add(16).writePointer(data); }
    return s;
  }
  const retained = [];
  const keep = x => { retained.push(x); return x; };

  const backScene = fn('_ZN10TitleScene9backSceneEv', 'void', ['pointer']);

  let pendingNew = false, askScene = null;
  const getText = fn('_ZN9GameScene7getTextERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE', 'pointer', ['pointer', 'pointer']);
  const exitKey = keep(stdString('TITLE_CONFIRM_APP_EXIT'));
  function ask(self) {
    pendingNew = true;
    const entry = getText(self, exitKey), saved = entry.readByteArray(24);
    const text = Memory.allocUtf8String(MESSAGE); stringData.push(text);
    let len = 0; while (text.add(len).readU8() !== 0) len++;
    entry.add(8).writeU64(uint64(len)); entry.add(16).writePointer(text);
    try { backScene(self); } catch (e) { note('TITLE_NEW_GAME_DIALOG_ERROR ' + e); }
    finally { entry.writeByteArray(saved); }
    if (self.add(0x575).readU8() === 0) pendingNew = false;
    note('TITLE_NEW_GAME_ASK shown=' + pendingNew);
  }
  let titleTouch = 0;
  Interceptor.attach(exp('_ZN10TitleScene10touchEndedEPN7cocos2d5TouchEPNS0_5EventE'), {
    onEnter(a) { titleTouch++; this.self = a[0]; titleTouchScene = a[0]; }, onLeave() { titleTouch--; }
  });
  let titleTouchScene = null;
  Interceptor.attach(exp('_ZN9GameScene13isTouchButtonEiPN7cocos2d5TouchE'), {
    onEnter(a) { this.tag = titleTouch ? a[1].toInt32() : 0; },
    onLeave(r) {
      if (this.tag !== INFO_TAG || !(r.toInt32() & 1)) return;
      r.replace(ptr(0));
      askScene = titleTouchScene;
    }
  });
  Interceptor.replace(exp('_ZN10TitleScene17onTouchInfoButtonEv'), keep(new NativeCallback(self => ask(self), 'void', ['pointer'])));
  Interceptor.attach(exp('_ZN10TitleScene16confirmAnswerYesEi'), { onEnter(a) {
    if (!pendingNew || a[1].toInt32() !== CONFIRM_EXIT) return;
    pendingNew = false;
    try {
      bridge('titleAction', '(Ljava/lang/String;)Ljava/lang/String;', ['new']);
      note('TITLE_NEW_GAME done -> app exit');
    } catch (e) {
      a[1] = ptr(0);
      a[0].add(0x575).writeU8(0);
      note('TITLE_NEW_GAME_ERROR ' + e);
    }
  } });
  Interceptor.attach(exp('_ZN10TitleScene15confirmAnswerNoEi'), { onEnter(a) {
    if (pendingNew && a[1].toInt32() === CONFIRM_EXIT) pendingNew = false;
  } });
  Interceptor.attach(exp('_ZN10TitleScene11updateEventEv'), {
    onEnter(a) { this.t = a[0]; },
    onLeave() {
      if (askScene && askScene.equals(this.t)) { askScene = null; ask(this.t); }
    }
  });

  const libc = Process.getModuleByName('libc.so');
  const readStd = p => { try { const b = p.readU8(); return (b & 1) ? p.add(16).readPointer().readUtf8String(p.add(8).readU64().toNumber()) : p.add(1).readUtf8String(b >> 1); } catch (e) { return '?'; } };
  if (DUMP_TITLE_IMAGES) {
    const fopen = new NativeFunction(libc.getExportByName('fopen'), 'pointer', ['pointer', 'pointer']);
    const fwrite = new NativeFunction(libc.getExportByName('fwrite'), 'ulong', ['pointer', 'ulong', 'ulong', 'pointer']);
    const fclose = new NativeFunction(libc.getExportByName('fclose'), 'int', ['pointer']);
    const mkdir = new NativeFunction(libc.getExportByName('mkdir'), 'int', ['pointer', 'int']);
    const DIR = '/data/data/com.exvius.jpkorean.app/files/exvius/title_dump/';
    mkdir(Memory.allocUtf8String(DIR), 0x1ff);
    let dumped = 0, titleBuilt = false;
    Interceptor.attach(exp('_ZN10TitleScene6setBtnEPN7cocos2d15SpriteBatchNodeEiiNSt6__ndk112basic_stringIcNS3_11char_traitsIcEENS3_9allocatorIcEEEES9_S9_'),
      { onLeave() { titleBuilt = true; } });
    Interceptor.attach(exp('_ZN7cocos2d5Image17initWithImageDataEPKhl'), { onEnter(a) {
      const n = a[2].toInt32();
      if (titleBuilt || dumped >= 80 || n < 1024) return;
      const f = fopen(Memory.allocUtf8String(DIR + String(++dumped).padStart(3, '0') + '_' + n + '.png'), Memory.allocUtf8String('wb'));
      if (!f.isNull()) { fwrite(a[1], 1, n, f); fclose(f); }
    } });
  }
  note('JP_TITLE_MENU_READY');
}
