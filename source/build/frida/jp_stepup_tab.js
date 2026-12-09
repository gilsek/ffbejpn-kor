(function () {
  const TAG = 'STEPUP_TAB';
  function log(s) { try { note(TAG + ' ' + s); } catch (e) { console.log(TAG + ' ' + s); } }
  const STEP = 5;
  const wait = setInterval(() => {
    const m = Process.findModuleByName('libgame.so'); if (!m) return; clearInterval(wait);
    const pay = m.findExportByName('_ZN8GachaMst9isPayTypeEv');
    const free = m.findExportByName('_ZN8GachaMst10isFreeTypeEv');
    const exch = m.findExportByName('_ZN8GachaMst14isExchangeTypeEv');
    if (!pay || !free || !exch) { log('missing export ' + pay + ' ' + free + ' ' + exch); return; }
    const type = self => self.add(0xbc).readS32();
    const payListTicketRet = m.base.add(0x1ab49d8);
    const freeListTicketRet = m.base.add(0x1ab4c50);
    const listBadgeRet = m.base.add(0x1ab5254);
    Interceptor.replace(pay, new NativeCallback(function (self) {
      if (this.returnAddress.equals(payListTicketRet)) return 0;
      return type(self) === 1 ? 1 : 0;
    }, 'int', ['pointer']));
    Interceptor.replace(free, new NativeCallback(function (self) {
      if (this.returnAddress.equals(freeListTicketRet)) return 0;
      const t = type(self);
      return (t === 2 || t === 0 || t === 7) ? 1 : 0;
    }, 'int', ['pointer']));
    Interceptor.replace(exch, new NativeCallback(function (self) {
      if (this.returnAddress.equals(listBadgeRet)) return 0;
      const t = type(self);
      return (t === 3 || t === STEP || t === 6 || t === 8) ? 1 : 0;
    }, 'int', ['pointer']));
    const ticketBtnHookAt = m.base.add(0x1ad89e4);
    const rightBtnStr = m.base.add(0x25e0bc4);
    Interceptor.attach(ticketBtnHookAt, function () {
      this.context.x1 = rightBtnStr;
    });
    const ticketOnly = m.findExportByName('_ZN14GachaDetailMst17isTicketOnlyGachaEv');
    const getDefInt = m.findExportByName('_ZN9DefineMst11getIntValueEPKc');
    const ticketSetLayoutRet = m.base.add(0x1b03a84);
    if (ticketOnly) {
      Interceptor.attach(ticketOnly, {
        onEnter() {
          this.fromTicketConfirm = this.returnAddress.equals(ticketSetLayoutRet);
        },
        onLeave(retval) {
          if (this.fromTicketConfirm) retval.replace(1);
        }
      });
    }
    if (getDefInt) {
      Interceptor.attach(getDefInt, {
        onEnter(args) {
          this.isExLimit = !args[1].isNull() && args[1].readUtf8String() === 'GACHA_EX_TICKET_USE_LIMIT';
        },
        onLeave(retval) {
          if (this.isExLimit) retval.replace(11);
        }
      });
    }
    const uiFooterUpdateBadge = m.findExportByName('_ZN8UIFooter11updateBadgeEii');
    const uiFooterNeedBadge = m.findExportByName('_ZN8UIFooter15needUpdateBadgeEii');
    for (const fn of [uiFooterUpdateBadge, uiFooterNeedBadge]) {
      if (fn) {
        Interceptor.attach(fn, {
          onEnter(args) {
            args[1] = ptr(0);
          }
        });
      }
    }
    log('hook installed (1->FFBE, 2/0/7->FF_SERIES, 3/5/6/8->COLLAB + no list ticket box + no footer gacha badge + ticket 11x)');
  }, 50);
})();
