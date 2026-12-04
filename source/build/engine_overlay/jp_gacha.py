"""JP-only summon projection adjustments; installed by android_game.start."""

# Extra tickets exposed alongside group 10020 so universal EX tickets and banner-matched collab/series
# tickets (preserved from login bonuses instead of downgraded to generic rare tickets) work natively.
# Mirrors `k_extra_tickets` in build/static_patch/src/jp_offline_gacha.c 1-to-1.
EXTRA_TICKETS = {
    # ticket_id: (item_type, item_id, min_rarity, allowed_banner_ids_or_None)
    10:   (23, 160,       '3', None),
    11:   (23, 170,       '4', None),
    12:   (23, 180,       '5', None),
    9001: (20, 106224700, '3', frozenset({99920030})),  # SINoALICE
    9002: (20, 106223500, '5', frozenset({99920024})),  # Xenogears
    9003: (20, 106232020, '5', frozenset({99920037})),  # Dai no Daiboken (5*)
    9011: (20, 106232010, '3', frozenset({99920037})),  # Dai no Daiboken (Pickup)
    1516: (23, 10117,     '3', frozenset({99920006})),  # DQMSL
    9004: (20, 106212250, '4', frozenset({99211010})),  # FFBE WOTV
    9005: (20, 106223100, '5', frozenset({99210005})),  # FFV
    9006: (20, 106212210, '5', frozenset({99210007})),  # FFVII
    9007: (20, 106216600, '4', frozenset({99210007})),  # FFVII
    9008: (20, 106216800, '4', frozenset({99210007})),  # FFVII
    1048: (23, 10010,     '3', frozenset({99210008})),  # FFVIII
    1616: (23, 10165,     '3', frozenset({99210008})),  # FFVIII
    1109: (23, 10016,     '3', frozenset({99210009})),  # FFIX
    1543: (23, 10125,     '3', frozenset({99210010})),  # FFX
    1089: (23, 10014,     '3', frozenset({99210012})),  # FFXII
    1032: (23, 10009,     '3', frozenset({99210013})),  # FFXIII
    9009: (20, 106231620, '5', frozenset({99210013})),  # FFXIII
    9010: (20, 106212660, '5', frozenset({99211003})),  # FF Type-0
    1069: (23, 10012,     '3', frozenset({99211003})),  # FF Type-0
}

PRESERVED_TICKET_ITEMS = frozenset(
    (row[0], row[1]) for row in EXTRA_TICKETS.values() if row[3] is not None
)


def normalize_ticket_rarity(rar):
    """Normalize JP F_TICKET_MST.9fW0TePj weighted strings (e.g. '4:95000000,...#4:90000000,...')
    to their minimum guaranteed base rarity integer string so int() casts in roll_gacha succeed."""
    s = str(rar if rar is not None else '').strip()
    if not s or s.isdigit():
        return s
    last_block = s.split('#')[-1].split('@')[0]
    rars = []
    for part in last_block.split(','):
        part = part.strip()
        if ':' in part:
            k, _, weight = part.partition(':')
            k = k.strip()
            weight = weight.strip()
            if k.isdigit() and (not weight.isdigit() or int(weight) > 0):
                rars.append(int(k))
        elif part.isdigit():
            rars.append(int(part))
    return str(min(rars)) if rars else '0'


def _default_gold_button(cost, draws):
    kind = str((cost or {}).get('kind') or 'free')
    if kind == 'friend_point':
        return 'gacha_btn_n'
    if kind == 'free':
        return 'gacha_btns_gold_free_1'
    if kind == 'lapis':
        n = int(draws or 1)
        return f'gacha_btns_gold_{n}' if 1 <= n <= 11 else 'gacha_btn_r_multi'
    if kind in ('item', 'important'):
        return 'gacha_btns_gold_1' if (cost or {}).get('is_coin') else 'gacha_btn_r_ticket'
    return 'gacha_btns_gold_1'


def _detail_button(cost, draws):
    """Buttons sized 304x136 for GachaDetailScene (layout == 0), matching its price/icon geometry."""
    kind = str((cost or {}).get('kind') or ('free' if isinstance(cost, dict) else ''))
    if kind == 'friend_point':
        return 'gacha_btn_n2' if int(draws or 1) > 1 else 'gacha_btn_n'
    if kind in ('item', 'important'):
        return 'gacha_btn_r_ticket'
    if not kind:
        return 'gacha_btn_r'
    if kind == 'free' or (kind == 'lapis' and int((cost or {}).get('amount') or 0) <= 0):
        return 'gacha_btn_r_free'
    n = int(draws or 1)
    if kind == 'lapis' and 2 <= n <= 7:
        return f'gacha_btn_r_{n}times'
    if kind == 'lapis' and n >= 11:
        return 'gacha_btn_r_multi'
    return 'gacha_btn_r'


def normalize_banner_for_jp(banner, gacha):
    """Route banners between GachaPayDetailScene (layout=1, preview stage + 626x184 banner + 204x96 gold buttons)
    and GachaDetailScene (layout=0, 640x392 banner + 304x136 buttons) without mutating the input."""
    b = dict(banner)
    cost = b.get('cost')
    cost0 = cost[0] if isinstance(cost, list) and cost else (cost if isinstance(cost, dict) else {})
    has_cost = bool(cost)
    has_steps = bool(b.get('steps')) or str(b.get('type')) == 'step'
    has_boxes = bool(b.get('boxes'))
    field_units = gacha.gacha_field_units(b)
    if 'kind' in cost0:
        kind = str(cost0.get('kind') or 'free')
    elif not has_cost and b.get('ticket_group_id'):
        kind = ''
    else:
        kind = 'free'
    if has_steps:
        # 2 = new step-up (isNewStepUpGacha: full-screen bg from GachaDetailMst+0xf0 + 640x220 strip);
        # an authored value (0 = old step-up, 640x420 banner slot) wins (2026-11-16 old-layout test).
        b['gacha_layout'] = int(banner.get('stepup_layout', 2))
        return b
    layout = 1 if (field_units and not has_boxes and kind in ('lapis', 'free')) else 0
    b['gacha_layout'] = layout
    gold_btn = getattr(gacha, '_gold_button', _default_gold_button)
    btn_fn = gold_btn if layout == 1 else _detail_button
    btn_cost = cost0 if (has_cost or not b.get('ticket_group_id')) else None
    b['img_btn_primary'] = btn_fn(btn_cost, b.get('draws', 1))
    sec = b.get('secondary_offer')
    if isinstance(sec, dict) and sec:
        sec_copy = dict(sec)
        sec_cost = sec_copy.get('cost') or btn_cost
        if isinstance(sec_cost, list):
            sec_cost = sec_cost[0] if sec_cost and isinstance(sec_cost[0], dict) else None
        sec_copy['img_btn'] = btn_fn(sec_cost, sec_copy.get('draws', 11))
        b['secondary_offer'] = sec_copy
    return b


def wire_type(banner, code, original):
    tab_group = banner.get('tab_group') or banner.get('season')
    if tab_group == 'ffbe':
        return 1
    if tab_group == 'ff_series':
        return 2
    if tab_group == 'collaborations':
        return 3
    # JP has no GL Limited Time tab (50). Box type 7 is already a JP FREE type;
    # changing it to 1 incorrectly moves coin-funded boxes onto the lapis tab.
    value = original(banner, code)
    # GL's explicit tab='limited' wins over item costs in gacha_archive.wire_type.
    # JP files ordinary ticket/coin/free/friend summons on its free tab. Preserve
    # structural step, select/exchange and box codes so their native flows survive.
    costs = banner.get('cost')
    entries = costs if isinstance(costs, list) else [costs or {}]
    if (not banner.get('steps') and not banner.get('selection') and not banner.get('boxes')
            and value not in (5, 6, 7, 8)
            and all(isinstance(c, dict) and c.get('kind', 'free') in ('item', 'important', 'free', 'friend_point') for c in entries)):
        return 0
    return 1 if value == 50 else value


STAR = {1: '★1', 2: '★2', 3: '★3', 4: '★4', 5: '★5', 6: '★6', 7: 'NV', 8: 'NV'}


def _unit_mst_names():
    """Lazily cache unit_id -> display name (F_UNIT_MST.G4L0YIB2) for runtime fallback."""
    global _UNIT_NAMES_MST
    if _UNIT_NAMES_MST is None:
        names = {}
        try:
            import player_state as ps
            mst = ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B') or {}
            for uid, row in mst.items():
                if isinstance(row, dict):
                    name = str(row.get('G4L0YIB2') or '').strip()
                    if name:
                        names[str(uid)] = name
        except Exception:
            pass
        if not names:
            try:
                import json as _json
                from pathlib import Path as _Path
                import player_state as ps
                mst_dir = getattr(ps, 'MST_DIR', None)
                if mst_dir:
                    p = _Path(mst_dir) / 'F_UNIT_MST.ndjson'
                    if p.is_file():
                        with p.open(encoding='utf-8') as fh:
                            for line in fh:
                                line = line.strip()
                                if not line:
                                    continue
                                row = _json.loads(line)
                                uid = str(row.get('3HriTp6B') or '').strip()
                                name = str(row.get('G4L0YIB2') or '').strip()
                                if uid and name:
                                    names[uid] = name
            except Exception:
                pass
        if names:
            _UNIT_NAMES_MST = names
        return names
    return _UNIT_NAMES_MST


def _unit_series_map():
    """Lazily cache unit_id -> series_id (F_UNIT_MST.woghJa61) for owned-unit matching."""
    global _UNIT_SERIES
    if _UNIT_SERIES is None:
        series = {}
        try:
            import player_state as ps
            mst = ps._load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B') or {}
            for uid, row in mst.items():
                if isinstance(row, dict):
                    s = str(row.get('woghJa61') or '').strip()
                    if s:
                        series[str(uid)] = s
        except Exception:
            pass
        if series:
            _UNIT_SERIES = series
        return series
    return _UNIT_SERIES


def _owned_unit_sets():
    """Return (owned_unit_ids, owned_series_ids) from the active player state."""
    owned_ids = set()
    owned_series = set()
    try:
        from ffbe_state import State
        player = State.player
        if player is None or not isinstance(getattr(player, 'data', None), dict):
            return owned_ids, owned_series
        jdict = player.data.get('jp_dictionary') or {}
        for uid in (jdict.get('unit') or ()):
            if uid:
                owned_ids.add(str(uid))
        for unit in (player.data.get('roster') or ()):
            if not isinstance(unit, dict):
                continue
            for key in ('master_id', 'first_get_unit_id'):
                val = str(unit.get(key) or '').strip()
                if val:
                    owned_ids.add(val)
        series_map = _unit_series_map()
        for uid in owned_ids:
            s = series_map.get(uid)
            if s:
                owned_series.add(s)
    except Exception:
        pass
    return owned_ids, owned_series


def rates_page(banner_id):
    """Korean drop-rate page for the JP client's rate WebView (summons_list.php?SummonsId=<id>)."""
    import json as _json
    from html import escape
    from pathlib import Path as _Path
    import ffbe_gacha
    from player_state import expand_pool
    banner = next((b for b in ffbe_gacha.all_banners() if str(b['id']) == str(banner_id)), None)
    if banner is None:
        return None
    global _NAMES_KO
    if _NAMES_KO is None:
        try:
            _NAMES_KO = _json.loads(_Path(__file__).with_name('jp_unit_names_ko.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _NAMES_KO = {}
    pool = [r for r in expand_pool(banner) if r.get('unit_id')]
    total = sum(max(0.0, float(r.get('rate', 0))) for r in pool) or 1.0
    owned_ids, owned_series = _owned_unit_sets()
    series_map = _unit_series_map() if (owned_ids or owned_series) else {}

    def _is_owned(uid):
        if uid in owned_ids:
            return True
        s = series_map.get(uid)
        return bool(s and s in owned_series)

    owned_count = sum(1 for r in pool if _is_owned(str(r['unit_id']))) if (owned_ids or owned_series) else 0
    owned_summary = ''
    if pool and (owned_ids or owned_series):
        pct = owned_count * 100.0 / len(pool)
        owned_summary = '<br>보유 현황: <strong>%d / %d종 (%.1f%%)</strong>' % (owned_count, len(pool), pct)

    tiers = {}
    for r in pool:
        tiers.setdefault(int(r.get('rarity') or 0), []).append(r)
    body = ('<h1>' + escape(str(banner.get('name') or ''))
            + '</h1><p class="notice">단발과 11연 모두 아래 확률로 뽑습니다. 유닛 '
            + str(len(pool)) + '종.' + owned_summary
            + '</p><table><thead><tr><th>등급</th><th>종류</th><th>합계</th></tr></thead><tbody>')
    for rar in sorted(tiers, reverse=True):
        share = sum(float(r['rate']) for r in tiers[rar]) * 100 / total
        body += '<tr><td>%s</td><td>%d</td><td>%.2f%%</td></tr>' % (STAR.get(rar, str(rar)), len(tiers[rar]), share)
    body += '</tbody></table>'
    mst_names = None

    def _display_name(uid):
        nonlocal mst_names
        name = _NAMES_KO.get(uid)
        if name:
            return name
        if mst_names is None:
            mst_names = _unit_mst_names()
        return mst_names.get(uid) or uid

    for rar in sorted(tiers, reverse=True):
        body += '<h2>' + STAR.get(rar, str(rar)) + '</h2><table><tbody>'
        for r in sorted(tiers[rar], key=lambda x: _display_name(str(x['unit_id']))):
            uid = str(r['unit_id'])
            owned = _is_owned(uid)
            badge = '<span class="owned">보유중 ✓</span>' if owned else ''
            row_cls = ' class="is-owned"' if owned else ''
            body += '<tr%s><td>%s%s</td><td>%.4f%%</td></tr>' % (
                row_cls, escape(_display_name(uid)), badge, float(r['rate']) * 100 / total)
        body += '</tbody></table>'
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>제공 비율</title>'
            '<style>body{margin:0;padding:14px;background:#081d43;color:#fff;font:16px sans-serif}h1{font-size:21px}'
            'h1,h2{color:#ffe398}h2{font-size:18px;margin:18px 0 6px}.notice{padding:12px;background:#15385b;line-height:1.5}'
            'table{width:100%;border-collapse:collapse}th,td{padding:8px;border:1px solid #4b6990;text-align:left}'
            'td:last-child{white-space:nowrap;text-align:right}th{background:#194875}'
            'tr.is-owned{background:#102b52}.owned{display:inline-block;margin-left:8px;padding:2px 6px;'
            'border-radius:4px;background:#246a47;color:#c8ffd9;font-size:12px;font-weight:bold;vertical-align:middle}'
            '@media (min-width:600px){html{zoom:1.35}}@media (min-width:840px){html{zoom:1.6}}</style></head><body>'
            + body + '</body></html>')


_NAMES_KO = None
_UNIT_SERIES = None
_UNIT_NAMES_MST = None


def _install_rates_page():
    """The JP client opens .../web/statics/summons_list.php?SummonsId=<id>; the Global engine only knows
    /exvius/gacha-rates/<id>.html and answered 404 (blank rate screen, device log 2026-11-16 09:06)."""
    import re
    import sys
    import gacha_rates
    gacha_rates.page = rates_page
    handlers = {getattr(m, 'Handler', None) for m in list(sys.modules.values())}
    handlers = [h for h in handlers if h is not None and hasattr(h, '_cdn_fetch')]
    for handler in handlers:
        original = handler._cdn_fetch

        def fetch(self, _original=original):
            m = re.search(r'/web/statics/summons_list\.php\?(?:.*&)?SummonsId=(\d+)', self.path)
            if m:
                self.path = '/exvius/gacha-rates/' + m.group(1) + '.html'
            return _original(self)
        handler._cdn_fetch = fetch
    print('JP: summon rate page routed for ' + str(len(handlers)) + ' handler class(es)', flush=True)


def _nvplus_pattern(res, ps, banner):
    """Force the NV+ summon animation (JP pattern grade 8) when the TOP award is an NV+ unit.

    The engine reports NV and NV+ with the same rarity (F_UNIT_MST `9fW0TePj` = 7 for both), so the
    rarity alone cannot select the grade-8 pattern (`6228`/`6227`, ending in `gacha_r4_c4_nvplus`).
    The NV+ flag is `F_UNIT_MST` `5Mgpv8hJ` (1 = NV, 2 = NV+). Only the highest award rarity counts:
    an NV+ that is not the best pull must not upgrade the animation. Never raises.
    """
    if not res:
        return res
    try:
        awards = res.get('awards') or []
        if not awards:
            return res
        top = max((int(a.get('granted_rarity') or a.get('rarity') or 1) for a in awards), default=1)
        for a in awards:
            uid = a.get('unit_id')
            if uid in (None, ''):
                continue
            row = ps.unit_mst(str(uid)) or {}
            if str(row.get('5Mgpv8hJ') or '0') != '2':
                continue
            if int(row.get('9fW0TePj') or a.get('granted_rarity') or a.get('rarity') or 1) != top:
                continue
            gid = banner.get('id') if isinstance(banner, dict) else None
            pat = ps.effect_pattern_for(8, gid)
            if pat:
                res['pattern_id'] = pat
            break
    except Exception:  # noqa: BLE001
        pass
    return res


def install(gacha):
    original_units = gacha.gacha_field_units
    # Season banners pose every top-rarity unit of the banner (user decision 2026-11-16); the engine's own
    # one-unit limit stays for banners without preview_units.
    # Brave Shift on the field: the client groups units by NV series (F_UNIT_MST JPW8Vs40 -> UnitMst+0x20c)
    # and shift order (I3SKJ4q0 -> +0x214); BRAVE SHIFT steps the shown unit from order 0 to order 1
    # (GachaPayDetailScene::onSceneVisible 0x1ad4cf4, UnitMstList::getNeoVisionShiftUnit 0x1c714e4). Posing
    # the order-1 row (336000127 Alice/Half Nightmare) made it shift into itself, so pose the series' order-0
    # row (336000117 Alice) and let the button reveal the other form. Repeats collapse to one page.
    try:
        import player_state
        unit_mst = player_state.unit_mst
    except Exception as exc:  # noqa: BLE001
        print('JP: gacha field shift base mapping off (%r)' % (exc,), flush=True)
        unit_mst = None

    def shift_base(u):
        if unit_mst is None:
            return str(u)
        r = unit_mst(str(u)) or {}
        series = str(r.get('JPW8Vs40') or '')
        if str(r.get('I3SKJ4q0') or '0') != '0' and series not in ('', '0', str(u)) and unit_mst(series):
            return series
        return str(u)

    def field_units(banner):
        ids = list(banner['preview_units']) if 'preview_units' in banner else original_units(banner)
        seen, out = set(), []
        for u in ids:
            key = shift_base(u)
            if key in seen:
                continue
            seen.add(key)
            out.append(key)
        return out or [str(u) for u in ids[:1]]
    gacha.gacha_field_units = field_units
    # GachaPayDetailScene::getUnitInfoList (0x1adeb94) runs parseSetUnitInfo and getBannerInfoList (0x1adec44) runs
    # parseSetBannerInfo on BOTH detail rows (scene +0x5b0 single, +0x5b8 multi) into ONE vector each.
    # Strip field units and bannerInfo from the secondary (11-summon) row so units don't repeat and the small
    # detail banner stays at 1 static entry without swiping.
    original_detail_row = gacha._gacha_detail_row

    def detail_row(b, art, detail_id, *args, **kwargs):
        det = original_detail_row(b, art, detail_id, *args, **kwargs)
        try:
            secondary = (str(detail_id) == str(gacha.gacha_secondary_detail_id(b))
                         and str(detail_id) != str(b.get('detail_id', '')))
        except Exception:  # noqa: BLE001
            secondary = False
        if secondary and isinstance(det, dict):
            for key in ('t6aQ1voV', 'Rw4fS2m1', 'BUW0I4JL', '4yT7FUqj'):
                det.pop(key, None)
        return det
    gacha._gacha_detail_row = detail_row
    original_wgb = getattr(gacha, 'with_global_buttons', None)
    if original_wgb is not None:
        gacha.with_global_buttons = lambda b: normalize_banner_for_jp(original_wgb(b), gacha)
    original_banners = gacha.all_banners
    gacha.all_banners = lambda: [normalize_banner_for_jp(b, gacha) for b in original_banners()]
    original_cost = gacha._gacha_cost_string

    def jp_cost(cost, draws=1, item_id=0):
        wire = original_cost(cost, draws, item_id)
        if not wire and isinstance(cost, dict) and cost.get('kind', 'free') == 'free':
            # JP Confirm treats an empty cost map as a ticket and dereferences a null ItemMst.
            # A zero-lapis entry takes its valid lapis branch. Empty None cost (e.g. 60001 ticket-only) stays ''.
            return '50:1:0:1'
        if not wire and isinstance(cost, list) and cost and all(isinstance(c, dict) and c.get('kind', 'free') == 'free' for c in cost):
            return '50:1:0:1'
        return wire

    gacha._gacha_cost_string = jp_cost
    try:
        import player_state as ps
        if getattr(ps, 'ticket_by_id', None) and getattr(ps, 'ticket_group_items', None):
            orig_tbi = ps.ticket_by_id
            orig_tgi = ps.ticket_group_items

            def _norm_trow(row):
                return (row[0], row[1], normalize_ticket_rarity(row[2])) if row else row

            def jp_ticket_by_id(tid):
                try:
                    itid = int(tid)
                except (TypeError, ValueError):
                    itid = None
                if itid in EXTRA_TICKETS:
                    return EXTRA_TICKETS[itid][:3]
                return _norm_trow(orig_tbi(tid))

            def jp_ticket_group_items(gid):
                rows = [_norm_trow(r) for r in orig_tgi(gid)]
                if str(gid) == '10020':
                    have = set()
                    for r in rows:
                        if isinstance(r, (list, tuple)) and len(r) >= 2:
                            try:
                                have.add((int(r[0]), int(r[1])))
                            except (TypeError, ValueError):
                                continue
                    for row in EXTRA_TICKETS.values():
                        key = (int(row[0]), int(row[1]))
                        if key not in have:
                            rows.append(row[:3])
                            have.add(key)
                return rows

            ps.ticket_by_id = jp_ticket_by_id
            ps.ticket_group_items = jp_ticket_group_items
        if hasattr(ps, 'PlayerState'):
            rare_ticket_ids = (50, 70, 210, 220, 230, 240, 250)
            # 2026-11-17: dev-time refill (below 50 -> 99) disabled from 0.1.2 by user decision.
            # Tickets already in a save are kept and spent normally.
            JP_RARE_TICKET_REFILL = False

            def _ensure_rare_tickets(player):
                try:
                    import jp_login_bonus
                    jp_login_bonus.migrate_special_tickets(player)
                except Exception:  # noqa: BLE001
                    pass
                if not JP_RARE_TICKET_REFILL:
                    return
                if player is None or getattr(player, 'mode', None) == 'frozen':
                    return
                changed = False
                for iid in rare_ticket_ids:
                    cur = player.item_count(23, iid)
                    if cur < 50:
                        player.grant_item(23, iid, 99 - cur)
                        changed = True
                if changed:
                    player.dirty = True

            orig_imp_rows = ps.PlayerState.important_item_rows
            orig_cur_groups = ps.PlayerState.currency_groups
            orig_roll_gacha = ps.PlayerState.roll_gacha

            def jp_imp_rows(self):
                _ensure_rare_tickets(self)
                return orig_imp_rows(self)

            def jp_cur_groups(self):
                out = orig_cur_groups(self)
                out['0dNXQa3R'] = self.item_rows()
                return out

            def jp_roll_gacha(self, banner, repeats=1, ticket_id=None, offer=None):
                _ensure_rare_tickets(self)
                if ticket_id not in (None, '', 0, '0'):
                    try:
                        itid = int(ticket_id)
                    except (TypeError, ValueError):
                        itid = None
                    if itid in EXTRA_TICKETS and EXTRA_TICKETS[itid][3] is not None:
                        try:
                            bid = int(banner.get('id') or 0)
                        except (TypeError, ValueError):
                            bid = 0
                        if bid not in EXTRA_TICKETS[itid][3]:
                            return None
                if ticket_id not in (None, '', 0, '0') and not offer:
                    try:
                        rep = max(1, int(repeats or 1))
                    except (TypeError, ValueError):
                        rep = 1
                    t_banner = dict(banner, cost=None, steps=None, draws=1)
                    res = orig_roll_gacha(self, t_banner, rep, ticket_id, offer=None)
                    if not res:
                        return res
                    if rep == 10:
                        info = ps.ticket_by_id(ticket_id)
                        min_rar = max(4, int((info[2] if info else 3) or 3))
                        pool = ps.expand_pool(t_banner)
                        max_pool_rar = max((int(e.get('rarity') or 0) for e in pool), default=3)
                        bonus_rar = min(min_rar, max_pool_rar) if max_pool_rar > 0 else min_rar
                        bonus_banner = dict(
                            t_banner,
                            cost={'kind': 'free', 'amount': 0, 'draws': 1},
                            guarantee={'rarity': bonus_rar, 'count': 1},
                        )
                        bonus = orig_roll_gacha(self, bonus_banner, 1, None, offer=None)
                        if bonus and bonus.get('awards'):
                            res['awards'].extend(bonus['awards'])
                            if bonus.get('nv_cards'):
                                res.setdefault('nv_cards', []).extend(bonus['nv_cards'])
                            res['count'] = len(res['awards'])
                            top = max((int(a.get('granted_rarity') or 1) for a in res['awards']), default=1)
                            res['pattern_id'] = ps.effect_pattern_for(top, banner.get('id'))
                        else:
                            print(f'JP gacha: 10-pull bonus roll returned empty for banner {banner.get("id")!r}', flush=True)
                        self.data.setdefault('gacha', {})['last_pull'] = res
                    return _nvplus_pattern(res, ps, banner)
                return _nvplus_pattern(orig_roll_gacha(self, banner, repeats, ticket_id, offer=offer), ps, banner)

            ps.PlayerState.important_item_rows = jp_imp_rows
            ps.PlayerState.currency_groups = jp_cur_groups
            ps.PlayerState.roll_gacha = jp_roll_gacha
            # Raid box summon (gacha_box.roll) draws through PlayerState.roll_gacha and then RE-derives
            # pattern_id from the award rarity, dropping the NV+ grade for a box that hands one out.
            try:
                import gacha_box as _gacha_box
                _orig_box_roll = _gacha_box.roll

                def jp_box_roll(player, banner, requested_detail, repeats=1):
                    return _nvplus_pattern(_orig_box_roll(player, banner, requested_detail, repeats),
                                           ps, banner)
                _gacha_box.roll = jp_box_roll
            except Exception:  # noqa: BLE001
                pass
    except Exception:
        pass
    # Season x series banners (build/make_jp_season_banners.py, 2026-11-16).
    try:
        import player_state as ps
        # The engine drops pool units without a row in the GLOBAL text table F_TEXT_UNITS_NAME (a nameless award
        # crashed the Global client). The JP client names units from its own data, and 310 JP-only units (18 whole
        # banners) have no Global row, so the filter must not apply here. Pools are validated against JP F_UNIT_MST
        # by the generator.
        ps._only_named = lambda rows: rows
        import gacha_archive as ga
        # A banner that states its own 'season' stays there: the Global collaboration detector also matches art
        # names (WOTV) and would move series banners out of their season and re-sort the collaboration group.
        original_collab = ga._collaboration
        ga._collaboration = lambda banner: '' if banner.get('season') else original_collab(banner)

        def jp_catalogue(banners):
            ids = [str(b['id']) for b in banners]
            return [{'id': 'all', 'label': 'All', 'ids': ids, 'count': len(ids), 'tab': 0}]
        ga.catalogue = jp_catalogue
        ga.visible_banners = lambda player, banners: [
            dict(b, schedule=dict(b.get('schedule') or {}, disp_order=len(banners) - index))
            for index, b in enumerate(banners)
        ]
    except Exception as exc:  # noqa: BLE001
        print(f'JP: season banner patches NOT installed ({exc!r})', flush=True)
    # Step-up moogle + balloon: GachaDetailScene::setStepUpLayout (0x1af8d1c) skips both when GachaMst+0x70
    # (setExplainLong, wire 'VC9F3eJn' -- GachaMstResponse::readParam key order) is empty. The engine never sends
    # it, so authored banners carry 'mog_message' and it is added to their GachaMst row (2026-11-16).
    try:
        original_groups = gacha.gacha_groups

        def jp_groups(banners):
            out = original_groups(banners)
            msgs = {str(b['id']): str(b['mog_message']) for b in banners if b.get('mog_message')}
            if msgs:
                for row in out.get(getattr(gacha, 'GACHA_MST_TAG', 'PcUrGH13'), []):
                    msg = msgs.get(str(row.get('X1IuZnj2')))
                    if msg:
                        row['VC9F3eJn'] = msg
            return out
        gacha.gacha_groups = jp_groups
    except Exception as exc:  # noqa: BLE001
        print(f'JP: step-up moogle message NOT installed ({exc!r})', flush=True)
    try:
        _install_rates_page()
    except Exception as exc:  # noqa: BLE001
        print(f'JP: rates page NOT installed ({exc!r})', flush=True)
    print('JP: normal lapis/ticket costs restored; gacha_layout/button art aligned; ticket rarities normalized', flush=True)
