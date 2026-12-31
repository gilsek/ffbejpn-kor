
EXTRA_TICKETS = {
    10:   (23, 160,       '3', None),
    11:   (23, 170,       '4', None),
    12:   (23, 180,       '5', None),
    9001: (20, 106224700, '3', frozenset({99920030})),
    9002: (20, 106223500, '5', frozenset({99920024})),
    9003: (20, 106232020, '5', frozenset({99920037})),
    9011: (20, 106232010, '3', frozenset({99920037})),
    1516: (23, 10117,     '3', frozenset({99920006})),
    9004: (20, 106212250, '4', frozenset({99211010})),
    9005: (20, 106223100, '5', frozenset({99210005})),
    9006: (20, 106212210, '5', frozenset({99210007})),
    9007: (20, 106216600, '4', frozenset({99210007})),
    9008: (20, 106216800, '4', frozenset({99210007})),
    1048: (23, 10010,     '3', frozenset({99210008})),
    1616: (23, 10165,     '3', frozenset({99210008})),
    1109: (23, 10016,     '3', frozenset({99210009})),
    1543: (23, 10125,     '3', frozenset({99210010})),
    1089: (23, 10014,     '3', frozenset({99210012})),
    1032: (23, 10009,     '3', frozenset({99210013})),
    9009: (20, 106231620, '5', frozenset({99210013})),
    9010: (20, 106212660, '5', frozenset({99211003})),
    1069: (23, 10012,     '3', frozenset({99211003})),
}

PRESERVED_TICKET_ITEMS = frozenset(
    (row[0], row[1]) for row in EXTRA_TICKETS.values() if row[3] is not None
)

_PARENT_BY_CHILD = {}


def extract_hierarchy(banners):
    parents = {}
    child_counts = {}
    special_ids = []
    for b in banners or ():
        if not isinstance(b, dict):
            continue
        try:
            bid = int(b.get('id') or 0)
        except (TypeError, ValueError):
            continue
        if bid <= 0:
            continue
        raw_parent = b.get('parent_id')
        if raw_parent not in (None, '', 0, '0'):
            try:
                pid = int(raw_parent)
            except (TypeError, ValueError):
                pid = 0
            if pid > 0 and pid != bid:
                parents[str(bid)] = pid
                child_counts[pid] = child_counts.get(pid, 0) + 1
        if b.get('special_view') or b.get('special_slot'):
            special_ids.append(bid)
    has_children = sorted(pid for pid, cnt in child_counts.items() if cnt >= 2)
    _PARENT_BY_CHILD.clear()
    for cid_s, pid in parents.items():
        _PARENT_BY_CHILD[int(cid_s)] = pid
    return {
        'parents': parents,
        'has_children': has_children,
        'special_ids': special_ids,
    }


def parent_id_of(banner_or_id):
    if isinstance(banner_or_id, dict):
        raw_p = banner_or_id.get('parent_id')
        if raw_p not in (None, '', 0, '0'):
            try:
                return int(raw_p)
            except (TypeError, ValueError):
                pass
        banner_or_id = banner_or_id.get('id')
    try:
        bid = int(banner_or_id or 0)
    except (TypeError, ValueError):
        return 0
    return _PARENT_BY_CHILD.get(bid, 0)


def normalize_ticket_rarity(rar):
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
    value = original(banner, code)
    costs = banner.get('cost')
    entries = costs if isinstance(costs, list) else [costs or {}]
    if (not banner.get('steps') and not banner.get('selection') and not banner.get('boxes')
            and value not in (5, 6, 7, 8)
            and all(isinstance(c, dict) and c.get('kind', 'free') in ('item', 'important', 'free', 'friend_point') for c in entries)):
        return 0
    return 1 if value == 50 else value


STAR = {1: '★1', 2: '★2', 3: '★3', 4: '★4', 5: '★5', 6: '★6', 7: 'NV', 8: 'NV'}


def _unit_mst_names():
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
    if banner.get('boxes'):
        def _rw_label(rw):
            if not isinstance(rw, dict):
                return str(rw)
            lbl = str(rw.get('label') or '').strip()
            if lbl:
                return lbl
            k = int(rw.get('kind') or 0)
            iid = int(rw.get('id') or 0)
            if k == 10:
                return _NAMES_KO.get(str(iid)) or f'유닛 {iid}'
            kind_lbl = {20: '아이템', 21: '장비', 22: '어빌리티', 23: '티켓/중요'}.get(k, f'종류{k}')
            return f'{kind_lbl} {iid}'

        boxes = banner.get('boxes') or []
        rpool = banner.get('reward_pool') or []
        coin_id = int(banner.get('coin_id') or (banner.get('cost') or {}).get('item_id') or MOOGLE_RAID_COIN_ID)
        coin_name_ko = str(banner.get('coin_name_ko') or '모그리 왕 레이드 코인')
        coin_cost = int((banner.get('cost') or {}).get('amount') or 400)
        if coin_id != MOOGLE_RAID_COIN_ID:
            coin_notice = f'사용 코인: {coin_name_ko} {coin_cost}개/1회 (보유 {coin_cost}개 미만 시 모그리 왕 레이드 코인 자동 사용)'
        else:
            coin_notice = f'사용 코인: 모그리 왕 레이드 코인 {coin_cost}개/1회'
        body = ('<h1>' + escape(str(banner.get('name') or ''))
                + '</h1><p class="notice">' + escape(coin_notice) + '<br>'
                + '5단계 박스 소환 (총 ' + str(len(boxes))
                + '단계) — 각 단계 확정 보상을 모두 뽑거나 다음 단계로 넘길 수 있으며, '
                '5단계 완료 후 무한 반복 풀로 전환됩니다.</p>'
                '<table><thead><tr><th style="white-space:nowrap">단계</th><th style="white-space:nowrap">총 수량</th><th>주요 확정 보상</th></tr></thead><tbody>')
        for bi, box in enumerate(boxes, 1):
            total_copies = sum(int(ent.get('copies') or 0) for ent in (box or []))
            feats = []
            for ent in (box or []):
                if ent.get('featured'):
                    rw = ent.get('reward') or {}
                    lbl = str(ent.get('label') or _rw_label(rw))
                    qty = int(ent.get('copies') or 1) * int(rw.get('count') or 1)
                    feats.append(f'{lbl} ×{qty}')
            feat_str = ', '.join(feats) if feats else '확정 보상 포함'
            body += '<tr><td style="white-space:nowrap">%d단계</td><td style="white-space:nowrap">%d개</td><td>%s</td></tr>' % (
                bi, total_copies, escape(feat_str))
        body += '</tbody></table>'
        if rpool:
            rp_total = sum(max(0.0, float(r.get('rate') or 0)) for r in rpool) or 1.0
            body += '<h2>5단계 완료 후 무한 반복 풀 (' + str(len(rpool)) + '종)</h2>'
            body += '<table><thead><tr><th>보상</th><th>확률</th></tr></thead><tbody>'
            sorted_pool = sorted(rpool, key=lambda x: -float(x.get('rate') or 0))
            pcts = [round(float(rw.get('rate') or 0) * 100.0 / rp_total, 4) for rw in sorted_pool]
            if pcts:
                diff = round(100.0 - sum(pcts), 4)
                pcts[-1] = max(0.0, round(pcts[-1] + diff, 4))
            for rw, pct in zip(sorted_pool, pcts):
                cnt = int(rw.get('count') or 1)
                lbl = _rw_label(rw) + (f' ×{cnt}' if cnt > 1 else '')
                body += '<tr><td>%s</td><td>%.4f%%</td></tr>' % (escape(lbl), pct)
            body += '</tbody></table>'
        return ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1"><title>제공 비율</title>'
                '<style>body{margin:0;padding:14px;background:#081d43;color:#fff;font:16px sans-serif}h1{font-size:21px}'
                'h1,h2{color:#ffe398}h2{font-size:18px;margin:18px 0 6px}.notice{padding:12px;background:#15385b;line-height:1.5}'
                'table{width:100%;border-collapse:collapse}th,td{padding:8px;border:1px solid #4b6990;text-align:left}'
                'td:last-child{white-space:nowrap;text-align:right}th{background:#194875}'
                '@media (min-width:600px){html{zoom:1.35}}@media (min-width:840px){html{zoom:1.6}}</style></head><body>'
                + body + '</body></html>')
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


import re
import threading

MOOGLE_RAID_COIN_ID = 106301500
_RAID_BOX_CACHE = None
_RAID_PLAYER_TLS = threading.local()
_STRICT_INT_RE = re.compile(r'[+-]?\d+')


def _parse_strict_raid_count(raw):
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        if _STRICT_INT_RE.fullmatch(raw) is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None
    return None


def _raid_box_base_did(banner):
    base = banner.get('raid_box_base_did')
    if base is not None:
        return int(base)
    idx = banner.get('raid_box_idx')
    if idx is not None:
        return 982000000 + int(idx) * 40
    return 982000000 + (int(banner.get('id') or 0) % 10000) * 40


def _raid_box_pair(banner, stage, mode=0):
    base = _raid_box_base_did(banner)
    s = max(0, int(stage))
    m_off = 20 if int(mode) else 0
    return (str(base + m_off + s * 2 + 1), str(base + m_off + s * 2 + 2))


def _raid_box_all_pairs_str(banner, mode=0):
    num_stages = len(banner.get('boxes') or ()) + 1
    base = _raid_box_base_did(banner)
    m_off = 20 if int(mode) else 0
    return '@'.join(f'{base + m_off + s * 2 + 1},{base + m_off + s * 2 + 2}' for s in range(num_stages))


def _resolve_raid_box_detail(banner, req_detail_id):
    try:
        did = int(str(req_detail_id or '').strip())
    except (TypeError, ValueError):
        return None
    base = _raid_box_base_did(banner)
    off = did - base
    if off < 1 or off > 40:
        return None
    mode = 1 if off > 20 else 0
    if mode:
        off -= 20
    stage = (off - 1) // 2
    num_stages = len(banner.get('boxes') or ()) + 1
    if stage < 0 or stage >= num_stages:
        return None
    is_multi = ((off - 1) % 2) == 1
    ind_coin = int(banner.get('coin_id') or (banner.get('cost') or {}).get('item_id') or MOOGLE_RAID_COIN_ID)
    pay_coin = MOOGLE_RAID_COIN_ID if mode == 1 else ind_coin
    return (stage, mode, is_multi, pay_coin)


def _player_item_qty(player, item_id):
    if player is None:
        return 0
    iid = int(item_id)
    if hasattr(player, 'item_count'):
        try:
            return int(player.item_count(20, iid) or 0)
        except Exception:  # noqa: BLE001
            pass
    data = getattr(player, 'data', None)
    raw = data.get('items') if isinstance(data, dict) else getattr(player, 'items', None)
    total = 0
    if isinstance(raw, dict):
        for k, v in raw.items():
            if str(k) == str(iid) or str(k) == f'20:{iid}':
                if isinstance(v, dict):
                    total += int(v.get('qty') or v.get('num') or v.get('count') or 0)
                else:
                    total += int(v or 0)
    elif isinstance(raw, list):
        for row in raw:
            if not isinstance(row, dict):
                continue
            r_id = row.get('item_id') or row.get('id')
            if str(r_id) == str(iid):
                total += int(row.get('qty') or row.get('num') or row.get('count') or 0)
    return total


def _select_raid_box_coin(banner, player):
    ind_coin = int(banner.get('coin_id') or (banner.get('cost') or {}).get('item_id') or MOOGLE_RAID_COIN_ID)
    if ind_coin == MOOGLE_RAID_COIN_ID:
        return (MOOGLE_RAID_COIN_ID, 0)
    if player is not None and _player_item_qty(player, ind_coin) < 400 and _player_item_qty(player, MOOGLE_RAID_COIN_ID) >= 400:
        return (MOOGLE_RAID_COIN_ID, 1)
    return (ind_coin, 0)


def _load_raid_box_banners():
    global _RAID_BOX_CACHE
    if _RAID_BOX_CACHE is not None:
        return _RAID_BOX_CACHE
    import json
    from pathlib import Path
    mf_path = Path(__file__).resolve().parent / 'raid_box_manifest.json'
    if not mf_path.exists():
        _RAID_BOX_CACHE = []
        return _RAID_BOX_CACHE
    try:
        doc = json.loads(mf_path.read_text(encoding='utf-8'))
    except Exception:  # noqa: BLE001
        _RAID_BOX_CACHE = []
        return _RAID_BOX_CACHE
    common_coin_id = int(doc.get('common_coin_id') or MOOGLE_RAID_COIN_ID)
    coin_cost = int(doc.get('coin_cost') or 400)
    default_boxes = doc.get('default_boxes') or []
    default_pool = doc.get('default_reward_pool') or []
    banners = []
    detail_standin = str(doc.get('detail_banner') or '')
    for f_idx, f in enumerate(doc.get('folders') or []):
        fid = str(f['banner_id'])
        fdid = str(f.get('detail_id') or (980500000 + f_idx))
        banners.append({
            'id': fid,
            'detail_id': fdid,
            'name': str(f.get('title') or ''),
            'type': 'normal',
            'tab': 'limited',
            'raid_box': True,
            'raid_box_folder': True,
            'raid_box_folder_idx': f_idx,
            'raid_box_tab': int(f.get('tab') or 0),
            'exe_type': 'primary',
            'draws': 1,
            'cost': {'kind': 'item', 'item_id': common_coin_id, 'amount': coin_cost, 'is_coin': True},
            'pool': [],
            'schedule': {
                'disp_order': 110000 - f_idx,
                'banner_type': 0,
                'window': {'from': '2020-01-01 00:00:00', 'to': '2099-12-31 23:59:59'},
            },
            'art': {
                'banner': f['standin_banner'],
                'detail_banner': str(f.get('detail_banner') or detail_standin),
                'anime_file': 'gacha_animation',
                'anime_name': 'gacha_moogle_normal/anime',
                'img_btn': 'gacha_btn_r_ticket',
            },
            'pool_authored': True,
            'provenance': 'raid_box_folder',
            'source': 'raid_box_manifest',
        })
    for idx, e in enumerate(doc.get('entries') or []):
        bid = str(e['banner_id'])
        base_did = 982000000 + idx * 40
        did = str(e.get('detail_id') or (base_did + 1))
        ind_coin_id = int(e.get('coin_id') or common_coin_id)
        coin_name_ko = str(e.get('coin_name_ko') or '모그리 왕 레이드 코인')
        child = {
            'id': bid,
            'detail_id': did,
            'name': str(e.get('name') or ''),
            'type': 'box',
            'tab': 'limited',
            'raid_box': True,
            'raid_box_idx': idx,
            'raid_box_base_did': base_did,
            'raid_box_tab': int(e.get('tab') or 0),
            'raid_event_id': str(e.get('event_id') or ''),
            'coin_id': ind_coin_id,
            'coin_name_ko': coin_name_ko,
            'exe_type': 'primary',
            'draws': 1,
            'single_only': True,
            'box_base_id': int(e['box_base_id']),
            'boxes': e.get('boxes') if e.get('boxes') is not None else default_boxes,
            'reward_pool': e.get('reward_pool') if e.get('reward_pool') is not None else default_pool,
            'cost': {'kind': 'item', 'item_id': ind_coin_id, 'amount': coin_cost, 'is_coin': True},
            'schedule': {
                'disp_order': 5000 + idx,
                'banner_type': 0,
                'window': {'from': '2020-01-01 00:00:00', 'to': '2099-12-31 23:59:59'},
            },
            'art': {
                'banner': e['standin_banner'],
                'detail_banner': e['detail_banner'],
                'anime_file': 'gacha_animation',
                'anime_name': 'gacha_moogle_normal/anime',
                'img_btn': 'gacha_btns_gold_1',
            },
            'pool_authored': True,
            'provenance': 'raid_box',
            'source': 'raid_box_manifest',
        }
        if e.get('parent_id'):
            child['parent_id'] = str(e['parent_id'])
        banners.append(child)
    _RAID_BOX_CACHE = banners
    return _RAID_BOX_CACHE


def _valid_unit(ps, uid):
    if uid is None:
        return False
    key = str(uid)
    if not key:
        return False
    return ps.unit_mst(key) is not None


_INVALID_SPEC = object()


def _pool_spec_has_units(pool):
    if isinstance(pool, list):
        return bool(pool)
    if isinstance(pool, dict):
        tiers = pool.get('tiers')
        if not isinstance(tiers, list):
            return bool(pool)
        for tier in tiers:
            if not isinstance(tier, dict):
                continue
            if tier.get('units') or tier.get('featured'):
                return True
            if tier.get('rarity') is not None:
                return True
        return False
    return bool(pool)


def _sanitize_pool_spec(ps, pool):
    if isinstance(pool, list):
        out = []
        for entry in pool:
            if isinstance(entry, dict) and 'unit_id' in entry:
                if not _valid_unit(ps, entry.get('unit_id')):
                    continue
            out.append(entry)
        return out
    if isinstance(pool, dict):
        out = dict(pool)
        tiers = pool.get('tiers')
        if isinstance(tiers, list):
            clean_tiers = []
            for tier in tiers:
                if not isinstance(tier, dict):
                    clean_tiers.append(tier)
                    continue
                new_tier = dict(tier)
                explicit_units = bool(tier.get('units'))
                for key in ('units', 'featured'):
                    value = tier.get(key)
                    if isinstance(value, (list, tuple)):
                        new_tier[key] = [u for u in value if _valid_unit(ps, u)]
                if isinstance(new_tier.get('featured'), (list, tuple)) and not new_tier.get('featured'):
                    new_tier.pop('featured', None)
                if explicit_units:
                    # Explicit unit tier: never let an emptied `units` fall back to
                    # expand_pool's rarity `roots` pool. Use surviving featured units.
                    if not new_tier.get('units'):
                        if new_tier.get('featured'):
                            new_tier['units'] = list(new_tier['featured'])
                        else:
                            continue
                else:
                    # Rarity-based tier: expand_pool fills it from the master roots,
                    # so it survives even when no valid featured unit remains.
                    if new_tier.get('rarity') is None and not new_tier.get('featured'):
                        continue
                clean_tiers.append(new_tier)
            out['tiers'] = clean_tiers
        return out
    return pool


def _is_unit_kind(raw):
    if isinstance(raw, bool):
        return False
    try:
        return int(raw) == 10
    except (TypeError, ValueError):
        return False


def _sanitize_rewards_list(ps, rewards, allow_unit_id_fallback=False):
    if not isinstance(rewards, (list, tuple)):
        return rewards
    out = []
    for reward in rewards:
        if isinstance(reward, dict):
            if _is_unit_kind(reward.get('kind')):
                if allow_unit_id_fallback:
                    uid = reward.get('id')
                    if uid in (None, ''):
                        uid = reward.get('unit_id')
                    if not _valid_unit(ps, uid):
                        continue
                else:
                    raw_id = reward.get('id')
                    if isinstance(raw_id, bool):
                        continue
                    try:
                        unit_id = str(int(raw_id))
                    except (TypeError, ValueError):
                        continue
                    if not _valid_unit(ps, unit_id):
                        continue
            elif allow_unit_id_fallback and 'unit_id' in reward and reward.get('unit_id') not in (None, ''):
                if not _valid_unit(ps, reward.get('unit_id')):
                    continue
        out.append(reward)
    return out


def _sanitize_guarantee(ps, guarantee):
    if not isinstance(guarantee, dict):
        return guarantee
    out = dict(guarantee)
    if 'any_of' in out:
        any_of = out.get('any_of')
        if isinstance(any_of, (list, tuple)):
            had_any = bool(any_of)
            kept = [u for u in any_of if _valid_unit(ps, u)]
            if kept:
                out['any_of'] = kept
            else:
                out.pop('any_of', None)
                if had_any:
                    return _INVALID_SPEC
        elif any_of is not None and any_of != '':
            if not _valid_unit(ps, any_of):
                out.pop('any_of', None)
                return _INVALID_SPEC
        else:
            out.pop('any_of', None)
    if 'unit_id' in out:
        uid = out.get('unit_id')
        if uid not in (None, '') and not _valid_unit(ps, uid):
            return _INVALID_SPEC
        if uid in (None, ''):
            out.pop('unit_id', None)
    if out.get('pool') is not None:
        raw_pool = out['pool']
        clean_pool = _sanitize_pool_spec(ps, raw_pool)
        if _pool_spec_has_units(raw_pool) and not _pool_spec_has_units(clean_pool):
            return _INVALID_SPEC
        out['pool'] = clean_pool
    has_cond = (out.get('any_of') not in (None, [], ()) or
                out.get('unit_id') is not None or
                out.get('rarity') is not None or
                out.get('pool') is not None)
    return out if has_cond else None


def _is_invalid_step_marker(spec):
    return (isinstance(spec, dict)
            and 'pool' in spec and 'reward_pool' in spec
            and spec.get('pool') == [] and spec.get('reward_pool') == []
            and len(spec) == 2)


def _sanitize_spec_fields(ps, spec):
    if _is_invalid_step_marker(spec):
        return None
    out = dict(spec)
    invalid_reward_pool = False
    if 'pool' in out:
        raw_pool = out.get('pool')
        clean_pool = _sanitize_pool_spec(ps, raw_pool)
        if (not out.get('reward_pool') and _pool_spec_has_units(raw_pool)
                and not _pool_spec_has_units(clean_pool)):
            return None
        out['pool'] = clean_pool
    if 'reward_pool' in out and out.get('reward_pool') is not None:
        raw_rp = out.get('reward_pool')
        if isinstance(raw_rp, (list, tuple)):
            clean_rp = _sanitize_rewards_list(ps, raw_rp, allow_unit_id_fallback=True)
            if raw_rp and not clean_rp:
                invalid_reward_pool = True
            out['reward_pool'] = clean_rp
        else:
            out['reward_pool'] = raw_rp
    if 'guarantee' in out:
        clean_g = _sanitize_guarantee(ps, out.get('guarantee'))
        if clean_g is _INVALID_SPEC:
            return None
        if clean_g is None:
            out.pop('guarantee', None)
        else:
            out['guarantee'] = clean_g
    if 'guarantee_slots' in out and isinstance(out.get('guarantee_slots'), list):
        slots = []
        for slot in out['guarantee_slots']:
            if isinstance(slot, dict):
                clean_slot = _sanitize_guarantee(ps, slot)
                if clean_slot is _INVALID_SPEC:
                    return None
                if clean_slot is not None:
                    slots.append(clean_slot)
            else:
                slots.append(slot)
        out['guarantee_slots'] = slots
    if 'bonus_rewards' in out:
        out['bonus_rewards'] = _sanitize_rewards_list(ps, out.get('bonus_rewards'))
    if 'bonus_choice' in out and isinstance(out.get('bonus_choice'), list):
        choices = []
        for choice in out['bonus_choice']:
            if isinstance(choice, dict):
                clean_choice = dict(choice)
                if 'rewards' in clean_choice:
                    raw_rewards = clean_choice.get('rewards')
                    clean_choice['rewards'] = _sanitize_rewards_list(ps, raw_rewards)
                    if (isinstance(raw_rewards, (list, tuple)) and raw_rewards
                            and not clean_choice['rewards']):
                        continue
                choices.append(clean_choice)
            else:
                choices.append(choice)
        out['bonus_choice'] = choices
    if 'milestone_bonus' in out and isinstance(out.get('milestone_bonus'), dict):
        milestone = dict(out['milestone_bonus'])
        if 'rewards' in milestone:
            milestone['rewards'] = _sanitize_rewards_list(ps, milestone.get('rewards'))
        out['milestone_bonus'] = milestone
    if 'secondary_offer' in out and isinstance(out.get('secondary_offer'), dict):
        secondary = _sanitize_spec_fields(ps, out['secondary_offer'])
        if secondary is None:
            out.pop('secondary_offer', None)
        else:
            out['secondary_offer'] = secondary
    if 'steps' in out and isinstance(out.get('steps'), list):
        steps = []
        for step in out['steps']:
            if isinstance(step, dict):
                clean_step = _sanitize_spec_fields(ps, step)
                if clean_step is None:
                    # Keep the step slot (indices matter for gacha_step); the
                    # marker is explicitly empty so it can never fall back to
                    # banner.pool, and the reachable-step guard refuses it.
                    clean_step = {'pool': [], 'reward_pool': []}
                steps.append(clean_step)
            else:
                steps.append(step)
        out['steps'] = steps
    if invalid_reward_pool:
        return None
    return out


def _sanitize_banner_for_roll(ps, banner, offer=None):
    if not isinstance(banner, dict):
        return None
    clean_banner = _sanitize_spec_fields(ps, banner)
    if clean_banner is None:
        return None
    if isinstance(offer, dict):
        clean_offer = _sanitize_spec_fields(ps, offer)
        if clean_offer is None:
            return None
    else:
        clean_offer = offer
    return clean_banner, clean_offer


def _install_expand_pool_filter(ps):
    orig_expand_pool = ps.expand_pool
    if getattr(orig_expand_pool, '_jp_unit_filter', False):
        return orig_expand_pool

    def jp_expand_pool(banner):
        if isinstance(banner, dict):
            if 'pool' in banner:
                clean_banner = dict(banner)
                clean_banner['pool'] = _sanitize_pool_spec(ps, banner.get('pool'))
                rows = orig_expand_pool(clean_banner)
            elif 'tiers' in banner:
                rows = orig_expand_pool(_sanitize_pool_spec(ps, banner))
            else:
                rows = orig_expand_pool(banner)
        else:
            rows = orig_expand_pool(banner)
        out = []
        for entry in rows or []:
            if isinstance(entry, dict) and 'unit_id' in entry:
                if not _valid_unit(ps, entry.get('unit_id')):
                    continue
            out.append(entry)
        return out

    jp_expand_pool._jp_unit_filter = True
    ps.expand_pool = jp_expand_pool
    return jp_expand_pool


def install(gacha):
    original_units = gacha.gacha_field_units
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

    def _all_banners_with_raids():
        base = [normalize_banner_for_jp(b, gacha) for b in original_banners()]
        have_ids = {str(b.get('id')) for b in base if isinstance(b, dict)}
        for rb in _load_raid_box_banners():
            if str(rb['id']) not in have_ids:
                base.append(normalize_banner_for_jp(dict(rb), gacha))
                have_ids.add(str(rb['id']))
        return base

    gacha.all_banners = _all_banners_with_raids
    original_cost = gacha._gacha_cost_string

    def jp_cost(cost, draws=1, item_id=0):
        wire = original_cost(cost, draws, item_id)
        if not wire and isinstance(cost, dict) and cost.get('kind', 'free') == 'free':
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
        _install_expand_pool_filter(ps)
        if hasattr(ps, 'PlayerState'):
            rare_ticket_ids = (50, 70, 210, 220, 230, 240, 250)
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

            def _reachable_step_invalid(player, spec, repeats=1, offer=None):
                # Upstream roll_gacha resolves the step once via gacha_step and
                # advances exactly one step per call regardless of `repeats`
                # (player_state.py roll_gacha: `step_index = self.gacha_step(banner)`
                # and `nxt = step_index + 1`), so only the current step is reachable.
                # Upstream only consults `banner` steps, never `offer` metadata.
                if not isinstance(spec, dict):
                    return False
                steps = spec.get('steps') or []
                if not isinstance(steps, list) or not steps:
                    return False
                try:
                    idx = player.gacha_step(spec)
                except Exception:  # noqa: BLE001
                    idx = 0
                if isinstance(idx, bool) or not isinstance(idx, int) or idx < 0 or idx >= len(steps):
                    return True
                step = steps[idx]
                if not isinstance(step, dict):
                    return False
                if _sanitize_spec_fields(ps, step) is None:
                    return True
                return False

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
                        pid = parent_id_of(banner)
                        allowed = EXTRA_TICKETS[itid][3]
                        if bid not in allowed and (pid <= 0 or pid not in allowed):
                            return None
                if ticket_id not in (None, '', 0, '0') and not offer:
                    try:
                        rep = max(1, int(repeats or 1))
                    except (TypeError, ValueError):
                        rep = 1
                    t_banner = dict(banner, cost=None, steps=None, draws=1)
                    t_sanitized = _sanitize_banner_for_roll(ps, t_banner)
                    if t_sanitized is None:
                        return None
                    t_banner = t_sanitized[0]
                    bonus_banner = None
                    if rep == 10 and not t_banner.get('reward_pool'):
                        info = ps.ticket_by_id(ticket_id)
                        min_rar = max(4, int((info[2] if info else 3) or 3))
                        pool = ps.expand_pool(t_banner)
                        if not pool:
                            print(f'JP gacha: 10-pull bonus roll refused pre-charge (empty pool) for banner {banner.get("id")!r}', flush=True)
                            return None
                        max_pool_rar = max((int(e.get('rarity') or 0) for e in pool), default=0)
                        bonus_rar = min(min_rar, max_pool_rar) if max_pool_rar > 0 else min_rar
                        has_bonus_cand = any(int(e.get('rarity') or 0) >= bonus_rar for e in pool)
                        if not has_bonus_cand:
                            print(f'JP gacha: 10-pull bonus roll refused pre-charge (no eligible unit) for banner {banner.get("id")!r}', flush=True)
                            return None
                        bonus_banner = dict(
                            t_banner,
                            cost={'kind': 'free', 'amount': 0, 'draws': 1},
                            guarantee={'rarity': bonus_rar, 'count': 1},
                        )
                    res = orig_roll_gacha(self, t_banner, rep, ticket_id, offer=None)
                    if not res:
                        return res
                    if rep == 10 and bonus_banner is not None:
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
                    return _nvplus_pattern(res, ps, t_banner)
                if _reachable_step_invalid(self, banner, repeats, offer):
                    return None
                sanitized = _sanitize_banner_for_roll(ps, banner, offer)
                if sanitized is None:
                    return None
                banner, offer = sanitized
                return _nvplus_pattern(orig_roll_gacha(self, banner, repeats, ticket_id, offer=offer), ps, banner)

            ps.PlayerState.important_item_rows = jp_imp_rows
            ps.PlayerState.currency_groups = jp_cur_groups
            ps.PlayerState.roll_gacha = jp_roll_gacha
            try:
                import gacha_box as _gacha_box
                _orig_box_roll = _gacha_box.roll

                def jp_box_roll(player, banner, requested_detail, repeats=1):
                    mapped_detail = requested_detail
                    tapped = str(requested_detail or '')
                    roll_banner = banner
                    matched = False
                    if banner.get('raid_box') and player is not None:
                        saved = _gacha_box.state(player, banner)
                        cur_stage = min(max(0, int(saved.get('index') or 0)), len(banner.get('boxes') or ()))
                        resolved = _resolve_raid_box_detail(banner, tapped)
                        if resolved is None or resolved[0] != cur_stage:
                            return None
                        is_multi = bool(resolved[2])
                        req_count = _parse_strict_raid_count(repeats)
                        if req_count is None:
                            return None
                        if is_multi:
                            if req_count < 1 or req_count > 50:
                                return None
                        else:
                            if req_count != 1:
                                return None
                        pay_coin = resolved[3]
                        roll_banner = dict(banner)
                        roll_banner['cost'] = {**(banner.get('cost') or {}), 'item_id': pay_coin}
                        mapped_detail = _gacha_box.detail_id(player, roll_banner)
                        matched = True
                    res = _orig_box_roll(player, roll_banner, mapped_detail, req_count if matched else repeats)
                    if res and matched:
                        res['detail_id'] = tapped
                    return _nvplus_pattern(res, ps, banner)
                _gacha_box.roll = jp_box_roll
                _orig_next_box = _gacha_box.next_box

                def jp_next_box(spec, req):
                    patched_req = req
                    player = None
                    try:
                        import copy as _copy
                        from exvius_actions import _node as _ea_node
                        from ffbe_state import State as _State
                        node = _ea_node(req, '5yLD4dYI') or {}
                        bid = str(node.get('X1IuZnj2') or '')
                        nqz = str(node.get('nqzG3b2v') or '0')
                        player = _State.player
                        banner = next((b for b in gacha.all_banners() if str(b['id']) == bid and b.get('boxes')), None)
                        if banner is not None and player is not None and player.mode != 'frozen':
                            valid = {'', '0'}
                            if banner.get('raid_box'):
                                saved = _gacha_box.state(player, banner)
                                cur_stage = min(max(0, int(saved.get('index') or 0)), len(banner.get('boxes') or ()))
                                valid.update(_raid_box_pair(banner, cur_stage, 0))
                                valid.update(_raid_box_pair(banner, cur_stage, 1))
                            if nqz in valid and isinstance(req, dict):
                                patched_req = _copy.deepcopy(req)
                                rows = patched_req.get('5yLD4dYI')
                                if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                                    rows[0]['nqzG3b2v'] = _gacha_box.detail_id(player, banner)
                    except Exception as _exc:  # noqa: BLE001
                        import sys
                        sys.stderr.write(f'[jp_gacha] next_box req patch warning: {_exc}\n')
                    out = _orig_next_box(spec, patched_req)
                    try:
                        import gacha_archive as _ga
                        from ffbe_state import State as _State
                        banners = gacha.all_banners()
                        vis = _ga.visible_banners(_State.player, banners)
                        if isinstance(out, dict):
                            prev_p = getattr(_RAID_PLAYER_TLS, 'player', None)
                            _RAID_PLAYER_TLS.player = _State.player
                            try:
                                out.update(gacha.gacha_groups(vis))
                            finally:
                                _RAID_PLAYER_TLS.player = prev_p
                    except Exception as _exc:  # noqa: BLE001
                        import sys
                        sys.stderr.write(f'[jp_gacha] next_box warning: {_exc}\n')
                    return out

                _gacha_box.next_box = jp_next_box
                _gacha_box.HANDLERS['xa9uR3pI'] = jp_next_box
                try:
                    import exvius_actions as _ea
                    _ea._all_handlers()
                    _ea.HANDLERS['xa9uR3pI'] = jp_next_box
                except Exception as _exc:  # noqa: BLE001
                    import sys
                    sys.stderr.write(f'[jp_gacha] exvius_actions xa9uR3pI bind warning: {_exc}\n')
            except Exception:  # noqa: BLE001
                pass
    except Exception:
        pass
    try:
        import player_state as ps
        ps._only_named = lambda rows: rows
        import gacha_archive as ga
        original_collab = ga._collaboration
        ga._collaboration = lambda banner: '' if banner.get('season') else original_collab(banner)

        def jp_catalogue(banners):
            ids = [str(b['id']) for b in banners]
            return [{'id': 'all', 'label': 'All', 'ids': ids, 'count': len(ids), 'tab': 0}]
        ga.catalogue = jp_catalogue
        def _jp_visible_banners(player, banners):
            normal_total = sum(1 for b in banners if not (isinstance(b, dict) and b.get('raid_box')))
            child_order = {}
            if player is not None:
                children = []
                for pos, b in enumerate(banners):
                    if isinstance(b, dict) and b.get('raid_box') and not b.get('raid_box_folder'):
                        cid = int(b.get('coin_id') or MOOGLE_RAID_COIN_ID)
                        qty = _player_item_qty(player, cid) if cid != MOOGLE_RAID_COIN_ID else 0
                        if qty >= 400:
                            tier = 0
                        elif qty > 0:
                            tier = 1
                        else:
                            tier = 2
                        children.append((tier, -qty if tier < 2 else 0, pos, str(b.get('id'))))
                children.sort()
                for rank, (_t, _q, _p, bid_s) in enumerate(children):
                    child_order[bid_s] = 100000 - rank
            n_idx = 0
            f_idx = 0
            r_idx = 0
            out = []
            for b in banners:
                if isinstance(b, dict) and b.get('raid_box_folder'):
                    d_order = 110000 - f_idx
                    f_idx += 1
                elif isinstance(b, dict) and b.get('raid_box'):
                    d_order = child_order.get(str(b.get('id')), 100000 - r_idx)
                    r_idx += 1
                else:
                    d_order = normal_total - n_idx
                    n_idx += 1
                out.append(dict(b, schedule=dict(b.get('schedule') or {}, disp_order=d_order)))
            return out

        ga.visible_banners = _jp_visible_banners
        orig_menu = ga.menu

        def jp_menu(player, banners, selection=''):
            out = orig_menu(player, banners, selection)
            if isinstance(out, dict):
                out.update(extract_hierarchy(banners))
                rb_list = []
                names = dict(out.get('names') or {})
                for b in banners or ():
                    if isinstance(b, dict) and b.get('raid_box'):
                        bid_i = int(b['id'])
                        rb_list.append({'id': bid_i, 'tab': int(b.get('raid_box_tab') or 0)})
                        names[str(bid_i)] = str(b.get('name') or '')
                if rb_list:
                    out['raid_boxes'] = rb_list
                    out['names'] = names
            return out
        ga.menu = jp_menu
        try:
            extract_hierarchy(gacha.all_banners())
        except Exception:  # noqa: BLE001
            pass
    except Exception as exc:  # noqa: BLE001
        print(f'JP: season banner patches NOT installed ({exc!r})', flush=True)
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
            raid_banners = {str(b['id']): b for b in banners if isinstance(b, dict) and b.get('raid_box') and b.get('boxes')}
            if raid_banners:
                from ffbe_state import State as _State
                import gacha_box as _gb
                player = getattr(_RAID_PLAYER_TLS, 'player', None)
                if player is None:
                    player = _State.player
                det_tag = getattr(gacha, 'GACHA_DETAIL_TAG', 'IC0ueV5s')
                sch_tag = getattr(gacha, 'GACHA_SCHEDULE_TAG', '4D5k8dpI')
                orig_details = out.get(det_tag) or []
                new_details = []
                emitted = set()
                box_pair_by_bid = {}
                mode_by_bid = {}
                for row in orig_details:
                    rbid = str(row.get('X1IuZnj2') or '')
                    if rbid not in raid_banners:
                        new_details.append(row)
                        continue
                    if rbid in emitted:
                        continue
                    emitted.add(rbid)
                    rb = raid_banners[rbid]
                    active_coin, mode = _select_raid_box_coin(rb, player)
                    mode_by_bid[rbid] = mode
                    num_boxes = len(rb['boxes'])
                    num_stages = num_boxes + 1
                    box_base_id = int(rb['box_base_id'])
                    cost = rb.get('cost') or {}
                    coin_cost = int(cost.get('amount') or 400)
                    art = rb.get('art') or {}
                    detail_banner = str(art.get('detail_banner') or '')
                    name = str(rb.get('name') or '')
                    singles = []
                    multis = []
                    for s in range(num_stages):
                        did_s, did_m = _raid_box_pair(rb, s, mode)
                        b_id_str = str(box_base_id + s) if s < num_boxes else '0'
                        if s < num_boxes:
                            box_pair_by_bid[b_id_str] = f'{did_s},{did_m}'
                        base_row = dict(row)
                        base_row['X1IuZnj2'] = rbid
                        base_row['iKJp3am4'] = b_id_str
                        base_row['h6Tg0oGd'] = b_id_str
                        base_row['3kQKydT5'] = '0'
                        base_row['G4L0YIB2'] = name
                        base_row['4yT7FUqj'] = f'0:{detail_banner}'
                        base_row['XFLm4Mx6'] = 'gacha_btn_r_ticket'
                        s_row = dict(base_row)
                        s_row['nqzG3b2v'] = did_s
                        s_row['ijEey5f7'] = '1'
                        s_row['0GgK6ytT'] = f'20:{active_coin}:{coin_cost}:1'
                        singles.append(s_row)
                        m_row = dict(base_row)
                        m_row['nqzG3b2v'] = did_m
                        m_row['ijEey5f7'] = '2'
                        m_row['0GgK6ytT'] = f'20:{active_coin}:{coin_cost}:50'
                        multis.append(m_row)
                    new_details.extend(singles)
                    new_details.extend(multis)
                out[det_tag] = new_details
                for row in out.get(sch_tag) or []:
                    rbid = str(row.get('X1IuZnj2') or '')
                    if rbid in raid_banners:
                        rb = raid_banners[rbid]
                        mode = mode_by_bid.get(rbid, 0)
                        saved = _gb.state(player, rb)
                        cur_stage = min(max(0, int(saved.get('index') or 0)), len(rb['boxes']))
                        did_s, did_m = _raid_box_pair(rb, cur_stage, mode)
                        row['5vFjunq1'] = f'{did_s},{did_m}'
                        row['iD5g8f7Q'] = _raid_box_all_pairs_str(rb, mode)
                for row in out.get('05GvszcZ') or []:
                    pair = box_pair_by_bid.get(str(row.get('h6Tg0oGd') or ''))
                    if pair:
                        row['5vFjunq1'] = pair
            return out
        gacha.gacha_groups = jp_groups
    except Exception as exc:  # noqa: BLE001
        print(f'JP: step-up moogle message NOT installed ({exc!r})', flush=True)
    original_serve_gacha = getattr(gacha, 'serve_gacha', None)
    if original_serve_gacha is not None:
        def _jp_raid_decline(spec, req):
            import copy as _copy
            from ffbe_state import State as _State
            out = _copy.deepcopy(spec)
            gacha_tag = getattr(gacha, 'GACHA_TAG', None)
            if gacha_tag:
                out[gacha_tag] = [{
                    'X1IuZnj2': str(req.get('X1IuZnj2') or '0'),
                    'nqzG3b2v': str(req.get('nqzG3b2v') or '0'),
                    'zJ1A6HXm': '0',
                    '2RtVPS3b': '0',
                    'UJz5QED2': '',
                    'zoU5J3Kq': '1',
                    'oY0vAuE9': '0',
                }]
            if _State.player:
                out.update(_State.player.currency_groups())
            return out

        def jp_serve_gacha(spec, plaintext=None, reply_id=None):
            gacha_tag = getattr(gacha, 'GACHA_TAG', None)
            if ((reply_id is None or str(reply_id) == '9fVIioy1')
                    and isinstance(spec, dict) and gacha_tag and gacha_tag in spec):
                try:
                    req = gacha._request_gacha(plaintext)
                except Exception:  # noqa: BLE001
                    req = None
                if isinstance(req, dict):
                    bid = str(req.get('X1IuZnj2') or '')
                    banner = next((b for b in gacha.all_banners() if str(b.get('id')) == bid), None)
                    if banner is not None and banner.get('raid_box_folder'):
                        return _jp_raid_decline(spec, req)
                    if banner is not None and banner.get('raid_box'):
                        tapped = str(req.get('nqzG3b2v') or '')
                        resolved = _resolve_raid_box_detail(banner, tapped)
                        if resolved is None:
                            return _jp_raid_decline(spec, req)
                        is_multi = bool(resolved[2])
                        if '2RtVPS3b' not in req:
                            if is_multi:
                                return _jp_raid_decline(spec, req)
                            req_count = 1
                        else:
                            req_count = _parse_strict_raid_count(req.get('2RtVPS3b'))
                        if req_count is None or req_count <= 0:
                            return _jp_raid_decline(spec, req)
                        if is_multi:
                            if req_count < 1 or req_count > 50:
                                return _jp_raid_decline(spec, req)
                        elif req_count != 1:
                            return _jp_raid_decline(spec, req)
            return original_serve_gacha(spec, plaintext=plaintext, reply_id=reply_id)

        gacha.serve_gacha = jp_serve_gacha
        import sys as _sys
        for _mod_name in ('ffbe_pipeline',):
            _mod = _sys.modules.get(_mod_name)
            if _mod is None:
                try:
                    import importlib as _importlib
                    _mod = _importlib.import_module(_mod_name)
                except Exception as _exc:  # noqa: BLE001
                    _sys.stderr.write(f'[jp_gacha] bind {_mod_name}.serve_gacha warning: {_exc}\n')
                    continue
            if hasattr(_mod, 'serve_gacha'):
                _mod.serve_gacha = jp_serve_gacha
            else:
                _sys.stderr.write(f'[jp_gacha] {_mod_name} missing serve_gacha attribute\n')
    try:
        _install_rates_page()
    except Exception as exc:  # noqa: BLE001
        print(f'JP: rates page NOT installed ({exc!r})', flush=True)
    print('JP: normal lapis/ticket costs restored; gacha_layout/button art aligned; ticket rarities normalized', flush=True)
