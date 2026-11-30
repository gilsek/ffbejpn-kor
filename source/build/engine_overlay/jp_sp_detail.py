"""Home-quest (SP challenge) detail WebView page for the JP client.

WHAT WAS WRONG (device log 2026-11-20 16:33:19, emulator-5554):
    CDN  POST /<WEB>/lapis/app/php/web/statics/spChallenge.php ... -> 404 (not in the CDN root)
    ExviusLocal: Local content unavailable: 404 POST /<WEB>/.../spChallenge.php
The "퀘스트 상세" screen is not a native popup: the client opens `F_URL_MST` row
`SP_CHALLENGE_DETAIL_URL` = `<WEB>/lapis/app/php/web/statics/spChallenge.php` (mst_decoded/F_URL_MST.ndjson:34)
in a WebView. The live page was rendered by the game's web server; the offline engine ships no such file and
has no `_cdn_fetch` branch for it, so the WebView opened on an empty navy background. This module answers that
path with an authored Korean page, in the same way jp_gacha answers summons_list.php and jp_equip_grow answers
arms_reward.php.

THE PAGE: every group the engine currently serves (`jp_compat.GROUPS` plus this window's rotation groups, the
same set the list uses), one card per mission with its master title / condition / description (Korean when the
events-ko translation pairs carry the source, Japanese otherwise -- pre-resolved in jp_sp_detail_text.json by
make_jp_sp_detail_text.py) and its reward list (Korean item names from translations/items-ko and
jp_unit_names_ko.json). Progress/claimed come from the live player store, so the page agrees with the list.

THE POST BODY: the client opens these web pages with a POST whose body is device parameters. We do not know
whether it carries a group id, so the FIRST request logs only its KEY NAMES (never values) as
`SP DETAIL body: <n>B keys=[...]`; if a served group / schedule / challenge id appears as a standalone number in
the body, the page narrows to it. Without that, the whole served set is rendered (the safe default).
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse

SUFFIX = '/web/statics/spChallenge.php'
TEXT_FILE = 'jp_sp_detail_text.json'
_BODY_LOGGED = False
_TEXT_CACHE = None
_INSTALLED = False

_CURRENCY = {'30': '길', '50': '라피스', '51': '친구 포인트'}
_KIND_HINT = {'10': '유닛', '20': '아이템', '21': '장비', '22': '마테리아', '23': '중요 아이템',
              '26': '엠블럼', '27': '비전 카드', '60': '레시피'}


def _text():
    global _TEXT_CACHE
    if _TEXT_CACHE is None:
        import os
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), TEXT_FILE)
        try:
            with open(path, encoding='utf-8') as fh:
                doc = json.load(fh)
            _TEXT_CACHE = doc if isinstance(doc, dict) else {}
        except (OSError, ValueError) as exc:  # noqa: BLE001 - a missing table must not 404 the page
            print('SP detail: %s unreadable (%r) -- Japanese master text only' % (path, exc), flush=True)
            _TEXT_CACHE = {}
    return _TEXT_CACHE


def _ko(text):
    """Korean for a master string when the generated map has it, else the string itself."""
    if not isinstance(text, str):
        return ''
    return (_text().get('challenges') or {}).get(text, text)


def _name(kind, ident):
    """Korean (or shipped Japanese) name for a reward id, or None when the table has no row."""
    table = (_text().get('names') or {}).get(str(kind)) or {}
    return table.get(str(ident))


def _reward_items(spec):
    """`[(label, count_text)]` from an `dX6cor8j` reward string; never raises."""
    out = []
    for entry in str(spec or '').split(','):
        fields = [f.strip() for f in entry.split(':')]
        if len(fields) < 2 or not fields[0].isdigit() or not fields[1].isdigit():
            continue
        kind, ident = fields[0], fields[1]
        count = int(fields[2]) if len(fields) > 2 and fields[2].isdigit() else 1
        if len(fields) == 2:                       # `30:30000` / `51:2000` currency shorthand
            count, ident = int(fields[1]), '1'
        label = _CURRENCY.get(kind)
        if label:
            out.append((label, '{:,}'.format(count)))
            continue
        name = _name(kind, ident)
        if name:
            out.append((name, '×{:,}'.format(count)))
        else:
            hint = _KIND_HINT.get(kind, '종류 ' + kind)
            out.append(('%s #%s' % (hint, ident), '×{:,}'.format(count)))
    return out


def _period(gid, jp):
    """(label, text) for a group's schedule window, using the same windows the list sends."""
    try:
        if gid in jp.REGULAR:
            start, end = jp._window_bounds()
            return '정기 퀘스트', '리셋 %s' % _fmt_local(jp, end)
        if gid in jp._rotation_group_set():
            _, start, end = jp._rotation_window()
            left = max(0, int(end - (jp._sp_now() if hasattr(jp, '_sp_now') else time.time())))
            days, hours = left // 86400, (left % 86400) // 3600
            return '기간 한정', '%s까지 · 남은 %d일 %d시간' % (_fmt_local(jp, end), days, hours)
    except Exception:  # noqa: BLE001 - a window helper failing must not take the page down
        pass
    return '상시', ''


def _fmt_local(jp, epoch):
    try:
        return jp._fmt(epoch)
    except Exception:  # noqa: BLE001
        return time.strftime('%Y-%m-%d %H:%M', time.localtime(epoch))


def _group_name(gid, jp):
    for g, _, name in getattr(jp, 'GROUPS', ()):
        if g == gid:
            return name
    return '기간 한정 미션 %s' % gid


def _body_values(body):
    """The body's VALUES (not key names / not raw text) as one string, or '' when it cannot be parsed.

    Only structured values are searched so a device parameter that happens to contain "1001" cannot
    narrow the page. An unparsable body means "show everything" -- never a guess.
    """
    text = body.decode('utf-8', 'replace').strip()
    values = []

    def collect(obj):
        if isinstance(obj, dict):
            for value in obj.values():
                collect(value)
        elif isinstance(obj, (list, tuple)):
            for value in obj:
                collect(value)
        elif isinstance(obj, (str, int, float)):
            values.append(str(obj))

    try:
        if text.startswith('{') or text.startswith('['):
            collect(json.loads(text))
            return ' '.join(values)
    except ValueError:
        pass
    try:
        parsed = urllib.parse.parse_qs(text, keep_blank_values=True)
    except ValueError:
        return ''
    for value in parsed.values():
        values.extend(value if isinstance(value, list) else [value])
    return ' '.join(v for v in values if isinstance(v, str))


def _detect(body, picked):
    """`(group_id|None, challenge_id|None)` from the POST body's values, never from its key names."""
    text = _body_values(body)
    group_hit, quest_hit = None, None
    for gid, rows in picked:
        if re.search(r'(?<!\d)%s(?!\d)' % re.escape(gid), text):
            group_hit = gid
        for row in rows:
            qid = str(row.get('V36ygRYs') or '')
            if qid and re.search(r'(?<!\d)%s(?!\d)' % re.escape(qid), text):
                quest_hit = qid
    if quest_hit:
        for gid, rows in picked:
            if any(str(r.get('V36ygRYs') or '') == quest_hit for r in rows):
                group_hit = gid
    return group_hit, quest_hit


def _log_body_keys(body):
    """One line, key names only -- the body is device parameters and must not be echoed."""
    global _BODY_LOGGED
    if _BODY_LOGGED:
        return
    _BODY_LOGGED = True
    keys = []
    try:
        text = body.decode('utf-8', 'replace').strip()
        if text.startswith('{'):
            obj = json.loads(text)
            if isinstance(obj, dict):
                keys = sorted(str(k) for k in obj)[:40]
        if not keys:
            keys = sorted(urllib.parse.parse_qs(text, keep_blank_values=True))[:40]
        if not keys:
            keys = sorted(set(re.findall(r'[A-Za-z_][A-Za-z0-9_]{0,40}=', text)))[:40]
    except Exception:  # noqa: BLE001
        keys = []
    print('SP DETAIL body: %dB keys=%s' % (len(body), keys or ['(no body)' if not body else '(unparsed)']),
          flush=True)


_RICH_TAGS = (
    (re.compile(r'&lt;br\s*/?&gt;', re.I), '<br>'),
    (re.compile(r'&lt;(/?)(b|span)&gt;', re.I), r'<\1\2>'),
    (re.compile(r'&lt;font\s+color="(#[0-9a-fA-F]{3,8})"&gt;', re.I), r'<span style="color:\1">'),
    (re.compile(r'&lt;font\s+size="[1-4]"&gt;', re.I), '<span class="note">'),
    (re.compile(r'&lt;font[^&]*&gt;', re.I), '<span>'),
    (re.compile(r'&lt;/font&gt;', re.I), '</span>'),
)


def _rich(text):
    """원문 서식 태그(br·b·span·font)만 살리고 나머지는 이스케이프한다."""
    from html import escape
    out = escape(text, quote=False)
    for pattern, repl in _RICH_TAGS:
        out = pattern.sub(repl, out)
    return out


def _mission_html(gid, row, index, fp, player, highlight):
    from html import escape
    qid = str(row.get('V36ygRYs') or '')
    title = _ko(row.get('G4L0YIB2')) or '퀘스트 %s' % qid
    cond = _ko(row.get('6uvHX2JG'))
    desc = _ko(row.get('LVPGo73b'))
    meta = {}
    try:
        meta = fp._quest_index().get(qid) or {}
    except Exception:  # noqa: BLE001
        pass
    done, mx, claimed = 0, 0, 0
    try:
        mx = int(meta.get('max') or 0)
        done = fp.player_progress(qid, meta) if player is not None else 0
        claimed = player.progress_value(fp._progress_key('claimed', gid, qid)) if player is not None else 0
    except Exception:  # noqa: BLE001
        pass
    if claimed:
        badge = '<span class="badge ok">수령 완료</span>'
    elif mx and done >= mx:
        badge = '<span class="badge ready">수령 가능</span>'
    elif mx:
        badge = '<span class="badge">진행 %d/%d</span>' % (min(done, mx), mx)
    else:
        badge = '<span class="badge">진행 %d</span>' % done
    rewards = _reward_items(row.get('dX6cor8j'))
    parts = ['<div class="mission%s">' % (' hit' if highlight and qid == highlight else ''),
             '<div class="mtitle"><span class="num">%d</span>%s %s</div>' % (index, escape(title), badge)]
    if cond:
        parts.append('<div class="mcond">조건: %s</div>' % _rich(cond))
    if desc:
        parts.append('<div class="mdesc">%s</div>' % _rich(desc))
    if rewards:
        parts.append('<div class="mreward">보상: %s</div>' % escape(
            ', '.join('%s %s' % (name, count) if count and count != '×1' else name
                      for name, count in rewards)))
    else:
        parts.append('<div class="mreward">보상: -</div>')
    parts.append('</div>')
    return ''.join(parts)


_CSS = (
    'body{margin:0;padding:10px;background:#0b1226;color:#eef3ff;'
    'font:12px/1.5 "Noto Sans KR","Malgun Gothic",sans-serif;-webkit-text-size-adjust:100%}'
    '.head{background:#14203c;border:1px solid #2b4470;border-radius:8px;padding:10px 12px;margin-bottom:10px}'
    'h1{margin:0;font-size:17px;color:#ffd978}'
    '.sub{margin:4px 0 0;font-size:11px;color:#a9b8d6}'
    '.group{margin:0 0 14px}'
    'h2{margin:12px 0 2px;font-size:15px;color:#ffd978;border-left:4px solid #d9822b;padding-left:8px}'
    '.period{margin:0 0 6px;font-size:11px;color:#a9b8d6}'
    '.mission{background:#14203c;border:1px solid #2b4470;border-radius:7px;padding:8px 10px;margin:6px 0}'
    '.mission.hit{border-color:#ffd978;box-shadow:0 0 0 2px rgba(255,217,120,.25)}'
    '.mtitle{font-size:13px;font-weight:700;color:#ffffff}'
    '.mtitle .num{display:inline-block;min-width:20px;color:#7fa6e6;font-weight:700}'
    '.mcond{margin-top:4px;color:#ffd978;font-size:12px}'
    '.mdesc{margin-top:3px;color:#c9d6ef;font-size:12px}'
    '.mreward{margin-top:5px;color:#c9f5df;font-size:12px}'
    '.note{font-size:11px;color:#a9b8d6}'
    '.badge{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:999px;'
    'background:#26375c;color:#c9d6ef;font-size:10px;font-weight:700;vertical-align:middle}'
    '.badge.ready{background:#7a5a12;color:#ffe9ab}'
    '.badge.ok{background:#236647;color:#d8ffe9}'
    '@media (min-width:600px){html{zoom:1.35}}@media (min-width:840px){html{zoom:1.6}}'
)


def _wrap(title, body):
    from html import escape
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>' + escape(title) + '</title><style>' + _CSS + '</style></head><body>'
            + body + '</body></html>')


def render_page(fp, jp, group_id=None, highlight=None):
    """The whole page HTML. `jp` is jp_compat (group names and the schedule windows live there)."""
    from html import escape
    player = getattr(fp.State, 'player', None)
    picked = fp.sp_challenge_picked() if hasattr(fp, 'sp_challenge_picked') else []
    if group_id:
        picked = [pair for pair in picked if pair[0] == group_id] or picked
    total = sum(len(rows) for _, rows in picked)
    title = _group_name(picked[0][0], jp) if group_id and picked else '퀘스트 상세'
    body = ['<div class="head"><h1>%s</h1><div class="sub">%s · 미션 %d개</div></div>'
            % (escape(title), '현재 열린 퀘스트 그룹 %d개' % len(picked), total)]
    for gid, rows in picked:
        label, period = _period(gid, jp)
        body.append('<section class="group"><h2>%s</h2><div class="period">%s%s</div>'
                    % (escape(_group_name(gid, jp)), label, (' · ' + period) if period else ''))
        for index, row in enumerate(rows, 1):
            body.append(_mission_html(gid, row, index, fp, player, highlight))
        body.append('</section>')
    return _wrap(title, ''.join(body))


def _install_page(server):
    """Wrap every handler class's `_cdn_fetch` (see jp_gacha._install_rates_page)."""
    import contextlib
    fp = sys.modules.get('ffbe_player')
    jp = sys.modules.get('jp_compat')
    if fp is None or jp is None:
        raise RuntimeError('ffbe_player/jp_compat must be imported before jp_sp_detail')
    candidates = []
    if server is not None and hasattr(server, 'Handler'):
        candidates.append(server.Handler)
    for mod in list(sys.modules.values()):
        handler = getattr(mod, 'Handler', None)
        if handler is not None and handler not in candidates:
            candidates.append(handler)
    srv_mod = server if (server is not None and hasattr(server, 'STATE_LOCK')) else sys.modules.get('capture_server')
    patched = 0
    for handler_cls in candidates:
        if not hasattr(handler_cls, '_cdn_fetch') or getattr(handler_cls, '_sp_detail_patched', False):
            continue
        original = handler_cls._cdn_fetch

        def fetch(self, _orig=original, _srv=srv_mod):
            clean = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            if not clean.endswith(SUFFIX):
                return _orig(self)
            body = b''
            if self.command == 'POST':
                try:
                    length = int(self.headers.get('Content-Length') or 0)
                except (TypeError, ValueError):
                    length = 0
                if length > 0:
                    try:
                        body = self.rfile.read(min(length, 65536))
                    except Exception:  # noqa: BLE001 - a body we cannot read must not eat the page
                        body = b''
                _log_body_keys(body)
            lock = getattr(_srv, 'STATE_LOCK', None)
            with (lock if lock is not None else contextlib.nullcontext()):
                picked = fp.sp_challenge_picked() if hasattr(fp, 'sp_challenge_picked') else []
                group_id, highlight = _detect(body, picked) if body else (None, None)
                try:
                    html = render_page(fp, jp, group_id, highlight)
                except Exception as exc:  # noqa: BLE001 - the screen must say something, not 404
                    print('SP detail: page render failed (%r)' % (exc,), flush=True)
                    html = _wrap('퀘스트 상세', '<div class="head"><h1>퀘스트 상세</h1>'
                                 '<div class="sub">안내를 표시하지 못했습니다.</div></div>')
            data = html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if getattr(self, 'command', 'GET') != 'HEAD':
                self.wfile.write(data)
            return

        handler_cls._cdn_fetch = fetch
        handler_cls._sp_detail_patched = True
        patched += 1
    return patched


def install(server=None):
    """Register the page once. Safe to call twice (jp_compat.install can be re-entered by tests)."""
    global _INSTALLED
    patched = _install_page(server)
    _INSTALLED = True
    print('JP sp detail: spChallenge.php WebView page installed on %d handler(s)' % patched, flush=True)
