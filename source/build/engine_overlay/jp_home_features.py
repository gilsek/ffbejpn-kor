"""Home top-bar features for the JP offline build:
- Monthly Pass (Option A: always-active free 30-day auto-renewing pass, `q1KC3DQT`, banner `999100`)
- Dark Visions (Parade) home icon (`gXrD1h58` `RdV4nK8w='0'`, area `2512`, banner `66427`)
- Dark Visions Abyss (RoyalParade) home icon (`gXrD1h58` `RdV4nK8w='2'` + `sMPhc96i`, area `2008`, banner `68009`)
"""
import os
import sys
import time
import urllib.parse

BANNER_SCHEDULE_TAG = 'jBL5XNf6'
MONTHLY_PASS_TAG = 'q1KC3DQT'
PARADE_EVENT_TAG = 'gXrD1h58'
ROYAL_PARADE_ENTRY_TAG = 'sMPhc96i'

MONTHLY_PASS_BANNER_ID = '999100'
MONTHLY_PASS_NOTICE_ID = '9991'
MONTHLY_PASS_URL = 'https://v24.notice.exvius.com/lapis/content/monthly_pass.html'
DV_HOME_BANNER_ID = '66427'
DV_ABYSS_HOME_BANNER_ID = '68009'
HOME_CAROUSEL_BANNER_IDS = ('50665', '50663', '50670', '50675', '50658')
HOME_BANNER_IDS = (
    MONTHLY_PASS_BANNER_ID,
    DV_HOME_BANNER_ID,
    DV_ABYSS_HOME_BANNER_ID,
) + HOME_CAROUSEL_BANNER_IDS

CAROUSEL_BANNER_ART_FALLBACK = {
    'bnr_20210324_rotation_darkvisions.png': 'bnr_20200511_rotation_sp_FFBE.png',
    'bnr_ver780_rotation_darkvisionsabyss.png': 'bnr_20200430_rotation_series_boss.png',
    'bnr_20250901_rotation_keisyou.png': 'bnr_20200511_rotation_bossrush.png',
    'bnr_20250901_rotation_rensen.png': 'bnr_20200430_rotation_shin_kourin.png',
    'bnr_20250616_rotation_FFBE_01.png': 'bnr_20200430_rotation_sp_FF7.png',
}

DV_HOME_AREA = '2512'
DV_ABYSS_HOME_AREA = '2008'
DV_ABYSS_AREAS = frozenset(str(a) for a in range(2000, 2009))

OPEN_FROM = '2020-01-01 00:00:00'
OPEN_UNTIL = '2037-12-31 23:59:59'
PASS_DURATION_SECONDS = 30 * 86400

HOME_CARRIERS = frozenset({
    '75fYdNxq', 'X07iYtp5', '2eK5Vkr8', '4rjw5pnv',
    'lEHBdOEf', '6H1R9WID', '4kA1Ne05', 'Daud71Hn',
})


def _fmt_dt(ts):
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(int(ts)))


def _safe_int(val, default=0):
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def ensure_monthly_pass(player, now=None):
    """Ensure the player's free 30-day Monthly Pass state is initialized and active."""
    now_ts = int(time.time() if now is None else now)
    mp = player.data.get('jp_monthly_pass')
    end_ts = _safe_int(mp.get('end_ts'), 0) if isinstance(mp, dict) else 0
    if not isinstance(mp, dict) or end_ts <= 0 or now_ts >= end_ts:
        prev_cont = _safe_int(mp.get('continues'), 0) if isinstance(mp, dict) else 0
        mp = {
            'start_ts': now_ts,
            'end_ts': now_ts + PASS_DURATION_SECONDS,
            'continues': max(1, prev_cont + 1),
        }
        player.data['jp_monthly_pass'] = mp
        player.dirty = True
    return mp


def monthly_pass_rows(player, now=None):
    """Build `UserMonthlyPassInfoResponse` (`q1KC3DQT`) rows for MP (id=1) and MP Lite (id=2)."""
    mp = ensure_monthly_pass(player, now=now)
    ident = player.data.get('identity')
    uid = str(ident.get('user_id') or '0') if isinstance(ident, dict) else '0'
    start_s = _fmt_dt(_safe_int(mp.get('start_ts'), 0))
    end_s = _fmt_dt(_safe_int(mp.get('end_ts'), 0))
    continues = str(max(1, _safe_int(mp.get('continues'), 1)))
    return [
        {
            'bDkyU30R': '1',
            '9Tbns0eI': uid,
            '1FoP5GEg': '1',
            'Tx6MGkJ1': start_s,
            '2CL6pZmE': end_s,
            'ghumw46K': continues,
        },
        {
            'bDkyU30R': '2',
            '9Tbns0eI': uid,
            '1FoP5GEg': '2',
            'Tx6MGkJ1': start_s,
            '2CL6pZmE': end_s,
            'ghumw46K': continues,
        },
    ]


def home_parade_rows():
    """Build `ParadeEventInfoResponse` (`gXrD1h58`) rows for Dark Visions (0) and DV Abyss (2)."""
    return [
        {
            'uv60hgDW': DV_HOME_AREA,
            'L84eYzxv': '650001',
            'D1GdY4Vh': '1',
            'VjJQ51uG': OPEN_FROM,
            'm8ivD4NX': OPEN_UNTIL,
            'BGFw7qi4': OPEN_UNTIL,
            '2oL4dNFy': OPEN_UNTIL,
            'uwHx3jk0': OPEN_UNTIL,
            'XY5ZfS0w': OPEN_UNTIL,
            '0dh7yRIN': OPEN_UNTIL,
            'RdV4nK8w': '0',
            'td06MKEX': '65000',
        },
        {
            'uv60hgDW': DV_ABYSS_HOME_AREA,
            'L84eYzxv': '650002',
            'D1GdY4Vh': '1',
            'VjJQ51uG': OPEN_FROM,
            'm8ivD4NX': OPEN_UNTIL,
            'BGFw7qi4': OPEN_UNTIL,
            '2oL4dNFy': OPEN_UNTIL,
            'uwHx3jk0': OPEN_UNTIL,
            'XY5ZfS0w': OPEN_UNTIL,
            '0dh7yRIN': OPEN_UNTIL,
            'RdV4nK8w': '2',
            'td06MKEX': '65000',
        },
    ]


def home_royal_parade_rows():
    """Build `RoyalParadeEntryInfoResponse` (`sMPhc96i`) row for Dark Visions Abyss."""
    return [{'uv60hgDW': DV_ABYSS_HOME_AREA, 'G06ikrcL': '1'}]


def _normalize_parade_rows(rows, prepend_home=False):
    out = []
    seen = set()
    if prepend_home:
        for row in home_parade_rows():
            out.append(row)
            seen.add(str(row['uv60hgDW']))
    for row in rows or ():
        if not isinstance(row, dict):
            continue
        area = str(row.get('uv60hgDW') or '')
        if prepend_home and area in seen:
            continue
        item = dict(row)
        item['VjJQ51uG'] = OPEN_FROM
        item['m8ivD4NX'] = OPEN_UNTIL
        item['BGFw7qi4'] = OPEN_UNTIL
        item['2oL4dNFy'] = OPEN_UNTIL
        item['uwHx3jk0'] = OPEN_UNTIL
        item['XY5ZfS0w'] = OPEN_UNTIL
        item['0dh7yRIN'] = OPEN_UNTIL
        item['RdV4nK8w'] = '2' if area in DV_ABYSS_AREAS else '0'
        out.append(item)
        if area:
            seen.add(area)
    return out


def _merge_banner_schedules(out):
    raw_sched = out.get(BANNER_SCHEDULE_TAG)
    if not isinstance(raw_sched, (list, tuple)):
        raw_sched = []
    schedules = [dict(r) for r in raw_sched if isinstance(r, dict)]
    by_id = {str(r.get('fSxqkF10')): r for r in schedules}
    changed = False
    for bid in HOME_BANNER_IDS:
        if bid in by_id:
            if by_id[bid].get('VjJQ51uG') != OPEN_FROM or by_id[bid].get('m8ivD4NX') != OPEN_UNTIL:
                by_id[bid]['VjJQ51uG'] = OPEN_FROM
                by_id[bid]['m8ivD4NX'] = OPEN_UNTIL
                changed = True
        else:
            schedules.append({'fSxqkF10': bid, 'VjJQ51uG': OPEN_FROM, 'm8ivD4NX': OPEN_UNTIL})
            changed = True
    if changed or BANNER_SCHEDULE_TAG in out:
        out = dict(out)
        out[BANNER_SCHEDULE_TAG] = schedules
    return out


def _resolve_carousel_art_path(basename, cs):
    target = CAROUSEL_BANNER_ART_FALLBACK.get(basename)
    if not target:
        return None
    try:
        import player_state as ps
        direct = os.path.join(os.path.dirname(ps.MST_DIR), 'cpk_extract', 'common_lang', 'banner', 'Ver1_banner2_common', target)
        if os.path.isfile(direct):
            return direct
    except Exception:
        pass
    try:
        import ffbe_gacha as fg
        hit = fg.banner_art_index().get(target)
        if hit and os.path.isfile(hit):
            return hit
    except Exception:
        pass
    for idx_fn_name in ('banner_art_index', 'area_art_index'):
        fn = getattr(cs, idx_fn_name, None)
        if callable(fn):
            try:
                hit = fn().get(target)
                if hit and os.path.isfile(hit):
                    return hit
            except Exception:
                pass
    return None


def _install_banner_art_fallback(server, cs):
    candidates = []
    if server is not None and hasattr(server, 'Handler'):
        candidates.append(server.Handler)
    for mod in list(sys.modules.values()):
        h = getattr(mod, 'Handler', None)
        if h is not None and h not in candidates:
            candidates.append(h)

    for handler_cls in candidates:
        if not hasattr(handler_cls, '_cdn_fetch') or getattr(handler_cls, '_hf_banner_art_patched', False):
            continue
        orig = handler_cls._cdn_fetch

        def fetch(self, _orig=orig, _cs=cs):
            clean = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            base = os.path.basename(clean)
            if base in CAROUSEL_BANNER_ART_FALLBACK:
                hit = _resolve_carousel_art_path(base, _cs)
                if hit:
                    with open(hit, 'rb') as fh:
                        data = fh.read()
                    self.send_response(200)
                    self.send_header('Content-Type', 'image/png')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('Content-Length', str(len(data)))
                    self.end_headers()
                    if getattr(self, 'command', 'GET') != 'HEAD':
                        self.wfile.write(data)
                    return
            return _orig(self)

        handler_cls._cdn_fetch = fetch
        handler_cls._hf_banner_art_patched = True


def _inject_monthly_pass_notice(out):
    rows = [dict(r) for r in (out.get('3BI1xSGW') or []) if isinstance(r, dict)]
    if any(str(r.get('td06MKEX') or '') == MONTHLY_PASS_NOTICE_ID for r in rows):
        return out
    rows.append({
        'td06MKEX': MONTHLY_PASS_NOTICE_ID,
        '5GNraZM0': '1',
        'i4Bb9ySk': '먼슬리 패스',
        '1d8R5ajV': '2026-11-22 00:00:00',
        'VjJQ51uG': OPEN_FROM,
        'm8ivD4NX': OPEN_UNTIL,
        '1X65WPLU': MONTHLY_PASS_URL,
        'o6n5aQ8C': '0',
        '9miE75sp': '0',
        '5r8HSq1N': '0',
        'M9ZKJY3w': '0',
        'DSJpb89M': '0',
        'oIra47LK': '1',
        '1fKgZk2I': '0',
        '15Y3fBmF': '0',
        'w7VR6ypY': '0',
    })
    out = dict(out)
    out['3BI1xSGW'] = rows
    return out


_INSTALLED = False


def install(server):
    global _INSTALLED
    if _INSTALLED:
        return
    import capture_server as cs
    import ffbe_pipeline as pl
    import ffbe_player as fp

    inner = cs.reply_pipeline

    def reply_pipeline(spec, *args, **kwargs):
        reply_id = kwargs.get('reply_id')
        if reply_id is None and args:
            reply_id = args[0]
        rid = str(reply_id or '')
        player = fp.State.player
        if player is not None and rid in HOME_CARRIERS:
            ensure_monthly_pass(player)

        out = inner(spec, *args, **kwargs)
        if not isinstance(out, dict):
            return out

        if rid in HOME_CARRIERS or BANNER_SCHEDULE_TAG in out:
            out = _merge_banner_schedules(out)

        player = fp.State.player
        if player is not None and (rid in HOME_CARRIERS or '3oU9Ktb7' in out):
            out = dict(out)
            was_dirty = bool(getattr(player, 'dirty', False))
            out[MONTHLY_PASS_TAG] = monthly_pass_rows(player)
            if not was_dirty and getattr(player, 'dirty', False):
                try:
                    cs.st.save_state()
                except Exception:
                    pass
            out[PARADE_EVENT_TAG] = _normalize_parade_rows(out.get(PARADE_EVENT_TAG), prepend_home=True)
            if not out.get(ROYAL_PARADE_ENTRY_TAG):
                out[ROYAL_PARADE_ENTRY_TAG] = home_royal_parade_rows()
        elif isinstance(out.get(PARADE_EVENT_TAG), list) and out[PARADE_EVENT_TAG]:
            out = dict(out)
            out[PARADE_EVENT_TAG] = _normalize_parade_rows(out[PARADE_EVENT_TAG], prepend_home=False)

        if rid in HOME_CARRIERS or rid == 'CQ4jTm2F' or '3BI1xSGW' in out:
            out = _inject_monthly_pass_notice(out)

        return out

    cs.reply_pipeline = reply_pipeline
    pl.reply_pipeline = reply_pipeline
    _install_banner_art_fallback(server, cs)
    _INSTALLED = True
    print('JP home features: Monthly Pass (free 30d), Dark Visions (2512), Dark Visions Abyss (2008), '
          '3 carousel banners enabled', flush=True)
