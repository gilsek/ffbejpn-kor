"""Global-engine -> JP 11.0.0 reply fixes; installed by android_game.start (2026-11-09).

Special challenges ("퀘스트" screen, SpChallengeEntryRequest MTf2j9aK, ffbe_player.serve_sp_challenge).
The engine's F_SP_CHALLENGE_MST is the JP table (build/out/jp_offline/engine/static, docs/plans/2026-11-09-sp-challenge.md),
so the group/challenge ids below are JP ids.
  * Schedule title. Global builds it client-side from a text key (MST_SPCHALLENGE_SCHEDULE_NAME_<scheduleId>,
    F_TEXT_SPCHALLENGE). JP has no text tables: SpChallengeScheduleMstResponse::readParam (0x1dc5d30) reads the
    title from the row itself, token G4L0YIB2 -> SpChallengeScheduleMst::setName. The engine never sent it.
  * Tab. JP SpChallengeScheduleMst::getCategory (0x1c8c584): dispType(8s9wNSpd) 3/4/5 -> category 4/0/5; else
    resetType(sa1IipR6) != 0 -> 1; else persistent(BbnAH74Z) == 1 -> 2, else 3. SpChallengeTopScene tabs
    (getCategoryWithTab, table 0x25c5a44 = 1,2,4,3,5): REGULAR(정기)=1, EVENT(이벤트)=2, BEGINNER(초심자)=4,
    PERMANENT(상시)=3, SPECIAL(스페셜)=5. The engine sends Global's "persistent=1", which JP files under EVENT.
  * Groups. The engine served only Global 1001/1101. Served now: beginner 1001, permanent 1101/1201/4001 plus
    the 2026-11-20 permanent sets (1501/1503/6002-6005/9001/20003), regular 3001-3007 (JP day sets, three
    challenges each), event 5572 and the chronicle battles 7001-7019, and the 5-per-3-day window taken from
    the 461-group rotation list (jp_sp_rotation.json, build/make_jp_sp_rotation.py).
  * Regular reset. The regular groups' progress and claims are cleared every 12 hours (local 00:00 and 12:00).
  * Ticker (cT7S0ikb). JP SpChallengeTicker::getNextTickerLog (0x1a1cfd0) puts LVG65KBQ/Zmka8t36 straight into
    MISSION_SP_CHALLENGE_TICKER_TEXT, with no text lookup, so the Global keys would be shown raw. Cleared.
"""
import time

SCHEDULE_TAG, TICKER_TAG = 'NI12Hvxy', 'cT7S0ikb'
GROUP, NAME = 'zF6QIY2r', 'G4L0YIB2'
DISP_TYPE, RESET_TYPE, PERSISTENT = '8s9wNSpd', 'sa1IipR6', 'BbnAH74Z'
START, END, REWARD_LIMIT = 'VjJQ51uG', 'm8ivD4NX', '9yEe4dt6'
# (dispType, resetType, persistent) per tab (5-tab SpChallengeTopScene: 정기/이벤트/초보자/상시/캐릭터)
TAB_FLAGS = {'beginner': ('3', '0', '0'), 'permanent': ('0', '0', '0'), 'regular': ('0', '1', '0'),
             'event': ('0', '0', '1'), 'character': ('5', '0', '0')}
GROUPS = (
    # Beginner tab (dispType=3, category 4): 8 staged beginner cards
    [('1001', 'beginner', '초심자 퀘스트'),
     ('6005', 'beginner', '기본 미션'),
     ('9001', 'beginner', '추억의 방 미션'),
     ('91001', 'beginner', '초보자 패널 I [GL]'),
     ('91002', 'beginner', '초보자 패널 II [GL]'),
     ('91003', 'beginner', '초보자 패널 III [GL]'),
     ('91004', 'beginner', '초보자 패널 IV [GL]'),
     ('92001', 'beginner', '글로벌 콘텐츠 입문 가이드 [GL]')]
    # Permanent tab (dispType=0, resetType=0, persistent=0, category 3)
    + [('1101', 'permanent', '상급 퀘스트'), ('1201', 'permanent', '전문가 퀘스트'),
       ('4001', 'permanent', '파라미터 퀘스트'),
       ('1501', 'permanent', '시련 미션'), ('1502', 'permanent', '전투 미션'),
       ('1503', 'permanent', '어빌리티 미션'),
       ('5247', 'permanent', '시즌4 스토리 미션 1-1'), ('5269', 'permanent', '시즌4 스토리 미션 1-2'),
       ('5382', 'permanent', '시즌4 스토리 미션 2'), ('5412', 'permanent', '시즌4 스토리 미션 3'),
       ('5479', 'permanent', '시즌5 스토리 미션'), ('6001', 'permanent', '스토리 미션'),
       ('20003', 'permanent', '퀘스트 미션'),
       # GL core permanent groups
       ('99074', 'permanent', '신뢰의 창조물 I [GL]'),
       ('99075', 'permanent', '신뢰의 창조물 II [GL]'),
       ('99013', 'permanent', '강림의 틈 재도전 [GL]'),
       # GL World Revisit Parts 1-12
       ('99011', 'permanent', '월드 재탐방 1부 [GL]'),
       ('99012', 'permanent', '월드 재탐방 2부 [GL]'),
       ('99014', 'permanent', '월드 재탐방 3부 [GL]'),
       ('99016', 'permanent', '월드 재탐방 4부 [GL]'),
       ('99017', 'permanent', '월드 재탐방 5부 [GL]'),
       ('99018', 'permanent', '월드 재탐방 6부 [GL]'),
       ('99023', 'permanent', '월드 재탐방 7부 [GL]'),
       ('99064', 'permanent', '월드 재탐방 8부 [GL]'),
       ('99065', 'permanent', '월드 재탐방 9부 [GL]'),
       ('99066', 'permanent', '월드 재탐방 10부 [GL]'),
       ('99067', 'permanent', '월드 재탐방 11부 [GL]'),
       ('99068', 'permanent', '월드 재탐방 12부 [GL]')]
    # Regular tab (dispType=0, resetType=1, persistent=0, category 1): 12h reset
    + [(str(3000 + i), 'regular', '정기 퀘스트 %d' % i) for i in range(1, 8)]
    # Event tab (dispType=0, resetType=0, persistent=1, category 2)
    + [(str(7000 + i), 'event', '크로니클 배틀 미션 %d' % i) for i in range(1, 20)]
    + [('91005', 'event', '5주년 패널 I [GL]'),
       ('91006', 'event', '5주년 패널 II [GL]'),
       ('99089', 'event', '8주년 스페셜 [GL]'),
       ('92002', 'event', '이계의 결전 정복 [GL]')]
    # Character tab (dispType=5, resetType=0, persistent=0, category 5): 9 JP + 7 GL = 16 groups
    + [('5289', 'character', '시즌4 영웅 퀘스트'),
       ('5572', 'character', '레인&라스웰 육성 미션'),
       ('6002', 'character', '레인 육성'), ('6003', 'character', '라스웰 육성'),
       ('6004', 'character', '피나 육성'), ('6007', 'character', '리드 육성'),
       ('6008', 'character', '니콜 육성'), ('6009', 'character', '제이크 육성'),
       ('6010', 'character', '사쿠라 육성'),
       ('99003', 'character', '케이티 [GL]'),
       ('99070', 'character', '샤를로트&파이사리스 I [GL]'),
       ('99071', 'character', '샤를로트&파이사리스 II [GL]'),
       ('99072', 'character', '마담 에델 I [GL]'),
       ('99073', 'character', '마담 에델 II [GL]'),
       ('99083', 'character', '액트레이저 [GL]'),
       ('99088', 'character', '로카 마스터 크라운 [GL]')]
)
REGULAR = [g for g, tab, _ in GROUPS if tab == 'regular']
RESET_HOURS = 12
RESET_KEY = 'jp_sp_regular_window'

# --- Limited-time event mission rotation (2026-11-20) -----------------------------------------------------
# build/make_jp_sp_rotation.py writes jp_sp_rotation.json beside this file: the 461 JP groups whose every
# challenge row has a scoreable condition and a reachable target area (the 2026-11-20 classification).
# Every `window_days`-day device-local window opens `window_groups` of them on the event tab with the 5572
# flags. The order is a stable SHA-256 sort (deterministic on any Python/platform, unlike random.shuffle);
# the window number selects a block of that order, and two consecutive blocks of N residues modulo the list
# length are disjoint whenever the list has >= 2*N entries (461 >= 10), so adjacent windows never share a
# group. Progress/claim counters for these groups are never cleared (reset_regular clears REGULAR only), so
# a group that returns in a later window pays nothing twice -- the reward is permanent per row.
ROTATION_FILE = 'jp_sp_rotation.json'
ROTATION_NAME = '기간 한정 미션 %s'
_ROTATION_DOC = None
_ROTATION_ORDER = None
_ROTATION_CLOCK = None      # tests replace this with a fixed epoch


def _sp_now():
    return _ROTATION_CLOCK() if _ROTATION_CLOCK is not None else time.time()


def _rotation_document():
    global _ROTATION_DOC
    if _ROTATION_DOC is None:
        import json
        from pathlib import Path
        path = Path(__file__).resolve().parent / ROTATION_FILE
        try:
            _ROTATION_DOC = json.loads(path.read_text(encoding='utf-8'))
        except Exception as exc:  # noqa: BLE001 - a missing data file must not take the screen down
            print('JP compat: sp rotation data missing (%r) -- no limited-time groups' % (exc,), flush=True)
            _ROTATION_DOC = {}
    return _ROTATION_DOC


def _rotation_order():
    global _ROTATION_ORDER
    if _ROTATION_ORDER is None:
        import hashlib
        doc = _rotation_document()
        seed = str(doc.get('seed') or '')
        groups = [str(g) for g in doc.get('rotation_groups') or []]
        _ROTATION_ORDER = sorted(groups, key=lambda g: hashlib.sha256((seed + ':' + g).encode('utf-8')).hexdigest())
    return _ROTATION_ORDER


def _rotation_window():
    """(index, start, end) of the current rotation window, in device-local time."""
    doc = _rotation_document()
    span = max(1, int(doc.get('window_days') or 3)) * 86400
    off = _utc_offset()
    index = (int(_sp_now()) + off) // span
    start = index * span - off
    return index, start, start + span


def _rotation_group_set():
    """The groups open in the current window (empty when the data file is absent)."""
    order = _rotation_order()
    if not order:
        return set()
    count = max(1, int(_rotation_document().get('window_groups') or 5))
    if count >= len(order):
        return set(order)
    index, _, _ = _rotation_window()
    offset = (index * count) % len(order)
    return set((order + order)[offset:offset + count])


_UTC_OFFSET_CACHE = None


def _utc_offset():
    """Seconds east of UTC for the device. Python under Chaquopy may not see Android's zone (no TZ variable),
    so ask java.util.TimeZone first."""
    global _UTC_OFFSET_CACHE
    if _UTC_OFFSET_CACHE is not None:
        return _UTC_OFFSET_CACHE
    try:
        from java.util import TimeZone
        _UTC_OFFSET_CACHE = int(TimeZone.getDefault().getOffset(int(time.time() * 1000)) // 1000)
    except Exception:
        _UTC_OFFSET_CACHE = int(time.localtime().tm_gmtoff or 0)
    return _UTC_OFFSET_CACHE


def _local(epoch):
    return time.gmtime(epoch + _utc_offset())


def _window():
    """The current 12-hour window, in device local time (00:00-11:59 / 12:00-23:59)."""
    t = _local(time.time())
    return '%s-%d' % (time.strftime('%Y-%m-%d', t), t.tm_hour // RESET_HOURS)


def _window_bounds():
    """(start, end) epoch seconds of the current 12-hour window, local time."""
    off = _utc_offset()
    span = RESET_HOURS * 3600
    start = (int(time.time()) + off) // span * span - off
    return start, start + span


def _fmt(epoch):
    # The JP client prints the schedule dates as sent (the engine's UTC strings showed 21:46 KST as 12:46),
    # so send device-local time.
    return time.strftime('%Y-%m-%d %H:%M:%S', _local(epoch))


def reset_regular(player):
    """Clear the regular groups' progress and claims once per window. True when something was reset."""
    if player is None:
        return False
    now = _window()
    if player.data.get(RESET_KEY) == now:
        return False
    counters = (player.data.get('quest_progress') or {}).get('counters')
    removed = 0
    if isinstance(counters, dict):
        prefixes = tuple('%s/%s/' % (fam, g) for g in REGULAR for fam in ('spchallenge', 'claimed'))
        for k in [k for k in counters if str(k).startswith(prefixes)]:
            del counters[k]; removed += 1
    player.data[RESET_KEY] = now
    player.dirty = True
    print('JP compat: regular quests reset for window %s (%d counter(s) cleared)' % (now, removed), flush=True)
    return True


_V021_SP_OVERLAY_CACHE = None


def _v021_sp_challenge_overlay():
    """Load embedded v0.2.1 SP challenge groups/rows from jp_sp_detail_text.json (standalone + merged master)."""
    global _V021_SP_OVERLAY_CACHE
    if _V021_SP_OVERLAY_CACHE is None:
        import json as _json
        from pathlib import Path
        path = Path(__file__).resolve().parent / 'jp_sp_detail_text.json'
        try:
            doc = _json.loads(path.read_text(encoding='utf-8'))
            raw = doc.get('v021_sp_challenges') if isinstance(doc, dict) else None
            if isinstance(raw, dict):
                groups_meta = {str(g.get('group_id') or ''): g for g in (raw.get('groups') or ()) if isinstance(g, dict)}
                rows = [r for r in (raw.get('rows') or ()) if isinstance(r, dict) and r.get('V36ygRYs')]
                by_qid = {str(r['V36ygRYs']): r for r in rows}
                by_gid = {}
                for r in rows:
                    by_gid.setdefault(str(r.get('zF6QIY2r') or ''), []).append(r)
                full_clear = {
                    gid: str(meta['full_clear_reward']).strip()
                    for gid, meta in groups_meta.items()
                    if meta.get('full_clear_reward')
                }
                _V021_SP_OVERLAY_CACHE = {
                    'groups_meta': groups_meta,
                    'rows': rows,
                    'by_qid': by_qid,
                    'by_gid': by_gid,
                    'full_clear': full_clear,
                }
            else:
                _V021_SP_OVERLAY_CACHE = {'groups_meta': {}, 'rows': [], 'by_qid': {}, 'by_gid': {}, 'full_clear': {}}
        except Exception as exc:  # noqa: BLE001
            print('JP compat: v0.2.1 sp challenge overlay unavailable (%r)' % (exc,), flush=True)
            _V021_SP_OVERLAY_CACHE = {'groups_meta': {}, 'rows': [], 'by_qid': {}, 'by_gid': {}, 'full_clear': {}}
    return _V021_SP_OVERLAY_CACHE


def _parse_sp_reward_string(raw_str: str) -> list:
    """Parse an F_SP_CHALLENGE_MST dX6cor8j or full_clear_reward string into player._grant_items dicts."""
    from exvius_rewards import parse
    import ffbe_player as fp
    rewards = []
    for entry in str(raw_str or '').split(','):
        entry = entry.strip()
        if not entry:
            continue
        fields = [f.strip() for f in entry.split(':')]
        if len(fields) == 2:
            try:
                if int(fields[1]) <= 0:
                    continue
            except ValueError:
                continue
            try:
                rewards.extend({'kind': k, 'id': i, 'count': c} for k, i, c in fp._parse_reward(':'.join(fields)))
            except ValueError as exc:
                print('JP compat: skipped malformed sp reward token %r (%s)' % (entry, exc), flush=True)
        else:
            if len(fields) >= 3:
                if not all(f.isascii() and f.isdigit() for f in fields[:3]):
                    print('JP compat: skipped malformed sp reward token %r (non-numeric leading field)' % (entry,), flush=True)
                    continue
                try:
                    if int(fields[2]) <= 0:
                        continue
                except ValueError:
                    continue
                if len(fields) > 3 and fields[3] != '100':
                    fields[3] = '100'
                entry = ':'.join(fields)
            try:
                rewards.extend(parse(entry))
            except ValueError as exc:
                print('JP compat: skipped malformed sp reward token %r (%s)' % (entry, exc), flush=True)
    return rewards


def _wire_equip_item_rows(player) -> list:
    rows = player.equip_item_rows()
    try:
        import jp_equip_grow as _jeg
        return [r for r in rows if not _jeg._is_custom_id((r or {}).get('J1YX9kmM'))]
    except Exception:  # noqa: BLE001
        return rows


def _project_reward_groups_to_reply(player, granted_rows, out: dict) -> dict:
    """Project inventory/currency/emblem/unit groups for `granted_rows` onto reply dict `out`."""
    if not granted_rows or not isinstance(out, dict):
        return out
    kinds = {int(r['kind']) for r in granted_rows if isinstance(r, dict) and r.get('kind') is not None}
    if 10 in kinds:
        out['B71MekS8'] = player._unit_rows()
    if 20 in kinds:
        out['0dNXQa3R'] = player.item_rows()
    if 21 in kinds:
        out['MBPCGT84'] = _wire_equip_item_rows(player)
    if 22 in kinds:
        out['rL81fVUI'] = player.materia_rows()
    if 23 in kinds:
        out['Md0N5abE'] = player.important_item_rows()
    if 26 in kinds:
        out['3Ys8WPS6'] = player.emblem_rows()
    if 27 in kinds:
        out['4hPYneL3'] = player.vision_card_rows()
    if kinds.intersection((30, 50, 51)):
        out['J3pAG0I5'] = [{'T7sah9rc': str(player.currencies['lapis_free']),
                            'cb3WmiD0': str(player.currencies['lapis_paid'])}]
        out['3oU9Ktb7'] = [player._team_row()]
    if 60 in kinds:
        out['ZrDPm3j5'] = player.recipe_book_rows()
    if 28 in kinds:
        try:
            from exvius_actions_shops import _point_rows
            out['z36FApms'] = _point_rows()
        except Exception:  # noqa: BLE001
            pass
    if kinds.intersection((90, 91)):
        try:
            from exvius_actions_shops import _switches
            out = _switches(out)
        except Exception:  # noqa: BLE001
            pass
    return out


_INSTALLED_SERVERS = set()


def _normalize_emblem_setting_plaintext(plaintext, state_mod):
    """Normalize placeholder/header `9Tbns0eI` in `19YwqU2T` (`3Ys8WPS6`) to `identity.user_id`."""
    player = getattr(getattr(state_mod, 'State', None), 'player', None)
    if player is None or not isinstance(plaintext, str) or not plaintext:
        return plaintext
    import json as _json
    try:
        req = _json.loads(plaintext)
    except Exception:  # noqa: BLE001
        try:
            req = _json.JSONDecoder().raw_decode(plaintext.lstrip())[0]
        except Exception:  # noqa: BLE001
            return plaintext
    if not isinstance(req, dict):
        return plaintext
    rows = req.get('3Ys8WPS6')
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return plaintext
    pdata = getattr(player, 'data', None)
    ident = (pdata.get('identity') if isinstance(pdata, dict) else None) or {}
    expected = str(ident.get('user_id') or '')
    if not expected:
        return plaintext
    sent = str(rows[0].get('9Tbns0eI') or '')
    hdr_rows = req.get('LhVz6aD2')
    hdr_uid = (
        str(hdr_rows[0].get('9Tbns0eI') or '')
        if isinstance(hdr_rows, list) and hdr_rows and isinstance(hdr_rows[0], dict)
        else ''
    )
    if sent != expected and (sent == '100000001' or (hdr_uid and sent == hdr_uid)):
        patched_row = dict(rows[0])
        patched_row['9Tbns0eI'] = expected
        patched_req = dict(req)
        patched_req['3Ys8WPS6'] = [patched_row, *rows[1:]]
        return _json.dumps(patched_req, ensure_ascii=False, separators=(',', ':'))
    return plaintext


def install_emblem_setting_fix():
    """Guard `PlayerState.set_player_emblem` and normalize `apply_emblem_setting` `9Tbns0eI`."""
    try:
        import player_state as ps
    except Exception as exc:  # noqa: BLE001
        print('JP compat: emblem setting fix skipped (%r)' % (exc,), flush=True)
        ps = None
    orig = getattr(ps.PlayerState, 'set_player_emblem', None) if ps is not None else None
    if callable(orig) and not getattr(orig, '_jp_emblem_fix_wrapped', False):
        def _set_player_emblem_safe(self, emblem_id):
            try:
                eid = int(emblem_id)
            except (TypeError, ValueError):
                return False
            if eid != self.EMBLEM_NONE_ID and ps.emblem_mst(eid) is None:
                return False
            # A valid emblem can be selected before it was ever granted (authored saves and older
            # saves only carry the display id). Make sure it joins the owned set so `emblem_rows()`
            # ("3Ys8WPS6") lists it too -- and do this BEFORE the unchanged-id early return, so a
            # stored-but-unowned selection still gets repaired.
            if eid != self.EMBLEM_NONE_ID:
                def _clean_owned(raw):
                    cleaned = []
                    if isinstance(raw, (list, tuple, set)):
                        for item in raw:
                            if isinstance(item, bool):
                                continue
                            try:
                                val = int(item)
                            except (TypeError, ValueError):
                                continue
                            if val not in cleaned:
                                cleaned.append(val)
                    return cleaned

                try:
                    owned = self.owned_emblem_ids()
                except (TypeError, ValueError):
                    raw_owned = self.data.get('profile', {}).get('owned_emblems')
                    owned = _clean_owned(raw_owned)
                    self.data.setdefault('profile', {})['owned_emblems'] = owned
                    self.dirty = True
                if eid not in owned:
                    try:
                        granted = self.grant_emblem(eid)
                    except (TypeError, ValueError):
                        granted = False
                    if not granted:
                        # `grant_emblem` refuses a corrupt owned list; repair non-destructively instead.
                        raw_owned = self.data.get('profile', {}).get('owned_emblems')
                        cleaned = _clean_owned(raw_owned if raw_owned is not None else owned)
                        if eid not in cleaned:
                            cleaned.append(eid)
                        self.data.setdefault('profile', {})['owned_emblems'] = cleaned
                        self.dirty = True
            profile = self.data.setdefault('profile', {})
            try:
                current = int(profile.get('player_emblem_id') or 0)
            except (TypeError, ValueError):
                current = -1
            if current == eid:
                return True
            profile['player_emblem_id'] = eid
            self.dirty = True
            return True

        _set_player_emblem_safe._jp_emblem_fix_wrapped = True
        ps.PlayerState.set_player_emblem = _set_player_emblem_safe
        print('JP compat: player emblem setting guarded', flush=True)

    try:
        import ffbe_player as fp
    except Exception as exc:  # noqa: BLE001
        print('JP compat: emblem apply wrapper skipped (%r)' % (exc,), flush=True)
        return

    def _wrap_apply_fn(inner):
        def _apply_emblem_setting_safe(plaintext, spec, _fn=inner):
            return _fn(_normalize_emblem_setting_plaintext(plaintext, fp), spec)
        _apply_emblem_setting_safe._jp_emblem_apply_wrapped = True
        return _apply_emblem_setting_safe

    wrapped_any = False
    orig_fp_apply = getattr(fp, 'apply_emblem_setting', None)
    if callable(orig_fp_apply) and not getattr(orig_fp_apply, '_jp_emblem_apply_wrapped', False):
        fp.apply_emblem_setting = _wrap_apply_fn(orig_fp_apply)
        wrapped_any = True

    try:
        import ffbe_pipeline as pl
    except Exception:  # noqa: BLE001
        pl = None

    if pl is not None:
        pl_apply = getattr(pl, 'apply_emblem_setting', None)
        if callable(pl_apply) and not getattr(pl_apply, '_jp_emblem_apply_wrapped', False):
            if pl_apply is orig_fp_apply and getattr(fp.apply_emblem_setting, '_jp_emblem_apply_wrapped', False):
                pl.apply_emblem_setting = fp.apply_emblem_setting
            else:
                pl.apply_emblem_setting = _wrap_apply_fn(pl_apply)
            wrapped_any = True

        for seq_name in ('PIPELINE', 'STEPS'):
            seq = getattr(pl, seq_name, None)
            if not seq:
                continue
            for step in seq:
                if getattr(step, 'key', None) != 'apply_emblem_setting':
                    continue
                step_call = getattr(step, 'call', None)
                if not callable(step_call) or getattr(step_call, '_jp_emblem_apply_wrapped', False):
                    continue

                def _step_apply_emblem_safe(ctx, _inner_step=step_call):
                    orig_pt = getattr(ctx, 'plaintext', None)
                    patched_pt = _normalize_emblem_setting_plaintext(orig_pt, fp)
                    if patched_pt is orig_pt or patched_pt == orig_pt:
                        return _inner_step(ctx)
                    try:
                        ctx.plaintext = patched_pt
                    except (AttributeError, TypeError):
                        class _CtxProxy:
                            __slots__ = ('_ctx', 'plaintext')

                            def __init__(self, c, pt):
                                self._ctx = c
                                self.plaintext = pt

                            def __getattr__(self, name):
                                return getattr(self._ctx, name)

                        return _inner_step(_CtxProxy(ctx, patched_pt))
                    try:
                        return _inner_step(ctx)
                    finally:
                        ctx.plaintext = orig_pt

                _step_apply_emblem_safe._jp_emblem_apply_wrapped = True
                step.call = _step_apply_emblem_safe
                wrapped_any = True

    if wrapped_any:
        print('JP compat: apply_emblem_setting 9Tbns0eI normalization enabled', flush=True)


def install(server):
    if id(server) in _INSTALLED_SERVERS:
        return
    _INSTALLED_SERVERS.add(id(server))
    import ffbe_player as fp
    import ffbe_pipeline as pl
    flags = {g: TAB_FLAGS[tab] for g, tab, _ in GROUPS}
    names = {g: n for g, _, n in GROUPS}
    v021_overlay = _v021_sp_challenge_overlay()

    _sp_tables_cache = {}
    _orig_sp_challenge_tables = fp.sp_challenge_tables

    def _cached_sp_challenge_tables():
        key = getattr(fp, 'MST_DIR', '')
        cached = _sp_tables_cache.get(key)
        if cached is None:
            raw_tables = _orig_sp_challenge_tables()
            groups_copy = {gid: list(rows) for gid, rows in (raw_tables.get('groups') or {}).items()}
            for gid, extra_rows in (v021_overlay.get('by_gid') or {}).items():
                existing = groups_copy.setdefault(gid, [])
                have_qids = {str(r.get(fp.SP_CHALLENGE_ID, '')) for r in existing}
                for row in extra_rows:
                    qid = str(row.get(fp.SP_CHALLENGE_ID, ''))
                    if qid and qid not in have_qids:
                        existing.append(dict(row))
                        have_qids.add(qid)
            cached = dict(raw_tables, groups=groups_copy)
            _sp_tables_cache[key] = cached
        return cached

    fp.sp_challenge_tables = _cached_sp_challenge_tables
    pl.sp_challenge_tables = _cached_sp_challenge_tables

    # Enhance _quest_index with v0.2.1 overlay rows + Korean '1턴' single-turn chain matcher.
    _orig_quest_index = fp._quest_index
    _v021_index_applied = [False]

    def _v021_quest_index():
        idx = _orig_quest_index()
        if not _v021_index_applied[0]:
            # Inject any v0.2.1 rows not yet present in F_SP_CHALLENGE_MST.ndjson
            for row in v021_overlay.get('rows') or ():
                qid = str(row.get('V36ygRYs', ''))
                if not qid:
                    continue
                if qid not in idx:
                    spec_str = str(row.get('Pzn5h0Ga', ''))
                    cond, _, param = spec_str.partition(':')
                    try:
                        mx = int(row.get('oz5Vt6AR', 0) or 0)
                    except (TypeError, ValueError):
                        mx = 0
                    idx[qid] = {
                        'family': 'spchallenge',
                        'schedule': str(row.get('zF6QIY2r', '')),
                        'cond': cond,
                        'param': param.strip(),
                        'max': mx,
                    }
                meta = idx[qid]
                if meta.get('cond') in ('24', '25'):
                    title = str(row.get('G4L0YIB2') or '').lower()
                    is_elem = meta.get('cond') == '25' or 'element chain' in title or '엘리먼트 체인' in title
                    scope = (
                        'turn' if any(s in title for s in ('1 turn', 'one turn', '1ターン', '１ターン', '1턴')) else
                        'battle' if 'in a quest' in title else 'total'
                    )
                    meta['chain'] = ('element' if is_elem else 'all', scope)
            # Also upgrade any already-loaded F_SP_CHALLENGE_MST rows whose Korean title says '1턴'
            tables_groups = _cached_sp_challenge_tables().get('groups') or {}
            for rows in tables_groups.values():
                for row in rows:
                    qid = str(row.get('V36ygRYs', ''))
                    meta = idx.get(qid)
                    if meta and meta.get('cond') in ('24', '25'):
                        title = str(row.get('G4L0YIB2') or '').lower()
                        if '1턴' in title:
                            cur_chain = meta.get('chain')
                            kind_c = cur_chain[0] if isinstance(cur_chain, tuple) and cur_chain else ('element' if meta['cond'] == '25' else 'all')
                            meta['chain'] = (kind_c, 'turn')
            _v021_index_applied[0] = True
        return idx

    fp._quest_index = _v021_quest_index
    if hasattr(pl, '_quest_index'):
        pl._quest_index = _v021_quest_index

    _orig_quest_reward = fp._quest_reward

    def _v021_quest_reward(quest_id: str) -> list:
        rew = _orig_quest_reward(quest_id)
        if rew:
            return rew
        row = (v021_overlay.get('by_qid') or {}).get(str(quest_id))
        if row and row.get('dX6cor8j'):
            return _parse_sp_reward_string(row['dX6cor8j'])
        return []

    fp._quest_reward = _v021_quest_reward

    def sp_challenge_picked():
        if fp.State.player is None:
            return []
        groups = fp.sp_challenge_tables()['groups']
        wanted = [g for g, _, _ in GROUPS]
        # The window's rotation groups ride the same selection, so the list, the claim echo and the home
        # badges (NI12Hvxy/WS1g0ECn) all speak about one group set.
        wanted += [g for g in sorted(_rotation_group_set(), key=lambda x: int(x) if x.isdigit() else 0)
                   if g not in wanted]
        picked = [(g, groups[g]) for g in wanted if groups.get(g)]
        missing = [g for g in wanted if not groups.get(g)]
        if missing:
            print('JP compat: sp challenge groups missing from F_SP_CHALLENGE_MST: ' + ','.join(missing), flush=True)
        return picked

    original_serve, original_claim, original_progress = fp.serve_sp_challenge, fp.claim_sp_challenge, fp.apply_progress

    def _format_schedule_row(row, gid, w_start_s, w_end_s, now_s, year_s, rot=None, rot_start_s=None, rot_end_s=None):
        rot = _rotation_group_set() if rot is None else rot
        if gid in flags:
            row[DISP_TYPE], row[RESET_TYPE], row[PERSISTENT] = flags[gid]
        elif gid in rot:                        # event tab flags, same as 5572
            row[DISP_TYPE], row[RESET_TYPE], row[PERSISTENT] = TAB_FLAGS['event']
        if gid in REGULAR:      # the period shown is the 12-hour reset window
            row[START], row[END], row[REWARD_LIMIT] = w_start_s, w_end_s, w_end_s
        elif gid in rot:        # the period shown is the rotation window
            if rot_start_s is None or rot_end_s is None:
                rs, re_ = _rotation_window()[1:]
                rot_start_s, rot_end_s = _fmt(rs), _fmt(re_)
            row[START], row[END], row[REWARD_LIMIT] = rot_start_s, rot_end_s, rot_end_s
        else:
            row[START], row[END], row[REWARD_LIMIT] = now_s, year_s, year_s
        if not row.get(NAME):
            row[NAME] = names.get(gid) or (ROTATION_NAME % gid if gid in rot else None) or ('퀘스트 ' + gid)

    def _build_sp_schedules_and_statuses():
        player = fp.State.player
        was_reset = reset_regular(player)
        picked = sp_challenge_picked()
        if not picked:
            return [], [], was_reset
        w_start, w_end = _window_bounds()
        rot, rot_bounds = _rotation_group_set(), _rotation_window()[1:]
        counters = ((player.data.get('quest_progress') or {}).get('counters') or {}) if player is not None else {}
        if not was_reset and player is not None:
            try:
                c_sum = sum(int(v) for v in counters.values() if isinstance(v, (int, float)) or str(v).lstrip('-').isdigit())
            except Exception:
                c_sum = id(counters)
            cleared_cnt = len((player.data.get('progress') or {}).get('cleared_missions') or ())
            roster = player.data.get('roster') or ()
            roster_sig = tuple(sorted(
                (str(u.get('master_id') or ''), int(u.get('level') or 0), int(u.get('nv_ex_level') or 0))
                for u in roster
            ))
            sub_skills = (player.data.get('exvius_sublimation') or {}).get('skills') or {}
            sub_sig = tuple(sorted(
                (str(k), str(v))
                for sk in sub_skills.values() if isinstance(sk, dict)
                for k, v in sk.items()
            ))
            ckey = (w_start, rot_bounds, len(counters), c_sum, cleared_cnt, roster_sig, sub_sig)
            cached = getattr(player, '_jp_sp_badge_cache', None)
            if cached is not None and cached[0] == ckey:
                return cached[1], cached[2], False
        else:
            ckey = None
        index = fp._quest_index()
        now = time.time()
        w_start_s, w_end_s = _fmt(w_start), _fmt(w_end)
        r_start_s, r_end_s = _fmt(rot_bounds[0]), _fmt(rot_bounds[1])
        now_s, year_s = _fmt(now), _fmt(now + 365 * 86400)
        schedules, statuses = [], []
        for i, (gid, rows) in enumerate(picked):
            sched_id = fp.sp_schedule_id(gid)
            sched_row = {
                fp.SP_SCHEDULE_ID: sched_id,
                GROUP: gid,
                fp.SP_SWITCH_INFO: '',
                fp.SP_DISP_ORDER: str(i),
            }
            _format_schedule_row(sched_row, gid, w_start_s, w_end_s, now_s, year_s, rot, r_start_s, r_end_s)
            schedules.append(sched_row)
            n = 0
            for q in rows:
                qid = str(q.get(fp.SP_CHALLENGE_ID, ''))
                if not qid:
                    continue
                meta = index.get(qid) or {}
                mx = int(meta.get('max') or 0)
                done = fp.player_progress(qid, meta)
                claimed = player.progress_value(fp._progress_key('claimed', gid, qid))
                if done and mx and done >= mx and not claimed:
                    n += 1
            statuses.append({
                fp.SP_SCHEDULE_ID: sched_id,
                GROUP: gid,
                fp.SP_REWARD_COUNT: str(n),
                fp.SP_IS_NEW: '0',
            })
        if player is not None and ckey is not None:
            player._jp_sp_badge_cache = (ckey, schedules, statuses)
        return schedules, statuses, was_reset

    def serve_sp_challenge(spec, reply_id):
        if reply_id == fp.SP_CHALLENGE_REQUEST:
            reset_regular(fp.State.player)
        out = original_serve(spec, reply_id)
        if not isinstance(out, dict) or not isinstance(out.get(SCHEDULE_TAG), list):
            return out
        w_start, w_end = _window_bounds()
        rot, rot_bounds = _rotation_group_set(), _rotation_window()[1:]
        now = time.time()
        w_start_s, w_end_s = _fmt(w_start), _fmt(w_end)
        r_start_s, r_end_s = _fmt(rot_bounds[0]), _fmt(rot_bounds[1])
        now_s, year_s = _fmt(now), _fmt(now + 365 * 86400)
        for row in out[SCHEDULE_TAG]:
            if not isinstance(row, dict):
                continue
            _format_schedule_row(row, str(row.get(GROUP, '')), w_start_s, w_end_s, now_s, year_s, rot, r_start_s, r_end_s)
        if TICKER_TAG in out:
            out[TICKER_TAG] = []
        return out

    def claim_sp_challenge(spec, reply_id, plaintext=None):
        if reply_id == fp.SP_CHALLENGE_CLAIM_REQUEST:
            reset_regular(fp.State.player)
        out = original_claim(spec, reply_id, plaintext)
        player = fp.State.player
        if reply_id != fp.SP_CHALLENGE_CLAIM_REQUEST or player is None or getattr(player, 'mode', '') == 'frozen':
            return out
        # Award panel full-clear bonus (9/9 claimed) for converted Rookie & 5th Anniversary panels (91001..91006).
        full_clear_map = v021_overlay.get('full_clear') or {}
        if full_clear_map:
            tables_groups = fp.sp_challenge_tables().get('groups') or {}
            extra_granted = []
            for gid, reward_str in full_clear_map.items():
                bonus_key = fp._progress_key('claimed_full', gid, 'all')
                if player.progress_value(bonus_key):
                    continue
                g_rows = tables_groups.get(gid) or ()
                if not g_rows:
                    continue
                qids = [str(r.get(fp.SP_CHALLENGE_ID, '')) for r in g_rows if r.get(fp.SP_CHALLENGE_ID)]
                if qids and all(player.progress_value(fp._progress_key('claimed', gid, qid)) for qid in qids):
                    rewards = _parse_sp_reward_string(reward_str)
                    creditable = [r for r in rewards if player._can_credit(r)]
                    if creditable:
                        credited = player._grant_items(creditable)
                        if credited:
                            player.bump_progress(bonus_key, 1, cap=1, what=f'panel full clear {gid}')
                            extra_granted.extend(credited)
                            title = names.get(gid) or ('패널 ' + gid)
                            try:
                                player.deliver_mail(
                                    title + ' 전체 달성 보상', [],
                                    message=f'{title} {len(qids)}/{len(qids)} 전체 달성 보상이 인벤토리에 지급되었습니다.',
                                )
                            except Exception:  # noqa: BLE001
                                pass
            if extra_granted and isinstance(out, dict):
                player.dirty = True
                out = dict(out)
                out = _project_reward_groups_to_reply(player, extra_granted, out)
        return out

    def apply_progress(spec, reply_id, plaintext=None):
        reset_regular(fp.State.player)      # before scoring, so a new window's first clears are kept
        return original_progress(spec, reply_id, plaintext)

    _SP_MASTER_CACHE = {'mst_dir': None, 'class_up': None, 'sub_adj': None, 'family': {}}

    def _ensure_sp_master_cache():
        import player_state as ps
        mst_dir = getattr(ps, 'MST_DIR', '')
        if _SP_MASTER_CACHE['mst_dir'] != mst_dir or _SP_MASTER_CACHE['class_up'] is None:
            cup = ps._load_ndjson('F_UNIT_CLASS_UP_MST.ndjson', '3HriTp6B')
            _SP_MASTER_CACHE['class_up'] = {str(k): str(v.get('t74crqAL') or '') for k, v in cup.items()}
            rec = ps._load_ndjson('F_SUBLIMATION_RECIPE_MST.ndjson', 'SJ56uhz2')
            adj = {}
            for r in rec.values():
                bef, aft = str(r.get('hxu12ZFS') or ''), str(r.get('Q1n9iYgz') or '')
                if bef and aft:
                    adj.setdefault(bef, []).append(aft)
            _SP_MASTER_CACHE['sub_adj'] = adj
            _SP_MASTER_CACHE['family'] = {}
            _SP_MASTER_CACHE['mst_dir'] = mst_dir

    def _unit_class_up_family(unit_id):
        _ensure_sp_master_cache()
        uid = str(unit_id)
        fam = _SP_MASTER_CACHE['family'].get(uid)
        if fam is None:
            cup = _SP_MASTER_CACHE['class_up']
            seen = [uid]
            seen_set = {uid}
            cur = uid
            while cur in cup:
                nxt = cup[cur]
                if not nxt or nxt in seen_set:
                    break
                seen.append(nxt)
                seen_set.add(nxt)
                cur = nxt
            fam = frozenset(seen)
            _SP_MASTER_CACHE['family'][uid] = fam
        return fam

    def _sublimation_level(root_id, current_id):
        _ensure_sp_master_cache()
        root_s, cur_s = str(root_id), str(current_id)
        if cur_s == root_s:
            return 1
        adj = _SP_MASTER_CACHE['sub_adj']
        queue = [(root_s, 0)]
        visited = {root_s}
        while queue:
            node, depth = queue.pop(0)
            if depth >= 10:
                continue
            for nxt in adj.get(node, ()):
                if nxt == cur_s:
                    return depth + 2
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append((nxt, depth + 1))
        return 0

    def _mission_aliases(mid_str: str) -> set:
        out_set = {str(mid_str)}
        try:
            import jp_battle_source as _jbs
            rm = _jbs._load_gl_remap()
            if mid_str in rm['mission_orig_to_new']:
                out_set.add(rm['mission_orig_to_new'][mid_str])
            if mid_str in rm['mission_new_to_orig']:
                out_set.add(rm['mission_new_to_orig'][mid_str])
        except Exception:  # noqa: BLE001
            pass
        return out_set

    orig_player_progress = fp.player_progress
    _in_cond65 = set()

    def player_progress(quest_id, meta):
        stored = orig_player_progress(quest_id, meta)
        player = fp.State.player
        if player is None or not meta:
            return stored
        code = str(meta.get('cond') or '')
        param = str(meta.get('param') or '').strip()
        cleared_set = {str(m) for m in ((player.data.get('progress') or {}).get('cleared_missions') or ())}

        if code in ('15', '42') and param and param != '*':
            targets = [p.strip() for p in param.split('@') if p.strip()]
            if targets:
                matched = sum(1 for t in targets if _mission_aliases(t) & cleared_set)
                if matched > 0:
                    mx_val = int(meta.get('max') or 0)
                    stored = max(stored, 1 if mx_val == 1 else matched)
        elif code == '65' and param:
            if ':' in param:
                # Group-clear count: 65:<sched_id>:<target_gid> (e.g. 65:55720:5572, 65:15010:1501)
                target_gid = param.rsplit(':', 1)[-1].strip()
                if target_gid and target_gid not in _in_cond65:
                    _in_cond65.add(target_gid)
                    try:
                        g_rows = (fp.sp_challenge_tables().get('groups') or {}).get(target_gid) or ()
                        idx = fp._quest_index()
                        done_cnt = 0
                        for q in g_rows:
                            sub_qid = str(q.get(fp.SP_CHALLENGE_ID, ''))
                            if not sub_qid or sub_qid == str(quest_id):
                                continue
                            sub_meta = idx.get(sub_qid) or {}
                            if str(sub_meta.get('cond') or '') == '65':
                                continue
                            if player.progress_value(fp._progress_key('claimed', target_gid, sub_qid)):
                                done_cnt += 1
                            else:
                                sub_mx = int(sub_meta.get('max') or 0)
                                if sub_mx and player_progress(sub_qid, sub_meta) >= sub_mx:
                                    done_cnt += 1
                        stored = max(stored, done_cnt)
                    finally:
                        _in_cond65.discard(target_gid)
            else:
                # GL mission-clear targets: 65:<mid> or 65:<mid1>@<mid2> (honoring gl_remap served/orig IDs)
                targets = [p.strip() for p in param.split('@') if p.strip()]
                if targets:
                    matched = sum(1 for t in targets if _mission_aliases(t) & cleared_set)
                    if matched > 0:
                        stored = max(stored, matched)
        elif code == '79' and param.isdigit():
            if _mission_aliases(param) & cleared_set:
                stored = max(stored, 1)
        elif code == '54' and param.isdigit():
            fam = _unit_class_up_family(param)
            best = max((int(u.get('nv_ex_level') or 0) for u in (player.data.get('roster') or [])
                        if str(u.get('master_id') or '') in fam), default=0)
            stored = max(stored, best)
        elif code == '60' and param.isdigit():
            import player_state as ps
            fam = _unit_class_up_family(param)
            for u in (player.data.get('roster') or []):
                mid = str(u.get('master_id') or '')
                if mid in fam and int((ps.unit_mst(mid) or {}).get('JPW8Vs40') or 0) > 0:
                    stored = max(stored, 1)
                    break
        elif code == '63' and param.isdigit():
            fam = _unit_class_up_family(param)
            best = max((int(u.get('level') or 0) for u in (player.data.get('roster') or [])
                        if str(u.get('master_id') or '') in fam), default=0)
            stored = max(stored, best)
        elif code == '62' and param.isdigit():
            skills_map = (player.data.get('exvius_sublimation') or {}).get('skills') or {}
            best = 0
            for unit_skills in skills_map.values():
                if isinstance(unit_skills, dict) and param in unit_skills:
                    best = max(best, _sublimation_level(param, unit_skills[param]))
            stored = max(stored, best)
        mx = int(meta.get('max') or 0)
        return min(mx, stored) if mx else stored

    player_progress._jp_compat_wrapped = True
    fp.sp_challenge_picked = sp_challenge_picked
    if not getattr(fp.player_progress, '_jp_compat_wrapped', False):
        fp.player_progress = player_progress
    if hasattr(pl, 'player_progress') and not getattr(pl.player_progress, '_jp_compat_wrapped', False):
        pl.player_progress = player_progress
    for mod in (fp, pl):
        mod.serve_sp_challenge = serve_sp_challenge
        mod.claim_sp_challenge = claim_sp_challenge
        mod.apply_progress = apply_progress
    print('JP compat: sp challenge groups %d (5 tabs: regular/event/beginner/permanent/character), names, ticker cleared, regular reset every %dh (utc offset %ds, window %s)'
          % (len(GROUPS), RESET_HOURS, _utc_offset(), _window()), flush=True)
    install_unit_mix_batch(server)
    install_story_switches(server)
    install_scene_waves(server)
    install_field_treasures(server)
    install_jp_nv_vision_card_guard(server)
    install_harvest_points(server)
    install_quest_info(server)
    install_dictionary(server)
    install_resource_all(server)
    install_map_event_resources(server)
    install_encount(server)
    try:
        import jp_battle_source
        jp_battle_source.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP battle source guards NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_glance_castle
        jp_glance_castle.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP glance castle monster repair NOT installed (%r)' % (exc,), flush=True)
    install_skill_names(server)
    install_shop(server)
    install_stores(server)
    install_slot_expansion(server)
    install_events(server)
    install_collapsed_missions(server)
    install_dungeon_key_drops(server)
    install_steal_rewards(server)
    install_challenge_item_sync(server)
    install_v021_gl_events(server)
    install_esper_switch_fix(server)
    import jp_login_bonus
    jp_login_bonus.install(server)
    # Chamber of Seals (封印の間): the 0xkoNP8U rows SealUtil::getTabMap reads + one-shot test keys.
    import jp_seal_room
    jp_seal_room.install(server)
    # Dimension-gap survival (차원의 틈새): the SurvivalEventInfo lists SurvivalMissionEntryRequest's empty reply needs.
    import jp_survival
    jp_survival.install(server)
    # Rm (map-type event) mission selection by JP area, not the 영문판 mission type 12.
    install_rm_modes(server)
    # Unit conversion (exeType rules + five-key node), EX awakening no-change answer, warehouse records/rename
    # (rules from the lapis JP server, docs/REPORT_11_LAPIS_HANDLER_COMPARISON.md).
    try:
        import jp_unit_fixes
        jp_unit_fixes.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP unit fixes NOT installed (%r)' % (exc,), flush=True)
    # Requests the engine left unanswered (empty body = client network error): chocobo exploration, transfer
    # code, delete user (refused, save untouched), item world entry/resume/fix with no run, mission break.
    try:
        import jp_missing_handlers
        jp_missing_handlers.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP missing handlers NOT installed (%r)' % (exc,), flush=True)
    # Refused awakening (★/NV/NV+) and unit fusion: answer with an unchanged result node and give fusion
    # materials back, instead of an empty body or the full unit list (lapis unit.py _refused_safely/_restore).
    try:
        import jp_unit_refusals
        jp_unit_refusals.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP unit refusals NOT installed (%r)' % (exc,), flush=True)
    # Units with several LBs (CSV id): without this they are served lb_level 0 and the LB crashes the client.
    try:
        import jp_multi_lb
        jp_multi_lb.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP multi-LB NOT installed (%r)' % (exc,), flush=True)
    # Post-battle LB EXP, TMR (30% chance of +1%) and trust bonus drop (lapis battle_growth.py).
    try:
        import jp_battle_growth
        jp_battle_growth.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP battle growth NOT installed (%r)' % (exc,), flush=True)
    # A story ending sends MissionEnd twice for one mission (main1-4_ED, mission 1110303): the retry must be
    # scored/served like the first clear (result rows, projected counters) without paying the rewards again.
    try:
        import jp_repeat_end
        jp_repeat_end.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP repeat-end NOT installed (%r)' % (exc,), flush=True)
    # Item world (EquipGrow / 武具強化イベント): home banner 64017, area 786 floors, custom equipment (uRZxw78i),
    # party type 4 (m9n5WfZC), ability pool draw/fix, orb recovery potion (shop 24).
    try:
        import jp_equip_grow
        jp_equip_grow.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP equip-grow NOT installed (%r)' % (exc,), flush=True)
    # Dynamic NV / NV+ friend catalog (category browser in FriendSuggestScene, instant accept on request).
    try:
        import jp_friends
        jp_friends.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP friends NOT installed (%r)' % (exc,), flush=True)
    # Chocobo Exploration (探検チョコボ): 5 JP endpoints, UserExploreInfo (2J1wCyhQ), ExploreScheduleMst (w46Zt1MT).
    try:
        import jp_explore
        jp_explore.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP explore NOT installed (%r)' % (exc,), flush=True)
    # Home top-bar features: Monthly Pass (free 30d), Dark Visions (2512), Dark Visions Abyss (2008).
    try:
        import jp_home_features
        jp_home_features.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP home features NOT installed (%r)' % (exc,), flush=True)
    # Reconcile late-appended Vortex 0xkoNP8U rows (e.g. jp_equip_grow area 786 with legacy qnUhs32P='11')
    # to the authoritative v0.2.1 5x5 wire & contiguous order.
    try:
        import jp_event_archive as _jea_post
        if not getattr(fp.serve_event_gate, '_jp_v021_wire_reconciled', False):
            _prev_gate = fp.serve_event_gate
            _active_areas = _jea_post.selected_area_ids()

            def _reconcile_v021_gate_wires(spec, reply_id=None, _inner=_prev_gate):
                out = _inner(spec, reply_id=reply_id)
                if not isinstance(out, dict):
                    return out
                rows = out.get('0xkoNP8U')
                if not isinstance(rows, list) or not rows:
                    return out
                changed = False
                new_rows = []
                for r in rows:
                    if isinstance(r, dict):
                        aid = str(r.get('uv60hgDW') or '')
                        if aid in _active_areas and str(r.get('qnUhs32P') or '') != '5':
                            want_wire = _jea_post.wire_for(aid)
                            want_ord = str(_jea_post.order_for(aid))
                            if want_wire and (r.get('qnUhs32P') != want_wire or str(r.get('3sv5cRfH') or '') != want_ord):
                                r = dict(r)
                                r['qnUhs32P'] = want_wire
                                r['3sv5cRfH'] = want_ord
                                changed = True
                    new_rows.append(r)
                if changed:
                    out = dict(out)
                    out['0xkoNP8U'] = new_rows
                return out

            _reconcile_v021_gate_wires._jp_v021_wire_reconciled = True
            fp.serve_event_gate = _reconcile_v021_gate_wires
            pl.serve_event_gate = _reconcile_v021_gate_wires
    except Exception as exc:  # noqa: BLE001
        print('JP compat: v0.2.1 gate wire reconcile skipped (%r)' % (exc,), flush=True)
    try:
        import jp_parade_rewards
        jp_parade_rewards.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP parade rewards NOT installed (%r)' % (exc,), flush=True)
    # Home-quest (SP challenge) detail WebView: F_URL_MST SP_CHALLENGE_DETAIL_URL posts to
    # `<WEB>/lapis/app/php/web/statics/spChallenge.php`, which the engine had no page for -- 404 and a blank
    # panel on the device (2026-11-20 16:33:19). jp_sp_detail answers it with the served groups' missions.
    try:
        import jp_sp_detail
        jp_sp_detail.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP sp-detail page NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_webviews
        jp_webviews.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP compat: jp_webviews skipped (%r)' % (exc,), flush=True)
    # Arena RbRankingInfoList::removeList(w1, w2) indexes 1-based m_list[w1-1][w2-1]; upstream sets
    # AUTHORED_RB_RANK_SELECTOR = 0, which underflows to (this - 0x18) on term=1 (SIGSEGV). Pin to 1.
    try:
        import exvius_actions as _ea
        import exvius_actions_arena as _eaa
        _eaa.AUTHORED_RB_RANK_SELECTOR = 1
        _orig_rb = _ea.HANDLERS.get('kcW85SfU')
        if callable(_orig_rb) and not getattr(_orig_rb, '_jp_rb_selector_wrapped', False):
            def _rb_ranking_safe(spec, req, _inner=_orig_rb):
                res = _inner(spec, req)
                if isinstance(res, dict) and isinstance(res.get('YQN6zx3R'), list):
                    fixed = []
                    for row in res['YQN6zx3R']:
                        if isinstance(row, dict) and str(row.get('8s9wNSpd') or '0') == '0':
                            row = dict(row)
                            row['8s9wNSpd'] = '1'
                        fixed.append(row)
                    res = dict(res)
                    res['YQN6zx3R'] = fixed
                return res
            _rb_ranking_safe._jp_rb_selector_wrapped = True
            _ea.HANDLERS['kcW85SfU'] = _rb_ranking_safe
        print('JP compat: arena RbRanking selector pinned to 1 (prevents removeList(1,0) SIGSEGV)', flush=True)
    except Exception as exc:  # noqa: BLE001
        print('JP compat: arena RbRanking selector fix skipped (%r)' % (exc,), flush=True)
    _install_colosseum_fixes()
    _install_beast_piece_guard()
    _install_gil_cap_patch()
    install_profile_update(server)
    install_story_units(server)
    import jp_arena
    jp_arena.install()
    import jp_unit_fixes
    jp_unit_fixes.install_brave_shift_persistence()
    _install_groups_fastpath_and_cache()
    install_esper_ore_sell_price()
    install_item_stack_autosell()
    install_emblem_setting_fix()
    # Keep HOME mail (t8TPs6o2 / QB47tpMF.Ei5Kx2Bb) and mission (NI12Hvxy / WS1g0ECn) badges current on every reply.
    import capture_server as cs
    inner_pipeline = cs.reply_pipeline

    def _sync_home_badges(spec, *args, **kwargs):
        out = inner_pipeline(spec, *args, **kwargs)
        reply_id = kwargs.get('reply_id')
        if reply_id is None and args:
            reply_id = args[0]
        if (not isinstance(out, dict) or not out or fp.State.player is None
                or str(reply_id) in (
                    'f8kXGWy0', '5g0vWZFq', 'P6pTz4WA', '75fYdNxq',
                    'X07iYtp5', '2eK5Vkr8', '4rjw5pnv', 'AJhnI37s',
                )):
            return out
        out = dict(out)
        counters = fp.State.player.mail_counters()
        out['t8TPs6o2'] = counters
        home_rows = out.get('QB47tpMF')
        if isinstance(home_rows, list) and home_rows and isinstance(home_rows[0], dict):
            rows = [dict(r) if isinstance(r, dict) else r for r in home_rows]
            rows[0]['Ei5Kx2Bb'] = str((counters[0] if counters else {}).get('sC84jvZH', '0'))
            out['QB47tpMF'] = rows
        schedules, statuses, was_reset = _build_sp_schedules_and_statuses()
        if schedules:
            out[SCHEDULE_TAG] = schedules
            out[fp.SP_CHALLENGE_STATUS_TAG] = statuses
        if was_reset:
            cs.st.save_state()
        return out

    cs.reply_pipeline = _sync_home_badges
    pl.reply_pipeline = _sync_home_badges
    install_vision_card_live_sync(server)
    install_field_character_id(server)
    install_nonempty_reply_guard(server)
    import os as _os
    if _os.environ.get('EXVIUS_DEV_HOT_RELOAD') != '1':
        try:
            _noop = lambda: None
            for _fn in ('warn_if_source_is_newer', 'reload_replies_if_changed', 'reload_season_if_changed'):
                if hasattr(cs, _fn):
                    setattr(cs, _fn, _noop)
                if hasattr(cs, 'st') and hasattr(cs.st, _fn):
                    setattr(cs.st, _fn, _noop)
        except Exception:
            pass
    print('JP compat: HOME mail and mission badges synced on every reply', flush=True)
    try:
        import jp_crash_report
        jp_crash_report.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP compat: crash reporter skipped (%r)' % (exc,), flush=True)


# --- Unit fusion batches (UnitMixRequest UiSC9y8R -> f08du6EW, 2026-11-20) ---------------------------------------
# JP capture `state/requests/20261119T084402_0028.json` sent FOUR rows in one request (one per base unit, each with
# its own material list). The shipped serve_unit_mix reads `rows[0]` only, so three fusions were silently skipped
# (base and materials unchanged). Here: run every row through the shipped handler in order (one row per call keeps
# its own exp/LB/affinity/trust scoring) and serve one reply row per fused base, plus the final player groups.
def install_unit_mix_batch(server):
    import json as _json
    import ffbe_player as fp
    import ffbe_pipeline as pl
    mix_tag = getattr(fp, 'MIX_GROUP', 'f08du6EW')
    orig = fp.serve_unit_mix

    def serve_unit_mix(spec, plaintext=None):
        if getattr(serve_unit_mix, '_in_batch', False):
            return orig(spec, plaintext)
        try:
            req = fp._request_json(plaintext)
        except Exception:                       # bytes/None/malformed: leave the shipped handling alone
            req = None
        rows = req.get(mix_tag) if isinstance(req, dict) else None
        if not isinstance(rows, list) or len(rows) < 2:
            return orig(spec, plaintext)
        replies, latest, fused = [], {}, 0
        serve_unit_mix._in_batch = True
        try:
            for row in rows:
                if not isinstance(row, dict):
                    continue
                one = fp.serve_unit_mix({}, _json.dumps({mix_tag: [row]}))
                if not isinstance(one, dict):
                    continue
                got = one.get(mix_tag)
                if isinstance(got, list) and got:
                    replies.extend(got)
                    fused += 1
                latest = {k: v for k, v in one.items() if k != mix_tag}
        finally:
            serve_unit_mix._in_batch = False
        if not fused:
            return orig(spec, plaintext)        # every row refused: the shipped answer for the first one
        out = dict(spec) if isinstance(spec, dict) else {}
        out.update(latest)                      # the player groups of the LAST fusion (final roster/inventory)
        out[mix_tag] = replies
        print('JP compat: unit mix fused %d/%d row(s) from one request' % (fused, len(rows)), flush=True)
        return out

    fp.serve_unit_mix = serve_unit_mix
    pl.serve_unit_mix = serve_unit_mix
    print('JP compat: unit fusion handles every row of a batch request', flush=True)


# --- Treasure chests (2026-11-09) --------------------------------------------------------------------------------
# exvius_field_treasures.serve attaches ALL 2,667 Global chest rows (FieldTreasureMstResponse pDFgB3i0) to the login,
# world, home and resource-load replies. The JP 「보물상자 획득 현황」 screen (TreasureChestObtainStateScene::
# setTreasureChestCount) shows the CURRENT town/dungeon and counts every row it was given (Mitra read 0/1923, 0/377,
# 0/128), and the 宝箱 badge (MapEventUtils::getTreasureChestTotalUnopenCount) counted them all (99+).
# JP: on the resource load of a place (jnw49dUq, mission id = town or mission) serve only that place's chests; other
# replies carry no chest list, so the client keeps the last place's list. A chest belongs to a place when the
# catalogue names the town or mission, its map file is one of the town's maps, or (no location recorded) its 7-digit
# id starts with the 4-digit town id (1101013 = Mitra; ids follow that rule in 455 of 470 town-tagged rows).
_EXP_FIX = None


def _exploration_fix():
    global _EXP_FIX
    if _EXP_FIX is None:
        import json as _json, os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_exploration_fix.json')
        try:
            with open(p, encoding='utf-8') as fh:
                _EXP_FIX = _json.load(fh)
        except Exception:
            _EXP_FIX = {}
    return _EXP_FIX


TREASURE_GROUP, RESOURCE_LOAD = 'pDFgB3i0', 'jnw49dUq'
_PLACE = {}    # the last place served a chest list (town 4 digits / mission 7-8 digits)

_DRAGON_KING_MIDS = (
    '1920101', '1920201', '1920301', '1920401',
    '1920501', '1920601', '1920701', '1920801',
)
_DRAGON_KING_MID_SET = frozenset(_DRAGON_KING_MIDS)
_DRAGON_KING_EPHEMERAL_SWITCHES = (
    '10164002', '10165003', '10166003', '10167003',
    '10168003', '10169003', '10170003',
)
_DRAGON_KING_SCENARIO_DROPS = tuple(
    {
        'ja07xgLF': f'1920{i}01',
        '2fY1IomW': str(192080137 + i),
        'Z0EN6jSh': '1',
        'xqartN26': '407031005',
        '6Yc4RkdM': '1',
        '9BetM2Ds': '20:106210100:1:100',
        'MZn8LC6H': '',
        'g4voc2Aw': '',
        'Vf5DGw07': '',
    }
    for i in range(1, 8)
)
_DRAGON_KING_CARRY_WATCH = ('106210100', '106000100', '106100100')

_BLUE_ORB_EXPLORATION_MIDS = frozenset((
    '15999902', '21010101', '21010102', '21010103', '21010104', '21010202',
))


def _scenario_drop_row(ja07xgLF: str, battle_group: str, monster_id: str, drop_csv: str) -> dict:
    return {
        'ja07xgLF': ja07xgLF,
        '2fY1IomW': battle_group,
        'Z0EN6jSh': '1',
        'xqartN26': monster_id,
        '6Yc4RkdM': '1',
        '9BetM2Ds': drop_csv,
        'MZn8LC6H': '',
        'g4voc2Aw': '',
        'Vf5DGw07': '',
    }


_BLUE_ORB_SCENARIO_DROPS = (
    # 15999902 거고래의 시련 (Bismarck)
    _scenario_drop_row('15999902', '159999021', '403201103', '20:360005400:20:100'),
    # 21010202 괴조의 시련 (Garuda)
    _scenario_drop_row('22010102', '210104020', '302161001', '20:360005400:20:100'),
    # 21010101 봉인된 탑 1층 (floor exit boss 4 variants)
    *(_scenario_drop_row(str(jid), '210102014', '312055000', '20:360005400:20:100') for jid in range(21010112, 21010117)),
    # 21010102 봉인된 탑 2층 (floor exit boss 5)
    _scenario_drop_row('21010207', '210101015', '406054001', '20:360005400:20:100'),
    # 21010103 봉인된 탑 3층 (floor exit boss 4)
    _scenario_drop_row('21010304', '210103014', '307217000', '20:360005400:20:100'),
    # 21010104 봉인된 탑 4층 (floor exit boss 4 area-effect variants)
    *(_scenario_drop_row(str(jid), '210104010', '401233000', '20:360005400:20:100') for jid in (21010416, *range(21010461, 21010467))),
    *(_scenario_drop_row(str(jid), '210104011', '401238000', '20:360005400:20:100') for jid in (21010417, *range(21010467, 21010473))),
    *(_scenario_drop_row(str(jid), '210104009', '401235000', '20:360005400:20:100') for jid in (21010418, *range(21010473, 21010479))),
)


def _clear_dragon_king_ephemeral_switches(player):
    """Clear the 7 ephemeral Shadow Bahamut boss flags (type 103) between Dragon King runs."""
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return False
    import player_state as ps
    changed = False
    for sid in _DRAGON_KING_EPHEMERAL_SWITCHES:
        pos = ps.switch_position(sid)
        if not pos:
            continue
        stype, idx = str(pos[0]), int(pos[1])
        bits = player.switches.get(stype)
        if bits and idx in bits:
            bits.discard(idx)
            changed = True
    if changed:
        player.switches.setdefault('103', set())
        player.dirty = True
    return changed


def _sync_bahamut_1star(player):
    """Grant Bahamut 1★ (esper_id=15) + switch 82015100 once 82015101 (1★ defeat) is earned.

    183010800/map.bin has normal map exits (0x43 @0x5b95, @0xf87c) and Zones 2-7 have Tent exits,
    so 1920801 can clear (setting 10171100) without defeating Bahamut. Only 183030101_event.bin
    (@0x1401) sets switch 82015101 (type 822, idx 2) upon defeating 1★ Bahamut.
    """
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return False
    import player_state as ps
    earned = (
        _has_mission_switch(ps, player, '82015101')
        or _has_mission_switch(ps, player, '82015100')
        or _has_mission_switch(ps, player, '82015200')
        or _has_mission_switch(ps, player, '82015300')
    )
    if not earned:
        return False
    changed = False
    if not player.owns_beast(15):
        if player.grant_beast(15, rarity=1, level=1) is not None:
            changed = True
    pos = ps.switch_position('82015100')
    if pos and int(pos[1]) not in (player.switches.get(str(pos[0])) or ()):
        player.grant_switch(*pos)
        changed = True
    if changed:
        player.dirty = True
    return changed


def _norm_cpk_name(name, with_ext=True):
    s = str(name or '').strip()
    if not s:
        return ''
    if with_ext:
        return s if s.endswith('.cpk') else (s + '.cpk')
    return s[:-4] if s.endswith('.cpk') else s


def _extract_request_loc_and_cpks(plaintext, with_ext=True):
    """Extract location id (town/mission) and normalized CPK names/stems from a jnw49dUq request."""
    import json as _json
    from player_state import _load_ndjson

    loc, cpks = '', set()
    try:
        req = _json.JSONDecoder().raw_decode(plaintext)[0] if plaintext else {}
    except (ValueError, TypeError):
        req = {}
    if not isinstance(req, dict):
        req = {}
    for group, key in (('1zTjkp5B', '6uIYE15X'), ('jQsE54Iz', 'qo3PECw6')):
        rows = req.get(group)
        if isinstance(rows, list) and rows and isinstance(rows[0], dict) and rows[0].get(key):
            loc = str(rows[0][key])
            break
    try:
        maps = _load_ndjson('F_RESOURCE_MAP_MST.ndjson', 'Nnb20keZ')
        res_mst = _load_ndjson('F_RESOURCE_MST.ndjson', '9ZCEWn0z')
        for r in req.get('XTz8dp5A') or []:
            f = _norm_cpk_name((maps.get(str((r or {}).get('Nnb20keZ') or '')) or {}).get('pJ56sAEo'), with_ext=with_ext)
            if f:
                cpks.add(f)
        if len(loc) == 4:
            trow = _load_ndjson('F_TOWN_MST.ndjson', 'Gh92V3Tx').get(loc) or {}
            for rid in str(trow.get('q4f9IdMs') or '').split(','):
                f = _norm_cpk_name((maps.get(rid.strip()) or {}).get('pJ56sAEo'), with_ext=with_ext)
                if f:
                    cpks.add(f)
        elif len(loc) >= 7:
            mrow = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6').get(loc) or {}
            for rid in str(mrow.get('q4f9IdMs') or '').split(','):
                rid = rid.strip()
                if not rid:
                    continue
                for tbl in (maps, res_mst):
                    f = _norm_cpk_name((tbl.get(rid) or {}).get('pJ56sAEo'), with_ext=with_ext)
                    if f:
                        cpks.add(f)
    except Exception:
        pass
    return loc, cpks


def install_jp_nv_vision_card_guard(server=None):
    """Ensure every NV unit's bonus Vision Card exists in JP F_VISION_CARD_MST (avoid UnitGetScene SIGSEGV)."""
    import json as _json
    import os
    import player_state as _ps

    player = getattr(getattr(server, 'State', None), 'player', None)
    if player is None:
        try:
            import ffbe_player as _fp
            player = _fp.State.player
        except Exception:
            player = None
    if player is not None and isinstance(getattr(player, 'data', None), dict):
        repaired = 0
        for row in (player.data.get('vision_cards') or ()):
            if isinstance(row, dict) and row.get('vc_id') is not None:
                vc_id = str(row['vc_id'])
                if _ps.vision_card_mst(vc_id) is None:
                    row['vc_id'] = _ps.NV_DEFAULT_VISION_CARD
                    repaired += 1
        if repaired:
            player.dirty = True
            print(f'JP compat: repaired {repaired} invalid Vision Card(s) in save -> {_ps.NV_DEFAULT_VISION_CARD}', flush=True)

    if getattr(_ps.nv_vision_card, '_jp_vc_guard_wrapped', False):
        return

    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(here, 'jp_valid_ids.json'), encoding='utf-8') as fh:
            valid = _json.load(fh)
        conflict_units = frozenset(map(str, valid.get('conflict_units') or ()))
    except OSError:
        conflict_units = frozenset()

    orig_nv_vc = _ps.nv_vision_card

    def guarded_nv_vision_card(unit_id):
        uid = str(unit_id)
        if uid in conflict_units:
            uname = str((_ps.unit_mst(uid) or {}).get('G4L0YIB2') or '')
            if not uname.endswith(' (GL)'):
                return _ps.NV_DEFAULT_VISION_CARD
        vc_id = orig_nv_vc(unit_id)
        if _ps.vision_card_mst(vc_id) is None:
            return _ps.NV_DEFAULT_VISION_CARD
        return vc_id

    guarded_nv_vision_card._jp_vc_guard_wrapped = True
    _ps.nv_vision_card = guarded_nv_vision_card
    print('JP compat: nv_vision_card JP master guard installed', flush=True)


def install_field_treasures(server):
    import json as _json
    import os
    import exvius_field_treasures as ft
    import ffbe_pipeline as pl
    from player_state import _load_ndjson
    original = pl.serve_field_treasures
    fix = _exploration_fix()
    fix_missions = {str(k): [str(x) for x in v] for k, v in (fix.get('mission_treasures') or {}).items()}
    fix_stems = {str(k): [str(x) for x in v] for k, v in (fix.get('stem_treasures') or {}).items()}
    stem_by_tid = {}
    for stem, tids in fix_stems.items():
        for tid in tids:
            stem_by_tid.setdefault(tid, set()).add(stem)
    mid_by_tid = {}
    for rmid, tids in fix_missions.items():
        for tid in tids:
            mid_by_tid.setdefault(tid, set()).add(rmid)

    cat_init = ft.catalogue()
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, 'jp_valid_ids.json'), encoding='utf-8') as fh:
            _valid = _json.load(fh)
        _kinds = {str(k): set(map(str, v)) for k, v in (_valid.get('kinds') or {}).items()}
    except OSError:
        _kinds = {}
    if _kinds:
        drop_tids = []
        for iid, row in cat_init.items():
            rew = str(row.get('rewards') or row.get('reward') or '')
            if not rew:
                continue
            for entry in rew.split(','):
                parts = entry.strip().split(':')
                if len(parts) >= 2 and parts[0] in _kinds and parts[1] not in _kinds[parts[0]]:
                    drop_tids.append(iid)
                    break
        for iid in drop_tids:
            cat_init.pop(iid, None)
        if drop_tids:
            print(f'JP compat: pruned {len(drop_tids)} GL-only field treasure(s)', flush=True)
    for iid, row in cat_init.items():
        s_extra = stem_by_tid.get(str(iid))
        if s_extra:
            res = [str(x) for x in (row.get('resources') or [])]
            for stem in sorted(s_extra):
                if stem not in res and (stem + '.cpk') not in res:
                    res.append(stem)
            row['resources'] = res
        m_extra = mid_by_tid.get(str(iid))
        if m_extra and (row.get('mission') or row.get('missions') or row.get('town') or row.get('towns')):
            old_m = row.pop('mission', None)
            ms = [str(x) for x in (row.get('missions') or [])]
            if old_m and str(old_m) not in ms:
                ms.append(str(old_m))
            for rmid in sorted(m_extra):
                if rmid not in ms:
                    ms.append(rmid)
            row['missions'] = ms

    def belongs(row, loc, files):
        iid = str(row.get('id'))
        towns = [str(x) for x in (row.get('towns') or ([row['town']] if row.get('town') else []))]
        missions = [str(x) for x in (row.get('missions') or ([row['mission']] if row.get('mission') else []))]
        res = set(map(str, row.get('resources') or []))
        if loc in towns or loc in missions or (files & res):
            return True
        return (len(loc) == 4 and len(iid) == 7 and iid.startswith(loc)
                and not towns and not missions and not res)

    import player_state as _ps

    _CARRY_KEYS = ((106100100, 3), (106210100, 1))
    _req_ctx = {'debited': {}, 'refresh_items': False, 'dk_reset_103': False, 'dk_resume_mid': '', 'dk_skip_reset': False}
    dk_treasures = frozenset(tid for m in _DRAGON_KING_MIDS for tid in fix_missions.get(m, ()))

    def _sync_carry_keys(player, refill_keys=True):
        if player is None or player.mode == 'frozen':
            return
        inv = player.data.setdefault('inventory', {})
        old = inv.get('carry_items')
        old_list = old if isinstance(old, list) else []
        clean = []
        used_orders = set()
        seen_ids = set()
        for row in old_list:
            if not isinstance(row, dict):
                continue
            try:
                disp = int(row.get('disp_order', -1))
                iid = int(row.get('item_id', 0))
                cnt = int(row.get('count', 0))
            except (TypeError, ValueError):
                continue
            if not (0 <= disp < 10) or iid <= 0 or disp in used_orders or iid in seen_ids:
                continue
            owned = player.item_count(20, iid)
            cnt = min(cnt, owned)
            if cnt <= 0:
                continue
            used_orders.add(disp)
            seen_ids.add(iid)
            clean.append({'disp_order': disp, 'item_id': iid, 'count': cnt})

        by_id = {r['item_id']: r for r in clean}
        for key_id, default_cap in _CARRY_KEYS:
            mst = _ps.item_mst(key_id) or {}
            try:
                cap = int(mst.get('DnCP52Jk') or default_cap)
            except (TypeError, ValueError):
                cap = default_cap
            if cap <= 0:
                cap = default_cap
            owned = player.item_count(20, key_id)
            want = min(owned, cap) if owned > 0 else 0
            if want <= 0:
                continue
            if key_id in by_id:
                by_id[key_id]['count'] = want if refill_keys else min(by_id[key_id]['count'], want)
            else:
                free_order = next((i for i in range(10) if i not in used_orders), None)
                if free_order is not None:
                    used_orders.add(free_order)
                    entry = {'disp_order': free_order, 'item_id': key_id, 'count': want}
                    clean.append(entry)
                    by_id[key_id] = entry

        clean.sort(key=lambda r: r['disp_order'])
        if clean != old_list:
            inv['carry_items'] = clean
            player.dirty = True

    if not getattr(_ps.PlayerState, '_jp_carry_wrapped', False):
        _orig_groups = _ps.PlayerState.groups
        _orig_apply_to_reply = _ps.PlayerState.apply_to_reply

        def _wrapped_groups(self):
            _sync_carry_keys(self)
            out = _orig_groups(self)
            out['nE7pV2wr'] = self.carry_item_rows()
            return out

        def _wrapped_apply_to_reply(self, spec, reply_id=None):
            rid = str(reply_id or '')
            if rid == 'UM7hA0Zd':
                return spec
            if rid in ('Daud71Hn', '4kA1Ne05'):
                converted = normalize_raid_coins(self)
                if converted > 0:
                    print('JP compat: login/home (%s) converted %d legacy raid coin(s) -> 20:%d'
                          % (rid, converted, COMMON_RAID_COIN_ID), flush=True)
            return _orig_apply_to_reply(self, spec, reply_id=reply_id)

        _ps.PlayerState.groups = _wrapped_groups
        _ps.PlayerState.apply_to_reply = _wrapped_apply_to_reply
        _ps.PlayerState._jp_carry_wrapped = True

    def _parse_carry_entries(request):
        entries = []
        for row in ft._rows(request, 'nE7pV2wr'):
            raw = str(row.get('jsvoa0I2') or '').strip()
            if not raw:
                continue
            for part in raw.split(','):
                part = part.strip()
                if not part:
                    continue
                pieces = part.split(':')
                if len(pieces) < 3:
                    continue
                try:
                    disp = int(pieces[0])
                    iid = int(pieces[1])
                    cnt = int(pieces[2])
                except ValueError:
                    continue
                if 0 <= disp < 10 and iid > 0 and cnt >= 0:
                    entries.append({'disp_order': disp, 'item_id': iid, 'count': cnt})
        return entries

    def _finalize_reply(out, reply_id):
        if not isinstance(out, dict) or ft.State.player is None:
            return out
        if _req_ctx['refresh_items'] or str(reply_id or '') in ('29JRaDbd', 'BSq28mwY', 'jnw49dUq'):
            _sync_carry_keys(ft.State.player)
            out = dict(out)
            out['nE7pV2wr'] = ft.State.player.carry_item_rows()
            if _req_ctx['refresh_items']:
                out['0dNXQa3R'] = ft.State.player.item_rows()
        return out

    def serve(spec, plaintext, reply_id=None):
        _req_ctx['debited'].clear()
        _req_ctx['refresh_items'] = False
        _req_ctx['dk_reset_103'] = False
        _req_ctx['dk_skip_reset'] = False
        # dk_resume_mid is valid ONLY for the immediately following jnw49dUq of that same mid;
        # popping it unconditionally on every request prevents stale survival across unrelated rids.
        _prev_resume_mid = _req_ctx.get('dk_resume_mid', '')
        _req_ctx['dk_resume_mid'] = ''
        req_loc = ''
        req_has_end = False
        if plaintext:
            try:
                _parsed = _json.JSONDecoder().raw_decode(plaintext)[0]
            except (ValueError, TypeError):
                _parsed = None
            if isinstance(_parsed, dict):
                req_has_end = '09HRWXDf' in _parsed
                for _grp, _k in (('1zTjkp5B', '6uIYE15X'), ('jQsE54Iz', 'qo3PECw6')):
                    _rows = _parsed.get(_grp)
                    if isinstance(_rows, list) and _rows and isinstance(_rows[0], dict) and _rows[0].get(_k):
                        req_loc = str(_rows[0][_k])
                        break
        _pl_now = getattr(ft.State, 'player', None)
        if _pl_now is not None:
            _pd = getattr(_pl_now, 'data', None)
            _att_mid = str((((_pd.get('exvius_repeat') or {}).get('attempt') or {}).get('mid')) or '') if isinstance(_pd, dict) else ''
            _is_end = req_has_end or (isinstance(spec, dict) and '09HRWXDf' in spec)
            _rid_s = str(reply_id or '')
            if _rid_s == 'BSq28mwY' and (req_loc in _DRAGON_KING_MID_SET or _att_mid in _DRAGON_KING_MID_SET):
                # Mid-exploration resume: preserve in-run Shadow Bahamut flags across the immediately following jnw49dUq.
                _req_ctx['dk_resume_mid'] = req_loc or _att_mid
                _req_ctx['dk_skip_reset'] = True
            elif _rid_s == RESOURCE_LOAD and req_loc in _DRAGON_KING_MID_SET and _prev_resume_mid == req_loc:
                _req_ctx['dk_skip_reset'] = True
            elif (
                (_rid_s in (RESOURCE_LOAD, '29JRaDbd') and req_loc in _DRAGON_KING_MID_SET)
                or (_is_end and (req_loc in _DRAGON_KING_MID_SET or _att_mid in _DRAGON_KING_MID_SET))
            ):
                if _clear_dragon_king_ephemeral_switches(_pl_now):
                    print('JP compat: reset ephemeral Dragon King boss switches (103) for %s' % (req_loc or _att_mid), flush=True)
                _req_ctx['dk_reset_103'] = True
        out = original(spec, plaintext, reply_id)
        if not isinstance(out, dict) or TREASURE_GROUP not in out:
            return _finalize_reply(out, reply_id)
        out = dict(out)
        if reply_id != RESOURCE_LOAD:
            out.pop(TREASURE_GROUP, None)
            return _finalize_reply(out, reply_id)
        # The JP request names the place in 1zTjkp5B[0].6uIYE15X (town 1101 or a mission id) and lists the
        # resources it loads in XTz8dp5A (Nnb20keZ = F_RESOURCE_MAP ids, e.g. 211201 -> 111020100.cpk).
        loc, files = _extract_request_loc_and_cpks(plaintext, with_ext=False)
        cat = ft.catalogue()
        if loc in _DRAGON_KING_MID_SET:
            # All 8 Dragon King entry points share one seamless 8-zone exploration with 37 field chests.
            keep = set(dk_treasures) & set(cat)
        else:
            keep = {iid for iid, row in cat.items() if belongs(row, loc, files)}
            if len(loc) in (7, 8):
                # One map file serves several missions (111010100.cpk: 飛空艇・甲板 1110100, 土の神殿・探索 1110104,
                # 上位探索 1110105), so the catalogue lists every chest of that file for all of them: the exploration
                # showed 15 = 111010101-103 (deck) + 401-407 + 501-505 (上位探索). A 9-digit/10-digit chest id starts with
                # the mission that owns it (map.bin holds 401-407 in the exploration's sub-maps, 501-505 in others; the
                # Earth Shrine Exploration wiki lists 7 chests). Own chests when there are any; otherwise drop chests
                # numbered after another mission of the same file.
                clen = len(loc) + 2
                own = {iid for iid in keep if len(iid) == clen and iid[:len(loc)] == loc}
                if own:
                    keep = own
                else:
                    keep = {
                        iid for iid in keep
                        if not (len(iid) in (9, 10) and iid[:-2] != loc and iid[:-2] in
                                [str(x) for x in (cat[iid].get('missions') or
                                 ([cat[iid]['mission']] if cat[iid].get('mission') else []))])
                    }
            if loc in fix_missions:
                keep |= set(fix_missions[loc])
        rows = [r for r in out[TREASURE_GROUP] if str(r.get('4tNM5fGC')) in keep]
        out[TREASURE_GROUP] = rows
        _PLACE['loc'] = loc
        print('JP compat: treasure chests for %s: %d of %d' % (loc or '?', len(rows), len(cat)), flush=True)
        return _finalize_reply(out, reply_id)

    pl.serve_field_treasures = serve

    original_credit = ft._credit

    def _wrapped_credit(iid, row):
        credited = original_credit(iid, row)
        if not credited:
            return False
        pos = switch_position(row.get('switch'))
        if pos and pos[0] in ('410', '411'):
            key = '106100100'
            if pos[0] == '410' and _req_ctx['debited'].get(key, 0) > 0:
                _req_ctx['debited'][key] -= 1
            elif ft.State.player is not None and ft.State.player.item_count(20, 106100100) > 0:
                if ft.State.player.spend_item(20, 106100100, 1):
                    _sync_carry_keys(ft.State.player)
                    _req_ctx['refresh_items'] = True
                    print('JP compat: spent 1x 106100100 (Magic Key) for locked chest %s (%s)' % (iid, pos[0]), flush=True)
        return True

    ft._credit = _wrapped_credit

    # exvius_field_treasures._mission_treasures credits a chest only when its "kind:id:count:switch" is in
    # 09HRWXDf.Z7G0yxXe (or R1kg3EBA). JP MissionEndRequest puts each chest under its reward kind's own field
    # (MissionResultInfo: 20 Z7G0yxXe, 21 Mh1BA4uv, 22 30u6XYiB, 23 95JxZzuG, recipes R1kg3EBA): 1110104 sent
    # Mh1BA4uv "21:302000100:1:40002001" (Broadsword chest 111010401), so equipment/materia chests were never
    # credited, their switch stayed off and the chest counted as unopened. Read every kind field.
    original_mt = ft._mission_treasures
    kind_fields = ('Mh1BA4uv', '30u6XYiB', '95JxZzuG')

    def mission_treasures(out, request):
        player = ft.State.player
        if (
            isinstance(request, dict)
            and '09HRWXDf' in request
            and 'nE7pV2wr' in request
            and player is not None
            and player.mode != 'frozen'
        ):
            nodes = ft._rows(request, 'jQsE54Iz')
            mid = str(nodes[0].get('qo3PECw6') or '') if nodes else ''
            _pdata = getattr(player, 'data', None)
            _rep = _pdata.get('exvius_repeat') if isinstance(_pdata, dict) else None
            _att = _rep.get('attempt') if isinstance(_rep, dict) else None
            attempt = _att if isinstance(_att, dict) else {}
            if (
                mid
                and attempt.get('mid') == mid
                and attempt.get('status') == 'completed'
                and attempt.get('normal_rewards_recorded')
                and not attempt.get('carry_settled')
            ):
                entries = _parse_carry_entries(request)
                before = {}
                for row in (player.data.get('inventory') or {}).get('carry_items') or []:
                    if isinstance(row, dict) and row.get('item_id'):
                        iid = int(row['item_id'])
                        before[iid] = before.get(iid, 0) + max(0, int(row.get('count', 0)))
                after = {}
                for row in entries:
                    iid = int(row['item_id'])
                    after[iid] = after.get(iid, 0) + max(0, int(row['count']))
                for iid, b_cnt in before.items():
                    used = max(0, b_cnt - after.get(iid, 0))
                    if used <= 0:
                        continue
                    spend = min(used, player.item_count(20, iid))
                    if spend > 0 and player.spend_item(20, iid, spend):
                        _req_ctx['debited'][str(iid)] = _req_ctx['debited'].get(str(iid), 0) + spend
                        print('JP compat: spent carry item %d x %d on MissionEnd' % (iid, spend), flush=True)
                player.set_carry_items([r for r in entries if r['count'] > 0])
                _sync_carry_keys(player)
                attempt['carry_settled'] = True
                player.dirty = True
                _req_ctx['refresh_items'] = True

        rows = request.get('09HRWXDf') if isinstance(request, dict) else None
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            parts = [str(rows[0].get(k) or '') for k in ('Z7G0yxXe',) + kind_fields]
            joined = ','.join(p for p in parts if p)
            if joined != str(rows[0].get('Z7G0yxXe') or ''):
                request = dict(request)
                request['09HRWXDf'] = [dict(rows[0], Z7G0yxXe=joined)] + rows[1:]
        result = original_mt(out, request)
        if isinstance(request, dict) and '09HRWXDf' in request and player is not None and player.mode != 'frozen':
            before_carry = list((player.data.get('inventory') or {}).get('carry_items') or [])
            _sync_carry_keys(player)
            after_carry = (player.data.get('inventory') or {}).get('carry_items') or []
            if after_carry != before_carry:
                _req_ctx['refresh_items'] = True
            elif isinstance(rows, list) and rows and isinstance(rows[0], dict):
                drop_blob = ','.join(
                    str(rows[0].get(k) or '')
                    for k in ('xF9Sr1a6', 'Z7G0yxXe', 'EWmQy52k', 'R1kg3EBA')
                )
                if any(watch in drop_blob for watch in _DRAGON_KING_CARRY_WATCH):
                    _req_ctx['refresh_items'] = True
        if _req_ctx['refresh_items'] and isinstance(result, dict) and player is not None:
            result = dict(result)
            result['0dNXQa3R'] = player.item_rows()
            result['nE7pV2wr'] = player.carry_item_rows()
        return result

    ft._mission_treasures = mission_treasures

    try:
        import exvius_actions as _ea
        import exvius_actions_expedition as _eae
        _handlers = _ea._all_handlers() if hasattr(_ea, '_all_handlers') else _ea.HANDLERS
        _orig_sw_upd = _handlers.get('Tvq54dx6') or _eae.HANDLERS.get('Tvq54dx6')
        if callable(_orig_sw_upd) and not getattr(_orig_sw_upd, '_jp_carry_sync_wrapped', False):
            def _sw_upd_carry_sync(spec, req):
                res = _orig_sw_upd(spec, req)
                pl_cur = ft.State.player
                if (
                    isinstance(req, dict) and 'nE7pV2wr' in req
                    and isinstance(res, dict) and 'bCf65yoK' not in res
                    and pl_cur is not None and pl_cur.mode != 'frozen'
                ):
                    _sync_carry_keys(pl_cur, refill_keys=False)
                    res = dict(res)
                    res['0dNXQa3R'] = pl_cur.item_rows()
                    res['nE7pV2wr'] = pl_cur.carry_item_rows()
                return res
            _sw_upd_carry_sync._jp_carry_sync_wrapped = True
            _handlers['Tvq54dx6'] = _sw_upd_carry_sync
            _eae.HANDLERS['Tvq54dx6'] = _sw_upd_carry_sync

        _orig_mis_upd = _handlers.get('j5JHKq6S') or _eae.HANDLERS.get('j5JHKq6S')
        if callable(_orig_mis_upd) and not getattr(_orig_mis_upd, '_jp_carry_sync_wrapped', False):
            def _mis_upd_carry_sync(spec, req):
                res = _orig_mis_upd(spec, req)
                pl_cur = ft.State.player
                if (
                    isinstance(req, dict) and 'nE7pV2wr' in req
                    and isinstance(res, dict) and 'bCf65yoK' not in res
                    and pl_cur is not None and pl_cur.mode != 'frozen'
                ):
                    _pdata_cur = getattr(pl_cur, 'data', None)
                    _rm_st = _pdata_cur.get('exvius_rm') if isinstance(_pdata_cur, dict) else None
                    _parade_st = _pdata_cur.get('exvius_parade') if isinstance(_pdata_cur, dict) else None
                    # Skip when RM/Parade snapshot-based carry mode owns carry_items
                    if (
                        (isinstance(_rm_st, dict) and (_rm_st.get('active') or _rm_st.get('run')))
                        or (isinstance(_parade_st, dict) and _parade_st.get('active'))
                    ):
                        return res
                    # Mirror Tvq54dx6 (mission_switch_update) defensive carry validation strictly
                    _carry_rows = req.get('nE7pV2wr')
                    _carry_node = _carry_rows[0] if isinstance(_carry_rows, list) and _carry_rows and isinstance(_carry_rows[0], dict) else None
                    if _carry_node is None:
                        return res
                    entries = []
                    _malformed = False
                    for _tok in filter(None, str(_carry_node.get('jsvoa0I2') or '').split(',')):
                        _parts = _tok.split(':')
                        if len(_parts) != 3 or not all(_p.isdigit() for _p in _parts):
                            _malformed = True
                            break
                        entries.append({'disp_order': int(_parts[0]), 'item_id': int(_parts[1]), 'count': int(_parts[2])})
                    if _malformed or len({r['disp_order'] for r in entries}) != len(entries):
                        return res
                    before = {}
                    for row in (pl_cur.data.get('inventory') or {}).get('carry_items') or []:
                        if isinstance(row, dict) and row.get('item_id'):
                            iid = int(row['item_id'])
                            before[iid] = before.get(iid, 0) + max(0, int(row.get('count', 0)))
                    after = {}
                    for row in entries:
                        iid = int(row['item_id'])
                        after[iid] = after.get(iid, 0) + max(0, int(row['count']))
                    debits = {iid: max(0, b_cnt - after.get(iid, 0)) for iid, b_cnt in before.items()}
                    if (
                        any(after.get(iid, 0) > b_cnt for iid, b_cnt in before.items())
                        or any(iid not in before and cnt > 0 for iid, cnt in after.items())
                        or any(pl_cur.item_count(20, iid) < cnt for iid, cnt in debits.items())
                    ):
                        return res
                    for iid, spend in debits.items():
                        if spend > 0:
                            pl_cur.spend_item(20, iid, spend)
                    pl_cur.set_carry_items([r for r in entries if r['count'] > 0])
                    _sync_carry_keys(pl_cur, refill_keys=False)
                    pl_cur.dirty = True
                    res = dict(res)
                    res['0dNXQa3R'] = pl_cur.item_rows()
                    res['nE7pV2wr'] = pl_cur.carry_item_rows()
                return res
            _mis_upd_carry_sync._jp_carry_sync_wrapped = True
            _handlers['j5JHKq6S'] = _mis_upd_carry_sync
            _eae.HANDLERS['j5JHKq6S'] = _mis_upd_carry_sync
    except Exception:
        pass

    # Dungeon chest switches are per dungeon. F_SWITCH_TYPE_MST: 400 宝箱_ダンジョン, 410 鍵宝箱_ダンジョン,
    # 500 メダル_ダンジョン (scope 0, like the per-mission メイン_C), while town chests are 401/411/501 (scope 1). JP
    # reuses the ids: the deck (111010101-103) and 1110204 (MissionEnd 05:17 sent "40003001,40003002,40003003") both
    # open 40003001-003. The engine keeps one global bit set, so a chest opened in one dungeon showed as opened in
    # every dungeon using that id. Serve these types from the chests credited IN the mission being played: on its
    # resource load (jnw49dUq, after MissionStart) and on the MissionEnd reply; elsewhere they are empty.
    import ffbe_battle as fb
    from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD, SWITCH_CONTAINER_MIN
    from player_state import switch_position
    original_switches = pl.serve_switches
    scoped = ('400', '410', '500')

    def _chest_owners(iid, row):
        owners = {str(row['mission'])} if row.get('mission') else set(map(str, row.get('missions') or []))
        if len(iid) in (9, 10) and iid[:-2] in owners:
            return {iid[:-2]}       # deck 111010101 is listed for 1110100/1110104/1110105: owner 1110100
        return owners

    def _alias_key(row):
        sw = row.get('switch')
        rw = row.get('rewards')
        if not sw or not rw:
            return None
        return (str(sw), _json.dumps(rw, sort_keys=True))

    def mission_bits(mid):
        bits = {t: set() for t in scoped}
        _pl = getattr(fb.State, 'player', None)
        _pdata = getattr(_pl, 'data', None) if _pl is not None else None
        if not mid or not isinstance(_pdata, dict):
            return bits
        cat = ft.catalogue()
        if mid in _DRAGON_KING_MID_SET:
            explicit = set(dk_treasures)
            mid_matches = _DRAGON_KING_MID_SET
        else:
            explicit = set(fix_missions.get(mid, ()))
            mid_matches = {mid}
        mid_aliases = set()
        for eiid in explicit:
            k = _alias_key(cat.get(str(eiid)) or {})
            if k:
                mid_aliases.add(k)
        for iid, row in cat.items():
            if _chest_owners(str(iid), row) & mid_matches:
                k = _alias_key(row)
                if k:
                    mid_aliases.add(k)
        for iid in (_pdata.get('exvius_field_treasures') or []):
            sid = str(iid)
            row = cat.get(sid) or {}
            owned = sid in explicit or bool(_chest_owners(sid, row) & mid_matches)
            if not owned:
                k = _alias_key(row)
                owned = bool(k and k in mid_aliases)
            pos = switch_position(row.get('switch')) if owned else None
            if pos and pos[0] in bits:
                bits[pos[0]].add(int(pos[1]))
        return bits

    def container(indices, min_width=SWITCH_CONTAINER_MIN):
        width = max([min_width] + [i // 4 + 1 for i in indices])
        c = '0' * width
        for i in indices:
            c = fb._set_switch_bit(c, i)
        return c

    def serve_switches(spec, reply_id=None):
        _pl = getattr(fb.State, 'player', None)
        if _pl is None:
            return spec
        bahamut_synced = _sync_bahamut_1star(_pl)
        if bahamut_synced:
            fb.State.state_dirty = True
            print('JP compat: granted Bahamut 1★ (esper_id=15) + switch 82015100', flush=True)
            if isinstance(spec, dict) and not any(
                isinstance(rows, list) and any(isinstance(r, dict) and SWITCH_TYPE_FIELD in r for r in rows)
                for rows in spec.values()
            ):
                spec = dict(spec)
                spec['8J1R5PXG'] = [{SWITCH_TYPE_FIELD: '820', SWITCH_BITS_FIELD: '0'}]
        loc = _PLACE.get('loc') or ''
        _pdata = getattr(_pl, 'data', None)
        _rep = _pdata.get('exvius_repeat') if isinstance(_pdata, dict) else None
        _att = _rep.get('attempt') if isinstance(_rep, dict) else None
        _att_mid = str((_att.get('mid') if isinstance(_att, dict) else None) or '')
        if (
            not _req_ctx.get('dk_skip_reset')
            and (
                (reply_id == RESOURCE_LOAD and loc in _DRAGON_KING_MID_SET)
                or (isinstance(spec, dict) and fb.RESULT_TAG in spec and _att_mid in _DRAGON_KING_MID_SET)
            )
        ):
            _clear_dragon_king_ephemeral_switches(_pl)
            _req_ctx['dk_reset_103'] = True
        out = original_switches(spec, reply_id)
        if not isinstance(out, dict):
            return out
        if bahamut_synced:
            out = dict(out)
            out['gP9TW2Bf'] = _pl._beast_rows()
        if reply_id == RESOURCE_LOAD:
            mid = loc if len(loc) >= 7 else ''
        elif fb.RESULT_TAG in out:
            mid = _att_mid
        else:
            mid = ''
        dk_reset_103 = not _req_ctx.get('dk_skip_reset') and (
            bool(_req_ctx.get('dk_reset_103'))
            or (mid in _DRAGON_KING_MID_SET and (reply_id == RESOURCE_LOAD or fb.RESULT_TAG in out))
        )
        groups = [k for k, rows in out.items() if isinstance(rows, list)
                  and any(isinstance(r, dict) and SWITCH_TYPE_FIELD in r for r in rows)]
        if not groups and reply_id != RESOURCE_LOAD and not dk_reset_103:
            return out
        bits = mission_bits(mid)
        out = dict(out)
        for key in groups or ['8J1R5PXG']:
            rows = [dict(r) if isinstance(r, dict) else r for r in out.get(key, [])]
            have = set()
            has_103 = False
            for r in rows:
                if isinstance(r, dict) and str(r.get(SWITCH_TYPE_FIELD)) in bits:
                    t = str(r[SWITCH_TYPE_FIELD]); have.add(t); r[SWITCH_BITS_FIELD] = container(bits[t])
                elif dk_reset_103 and isinstance(r, dict) and str(r.get(SWITCH_TYPE_FIELD)) == '103':
                    has_103 = True
                    r[SWITCH_BITS_FIELD] = container(sorted(_pl.switches.get('103') or ()), min_width=max(SWITCH_CONTAINER_MIN, 71))
            rows += [{SWITCH_TYPE_FIELD: t, SWITCH_BITS_FIELD: container(bits[t])} for t in scoped if t not in have]
            if dk_reset_103 and not has_103:
                rows.append({
                    SWITCH_TYPE_FIELD: '103',
                    SWITCH_BITS_FIELD: container(sorted(_pl.switches.get('103') or ()), min_width=max(SWITCH_CONTAINER_MIN, 71)),
                })
            out[key] = rows
        if reply_id == RESOURCE_LOAD or fb.RESULT_TAG in out:
            print('JP compat: dungeon chest switches for %s: %s' % (
                mid or '-', {t: sorted(v) for t, v in bits.items() if v}), flush=True)
        return out

    pl.serve_switches = serve_switches
    print('JP compat: treasure chest list scoped to the current town/dungeon; chest rewards read from every kind field;'
          ' dungeon chest switches per mission', flush=True)


# --- Exploration harvest points (vM21k0do / EWmQy52k) -------------------------------------------------------------
_HARVEST_DATA = None


def _harvest_catalogue():
    global _HARVEST_DATA
    if _HARVEST_DATA is None:
        import json as _json, os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_harvest_points.json')
        try:
            with open(p, encoding='utf-8') as fh:
                _HARVEST_DATA = _json.load(fh)
        except Exception:
            _HARVEST_DATA = {'areas': {}, 'points': []}
    return _HARVEST_DATA


def install_harvest_points(server):
    import json as _json
    import random as _random
    import ffbe_battle as fb
    import ffbe_pipeline as pl

    def harvest_tags_for_request(plaintext):
        cat = _harvest_catalogue()
        points = cat.get('points') or []
        if not points:
            return []
        loc, cpks = _extract_request_loc_and_cpks(plaintext, with_ext=True)
        if not cpks:
            return []
        areas = cat.get('areas') or {}
        rows = []
        for entry in points:
            epacks = {_norm_cpk_name(p, with_ext=True) for p in (entry.get('packs') or ()) if p}
            if not (cpks & epacks):
                continue
            pool = areas.get(entry.get('area') or '')
            if pool:
                item_id, _w, fewest, most = _random.choices(pool, weights=[p[1] for p in pool])[0]
                cnt = _random.randint(int(fewest), int(most))
                info = f'20:{item_id}:{cnt}'
            else:
                info = ','.join(f'{int(k)}:{i}:{int(n)}' for k, i, n in (entry.get('rewards') or ()))
            if info:
                rows.append({'N3hB0CwE': str(entry['id']), '9GIvAQC2': '1', '1Fa7rL5R': info})
        if rows:
            print('JP compat: harvest points for %s (%s): %d point(s)' % (
                loc or '?', ','.join(sorted(cpks)[:3]), len(rows)), flush=True)
        return rows

    orig_serve = pl.serve_field_treasures

    def serve_with_harvest(spec, plaintext, reply_id=None):
        out = orig_serve(spec, plaintext, reply_id)
        if reply_id == RESOURCE_LOAD and isinstance(out, dict):
            rows = harvest_tags_for_request(plaintext)
            if rows:
                out = dict(out)
                out['vM21k0do'] = rows
        return out

    pl.serve_field_treasures = serve_with_harvest

    if not getattr(fb._reported_drops, '_jp_harvest_wrapped', False):
        orig_reported_drops = fb._reported_drops

        def _reported_drops_with_harvest(row):
            base = orig_reported_drops(row)
            h_csv = str(row.get('EWmQy52k') or '').strip() if isinstance(row, dict) else ''
            if h_csv:
                return f'{base},{h_csv}' if base else h_csv
            return base

        _reported_drops_with_harvest._jp_harvest_wrapped = True
        fb._reported_drops = _reported_drops_with_harvest

    if not getattr(fb.mission_end_echo, '_jp_harvest_wrapped', False):
        orig_echo = fb.mission_end_echo

        def _echo_with_harvest(spec, plaintext):
            out = orig_echo(spec, plaintext)
            if not isinstance(out, dict) or not plaintext:
                return out
            try:
                req = _json.JSONDecoder().raw_decode(plaintext)[0]
                r_rows = req.get('09HRWXDf') if isinstance(req, dict) else None
                h_csv = str(r_rows[0].get('EWmQy52k') or '').strip() if (isinstance(r_rows, list) and r_rows and isinstance(r_rows[0], dict)) else ''
            except (ValueError, TypeError, AttributeError):
                h_csv = ''
            if h_csv and isinstance(out.get('09HRWXDf'), list):
                out = dict(out)
                out['09HRWXDf'] = [dict(r, EWmQy52k=h_csv) if isinstance(r, dict) else r for r in out['09HRWXDf']]
            return out

        _echo_with_harvest._jp_harvest_wrapped = True
        fb.mission_end_echo = _echo_with_harvest
        pl.mission_end_echo = _echo_with_harvest

    server._jp_harvest_tags_for_request = harvest_tags_for_request
    print('JP compat: exploration harvest points (vM21k0do / EWmQy52k) enabled', flush=True)


# --- Mitra story flags (2026-11-09, docs/plans/2026-11-09-town-map.md) -----------------------------------------
# ffbe_player.serve_switches grants the switch that opens FUNCTION_REEL_DIMENSION (the Vortex home tile) on every
# reply: 10005001 (type 100 index 8). In JP that switch is also the completion flag of the Mitra event where Lid
# shows the party the dimensional rift (111020101_event.bin uses 10004001-10004003 and 10005001). With 10005001 on
# and 10004001 off, the town entry script took a later branch: moveMap(66, 4, 8) onto an empty cell of the inner map
# and nothing followed, so the town stayed black. JP: do not pre-grant it; the client's own UpdateSwitchInfo after
# the event still records it (ffbe_battle.record_pushed_switches is a separate step).
STORY_LOCKED = ('10005001',)
STORY_PREREQ = {'10005001': '10004001'}
STORY_RECIPE_GRANTS = (
    # F_RECIPE_MST 901000500 (魔法の鍵 / 마법의 열쇠, VC9F3eJn="グランシェルト城内をクリア"):
    # map event 1008003 (111010703.cpk, required switch 10010300 from mission 1110703, end switch 10010002)
    # executes event opcode 0x60 (kind=60, id=901000500) with no 0x4d town chest ID.
    ('901000500', '1110703', ('10010300', '10010002')),
)


def sync_story_recipes(player):
    """Grant story-cutscene recipe books when their mission or map-event switch is earned (retroactive + live)."""
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return []
    from player_state import switch_position
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        return []
    cleared_missions = {str(m) for m in ((data.get('progress') or {}).get('cleared_missions') or ())}
    books = (data.get('exvius_craft') or {}).get('books') or {}
    granted = []
    for book_id, mission_id, switch_ids in STORY_RECIPE_GRANTS:
        if books.get(str(book_id)):
            continue
        earned = str(mission_id) in cleared_missions
        if not earned:
            for sid in switch_ids:
                pos = switch_position(sid)
                if pos and int(pos[1]) in player.switches.get(str(pos[0]), set()):
                    earned = True
                    break
        if earned:
            data.setdefault('exvius_craft', {}).setdefault('books', {})[str(book_id)] = True
            books = data['exvius_craft']['books']
            player.dirty = True
            granted.append(str(book_id))
            print('JP compat: granted story recipe book %s (mission %s)' % (book_id, mission_id), flush=True)
    return granted


# --- Scene-only missions with a non-zero wave count (2026-11-15) ---------------------------------------------------
# capture_server._handle treats a mission as scene-only when gQR24kST is 3/5, Y4VoF8yu is 1 and
# mission_wave_count() (F_MISSION_MST.8xi6Xvyk) is 0; otherwise it demands that many combat phases and answers
# "LOCAL BATTLE UNAVAILABLE ... fewer combat phases than the original mission". In the JP table 184 type-5 missions
# (150 in world 10, the story-event bodies such as 52000101; 34 in world 2) carry 8xi6Xvyk 1 or 2, yet every type-3/5
# mission in F_MISSION_PHASE_MST has 0 combat phases (gou39JeI=2) -- the column counts scene phases there. So the
# count is 0 for them. ffbe_battle needs the same value: mission_result_from() marks a scene mission cleared only
# when the count is 0 (else "mission clear withheld: no successful loaded battle" -> no clear mark, next mission
# stays locked; seen on the tablet 2026-11-15 with 52000101).
def install_scene_waves(server):
    import ffbe_battle as fb
    original = server.mission_wave_count

    def mission_wave_count(mission_id):
        row = server.mission_row(mission_id)
        if row is not None and str(row.get('gQR24kST')) in ('3', '5'):
            return 0
        return original(mission_id)

    server.mission_wave_count = mission_wave_count
    fb.mission_wave_count = mission_wave_count
    print('JP compat: scene missions (type 3/5) count 0 combat waves', flush=True)


# --- Story companion recruitment (2026-11-23) ------------------------------------------------------------------
# JP F_MISSION_MST carries no unit reward for story companions (Fina, Lid, Nichol, Jake, Sakura).
# Mirror lapis_full story_units.py: grant each companion once the introducing arc's mission is cleared
# (or its OpenSwitch is turned on, or a later arc has been reached), matching character by family+name
# so Dark Fina / Hunter Fina never block Fina's join.
STORY_UNIT_JOINS = (
    ('1120704', ('100000302',)),  # 피나 ★2 (레키오스 구릉·도적의 아지트)
    ('1210701', ('100000503',)),  # 리드 ★3 (암벨 마을)
    ('1310805', ('100000403',)),  # 니콜 ★3 (도르 호수·오염의 원흉)
    ('1410806', ('100000703',)),  # 제이크 ★3 (불의 신전·결전)
    ('1425105', ('100000603',)),  # 사쿠라 ★3 (무너진 고성·참철검)
)


def _holds_story_unit_form(player, unit_id):
    from player_state import unit_mst
    target_series = str((unit_mst(unit_id) or {}).get('woghJa61') or unit_id)
    for u in (player.data.get('roster') or []):
        mid = str(u.get('master_id') or '')
        if not mid:
            continue
        series = str((unit_mst(mid) or {}).get('woghJa61') or mid)
        if series == target_series:
            return True
    return False


def _story_mission_passed_flags(player):
    from player_state import mission_row, switch_position
    progress = player.data.get('progress') or {}
    cleared = set(str(x) for x in (progress.get('cleared_missions') or []))
    switches = progress.get('switches') or {}
    done = []
    for mid, _ in STORY_UNIT_JOINS:
        passed = mid in cleared
        if not passed:
            mrow = mission_row(mid) or {}
            for raw in str(mrow.get('dIPkNn61') or '').split(','):
                sid = raw.strip()
                if not sid or sid == '0':
                    continue
                pos = switch_position(sid)
                if pos and pos[1] in (switches.get(pos[0]) or ()):
                    passed = True
                    break
        done.append(passed)
    return [any(done[i:]) for i in range(len(done))]


def sync_story_units(player):
    """Grant any story companions owed for passed arcs; returns newly created roster rows."""
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return []
    flags = _story_mission_passed_flags(player)
    if not any(flags):
        return []
    granted = set(str(x) for x in (player.data.get('jp_story_units_granted') or []))
    added = []
    for (_, unit_ids), passed in zip(STORY_UNIT_JOINS, flags):
        if not passed:
            continue
        for uid in unit_ids:
            if uid in granted or _holds_story_unit_form(player, uid):
                granted.add(uid)
                continue
            row = player.grant_unit(uid)
            if row is not None:
                added.append(row)
                granted.add(uid)
    saved_list = sorted(granted)
    if saved_list != (player.data.get('jp_story_units_granted') or []):
        player.data['jp_story_units_granted'] = saved_list
        player.dirty = True
    return added


def install_profile_update(server):
    """Allow newline/tab in profile comment (Wk1v6upb) and persist gift_id (Utx8P1Qo) on ey8mupb4."""
    import exvius_actions as ea
    import ffbe_player as fp
    orig = ea.HANDLERS.get('ey8mupb4')
    if orig is None or getattr(orig, '_jp_profile_wrapped', False):
        return

    def update_profile_jp(spec, req):
        out = orig(spec, req)
        player = fp.State.player
        if player is None or getattr(player, 'mode', None) == 'frozen' or not isinstance(req, dict):
            return out
        node = ea._node(req, 'MZzST52W') or {}
        if not isinstance(node, dict):
            return out
        profile = player.data.setdefault('profile', {})
        changed = False
        msg = node.get('Wk1v6upb')
        if isinstance(msg, str) and '\x00' not in msg and len(msg) <= 200:
            if all(ch.isprintable() or ch in '\r\n\t' for ch in msg):
                norm = msg.replace('\r\n', '\n').replace('\r', '\n')
                if profile.get('message') != norm:
                    profile['message'] = norm
                    changed = True
        gid = node.get('Utx8P1Qo')
        if str(gid or '').isdigit() and int(gid) > 0:
            if profile.get('gift_id') != int(gid):
                profile['gift_id'] = int(gid)
                changed = True
        if changed:
            player.dirty = True
        return out

    update_profile_jp._jp_profile_wrapped = True
    ea.HANDLERS['ey8mupb4'] = update_profile_jp
    ea.update_profile = update_profile_jp


def install_story_units(server):
    import capture_server as cs
    import ffbe_player as fp
    inner = cs.reply_pipeline

    def reply_pipeline(spec, *args, **kwargs):
        out = inner(spec, *args, **kwargs)
        player = fp.State.player
        if not isinstance(out, dict) or player is None:
            return out
        plaintext = kwargs.get('plaintext') if 'plaintext' in kwargs else (args[1] if len(args) > 1 else None)
        is_end = isinstance(plaintext, str) and '09HRWXDf' in plaintext
        if '3oU9Ktb7' in out or 'B71MekS8' in out or is_end or 'ExQ7H1ok' in out:
            added = sync_story_units(player)
            if added:
                out = dict(out)
                if 'B71MekS8' in out:
                    out['B71MekS8'] = player._unit_rows()
                else:
                    added_ids = {str(u['instance_id']) for u in added}
                    new_rows = [r for r in player._unit_rows() if str(r.get('og2GHy49')) in added_ids]
                    if new_rows:
                        existing = list(out.get('8gSkPD6b') or []) if isinstance(out.get('8gSkPD6b'), list) else []
                        existing_ids = {str(r.get('og2GHy49')) for r in existing if isinstance(r, dict)}
                        out['8gSkPD6b'] = existing + [r for r in new_rows if str(r.get('og2GHy49')) not in existing_ids]
                try:
                    if getattr(cs, 'st', None) is not None:
                        cs.st.save_state()
                except Exception:
                    pass
                print('JP compat: granted story companion(s) %s' % ([u['master_id'] for u in added],), flush=True)
        return out

    cs.reply_pipeline = reply_pipeline
    print('JP compat: story companion recruitment (Fina/Lid/Nichol/Jake/Sakura) enabled', flush=True)


def install_story_switches(server):
    import threading
    import ffbe_player as fp
    import ffbe_pipeline as pl
    from player_state import switch_position
    locked = {sid: switch_position(sid) for sid in STORY_LOCKED}
    locked_positions = frozenset(pos for pos in locked.values() if pos)
    original = fp.serve_switches
    tls = threading.local()
    install_lock = threading.Lock()

    def _ensure_switch_guard(p):
        if getattr(p, '_jp_story_switch_guarded', False):
            return
        with install_lock:
            if getattr(p, '_jp_story_switch_guarded', False):
                return
            orig_grant = p.grant_switch

            def guarded_grant(stype, index):
                if getattr(tls, 'in_serve_switches', 0) > 0:
                    pos = (str(stype), int(index))
                    if pos in locked_positions and int(index) not in p.switches.get(str(stype), set()):
                        return  # the forced Vortex grant; the story sets this flag itself
                return orig_grant(stype, index)

            p.grant_switch = guarded_grant
            p._jp_story_switch_guarded = True

    def serve_switches(spec, reply_id=None):
        p = getattr(fp.State, 'player', None)
        if p is None:
            return spec
        pdata = getattr(p, 'data', None)
        if isinstance(pdata, dict):
            if pdata.get('exvius_repeat') is None:
                pdata['exvius_repeat'] = {}
            elif isinstance(pdata.get('exvius_repeat'), dict) and pdata['exvius_repeat'].get('attempt') is None:
                pdata['exvius_repeat']['attempt'] = {}
        if sync_story_recipes(p):
            fp.State.state_dirty = True
        _ensure_switch_guard(p)
        tls.in_serve_switches = getattr(tls, 'in_serve_switches', 0) + 1
        try:
            return original(spec, reply_id)
        finally:
            tls.in_serve_switches -= 1

    fp.serve_switches = serve_switches
    pl.serve_switches = serve_switches
    # one-time repair: a save where the completion flag is on but the event's first flag is not,
    # or a cleared story mission whose cutscene recipe book was not saved yet.
    p = getattr(getattr(server, 'State', None), 'player', None) or fp.State.player
    cleared = []
    granted_recipes = []
    if p is not None:
        for sid, pos in locked.items():
            pre = switch_position(STORY_PREREQ[sid])
            if pos and pre and pos[1] in p.switches.get(pos[0], set()) and pre[1] not in p.switches.get(pre[0], set()):
                p.switches[pos[0]].discard(pos[1]); p.dirty = True; cleared.append(sid)
        granted_recipes = sync_story_recipes(p)
        state_file = getattr(getattr(server, 'st', None), 'STATE_FILE', None)
        if (cleared or granted_recipes) and state_file:
            p.save(state_file, force=True)
    print('JP compat: story switch %s not pre-granted (Vortex), cleared from save: %s; story recipes granted: %s'
          % (','.join(STORY_LOCKED), ','.join(cleared) or '-', ','.join(granted_recipes) or '-'), flush=True)


# --- Town sub-quests (2026-11-10) --------------------------------------------------------------------------------
# A sub-quest accepted from a Mitra NPC (TownUpdateRequest 1sGiqV9T.i9han5Sz) is saved and sent back as
# UserQuestSubInfoResponse (login hQKAwj18 / update JG96kr5C), but the quest list stayed empty. The JP client also
# reads UserQuestInfoResponse (libgame UserQuestInfoResponse::readParam: Z34jU7ue quest id, 4kcAD9fW state,
# VjJQ51uG start, m8ivD4NX end), which the engine never sends. Its tags sit next to the sub-quest ones in the client
# (XoPQ5Rs3, mk5fza4r, hQKAwj18, JG96kr5C), so: XoPQ5Rs3 goes wherever hQKAwj18 goes and mk5fza4r with JG96kr5C.
# State per quest (F_QUEST_MST id): 2 when every step (F_QUEST_SUB_MST) is done, else 1.
# Another overlay already wraps capture_server.reply_pipeline, so that name is replaced directly (wrapping only
# ffbe_pipeline did nothing). Confirmed on the tablet: 「비밀 수첩」 appears in the quest list (user, 2026-11-10).
# The install line goes to files/exvius/jp_quest_trace.log (engine stdout does not reach logcat).
QUEST_SUB_TAGS = {'hQKAwj18': 'XoPQ5Rs3', 'JG96kr5C': 'mk5fza4r'}


def _set_player_switches(player, switch_ids):
    """Turn on valid switches on `player` and return True if any new switch was added."""
    if player is None or getattr(player, 'mode', None) == 'frozen' or not switch_ids:
        return False
    from player_state import switch_position
    progress = player.data.setdefault('progress', {})
    switches = progress.setdefault('switches', {})
    changed = False
    for raw in switch_ids:
        sid = str(raw or '').strip()
        if not sid:
            continue
        pos = switch_position(sid)
        if pos is None:
            continue
        stype, idx = pos
        bucket = switches.setdefault(stype, set())
        if idx not in bucket:
            bucket.add(idx)
            changed = True
    if changed:
        player.dirty = True
    return changed


_QUEST_STEPS_BY_QID = None


def _quest_steps_by_qid():
    global _QUEST_STEPS_BY_QID
    if _QUEST_STEPS_BY_QID is None:
        from player_state import _load_ndjson
        steps = _load_ndjson('F_QUEST_SUB_MST.ndjson', '7Svg2kdT')
        by_q = {}
        for sid, r in steps.items():
            by_q.setdefault(str(r.get('Z34jU7ue') or ''), []).append(sid)
        _QUEST_STEPS_BY_QID = by_q
    return _QUEST_STEPS_BY_QID


def _sync_completed_quest_switches(player):
    """Ensure F_QUEST_SUB_MST (juA0Z4m7/dIPkNn61) and F_QUEST_MST (dIPkNn61) switches match saved quests."""
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return False
    saved = ((getattr(player, 'data', None) or {}).get('exvius_map') or {}).get('quests') or {}
    if not saved:
        return False
    from player_state import _load_ndjson
    steps = _load_ndjson('F_QUEST_SUB_MST.ndjson', '7Svg2kdT')
    quests = _load_ndjson('F_QUEST_MST.ndjson', 'Z34jU7ue')
    steps_by_q = _quest_steps_by_qid()
    to_enable = []
    by_quest = set()
    for sid, row in saved.items():
        if not isinstance(row, dict):
            continue
        state = str(row.get('4kcAD9fW') or '')
        step = steps.get(str(sid))
        if step:
            if state in ('1', '2'):
                for s in str(step.get('juA0Z4m7') or '').split(','):
                    if s.strip():
                        to_enable.append(s.strip())
            if state == '2':
                for s in str(step.get('dIPkNn61') or '').split(','):
                    if s.strip():
                        to_enable.append(s.strip())
        qid = str(row.get('Z34jU7ue') or '')
        if qid:
            by_quest.add(qid)
    for qid in by_quest:
        all_steps = steps_by_q.get(qid) or []
        if all_steps and all(str((saved.get(sid) or {}).get('4kcAD9fW')) == '2' for sid in all_steps):
            qrow = quests.get(qid)
            if qrow:
                for s in str(qrow.get('dIPkNn61') or '').split(','):
                    if s.strip():
                        to_enable.append(s.strip())
    return _set_player_switches(player, to_enable)


def quest_rows(player):
    saved = ((getattr(player, 'data', None) or {}).get('exvius_map') or {}).get('quests') or {}
    steps_by_q = _quest_steps_by_qid()
    by_quest = set()
    for row in saved.values():
        if isinstance(row, dict) and row.get('Z34jU7ue'):
            by_quest.add(str(row.get('Z34jU7ue')))
    out = []
    for qid in sorted(by_quest):
        all_steps = steps_by_q.get(qid) or []
        done = all_steps and all(str((saved.get(sid) or {}).get('4kcAD9fW')) == '2' for sid in all_steps)
        out.append({'Z34jU7ue': qid, '4kcAD9fW': '2' if done else '1',
                    'VjJQ51uG': '2020-01-01 00:00:00', 'm8ivD4NX': '2099-12-31 23:59:59'})
    return out


def install_quest_info(server):
    import capture_server as cs
    import ffbe_pipeline as pl
    import ffbe_player as fp
    import exvius_actions as ea
    import exvius_actions_expedition as eae
    original = getattr(cs, 'reply_pipeline', None) or pl.reply_pipeline

    def trace(line):                       # engine stdout does not reach logcat: keep a small file
        try:
            import os, time as _t
            path = os.path.join(os.path.dirname(os.path.dirname(server.st.STATE_FILE)), 'jp_quest_trace.log')
            with open(path, 'a', encoding='utf-8') as f:
                f.write(_t.strftime('%H:%M:%S ') + line + chr(10))
        except Exception as e:             # tracing must never break a reply
            print('JP compat: quest trace failed %r' % (e,), flush=True)

    def _split_quest_op_requests(req):
        op = eae._node(req, '1sGiqV9T')
        if not isinstance(op, dict):
            return [req]
        ends = [x.strip() for x in str(op.get('9YPZuB2i') or '').split(',') if x.strip()]
        starts = [x.strip() for x in str(op.get('i9han5Sz') or '').split(',') if x.strip()]
        if len(ends) <= 1 and len(starts) <= 1:
            return [req]
        reqs = []
        base_op = {k: v for k, v in op.items() if k not in ('9YPZuB2i', 'i9han5Sz')}
        for idx, pair in enumerate(starts):
            sub_req = dict(req)
            sub_op = dict(base_op) if idx == 0 else {}
            sub_op['i9han5Sz'] = pair
            sub_req['1sGiqV9T'] = [sub_op]
            reqs.append(sub_req)
        for idx, pair in enumerate(ends):
            sub_req = dict(req)
            sub_op = dict(base_op) if (idx == 0 and not starts) else {}
            sub_op['9YPZuB2i'] = pair
            sub_req['1sGiqV9T'] = [sub_op]
            reqs.append(sub_req)
        return reqs or [req]

    def _wrap_mission_update(orig_fn):
        def mission_update_wrapper(spec, req):
            player = fp.State.player
            sw_changed = False
            if player is not None and isinstance(req, dict):
                town = eae._node(req, 'JcxS6A8N')
                if isinstance(town, dict) and town.get('dIPkNn61'):
                    sw_changed = _set_player_switches(
                        player, str(town.get('dIPkNn61')).split(',')
                    ) or sw_changed
            out = spec
            for sub_req in (_split_quest_op_requests(req) if isinstance(req, dict) else [req]):
                out = orig_fn(out, sub_req)
            if player is not None:
                sw_changed = _sync_completed_quest_switches(player) or sw_changed
                if sw_changed and isinstance(out, dict):
                    out = eae._switches(out, [])
            return out
        return mission_update_wrapper

    for req_id in ('j5JHKq6S', 'G1hQM8Dr'):
        orig_h = eae.HANDLERS.get(req_id)
        if orig_h is not None and not getattr(orig_h, '_jp_quest_wrapped', False):
            wrapped = _wrap_mission_update(orig_h)
            wrapped._jp_quest_wrapped = True
            eae.HANDLERS[req_id] = wrapped
            if req_id in ea.HANDLERS:
                ea.HANDLERS[req_id] = wrapped

    def reply_pipeline(spec, *args, **kwargs):
        player = fp.State.player
        out = original(spec, *args, **kwargs)
        if isinstance(out, dict) and player is not None:
            has_quest_tags = any(t in out for t in QUEST_SUB_TAGS)
            if has_quest_tags or '3oU9Ktb7' in out or 'ExQ7H1ok' in out:
                sw_changed = _sync_completed_quest_switches(player)
                if sw_changed:
                    out = eae._switches(out, [])
                    try:
                        if getattr(cs, 'st', None) is not None:
                            cs.st.save_state()
                    except Exception:
                        pass
            if has_quest_tags:
                rows = quest_rows(player)
                out = dict(out)
                for sub_tag, tag in QUEST_SUB_TAGS.items():
                    if sub_tag in out:
                        out[tag] = rows
        return out

    pl.reply_pipeline = reply_pipeline
    # capture_server does `from ffbe_pipeline import reply_pipeline`, so its own name must be replaced too
    was = getattr(cs, 'reply_pipeline', None)
    cs.reply_pipeline = reply_pipeline
    trace('installed: capture_server.reply_pipeline was %s' % ('the pipeline one' if was is original else repr(was)))


# --- Collection (도감) registration (2026-11-10) -----------------------------------------------------------------
# The JP 도감 showed nothing registered: the engine never sends the User*DictionaryResponse groups. Each one carries
# KJv6V7G9 = a hex string, bit (8 >> i%4) of character i//4 set when entry i is registered (UserDictionaryBase::
# isRegistered -> 0x152b018, strtol base 16); entry i = the master's QLfe23bu (UnitMst+0x154, ItemMst/EquipItemMst/
# MateriaMst+0x5c, VisionCardMst+0x15c read by getItemIndex). jp_dictionary_index.json maps id -> index from the JP
# masters (F_UNIT/ITEM/EQUIP_ITEM/MATERIA/VISION_CARD_MST). Everything the player owns now is registered and kept in
# the save (data['jp_dictionary']) so used-up items stay registered. Sent with the full user groups (3oU9Ktb7, which
# PlayerState.groups() always emits, or hQKAwj18 when quests exist).
# Monsters (UserMonsterDictionaryResponse HrVT9C6h): KJv6V7G9 = registered bits, z41pMJvC = libra bits (= the registered
# bits since 0.1.5: encountering or clearing a battle counts as analysed), 4yk1JQBs = knockdown counts as a comma list
# indexed by the same QLfe23bu (UserMonsterDictionary::getKnockdownCount).
# Encounters are recorded immediately on battle-load replies carrying y35YvQjZ (MissionWaveInfoResponse.xqartN26) and
# HrVT9C6h is attached to that reply so Libra info is available during the very first encounter. Kills come from
# MissionEndRequest 09HRWXDf: nar74pDu (dictionary ids met), f6M1cJgk (monster id:count, mapped to the dictionary id
# through F_MONSTER_MST V9j8wJcC). Past mission ends are read once from the request log folder.
MONSTER_TAG = 'HrVT9C6h'
DICT_TAGS = {'unit': 'VpWnB21X', 'item': '6RQhbe8m', 'equip': 'm4Bk5ex3', 'materia': 'wiTU2Hy1', 'vision': 'ap9do2GX'}
_DICT_INDEX = None


def _dict_index():
    global _DICT_INDEX
    if _DICT_INDEX is None:
        import json as _json, os
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_dictionary_index.json'), encoding='utf-8') as fh:
            _DICT_INDEX = _json.load(fh)
    return _DICT_INDEX


def _bits(indices):
    if not indices:
        return '0'
    nib = [0] * (max(indices) // 4 + 1)
    for i in indices:
        nib[i // 4] |= 8 >> (i % 4)
    return ''.join('%x' % n for n in nib)


def dictionary_groups(player):
    idx = _dict_index()
    data = player.data
    seen = data.setdefault('jp_dictionary', {})
    roster = data.get('roster') or []
    inv = data.get('inventory') or {}
    items = inv.get('items') or []
    equip = inv.get('equipment') or []
    carry = inv.get('carry_items') or []
    vc = data.get('vision_cards') or []
    mon = seen.setdefault('monster', {})
    fp_key = (
        len(roster),
        str(roster[-1].get('instance_id')) if roster else '',
        len(items), len(equip), len(carry), len(vc),
        len(mon),
        sum(int(v) for v in mon.values() if str(v).isdigit()),
        bool(seen.get('monster_boot')),
    )
    cached = getattr(player, '_jp_dict_cache', None)
    if cached is not None and cached[0] == fp_key:
        return cached[1]
    owned = {k: set(map(str, seen.get(k, []))) for k in DICT_TAGS}
    for u in roster:
        for key in ('master_id', 'first_get_unit_id'):
            if u.get(key):
                owned['unit'].add(str(u[key]))
    for row in items + equip + carry:
        iid = str(row.get('item_id') or '')
        for kind in ('item', 'equip', 'materia'):
            if iid in idx[kind]:
                owned[kind].add(iid)
    for row in vc:
        if row.get('vc_id'):
            owned['vision'].add(str(row['vc_id']))
    out = {}
    if not seen.get('monster_boot'):
        _boot_monsters(mon)
        seen['monster_boot'] = 1
        player.dirty = True
    mi = {d: idx['monster'][d] for d in mon if d in idx['monster']}
    counts = [0] * (max(mi.values()) + 1 if mi else 1)
    for d, i in mi.items():
        counts[i] = max(1, int(mon[d]))
    bits = _bits(list(mi.values()))
    out[MONSTER_TAG] = [{'KJv6V7G9': bits, 'z41pMJvC': bits, '4yk1JQBs': ','.join(map(str, counts))}]
    for kind, tag in DICT_TAGS.items():
        ids = sorted(i for i in owned[kind] if i in idx[kind])
        if ids != sorted(map(str, seen.get(kind, []))):
            seen[kind] = ids
            player.dirty = True
        out[tag] = [{'KJv6V7G9': _bits([idx[kind][i] for i in ids])}]
    fp_key_after = (
        len(roster),
        str(roster[-1].get('instance_id')) if roster else '',
        len(items), len(equip), len(carry), len(vc),
        len(mon),
        sum(int(v) for v in mon.values() if str(v).isdigit()),
        bool(seen.get('monster_boot')),
    )
    player._jp_dict_cache = (fp_key_after, out)
    return out


def record_encounters(mon, out):
    rows = out.get('y35YvQjZ') if isinstance(out, dict) else None
    if not isinstance(rows, list) or not rows:
        return False
    idx, changed = _dict_index(), False
    for row in rows:
        if not isinstance(row, dict):
            continue
        for part in str(row.get('xqartN26') or '').split(','):
            mid = part.partition(':')[0].strip()
            d = idx['monster_of'].get(mid)
            if d and d in idx['monster'] and d not in mon:
                mon[d] = 0
                changed = True
    return changed


def record_kills(mon, plaintext):
    import json as _json
    try:
        req = _json.JSONDecoder().raw_decode(plaintext)[0] if isinstance(plaintext, str) else plaintext
    except (ValueError, TypeError):
        return False
    rows = (req or {}).get('09HRWXDf') if isinstance(req, dict) else None
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return False
    idx, row, changed = _dict_index(), rows[0], False
    for key in ('nar74pDu', 'Dq4V7FtU'):     # met list / libra (getLibraMonsterCsv) list
        for item in str(row.get(key) or '').split(','):
            d = item.partition(':')[0]
            if d in idx['monster'] and d not in mon:
                mon[d] = 0; changed = True
    for part in str(row.get('f6M1cJgk') or '').split(','):
        mid, _, n = part.partition(':')
        d = idx['monster_of'].get(mid)
        if d and n.isdigit():
            mon[d] = int(mon.get(d, 0)) + int(n); changed = True
    return changed


def _record_quest_kills(player, plaintext):
    """Update active monster-subjugation quest progress (0G7J2vfD) from MissionEndRequest 09HRWXDf.f6M1cJgk."""
    import json as _json
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return False
    try:
        req = _json.JSONDecoder().raw_decode(plaintext)[0] if isinstance(plaintext, str) else plaintext
    except (ValueError, TypeError):
        return False
    rows = (req or {}).get('09HRWXDf') if isinstance(req, dict) else None
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return False
    kills_by_dict = {}
    idx = _dict_index()
    for part in str(rows[0].get('f6M1cJgk') or '').split(','):
        mid, _, n = part.partition(':')
        d = idx['monster_of'].get(mid.strip())
        if d and n.strip().isdigit() and int(n.strip()) > 0:
            kills_by_dict[d] = kills_by_dict.get(d, 0) + int(n.strip())
    if not kills_by_dict:
        return False

    exv_map = player.data.get('exvius_map')
    saved_quests = exv_map.get('quests') if isinstance(exv_map, dict) else None
    if not isinstance(saved_quests, dict) or not saved_quests:
        return False
    from player_state import _load_ndjson
    steps = _load_ndjson('F_QUEST_SUB_MST.ndjson', '7Svg2kdT')
    changed = False
    for sid, entry in saved_quests.items():
        if not isinstance(entry, dict) or str(entry.get('4kcAD9fW')) != '1':
            continue
        step = steps.get(str(sid))
        if not step or str(step.get('siLGXq94')) != '2':
            continue
        targets = []
        for tok in str(step.get('25oxcKwN') or '').split(','):
            did, _, need_s = tok.strip().partition(':')
            if did and need_s.isdigit():
                targets.append((did, int(need_s)))
        if not targets:
            continue
        cur_map = {}
        for tok in str(entry.get('0G7J2vfD') or '').split(','):
            did, _, cnt_s = tok.strip().partition(':')
            if did and cnt_s.isdigit():
                cur_map[did] = int(cnt_s)
        step_changed = False
        new_parts = []
        for did, need in targets:
            cur = cur_map.get(did, 0)
            add = kills_by_dict.get(did, 0)
            nxt = min(need, cur + add) if add > 0 else cur
            if nxt != cur:
                step_changed = True
            new_parts.append(f'{did}:{nxt}')
        if step_changed:
            entry['0G7J2vfD'] = ','.join(new_parts)
            changed = True
    return changed


def _boot_monsters(mon):
    import json as _json, os
    try:
        folder = os.path.join(os.path.dirname(_SERVER.st.STATE_FILE), 'requests')
        for name in sorted(os.listdir(folder)):
            try:
                with open(os.path.join(folder, name), encoding='utf-8') as fh:
                    rec = _json.load(fh)
            except (OSError, ValueError):
                continue
            if isinstance(rec, dict) and '09HRWXDf' in str(rec.get('plaintext') or ''):
                record_kills(mon, rec['plaintext'])
    except Exception as e:
        print('JP compat: monster history not read %r' % (e,), flush=True)


_SERVER = None


def install_dictionary(server):
    global _SERVER
    _SERVER = server
    import capture_server as cs
    import ffbe_player as fp
    inner = cs.reply_pipeline

    def reply_pipeline(spec, *args, **kwargs):
        plaintext = kwargs.get('plaintext') if 'plaintext' in kwargs else (args[1] if len(args) > 1 else None)
        is_end = isinstance(plaintext, str) and '09HRWXDf' in plaintext
        quest_kills_changed = False
        if fp.State.player is not None and is_end:
            try:
                seen = fp.State.player.data.setdefault('jp_dictionary', {})
                if record_kills(seen.setdefault('monster', {}), plaintext):
                    fp.State.player.dirty = True
            except Exception as e:
                print('JP compat: kill record failed %r' % (e,), flush=True)
            try:
                if _record_quest_kills(fp.State.player, plaintext):
                    fp.State.player.dirty = True
                    quest_kills_changed = True
            except Exception as e:
                print('JP compat: quest kill record failed %r' % (e,), flush=True)
        out = inner(spec, *args, **kwargs)
        if isinstance(out, dict) and fp.State.player is not None:
            if quest_kills_changed:
                try:
                    qs = ((fp.State.player.data.get('exvius_map') or {}).get('quests') or {})
                    out = dict(out)
                    out['JG96kr5C'] = list(qs.values())
                    out['mk5fza4r'] = quest_rows(fp.State.player)
                except Exception as e:
                    print('JP compat: quest kill reply failed %r' % (e,), flush=True)
            has_user_groups = '3oU9Ktb7' in out or 'hQKAwj18' in out
            has_waves = isinstance(out.get('y35YvQjZ'), list) and bool(out['y35YvQjZ'])
            if has_waves:
                try:
                    seen = fp.State.player.data.setdefault('jp_dictionary', {})
                    if record_encounters(seen.setdefault('monster', {}), out):
                        fp.State.player.dirty = True
                        try:
                            cs.st.save_state()
                        except Exception:
                            pass
                except Exception as e:
                    print('JP compat: encounter record failed %r' % (e,), flush=True)
            if has_user_groups or is_end:
                try:
                    out = dict(out); out.update(dictionary_groups(fp.State.player))
                except Exception as e:      # the collection must never break a reply
                    print('JP compat: dictionary failed %r' % (e,), flush=True)
            elif has_waves:
                try:
                    out = dict(out); out[MONSTER_TAG] = dictionary_groups(fp.State.player)[MONSTER_TAG]
                except Exception as e:
                    print('JP compat: encounter dictionary failed %r' % (e,), flush=True)
        return out

    cs.reply_pipeline = reply_pipeline
    print('JP compat: collection (도감) groups for units, items, equipment, materia, vision cards, monsters', flush=True)


# --- Resource "download all" (2026-11-10) -------------------------------------------------------------------------
# 도감 → 비전 카드 and the menu entry under 훈장 send ResourceAllDownloadRequest (i0d5n1Dp) with the same body as a
# dungeon resource load (XTz8dp5A resource ids). The engine had no reply for it, so the client showed 「로컬 게임
# 데이터를 불러올 수 없습니다」. Every resource is already local, so answer with the resource-load carrier
# (jnw49dUq) with no encounter, as for a town or map event.
# Then 비전 카드 sends LibraryVisionCardEntryRequest (Lx8F2iU0, Z3R1Cojv.9ZCEWn0z = resource ids): same answer.
RESOURCE_ALL = ('i0d5n1Dp', 'Lx8F2iU0')


def install_resource_all(server):
    import battle_content
    replies = server.State.replies
    for rid in RESOURCE_ALL:
        if rid not in replies and 'jnw49dUq' in replies:
            replies[rid] = battle_content.story_event_bundle(replies['jnw49dUq'])
    print('JP compat: %s answered with the resource-load carrier' % ','.join(RESOURCE_ALL), flush=True)


# --- Multi-scene map event & mission resource groups (2026-11-29) ------------------------------------------------
# Multi-scene F_MAP_EVENT_MST (40 rows), F_MAP_EXT_RESOURCE_MST combat/cutscene-exploration missions (1910800,
# 11315101, 11520901, 11520902, 12310702, 12310703), gQR24kST=='0' special story missions (8 rows), and reversed/
# round-trip gQR in ('3','5') story missions were served with empty or misaligned 1IfDqR4n, causing MapScene::isLoadCpk
# to load every CPK simultaneously and loop indefinitely.
_MAP_EVENT_RES_CACHE = None
_MISSION_MULTI_RES_CACHE = None
_CUTSCENE_EXPLORATION_MIDS = frozenset(('1910800', '11315101'))

# Binary-verified (event.bin 0x77 progress transitions <-> map.bin submap signatures)
# scene CPK -> map CPK pairings for 1910800 (excludes dungeon 19107 battle map 182010700.cpk)
# and 5 reversed multi-map story-event sets (12 missions) scrambled by numeric maps.sort().
_SCENE_MAP_OVERRIDES = {
    # 1910800 (Season 1 Finale: 암흑 공간 · 동료와 함께)
    '182010801.cpk': '182010800.cpk',
    '182010802.cpk': '182010810.cpk',
    '182010803.cpk': '182010820.cpk',
    '182010804.cpk': '182010830.cpk',
    '182010805.cpk': '182010800.cpk',
    # Story Event set 1 (4030458 / 7330808 / 52900808)
    '733080801.cpk': '111010200.cpk',
    '733080802.cpk': '151010300.cpk',
    '733080803.cpk': '131010900.cpk',
    '733080804.cpk': '121020200.cpk',
    '733080805.cpk': '122010100.cpk',
    # Story Event set 2 (4030470 / 7331006 / 52901006)
    '733100101.cpk': '111010200.cpk',
    '733100102.cpk': '111010100.cpk',
    # Story Event set 3 (7250101 / 51550101)
    '725010101.cpk': '142010300.cpk',
    '725010102.cpk': '112010600.cpk',
    '725010103.cpk': '121020200.cpk',
    '725010104.cpk': '131020100.cpk',
    '725010105.cpk': '142020200.cpk',
    # Story Event set 4 (7460808 / 52400808)
    '746080801.cpk': '112010600.cpk',
    '746080802.cpk': '111020200.cpk',
    # Story Event set 5 (7600201 / 52600201)
    '760020101.cpk': '760010100.cpk',
    '760020102.cpk': '151010500.cpk',
    # Season 2 에너지 추출 시설 (1214001 / 114215): progress 1 scene 550411006 -> map 550411100
    '550411006.cpk': '550411100.cpk',
    # Season 4 격랑의 해안 (1940115 / 6034012): progress 0 scene 554141108 -> map 554140200
    '554141108.cpk': '554140200.cpk',
    # Season 5 라스트배틀2 (6056018): progress 2 scene 555070801 -> map 555070500
    '555070801.cpk': '555070500.cpk',
}


def _cpk_stem(row: dict) -> str:
    from pathlib import PurePosixPath
    return PurePosixPath(str(row.get('pJ56sAEo') or '')).stem


def _build_progress_resources(
    target_id: str,
    maps: list[dict],
    scenes: list[dict],
    common: list[dict],
    *,
    roundtrip: bool = True,
) -> list[dict]:
    """Build progress-indexed 1IfDqR4n rows pairing each scene with its map and common assets."""
    if len(scenes) < 2:
        return []
    scenes = list(scenes)
    maps = list(maps)

    scene_stems = [_cpk_stem(s) for s in scenes]
    scenes_reversed = (
        all(len(st) >= 3 and st.isdecimal() for st in scene_stems)
        and len({st[:-2] for st in scene_stems}) == 1
        and all(int(scene_stems[i]) > int(scene_stems[i + 1]) for i in range(len(scene_stems) - 1))
    )
    if scenes_reversed:
        scenes.reverse()

    map_stems = [_cpk_stem(m) for m in maps]
    if len(maps) >= 2 and all(len(st) >= 3 and st.isdecimal() for st in map_stems):
        if scenes_reversed:
            maps.sort(key=lambda m: int(_cpk_stem(m)))
        elif (
            len({st[:-2] for st in map_stems}) == 1
            and all(int(map_stems[i]) > int(map_stems[i + 1]) for i in range(len(map_stems) - 1))
        ):
            maps.reverse()

    maps_by_name = {m.get('pJ56sAEo'): m for m in maps if m.get('pJ56sAEo')}
    unique_map_prefixes = len({_cpk_stem(m)[:-2] for m in maps if len(_cpk_stem(m)) >= 3}) == len(maps)
    groups = []
    for idx, scene in enumerate(scenes):
        override_map = _SCENE_MAP_OVERRIDES.get(scene.get('pJ56sAEo') or '')
        if override_map and override_map in maps_by_name:
            base = maps_by_name[override_map]
        else:
            stem = _cpk_stem(scene)
            exact = [
                m for m in maps
                if len(stem) >= 3 and len(_cpk_stem(m)) >= 3
                and stem.isdecimal() and _cpk_stem(m).isdecimal()
                and _cpk_stem(m)[:-2] == stem[:-2]
            ] if unique_map_prefixes else []
            if exact:
                base = exact[0]
            elif len(maps) == len(scenes):
                base = maps[idx]
            else:
                preceding = [
                    m for m in maps
                    if stem.isdecimal() and _cpk_stem(m).isdecimal()
                    and int(_cpk_stem(m)) <= int(stem)
                ]
                base = max(preceding, key=lambda m: int(_cpk_stem(m))) if preceding else (maps[0] if maps else None)
        groups.append(([base] if base else []) + [scene] + common)
    if roundtrip:
        groups.append(groups[0])
    return [
        {
            '6uIYE15X': str(target_id),
            '0G7J2vfD': str(progress),
            'dX0SkK3j': str(res.get('dX0SkK3j') or ''),
            'pJ56sAEo': res.get('pJ56sAEo') or '',
        }
        for progress, group in enumerate(groups)
        for res in group
        if res.get('pJ56sAEo')
    ]


def _load_resource_lookup():
    global _MAP_EVENT_RES_CACHE
    from player_state import _load_ndjson
    if _MAP_EVENT_RES_CACHE is None:
        map_events = _load_ndjson('F_MAP_EVENT_MST.ndjson', '4SWuwc0M')
        resources = {
            **_load_ndjson('F_RESOURCE_MST.ndjson', '9ZCEWn0z'),
            **_load_ndjson('F_RESOURCE_MAP_MST.ndjson', 'Nnb20keZ'),
        }
        _MAP_EVENT_RES_CACHE = (map_events, resources)
    return _MAP_EVENT_RES_CACHE


def _resolve_assets(rids: list[str], resources: dict) -> tuple[list[dict], list[dict], list[dict]]:
    seen = set()
    assets = []
    for raw in rids:
        rid = raw.strip()
        if rid and rid not in seen and rid in resources:
            seen.add(rid)
            assets.append(resources[rid])
    maps = [a for a in assets if str(a.get('dX0SkK3j')) == '200']
    scenes = [a for a in assets if str(a.get('dX0SkK3j')) == '300']
    common = [a for a in assets if str(a.get('dX0SkK3j')) not in ('200', '300')]
    return maps, scenes, common


def _map_event_resources(event_id: str) -> list[dict]:
    """Return 1IfDqR4n progress-indexed resource rows for multi-scene F_MAP_EVENT_MST events."""
    map_events, resources = _load_resource_lookup()
    row = map_events.get(str(event_id))
    if not isinstance(row, dict):
        return []
    maps, scenes, common = _resolve_assets(str(row.get('q4f9IdMs') or '').split(','), resources)
    return _build_progress_resources(str(event_id), maps, scenes, common, roundtrip=True)


def _mission_multi_scene_resources(mission_id: str) -> tuple[list[dict], bool]:
    """Return (1IfDqR4n rows, is_story_only_override) for multi-scene F_MISSION_MST / F_MAP_EXT_RESOURCE_MST."""
    global _MISSION_MULTI_RES_CACHE
    from player_state import _load_ndjson

    _, resources = _load_resource_lookup()
    if _MISSION_MULTI_RES_CACHE is None:
        missions = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
        dungeons = _load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
        ext_by_mid = {}
        for erow in (_load_ndjson('F_MAP_EXT_RESOURCE_MST.ndjson').get('__rows__') or ()):
            if isinstance(erow, dict) and str(erow.get('Lxj5u3WB')) == '1' and erow.get('6uIYE15X'):
                ext_by_mid[str(erow['6uIYE15X'])] = erow
        _MISSION_MULTI_RES_CACHE = (missions, dungeons, ext_by_mid)
    missions, dungeons, ext_by_mid = _MISSION_MULTI_RES_CACHE

    mid = str(mission_id)
    mrow = missions.get(mid)
    if not isinstance(mrow, dict):
        return [], False
    if mid in _DRAGON_KING_MID_SET:
        maps, scenes, common = _resolve_assets(str(mrow.get('q4f9IdMs') or '').split(','), resources)
        maps_by_name = {m.get('pJ56sAEo'): m for m in maps if m.get('pJ56sAEo')}
        scenes_by_name = {s.get('pJ56sAEo'): s for s in scenes if s.get('pJ56sAEo')}
        start = int(mid[4]) - 1
        rows = []
        for progress in range(8):
            zone = ((start + progress) % 8) + 1
            m_name = f'183010{zone}00.cpk'
            s_name = f'183010{zone}0101.cpk'
            group = [
                maps_by_name.get(m_name, {'dX0SkK3j': '200', 'pJ56sAEo': m_name}),
                scenes_by_name.get(s_name, {'dX0SkK3j': '300', 'pJ56sAEo': s_name}),
            ]
            if zone == 8:
                group.append(scenes_by_name.get('183030101.cpk', {'dX0SkK3j': '300', 'pJ56sAEo': '183030101.cpk'}))
            group.extend(common)
            for res in group:
                if res.get('pJ56sAEo'):
                    rows.append({
                        '6uIYE15X': mid,
                        '0G7J2vfD': str(progress),
                        'dX0SkK3j': str(res.get('dX0SkK3j') or ''),
                        'pJ56sAEo': res.get('pJ56sAEo') or '',
                    })
        return rows, False
    gqr = str(mrow.get('gQR24kST') or '')
    y4v = str(mrow.get('Y4VoF8yu') or '')
    erow = ext_by_mid.get(mid)

    if erow is not None and (mid in _CUTSCENE_EXPLORATION_MIDS or y4v == '1'):
        ext_rids = [rid.strip() for rid in str(erow.get('Y4PER0gB') or '').split(',') if rid.strip()]
        ext_has_maps = any(str((resources.get(rid) or {}).get('dX0SkK3j')) == '200' for rid in ext_rids)
        if not ext_has_maps:
            return [], False
        drow = dungeons.get(str(mrow.get('U9iHsau3') or '')) or {}
        d_map_rids = [
            rid.strip() for rid in str(drow.get('q4f9IdMs') or '').split(',')
            if rid.strip() and str((resources.get(rid.strip()) or {}).get('dX0SkK3j')) == '200'
        ]
        rids = d_map_rids + ext_rids + str(mrow.get('q4f9IdMs') or '').split(',')
        maps, scenes, common = _resolve_assets(rids, resources)
        if len(scenes) < 2 or not maps:
            return [], False
        return _build_progress_resources(mid, maps, scenes, common, roundtrip=True), False

    if y4v == '1' and gqr in ('0', '3', '5'):
        maps, scenes, common = _resolve_assets(str(mrow.get('q4f9IdMs') or '').split(','), resources)
        if len(scenes) < 2:
            return [], False
        return _build_progress_resources(mid, maps, scenes, common, roundtrip=True), (gqr in ('3', '5'))

    return [], False


def install_map_event_resources(server):
    import capture_server as cs
    from ffbe_battle import mission_id_from

    if getattr(cs.reply_pipeline, '_jp_map_event_res_wrapped', False):
        return
    inner = cs.reply_pipeline

    def reply_pipeline(spec, *args, **kwargs):
        out = inner(spec, *args, **kwargs)
        reply_id = kwargs.get('reply_id') if 'reply_id' in kwargs else (args[0] if args else None)
        if str(reply_id or '') != 'jnw49dUq' or not isinstance(out, dict):
            return out
        mid = kwargs.get('mid')
        if not mid:
            plaintext = kwargs.get('plaintext') if 'plaintext' in kwargs else (args[1] if len(args) > 1 else None)
            mid = mission_id_from(plaintext)
        if not mid:
            return out
        has_real_res = any(isinstance(r, dict) and r.get('pJ56sAEo') for r in (out.get('1IfDqR4n') or ()))
        rows = _map_event_resources(str(mid)) if not has_real_res else []
        if not rows:
            m_rows, is_story_only = _mission_multi_scene_resources(str(mid))
            if m_rows and (not has_real_res or is_story_only or str(mid) in _DRAGON_KING_MID_SET):
                rows = m_rows
        if rows:
            out = dict(out)
            out['1IfDqR4n'] = rows
        return out

    reply_pipeline._jp_map_event_res_wrapped = True
    cs.reply_pipeline = reply_pipeline
    print('JP compat: multi-scene map event & mission 1IfDqR4n resource groups enabled', flush=True)


# --- Exploration random encounters (2026-11-10) ------------------------------------------------------------------
# Explorations never had random battles (Global Offline too): the client picks them from EncountInfoResponse
# (6v0LPiRe), which the engine never sends. libgame: MapManager::checkEncount rolls the tile's F_ENCOUNT_FIELD_MST
# rate, then checkEncountFiled(field) -> EncountInfoList::drawing(field) = a uniform pick among the distinct
# 2fY1IomW (battle group) of the rows whose YzGa63QM == field; the group must be in BattleGroupMst (it is: the
# exploration bundle carries the mission's groups), and checkEnable(field, group, n) needs a row with
# h4Sjf96p == n, n = EncountLogList::getEncountNum (times met this mission; jp_encount.js pins it to 0).
# The original per-area tables are lost (no datamine has them), so: every field id of the JP F_ENCOUNT_FIELD_MST
# (except 99/100, rate 100 %, event tiles) gets every battle group of the mission (2fY1IomW = mission id + 2 digits)
# that the map binary does not use for its own fixed fights (content/field_group_bindings.json).
ENCOUNT_TAG = '6v0LPiRe'
ENCOUNT_FIELDS = (10, 11, 12, 13, 14, 20, 21, 22, 30, 31, 32, 40, 50, 60, 61, 62, 63, 64, 65, 66, 67, 70, 71, 72, 73, 74,
                  75, 110, 120, 130, 140, 150, 210, 211, 212, 220, 221, 222, 230, 231, 232, 240, 241, 242, 250, 251,
                  252, 260, 261, 262, 270, 271, 272, 280, 281, 282)


_TOP_HP, _SIZE, _BIND, _BAD_GROUPS, _WAVE_INFO = {}, {}, {}, set(), None
# Parts supplied by an overlay even though the raw content/battle TSVs lack them (jp_glance_castle:
# グランス城・探索 7640101/7640102). group_top_hp must not mark their group rows "bad", or
# install_encount's derive_mission filter drops every field group of those missions.
_REPAIRED_HP: dict[str, int] = {}


def register_repaired_parts(hp_by_id) -> None:
    """Let group_top_hp treat these part ids as present (id -> HP), then drop its cache."""
    _REPAIRED_HP.update({str(k): int(v) for k, v in hp_by_id.items()})
    if _TOP_HP:  # already computed: recompute with the newly registered parts
        _TOP_HP.clear()
        _SIZE.clear()
        _BAD_GROUPS.clear()


def _content():
    import os
    import battle_content
    return os.path.join(os.path.dirname(os.path.abspath(battle_content.__file__)), 'content')


def group_top_hp():
    """group id -> HP of its strongest monster; _SIZE: group id -> monster count (content/battle TSVs)."""
    if not _TOP_HP:
        import os
        base = _content()
        hp, part_ok, mon_ok = {}, set(), set()
        with open(os.path.join(base, 'battle', 'F_MONSTER_PARTS_MST.tsv'), encoding='utf-8') as fh:
            for line in fh:
                c = line.split('\t')
                if c[0].isdigit():
                    part_ok.add(c[0])
                if len(c) > 3 and c[3].isdigit():
                    hp[c[0]] = max(hp.get(c[0], 0), int(c[3]))
        with open(os.path.join(base, 'battle', 'F_MONSTER_MST.tsv'), encoding='utf-8') as fh:
            for line in fh:
                c = line.split('\t')
                if c[0].isdigit():
                    mon_ok.add(c[0])
        with open(os.path.join(base, 'battle', 'F_BATTLE_GROUP_MST.tsv'), encoding='utf-8') as fh:
            for line in fh:
                c = line.split('\t')
                if len(c) > 1 and not line.startswith('#'):
                    present = (c[1] in part_ok and c[1] in mon_ok) or c[1] in _REPAIRED_HP
                    if not present:
                        _BAD_GROUPS.add(c[0])
                    _TOP_HP[c[0]] = max(_TOP_HP.get(c[0], 0),
                                        hp.get(c[1], _REPAIRED_HP.get(c[1], 0)))
                    _SIZE[c[0]] = _SIZE.get(c[0], 0) + 1
        for bg in _BAD_GROUPS:
            _TOP_HP.pop(bg, None)
            _SIZE.pop(bg, None)
    return _TOP_HP


def bindings():
    if not _BIND:
        import json as _json, os
        with open(os.path.join(_content(), 'field_group_bindings.json'), encoding='utf-8') as fh:
            _BIND.update(_json.load(fh))
    return _BIND


def _median(v):
    v = sorted(x for x in v if x)
    return v[len(v) // 2] if v else 0


def _story_wave_info():
    """Return (non_boss_groups, boss_only_groups, dun_non_boss_groups) from F_MISSION_PHASE_MST + F_BATTLE_LOTTERY_MST."""
    global _WAVE_INFO
    if _WAVE_INFO is None:
        import os
        base = os.path.join(_content(), 'battle')
        lot_to_groups = {}
        with open(os.path.join(base, 'F_BATTLE_LOTTERY_MST.tsv'), encoding='utf-8') as fh:
            for line in fh:
                if line.startswith('#'):
                    continue
                c = line.rstrip('\n').split('\t')
                if len(c) >= 3:
                    lot_to_groups.setdefault(c[0], set()).add(c[2])
        phases_by_mid = {}
        with open(os.path.join(base, 'F_MISSION_PHASE_MST.tsv'), encoding='utf-8') as fh:
            for line in fh:
                if line.startswith('#'):
                    continue
                c = line.rstrip('\n').split('\t')
                if len(c) >= 11 and c[2] == '2':
                    gs = set(lot_to_groups.get(c[8], ())) | set(lot_to_groups.get(c[10], ()))
                    if c[10]:
                        gs.add(c[10])
                    phases_by_mid.setdefault(c[0], []).append((int(c[1]), gs))
        non_boss = set()
        boss_wave = set()
        mid_non_boss = {}
        for m, plist in phases_by_mid.items():
            plist.sort()
            nb = set()
            for idx, (_, gs) in enumerate(plist):
                if idx < len(plist) - 1:
                    nb.update(gs)
                else:
                    boss_wave.update(gs)
            non_boss.update(nb)
            mid_non_boss[m] = nb
        from player_state import _load_ndjson
        boss_only = boss_wave - non_boss
        dun_non_boss = {}
        missions = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
        for m, r in missions.items():
            if str(r.get('Y4VoF8yu')) != '2':
                dun = str(r.get('U9iHsau3') or '')
                if dun and m in mid_non_boss:
                    dun_non_boss.setdefault(dun, set()).update(mid_non_boss[m])
        _WAVE_INFO = (non_boss, boss_only, dun_non_boss)
    return _WAVE_INFO


def exploration_pool(mid):
    """Random-encounter groups of exploration `mid`, from the TSVs (no map list of them survives).

    Default: the groups numbered <mid>NN that are not scenario/boss fights, minus rare ones over 5x the
    pool's median HP.
    LATER ADDITIONS: 土の神殿・探索 1110104 is the first area of the game, but its <mid>NN groups are a later
    rework (10-12k HP) while the exploration's own map binary names the story groups 111010101-103 (90-100 HP).
    When the <mid>NN pool's median HP is over 10x the median of the dungeon's earlier story groups (or when
    <mid>NN is empty), use those story non-boss groups instead (preserving solo-spawn normal monsters while
    still excluding stage bosses and high-HP rares).
    """
    mid = str(mid)
    top, bind = group_top_hp(), bindings()
    non_boss, boss_only, dun_non_boss = _story_wave_info()
    bosses = {l['group'] for v in bind.get('scenario_links', {}).values() for l in v}
    scen_all = {str(g) for v in (_exploration_fix().get('mission_scenario_groups') or {}).values() for g in v}
    if mid in _DRAGON_KING_MID_SET:
        dk_pool = sorted(
            g for g in top
            if g.startswith('1920801') and len(g) == 9
            and g not in bosses and g not in scen_all and g not in boss_only
        )
        dk_med = _median(top[g] for g in dk_pool)
        if dk_med:
            dk_pool = [g for g in dk_pool if top[g] <= 5 * dk_med]
        return dk_pool, 'dragon king shared pool'
    pool = sorted(
        g for g in top
        if g.startswith(mid) and len(g) in (len(mid) + 1, len(mid) + 2)
        and g not in bosses and g not in scen_all and g not in boss_only
    )
    median = _median(top[g] for g in pool)
    if median:
        pool = [g for g in pool if top[g] <= 5 * median]
    early_set = set()
    if mid[-2:].isdigit():
        dun = mid[:-2]
        story = {dun + '%02d' % i for i in range(1, int(mid[-2:]))}
        early_set.update(
            g for g in top
            if g[:len(mid)] in story and len(g) in (len(mid) + 1, len(mid) + 2)
            and g not in bosses and g not in scen_all and g not in boss_only
        )
    from player_state import _load_ndjson
    mrow = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6').get(mid) or {}
    dun_id = str(mrow.get('U9iHsau3') or '')
    if dun_id in dun_non_boss:
        early_set.update(
            g for g in dun_non_boss[dun_id]
            if g in top and g not in bosses and g not in scen_all and g not in boss_only
        )
    early = sorted(early_set)
    pref6_fallback = False
    if len(mid) == 8 and not pool and not early and not mid.startswith('1'):
        pref6 = mid[:6]
        early = sorted(
            g for g in top
            if g.startswith(pref6) and len(g) in (8, 9, 10)
            and g not in bosses and g not in scen_all and g not in boss_only
        )
        pref6_fallback = bool(early)
    smed = _median(top[g] for g in early)
    if smed and (not pool or median > 10 * smed):
        min_size = 1 if pref6_fallback else 2
        return [
            g for g in early
            if (_SIZE.get(g, 0) >= min_size or g in non_boss or top[g] <= 1.5 * smed)
            and top[g] <= 3 * smed
        ], 'story groups (later rework skipped)'
    return pool, 'own groups'


def _is_esper_boss(row):
    """True for the 62 field esper-boss rooms (Y4VoF8yu=='2', gQR24kST=='1', 820xxxxx switch)."""
    if not isinstance(row, dict) or str(row.get('gQR24kST') or '') != '1':
        return False
    return any(s.strip().startswith('820') and len(s.strip()) == 8
               for s in str(row.get('dIPkNn61') or '').split(','))


_PARTS_DROPS = None


def _monster_parts_drops():
    """(monster_id, parts_num) -> tuple of 4-field drop entries ('cat:id:cnt:rate') from F_MONSTER_PARTS_MST.tsv."""
    global _PARTS_DROPS
    if _PARTS_DROPS is None:
        import json as _json, os
        drops = {}
        tsv_path = os.path.join(_content(), 'battle', 'F_MONSTER_PARTS_MST.tsv')
        with open(tsv_path, encoding='utf-8') as fh:
            first = fh.readline()
            idx_mon, idx_parts, idx_drop = 0, 1, 50
            if first.startswith('#'):
                try:
                    meta = _json.loads(first.lstrip('# ').strip())
                    fields = meta.get('fields') or []
                    if 'xqartN26' in fields and '6Yc4RkdM' in fields and '9BetM2Ds' in fields:
                        idx_mon = fields.index('xqartN26')
                        idx_parts = fields.index('6Yc4RkdM')
                        idx_drop = fields.index('9BetM2Ds')
                except (ValueError, TypeError) as exc:
                    print('JP compat: F_MONSTER_PARTS_MST.tsv header parse failed (%r); falling back to columns (0, 1, 50)' % (exc,), flush=True)
            else:
                fh.seek(0)
            for line in fh:
                if not line or line.startswith('#'):
                    continue
                c = line.rstrip('\r\n').split('\t')
                if len(c) <= max(idx_mon, idx_parts, idx_drop):
                    continue
                raw = c[idx_drop].strip()
                if not raw:
                    continue
                valid = []
                for entry in raw.split(','):
                    parts = entry.strip().split(':')
                    if len(parts) >= 4 and all(p.isascii() and p.isdigit() for p in parts[:4]):
                        valid.append(':'.join(parts[:4]))
                if valid:
                    drops[(c[idx_mon].strip(), c[idx_parts].strip() or '1')] = tuple(valid)
        _PARTS_DROPS = drops
    return _PARTS_DROPS


def _roll_drop_entries(entries, rng):
    rolled = []
    for it in entries:
        f = it.split(':')
        rate = int(f[3]) if len(f) > 3 and f[3].isdigit() else 100
        if rng.randint(1, 100) <= rate:
            rolled.append(it)
    return rolled


def encount_rows(mid, out, rng=None):
    """Build EncountInfo (ENCOUNT_TAG) rows for exploration random encounters.

    Binary contract (libgame.orig.so):
    - EncountInfoResponse::readParam (0x1dddf10): 4K8t5dVh -> m_unawaresFlg (+0xf8, !=0 = enemy preemptive).
      Pinned to '0' to disable unconditional enemy preemptive strikes in offline explorations.
    - EncountBattleScene::getDropItemList (0x16135e0) -> EncountInfoList::getDropItemList(field, group, n)
      (0x1d6e980) merges all EncountInfo rows matching (field, group, n), and MissionDropInfo::getDropItemList
      (0x1d7bd9c) tags each MissionDropItemInfo with (xqartN26=monsterId, 6Yc4RkdM=partsNum, Z0EN6jSh=dispOrder).
    - BattleScene::initDropInfo(MonsterUnit*) (0x161d700) attaches an item ONLY when all three match
      (getMonsterID, getPartsNum, getDispOrder). Therefore each (slot, parts) gets its own row with only its
      own rolled 4-field 9BetM2Ds drops — no duplication across slots, and EncountInfoList::drawing (0x1d6e794)
      deduplicates by group id so encounter rates stay unchanged.
    - Offline trade-off: jp_encount.c pins getEncountNum to 0, so re-encountering the same (field, group) within
      one exploration visit reuses that visit's rolled row (other fields and fresh entries roll independently).
    - Invariant: all rows for the same (field, group) share identical 4K8t5dVh='0', V2mCH5UR='', 14FMQseU='0'
      because getObject/drawing inspect a single row per group.
    """
    import random as _random
    import capture_server as cs
    rng = rng if rng is not None else _random
    row = cs.mission_row(mid) if hasattr(cs, 'mission_row') else None
    if str((row or {}).get('Y4VoF8yu')) != '2' or _is_esper_boss(row):  # explorations only, not esper boss rooms
        return []
    slots_by_group = {}
    for r in (out.get('Bi6hVv34') or []):
        if not isinstance(r, dict) or not r.get('2fY1IomW'):
            continue
        gid = str(r['2fY1IomW'])
        disp = str(r.get('Z0EN6jSh') or '1')
        mon_id = str(r.get('xqartN26') or '0')
        slots_by_group.setdefault(gid, []).append((disp, mon_id))
    for gid, s_list in slots_by_group.items():
        seen = set()
        dedup = []
        for item in sorted(s_list, key=lambda x: (int(x[0]) if x[0].isdigit() else 0, x[1])):
            if item not in seen:
                seen.add(item)
                dedup.append(item)
        slots_by_group[gid] = dedup

    parts_by_mon = {}
    for r in (out.get('bV34YIJQ') or []):
        if not isinstance(r, dict) or not r.get('xqartN26'):
            continue
        mon_id = str(r['xqartN26'])
        pnum = str(r.get('6Yc4RkdM') or '1')
        plist = parts_by_mon.setdefault(mon_id, [])
        if pnum not in plist:
            plist.append(pnum)
    for mon_id, plist in parts_by_mon.items():
        plist.sort(key=lambda x: int(x) if x.isdigit() else 0)

    groups = set(slots_by_group) | {
        str(r.get('2fY1IomW')) for v in out.values() if isinstance(v, list) for r in v
        if isinstance(r, dict) and r.get('2fY1IomW')
    }
    pool, why = exploration_pool(mid)
    missing = [g for g in pool if g not in groups]
    pool = [g for g in pool if g in groups]
    print('JP compat: encounters %s from %s: %s%s' % (mid, why, pool, (' (not in bundle: %s)' % missing) if missing else ''),
          flush=True)
    parts_drops = _monster_parts_drops()
    mid_s = str(mid)
    rows = []
    for f in ENCOUNT_FIELDS:
        f_s = str(f)
        for g in pool:
            slots = slots_by_group.get(g) or []
            slot_targets = []
            for disp, mon_id in slots:
                for pnum in (parts_by_mon.get(mon_id) or ['1']):
                    slot_targets.append((disp, mon_id, pnum))

            cand_targets = []
            rolled_rows = []
            for disp, mon_id, pnum in slot_targets:
                cands = parts_drops.get((mon_id, pnum))
                if not cands:
                    continue
                cand_targets.append((disp, mon_id, pnum, cands))
                rolled = _roll_drop_entries(cands, rng)
                if rolled:
                    rolled_rows.append((disp, mon_id, pnum, ','.join(rolled)))

            if not rolled_rows and cand_targets:
                # Guarantee at least one drop when a group has drop candidates so h4Sjf96p=0 reuse
                # cannot pin a group to zero drops for the entire visit (same convention as roll_drops).
                disp, mon_id, pnum, cands = rng.choice(cand_targets)
                rolled_rows.append((disp, mon_id, pnum, rng.choice(cands)))

            if rolled_rows:
                for disp, mon_id, pnum, drop_csv in rolled_rows:
                    rows.append({
                        'qo3PECw6': mid_s, 'YzGa63QM': f_s, '2fY1IomW': g, 'h4Sjf96p': '0',
                        'Z0EN6jSh': disp, 'xqartN26': mon_id, '6Yc4RkdM': pnum,
                        '9BetM2Ds': drop_csv, 'MZn8LC6H': '', 'g4voc2Aw': '', 'Vf5DGw07': '',
                        '4K8t5dVh': '0', 'V2mCH5UR': '', '14FMQseU': '0',
                    })
            else:
                # Group has no drop candidates at all: keep one placeholder row (omitting 9BetM2Ds
                # per SW-23 empty-CSV rule) so checkEnable/getObject still fire the encounter.
                disp, mon_id, pnum = slot_targets[0] if slot_targets else ('0', '0', '0')
                rows.append({
                    'qo3PECw6': mid_s, 'YzGa63QM': f_s, '2fY1IomW': g, 'h4Sjf96p': '0',
                    'Z0EN6jSh': disp, 'xqartN26': mon_id, '6Yc4RkdM': pnum,
                    'MZn8LC6H': '', 'g4voc2Aw': '', 'Vf5DGw07': '',
                    '4K8t5dVh': '0', 'V2mCH5UR': '', '14FMQseU': '0',
                })
    return rows


def _strip_broken_field_replies(replies):
    """Drop authored jnw49dUq@<mid> entries for Y4VoF8yu=='2' missions that lack 1IfDqR4n (e.g. 1115005 Ifrit)."""
    if not isinstance(replies, dict):
        return 0
    from player_state import mission_row
    removed = []
    for key in list(replies.keys()):
        if not isinstance(key, str) or not key.startswith('jnw49dUq@'):
            continue
        mid = key.split('@', 1)[1]
        spec = replies.get(key)
        if not isinstance(spec, dict) or spec.get('1IfDqR4n'):
            continue
        row = mission_row(mid)
        if row is not None and str(row.get('Y4VoF8yu') or '') == '2':
            replies.pop(key, None)
            removed.append(mid)
    if removed:
        print('JP compat: dropped broken field jnw49dUq overrides %s (using field_mission_bundle)' % (removed,), flush=True)
    return len(removed)


def install_encount(server):
    import capture_server as cs
    import battle_content as bc
    import ffbe_state as fs
    inner = cs.reply_pipeline
    field_bundle = bc.field_mission_bundle
    orig_derive = bc.derive_mission
    scen_map = {
        str(k): [str(x) for x in v]
        for k, v in (_exploration_fix().get('mission_scenario_groups') or {}).items()
    }

    _strip_broken_field_replies(getattr(fs.State, 'replies', None))
    orig_reload = getattr(cs, 'reload_replies_if_changed', None)
    if callable(orig_reload) and not getattr(orig_reload, '_jp_strip_field_wrapped', False):
        def _reload_and_strip():
            res = orig_reload()
            _strip_broken_field_replies(getattr(fs.State, 'replies', None))
            return res
        _reload_and_strip._jp_strip_field_wrapped = True
        cs.reload_replies_if_changed = _reload_and_strip

    _dun_sb_cache = None

    def _dungeon_scenario_groups():
        nonlocal _dun_sb_cache
        if _dun_sb_cache is not None:
            return _dun_sb_cache
        sb_by_dun = {}
        replies = getattr(fs.State, 'replies', None) or {}
        for row in (replies.get('29JRaDbd') or {}).get('YjHhvN65') or []:
            if not isinstance(row, dict):
                continue
            sbid = str(row.get('ja07xgLF') or '')
            bg = str(row.get('2fY1IomW') or '')
            if len(sbid) >= 7 and bg:
                sb_by_dun.setdefault(sbid[:-2], []).append(bg)
        _dun_sb_cache = sb_by_dun
        return _dun_sb_cache

    def derive_mission(mission, source, break_status=None, field_groups=None):
        if field_groups is not None:
            top = group_top_hp()
            field_groups = {g for g in field_groups if str(g) in top and str(g) not in _BAD_GROUPS}
        return orig_derive(mission, source, break_status=break_status, field_groups=field_groups)

    bc.derive_mission = derive_mission

    def field_mission_bundle(carrier, mission):
        # the bundle carries only <mid>NN groups and the map's own list; add the chosen pool's groups (and their
        # monsters/skills) so the client can fight them (story groups 1110101xx/1110103xx for 1110104).
        mid = str(mission.get('qo3PECw6'))
        dun = str(mission.get('U9iHsau3') or '')
        try:
            top = group_top_hp()
            pool = [] if _is_esper_boss(mission) else exploration_pool(mid)[0]
            if bc._FIELD_GROUP_BINDINGS is None:
                bc._FIELD_GROUP_BINDINGS = {k: list(v) for k, v in bindings()['missions'].items()}
            have = bc._FIELD_GROUP_BINDINGS.setdefault(mid, [])
            mid_own = [
                g for g in sorted(top)
                if g.startswith(mid) and len(g) in (len(mid) + 1, len(mid) + 2)
            ]
            scen_own = [g for g in scen_map.get(mid, ()) if g in top]
            dun_sb = [g for g in _dungeon_scenario_groups().get(dun, ()) if g in top]
            extra_esper = []
            if not mid_own and not scen_own and not dun_sb:
                sw = str(mission.get('dIPkNn61') or '')
                is_esper = any(s.strip().startswith('820') and len(s.strip()) == 8 for s in sw.split(','))
                if is_esper and len(mid) >= 5:
                    pref = mid[:-2]
                    extra_esper = [g for g in sorted(top) if g.startswith(pref) and len(g) == len(mid) + 2]
            for g in pool + mid_own + scen_own + dun_sb + extra_esper:
                if g not in have:
                    have.append(g)
        except Exception as e:
            print('JP compat: encounter groups not added %r' % (e,), flush=True)
        return field_bundle(carrier, mission)

    bc.field_mission_bundle = field_mission_bundle

    def reply_pipeline(spec, *args, **kwargs):
        out = inner(spec, *args, **kwargs)
        reply_id = kwargs.get('reply_id') if 'reply_id' in kwargs else (args[0] if args else None)
        mid = kwargs.get('mid')
        if not mid:
            plaintext = kwargs.get('plaintext') if 'plaintext' in kwargs else (args[1] if len(args) > 1 else None)
            from ffbe_battle import mission_id_from
            mid = mission_id_from(plaintext)
        mid_s = str(mid or '')
        if (reply_id == 'jnw49dUq' and mid_s and isinstance(out, dict)
                and isinstance(out.get('Bi6hVv34'), list)):
            try:
                rows = encount_rows(mid_s, out)
                if rows:
                    out = dict(out); out[ENCOUNT_TAG] = rows
                    n_groups = len({r['2fY1IomW'] for r in rows})
                    print('JP compat: encounters for %s: %d groups x %d fields (%d rows)' % (mid_s, n_groups, len(ENCOUNT_FIELDS), len(rows)), flush=True)
            except Exception as e:
                print('JP compat: encounters failed %r' % (e,), flush=True)
        if reply_id in ('jnw49dUq', '29JRaDbd', 'BSq28mwY') and mid_s in _DRAGON_KING_MID_SET and isinstance(out, dict):
            existing = list(out.get('JR7jZci2') or []) if isinstance(out.get('JR7jZci2'), list) else []
            seen = {
                (str(r.get('ja07xgLF') or ''), str(r.get('2fY1IomW') or ''))
                for r in existing if isinstance(r, dict)
            }
            added = [
                dict(r) for r in _DRAGON_KING_SCENARIO_DROPS
                if (r['ja07xgLF'], r['2fY1IomW']) not in seen
            ]
            if added:
                out = dict(out)
                out['JR7jZci2'] = existing + added
        if reply_id in ('jnw49dUq', '29JRaDbd', 'BSq28mwY') and mid_s in _BLUE_ORB_EXPLORATION_MIDS and isinstance(out, dict):
            existing = list(out.get('JR7jZci2') or []) if isinstance(out.get('JR7jZci2'), list) else []
            seen = {
                (str(r.get('ja07xgLF') or ''), str(r.get('2fY1IomW') or ''))
                for r in existing if isinstance(r, dict)
            }
            added = [
                dict(r) for r in _BLUE_ORB_SCENARIO_DROPS
                if (r['ja07xgLF'], r['2fY1IomW']) not in seen
            ]
            if added:
                out = dict(out)
                out['JR7jZci2'] = existing + added
        return out

    cs.reply_pipeline = reply_pipeline
    print('JP compat: exploration random encounters (EncountInfo) enabled', flush=True)


# --- Monster skill names by id, monster names (2026-11-10) ---------------------------------------------------------------------
# jp_korean.localize_skills renames a MonsterSkillMstResponse (Wp39QX52) row only when its name equals the JP source
# text. Bundles derived from content/battle/F_MONSTER_SKILL_MST.tsv (explorations, derived missions) carry the
# Global ENGLISH names (110060 Banish), so nothing matched and skills showed in English. Here: by id only.
def install_skill_names(server):
    import json as _json, os
    import capture_server as cs
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_monster_skills_ko.json'), encoding='utf-8') as fh:
        skills = _json.load(fh)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jp_monster_names_ko.json'), encoding='utf-8') as fh:
        names = _json.load(fh)
    inner = cs.reply_pipeline

    def reply_pipeline(spec, *args, **kwargs):
        out = inner(spec, *args, **kwargs)
        rows = out.get('Wp39QX52') if isinstance(out, dict) else None
        if isinstance(rows, list):
            new = []
            for r in rows:
                e = skills.get(str(r.get('6E5u1xrs'))) if isinstance(r, dict) else None
                if e and r.get('G4L0YIB2') != e['translation']:
                    r = dict(r, G4L0YIB2=e['translation'])
                new.append(r)
            out = dict(out); out['Wp39QX52'] = new
        # Monster names (MonsterPartsMst bV34YIJQ, MonsterMst wbet57nF) carry the JP text; jp_korean.localize_monsters
        # wraps server.reply_pipeline, which capture_server does not call (it imported the function), so do it here.
        for g in ('bV34YIJQ', 'wbet57nF'):
            rows = out.get(g) if isinstance(out, dict) else None
            if isinstance(rows, list):
                out = dict(out)
                out[g] = [dict(r, G4L0YIB2=names[r['G4L0YIB2']]) if isinstance(r, dict) and r.get('G4L0YIB2') in names else r
                          for r in rows]
        return out

    cs.reply_pipeline = reply_pipeline
    print('JP compat: monster skill names by id (%d), monster names (%d)' % (len(skills), len(names)), flush=True)


# --- Exchange shop: drop offers the JP client cannot draw (2026-11-10, docs/plans/2026-11-10-jp-shop.md step A) ------
# GachaSelectEntryRequest (6nTcSp4R) -> exvius_shop_catalogue.entry sends the Global catalogue (VIP list, recovered
# permanent_shops.json, Global medal fragments). The Obnixus tab (category 4) offered 12 units missing from the JP
# F_UNIT_MST and 4 conflicting ids; opening it crashed in GameUtils::getUnitParamFromLv (SIGSEGV 11-10 11:27:10).
# Here: catalogue() keeps only offers whose rewards and currency exist in the JP masters (jp_valid_ids.json, made by
# build/make_jp_valid_ids.py) and are not conflicting units; shops left without offers are dropped. entry, purchase
# and labels all read the module-global catalogue(), so the screen and the purchase path use the same list.
_SHOP_TOP_BANNER_BIDS = ('49901', '49919', '80254', '80255', '80256', '80258', '80159', '80157')
VIP_DETAIL_ID = '850001000'   # exvius_shop_catalogue: hard-coded monthly VIP stock (14 offers, 8 on JP tables)


def install_shop(server):
    import json as _json, os, shutil as _sh
    from functools import lru_cache
    import exvius_shop_catalogue as sc
    here = os.path.dirname(os.path.abspath(__file__))

    # Sync bundled official shop banner PNGs into <exvius>/data/static/client/files/ko/shop_banner/
    # so existing 0.1.8 devices receive the images on APK/IPA update without a separate data pack.
    st = getattr(server, 'st', None)
    state_file = getattr(st, 'STATE_FILE', None)
    src_banners = os.path.join(here, 'shop_banners')
    if state_file and os.path.isdir(src_banners):
        exvius_root = os.path.dirname(os.path.dirname(os.path.abspath(state_file)))
        dst_banners = os.path.join(exvius_root, 'data', 'static', 'client', 'files', 'ko', 'shop_banner')
        os.makedirs(dst_banners, exist_ok=True)
        for fn in os.listdir(src_banners):
            if not fn.endswith('.png'):
                continue
            sp = os.path.join(src_banners, fn)
            dp = os.path.join(dst_banners, fn)
            if not os.path.isfile(dp) or os.path.getsize(dp) != os.path.getsize(sp):
                _sh.copyfile(sp, dp)

    with open(os.path.join(here, 'jp_valid_ids.json'), encoding='utf-8') as fh:
        data = _json.load(fh)
    with open(os.path.join(here, 'jp_shops.json'), encoding='utf-8') as fh:
        jp_shops = _json.load(fh)
    gl_perm_path = os.path.join(here, 'gl_permanent_shops.json')
    try:
        with open(gl_perm_path, encoding='utf-8') as fh:
            gl_perm_shops = _json.load(fh)
    except (OSError, ValueError):
        gl_perm_shops = {'shops': [], 'names': {}}
    names = dict(jp_shops['names'])
    for k_name, v_name in (gl_perm_shops.get('names') or {}).items():
        if v_name:
            names.setdefault(str(k_name), str(v_name))
    valid = {int(k): set(v) for k, v in data['kinds'].items()}
    conflict = set(data['conflict_units'])
    original = sc.catalogue
    if getattr(original, '_jp_shop_wrapped', False):
        return
    if hasattr(original, '__wrapped__'):
        original.cache_clear()

    def known(kind, iid):
        kind, iid = int(kind), str(iid)
        if kind == 10 and iid in conflict:
            return False
        ids = valid.get(kind)
        return ids is None or iid in ids     # kinds without a JP table (lapis 50, gil 30, ...) are kept

    shop_meta = {'owned_did': '851000100', 'event_dids': set(), 'did_to_bid': {}, 'gl_perm_dids': set()}

    @lru_cache(maxsize=1)
    def catalogue():
        details, products, offers = original()
        # Upstream permanent_shops.json generates 850001003..850001016 (Obnixus/Xenostone); we serve them
        # cleanly via gl_permanent_shops.json (with Korean titles, non-colliding IDs & GL-1074 fallback),
        # while merging GL EX Coin (850001001) and Daily Coin (850001002) with existing v0.2.0 lineups.
        upstream_gl_cow_dids = {str(850001003 + i) for i in range(14)}
        dropped = {}
        kept_offers = {}
        for pid, offer in offers.items():
            if str(offer.get('detail') or '') in upstream_gl_cow_dids:
                continue
            bad = [(r['kind'], r['id']) for r in offer['rewards'] if not known(r['kind'], r['id'])]
            kind, currency = offer['cost']
            if not known(kind, currency):
                bad.append(('cost', currency))
            if bad:
                dropped[pid] = bad
            else:
                kept_offers[pid] = offer
        kept_products = [p for p in products if str(p['jPV7Xc4N']) in kept_offers]
        # VIP shop without monthly limits (user 2026-11-21: offline, trust moogles etc. are too scarce).
        # Same unlimited value the gil shop already uses: offer limit 2147483647, product row uYcL8IQ1 '-1'.
        vip_unlimited = 0
        for pid, offer in list(kept_offers.items()):
            if offer['detail'] == VIP_DETAIL_ID and offer['limit'] != 2147483647:
                kept_offers[pid] = dict(offer, limit=2147483647)
                vip_unlimited += 1
        for p in kept_products:
            if str(p['3X1gLufw']) == VIP_DETAIL_ID:
                p['uYcL8IQ1'] = '-1'
        if vip_unlimited:
            print('JP compat: VIP shop limits removed on %d product(s)' % vip_unlimited, flush=True)
        live = {str(p['3X1gLufw']) for p in kept_products}
        kept_details = [dict(d) for d in details if str(d['3X1gLufw']) in live]
        titles = {'VIP Shop': 'VIP 상점', 'EX Coin Shop': 'EX 코인 상점', 'Daily Coin Shop': '데일리 코인 상점'}
        cost_of = {o['detail']: o['cost'] for o in kept_offers.values()}
        for d in kept_details:
            kind, currency = cost_of[str(d['3X1gLufw'])]
            title = titles.get(d['6uvHX2JG']) or (int(kind) == 20 and names.get('20:%s' % currency))
            if title:
                d['6uvHX2JG'] = title
            if d['JV8AIH3n'] == '6':
                d['JV8AIH3n'] = '4'     # JP category 6 is the ギルで購入 tile: gil shop only
        print('JP compat: exchange shops %d/%d, offers %d/%d kept (dropped %d: %s)'
              % (len(kept_details), len(details), len(kept_offers), len(offers), len(dropped),
                 ', '.join('%s=%s' % (pid, bad) for pid, bad in list(dropped.items())[:12])), flush=True)

        # --- v0.2.1 GL 16 Permanent Shops (EX Coin, Daily Coin, 13 Obnixus incl. Volt, Xenostone) ---
        # Merge EX Coin (850001001) & Daily Coin (850001002) preserving all existing v0.2.0 products,
        # and add the 14 CoW/Obnixus/Xenostone permanent shops under non-colliding 852000001..852000014.
        gl_perm_d, gl_perm_p = [], []
        kept_details_by_did = {str(d['3X1gLufw']): d for d in kept_details}
        gl_perm_count = 0
        for s_idx, gshop in enumerate(gl_perm_shops.get('shops') or ()):
            did = str(gshop.get('detail_id') or '')
            cur = gshop.get('currency') or [20, '0']
            cur_kind, cur_id = int(cur[0]), str(cur[1])
            cat_str = str(gshop.get('category') or 4)
            monthly = gshop.get('reset_months') or False
            if gshop.get('merge_with_existing') and did in kept_details_by_did:
                # Merge cleanly into existing 850001001 / 850001002 while keeping all v0.2.0 items.
                d_row = kept_details_by_did[did]
                d_row['6uvHX2JG'] = str(gshop.get('name') or d_row.get('6uvHX2JG') or '')
                d_row['JV8AIH3n'] = cat_str
                d_row['0GgK6ytT'] = '%d:%s' % (cur_kind, cur_id)
                existing_rewards = set()
                for p in kept_products:
                    if str(p.get('3X1gLufw')) == did:
                        existing_rewards.add(str(p.get('P4puB2ch') or ''))
                for pid, offer in list(kept_offers.items()):
                    if str(offer.get('detail')) == did:
                        kept_offers[pid] = dict(offer, cost=(cur_kind, cur_id), monthly=monthly)
                for pos, row in enumerate(gshop.get('products') or ()):
                    rew_str = str(row['reward'])
                    if rew_str in existing_rewards:
                        continue
                    pid = str(960000000 + s_idx * 1000 + pos)
                    limit = int(row['limit'])
                    gl_perm_p.append({'jPV7Xc4N': pid, '3X1gLufw': did, 'P4puB2ch': rew_str,
                                      'e4mG8jTc': str(row['price']), 'uYcL8IQ1': str(-1 if limit == 2147483647 else limit),
                                      'Z0EN6jSh': '0', '6uvHX2JG': '', 'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END,
                                      'fbcj5Aq9': '', 'JasF1S3u': ''})
                    kept_offers[pid] = {'detail': did, 'rewards': sc.parse(rew_str), 'cost': (cur_kind, cur_id),
                                        'price': int(row['price']), 'limit': limit, 'monthly': monthly}
                    existing_rewards.add(rew_str)
                gl_perm_count += 1
            elif did:
                gl_perm_d.append({'3X1gLufw': did, 'X1IuZnj2': '0', 'JV8AIH3n': cat_str,
                                  'Z0EN6jSh': '0', 'fSxqkF10': '0', 'uYcL8IQ1': '-1',
                                  '6uvHX2JG': str(gshop.get('name') or ''),
                                  'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END,
                                  '0GgK6ytT': '%d:%s' % (cur_kind, cur_id)})
                for pos, row in enumerate(gshop.get('products') or ()):
                    pid = str(960000000 + s_idx * 1000 + pos)
                    rew_str = str(row['reward'])
                    limit = int(row['limit'])
                    gl_perm_p.append({'jPV7Xc4N': pid, '3X1gLufw': did, 'P4puB2ch': rew_str,
                                      'e4mG8jTc': str(row['price']), 'uYcL8IQ1': str(-1 if limit == 2147483647 else limit),
                                      'Z0EN6jSh': '0', '6uvHX2JG': '', 'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END,
                                      'fbcj5Aq9': '', 'JasF1S3u': ''})
                    kept_offers[pid] = {'detail': did, 'rewards': sc.parse(rew_str), 'cost': (cur_kind, cur_id),
                                        'price': int(row['price']), 'limit': limit, 'monthly': monthly}
                gl_perm_count += 1

        # JP permanent shops (jp_shops.json, made by build/make_jp_shops.py from saved guide pages) go first.
        add_d, add_p = [], []
        for index, shop in enumerate(jp_shops['shops']):
            did = str(851000000 + index)
            kind, currency = shop['currency']
            add_d.append({'3X1gLufw': did, 'X1IuZnj2': '0', 'JV8AIH3n': str(shop['category']),
                          'Z0EN6jSh': '0', 'fSxqkF10': '0', 'uYcL8IQ1': '-1', '6uvHX2JG': shop['name'],
                          'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END, '0GgK6ytT': '%d:%s' % (kind, currency)})
            for pos, row in enumerate(shop['products']):
                pid = str(951000000 + index * 1000 + pos)
                limit = int(row['limit'])
                add_p.append({'jPV7Xc4N': pid, '3X1gLufw': did, 'P4puB2ch': row['reward'],
                              'e4mG8jTc': str(row['price']), 'uYcL8IQ1': str(-1 if limit == 2147483647 else limit),
                              'Z0EN6jSh': '0', '6uvHX2JG': '', 'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END,
                              'fbcj5Aq9': '', 'JasF1S3u': ''})
                kept_offers[pid] = {'detail': did, 'rewards': sc.parse(row['reward']), 'cost': (kind, str(currency)),
                                    'price': int(row['price']), 'limit': limit,
                                    'monthly': shop['reset_months'] or False}
        all_d = add_d + kept_details + gl_perm_d
        all_p = add_p + kept_products + gl_perm_p

        # --- Fragment Select Ticket Exchange (20:106213510, smart grouping in category 5) -----------
        # 507 JP (250*) + 61 GL (310*) unit fragments, 1 ticket = 5 fragments, unlimited.
        # 851000100 = owned-unit fragments (filtered dynamically in entry()); 851000101..104 = NVA / FFBE / FF / Collab.
        import exvius_actions_shops as sh
        ex_groups = {}
        ex_frag_ids = set()
        for row in sh._rows('F_NV_EX_CLASS_UP_MST'):
            grp = str(row.get('JPW8Vs40') or '')
            for iid in _iter_frag_ids(row.get('KCk8u0am'), prefixes=('250', '310')):
                ex_frag_ids.add(iid)
                if grp and grp != '0':
                    ex_groups.setdefault(iid, set()).add(grp)
        nva_frags = {
            iid
            for row in sh._rows('F_UNIT_CLASS_UP_MST')
            for iid in _iter_frag_ids(row.get('KCk8u0am'), prefixes=('250', '310'), allowed_310=ex_frag_ids)
        }
        for row in sh._rows('F_ITEM_MST'):
            iid = str(row.get('tL6G9egd') or '').strip()
            if iid in ex_frag_ids or iid in nva_frags:
                name = str(row.get('G4L0YIB2') or '').strip()
                if name:
                    names.setdefault('20:%s' % iid, name)
        v20 = {str(iid) for iid in valid.get(20, ())}
        frag_pool = {iid for iid in v20 if iid.startswith('250')} | (ex_frag_ids & v20) | (nva_frags & v20)
        all_frags = sorted(
            frag_pool,
            key=lambda iid: (names.get('20:%s' % iid) or str(iid), str(iid)),
        )
        frag_groups = [('851000100', '보유 유닛', list(all_frags)),
                       ('851000101', '★7→NV 각성', []),
                       ('851000102', 'FFBE 오리지널', []),
                       ('851000103', 'FF 시리즈', []),
                       ('851000104', '콜라보', [])]
        for iid in all_frags:
            if iid in nva_frags:
                frag_groups[1][2].append(iid)
            else:
                grp_ids = ex_groups.get(iid) or ()
                uid = next(iter(sorted(grp_ids)), '')
                if uid.startswith(('100', '401')):
                    frag_groups[2][2].append(iid)
                elif uid.startswith('2'):
                    frag_groups[3][2].append(iid)
                else:
                    frag_groups[4][2].append(iid)

        frag_d, frag_p = [], []
        for g_idx, (did, title, items) in enumerate(frag_groups):
            if not items:
                continue
            frag_d.append({'3X1gLufw': did, 'X1IuZnj2': '0', 'JV8AIH3n': '5',
                           'Z0EN6jSh': '0', 'fSxqkF10': '0', 'uYcL8IQ1': '-1', '6uvHX2JG': title,
                           'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END, '0GgK6ytT': '20:106213510'})
            for pos, iid in enumerate(items):
                pid = str(952000000 + g_idx * 1000 + pos)
                reward_str = '20:%s:5' % iid
                frag_p.append({'jPV7Xc4N': pid, '3X1gLufw': did, 'P4puB2ch': reward_str,
                               'e4mG8jTc': '1', 'uYcL8IQ1': '-1', 'Z0EN6jSh': '0',
                               '6uvHX2JG': '', 'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END,
                               'fbcj5Aq9': '', 'JasF1S3u': ''})
                kept_offers[pid] = {'detail': did, 'rewards': sc.parse(reward_str),
                                    'cost': (20, '106213510'), 'price': 1,
                                    'limit': 2147483647, 'monthly': False}

        all_d = frag_d + all_d
        all_p = frag_p + all_p

        # Cache Vision Card Korean names from F_VISION_CARD_MST for labels() fallback.
        vc_names_mst = {}
        for row in sh._rows('F_VISION_CARD_MST'):
            vid = str(row.get('5giCMUd2') or '').strip()
            vname = str(row.get('G4L0YIB2') or '').strip()
            if vid and vname:
                vc_names_mst[vid] = vname
        shop_meta['vc_names'] = vc_names_mst

        # --- Map every exchange shop's 3X1gLufw (did) to a JP F_BANNER_MST row ------------------------
        # Trust Coin (cat 3) uses ShopExchangeItemListScene -> BannerMst type 4 (native JP art).
        # Categories 4/5/6 use NVShopItemListScene -> BannerMst type 18 (1X65WPLU == 3X1gLufw).
        banner_rows = [r for r in sh._rows('F_BANNER_MST') if str(r.get('w2A76noc') or '') == '18']
        by_img_url = {}
        for r in banner_rows:
            img = str(r.get('6Dgaqir0') or '')
            url = str(r.get('1X65WPLU') or '').strip()
            bid = str(r.get('fSxqkF10') or '').strip()
            if img and url.isdigit() and bid.isdigit():
                by_img_url.setdefault(img, {})
                if url not in by_img_url[img]:
                    by_img_url[img][url] = bid

        fixed_map = {
            '851000000': ('1600000', '49901'),  # 트러스트 코인 교환 (cat 3, type 4 native)
            '851000001': ('1500059', '49919'),  # 길 상점 (cat 6, type 18 -> gil_shop.png)
            '851000002': ('1500314', '80254'),  # 스타쿼츠 교환소 (cat 4, type 18 -> starquartz_exchange.png)
            '850001000': ('1500315', '80255'),  # VIP 상점 (cat 4, type 18 -> vip_top.png)
            '850001001': ('1500316', '80256'),  # EX 코인 상점 (cat 4, type 18 -> excoinexchange.png)
            '850001002': ('1500318', '80258'),  # 데일리 코인 상점 (cat 4, type 18 -> daily_coin_shop.png)
            '851000003': ('1500218', '80157'),  # 레이드 코인 교환소 (cat 4, type 18 -> bn_20200430_nvshop_daily.png)
            '851000004': ('1500016', '49943'),  # 레드 스타쿼츠 교환소 (cat 4, type 18 -> bn_20200430_nvshop_daily.png)
        }
        used_urls = {u for u, _ in fixed_map.values()}
        kakera_pool = [(u, b) for u, b in by_img_url.get('bn_20201130_nv_weekly.png', {}).items() if u not in used_urls]
        event_pool = [(u, b) for u, b in by_img_url.get('bn_20200430_nvshop_daily.png', {}).items() if u not in used_urls]

        did_remap = {}
        did_to_bid = {}
        k_idx = 0
        e_idx = 0
        owned_did = '851000100'
        event_dids = set()
        gl_perm_dids = set()
        for d in all_d:
            old_did = str(d.get('3X1gLufw') or '')
            if old_did in fixed_map:
                new_did, bid = fixed_map[old_did]
            elif old_did.startswith('8510001') and k_idx < len(kakera_pool):
                new_did, bid = kakera_pool[k_idx]
                k_idx += 1
                used_urls.add(new_did)
                if old_did == '851000100':
                    owned_did = new_did
            elif old_did.startswith('852000'):
                # v0.2.1 GL CoW/Obnixus/Xenostone shops: non-colliding BannerMst type-18
                # URL+bid from event_pool, never touching fixed_map (851000004/850001001/850001002);
                # tracked in gl_perm_dids so entry() smart-filters them by currency balance (> 0).
                while e_idx < len(event_pool) and event_pool[e_idx][0] in used_urls:
                    e_idx += 1
                if e_idx < len(event_pool):
                    new_did, bid = event_pool[e_idx]
                    e_idx += 1
                    used_urls.add(new_did)
                else:
                    new_did, bid = old_did, str(d.get('fSxqkF10') or '0')
                gl_perm_dids.add(new_did)
            elif old_did.startswith('850000') and str(d.get('JV8AIH3n')) == '5' and e_idx < len(event_pool):
                while e_idx < len(event_pool) and event_pool[e_idx][0] in used_urls:
                    e_idx += 1
                if e_idx < len(event_pool):
                    new_did, bid = event_pool[e_idx]
                    e_idx += 1
                    used_urls.add(new_did)
                else:
                    new_did, bid = old_did, str(d.get('fSxqkF10') or '0')
                event_dids.add(new_did)
            else:
                new_did, bid = old_did, str(d.get('fSxqkF10') or '0')
                if old_did.startswith('850000') and str(d.get('JV8AIH3n')) == '5':
                    event_dids.add(new_did)
            did_remap[old_did] = new_did
            if bid and bid != '0':
                did_to_bid[new_did] = bid
            d['3X1gLufw'] = new_did
            d['fSxqkF10'] = bid

        for p in all_p:
            old_did = str(p.get('3X1gLufw') or '')
            if old_did in did_remap:
                p['3X1gLufw'] = did_remap[old_did]
        for offer in kept_offers.values():
            old_did = str(offer.get('detail') or '')
            if old_did in did_remap:
                offer['detail'] = did_remap[old_did]

        shop_meta['owned_did'] = owned_did
        shop_meta['event_dids'] = event_dids
        shop_meta['did_to_bid'] = did_to_bid
        shop_meta['gl_perm_dids'] = gl_perm_dids

        # Normalize unit(10) and Vision Card(27) shop reward tuples so GachaSelectProductMst::
        # setAnalyzeTargetInfo always populates targetLv (+0xe8) >= 1 instead of 0 (which crashes
        # VisionCardGrowMst::getGrowthRate via arr[-1] when opening Vision Card detail from
        # NVShopItemListScene). Native crash_guard_vc_growth_rate acts as second-line defense.
        def _normalize_shop_reward_lv(raw):
            parts = []
            changed = False
            for entry in filter(None, str(raw or '').split(',')):
                fields = [f.strip() for f in entry.split(':')]
                if (len(fields) == 3 and fields[0] in ('10', '27')
                        and all(f.isascii() and f.isdigit() for f in fields)):
                    parts.append(':'.join(fields + ['100', '1']))
                    changed = True
                elif (len(fields) == 4 and fields[0] in ('10', '27')
                        and fields[3] == '100'
                        and all(f.isascii() and f.isdigit() for f in fields)):
                    parts.append(':'.join(fields + ['1']))
                    changed = True
                elif (len(fields) >= 5 and fields[0] in ('10', '27')
                        and fields[4] == '0'
                        and all(f.isascii() and f.isdigit() for f in fields)):
                    fields[4] = '1'
                    parts.append(':'.join(fields))
                    changed = True
                else:
                    parts.append(entry.strip())
            return ','.join(parts), changed

        vc_lv_fixed = 0
        for p in all_p:
            new_rew, changed = _normalize_shop_reward_lv(p.get('P4puB2ch'))
            if changed:
                p['P4puB2ch'] = new_rew
                pid = str(p.get('jPV7Xc4N') or '')
                if pid in kept_offers:
                    kept_offers[pid] = dict(kept_offers[pid], rewards=sc.parse(new_rew))
                vc_lv_fixed += 1

        for n, d in enumerate(all_d):
            d['Z0EN6jSh'] = str(n + 1)
        for n, p in enumerate(all_p):
            p['Z0EN6jSh'] = str(n + 1)
        print('JP compat: JP exchange shops added: %s; fragment select groups: %s; banners mapped %d/%d; targetLv fixed %d'
              % (', '.join('%s(cat %s, %d)' % (s['key'], s['category'], len(s['products'])) for s in jp_shops['shops']),
                 ', '.join('%s(%d)' % (d['3X1gLufw'], sum(1 for p in frag_p if p['3X1gLufw'] == d['3X1gLufw'])) for d in frag_d),
                 len(did_to_bid), len(all_d), vc_lv_fixed),
              flush=True)
        return all_d, all_p, kept_offers

    orig_entry = sc.entry

    @lru_cache(maxsize=4)
    def _fragment_master_index(mst_dir=''):
        import exvius_actions_shops as sh
        unit_rows = sh._table('F_UNIT_MST', '3HriTp6B')
        cu_rows = sh._table('F_UNIT_CLASS_UP_MST', '3HriTp6B')
        ex_rows = sh._rows('F_NV_EX_CLASS_UP_MST')
        ex_by_grp = {}
        ex_frag_ids = set()
        for row in ex_rows:
            grp = str(row.get('JPW8Vs40') or '')
            for iid in _iter_frag_ids(row.get('KCk8u0am'), prefixes=('250', '310')):
                ex_frag_ids.add(iid)
                if grp and grp != '0':
                    ex_by_grp.setdefault(grp, set()).add(iid)
        by_root = {}
        for uid, row in unit_rows.items():
            root = str(row.get('woghJa61') or uid)
            cu = cu_rows.get(str(row.get('3HriTp6B') or ''))
            cu_frags = list(
                _iter_frag_ids(cu.get('KCk8u0am'), prefixes=('250', '310'), allowed_310=ex_frag_ids)
            ) if cu else []
            grp = str(row.get('JPW8Vs40') or '')
            if cu_frags or (grp and grp != '0'):
                by_root.setdefault(root, []).append((grp if grp and grp != '0' else '', cu_frags))
        return by_root, ex_by_grp

    def _owned_fragment_ids(player):
        import player_state as ps_mod
        from player_state import unit_mst
        by_root, ex_by_grp = _fragment_master_index(str(getattr(ps_mod, 'MST_DIR', '') or ''))
        owned_roots = set()
        owned_grps = set()
        for u in player.data.get('roster', []):
            m = unit_mst(u.get('master_id')) or {}
            root = str(m.get('woghJa61') or u.get('master_id') or '')
            if root:
                owned_roots.add(root)
            grp = str(m.get('JPW8Vs40') or '')
            if grp and grp != '0':
                owned_grps.add(grp)
        frags = set()
        for root in owned_roots:
            for grp, cu_frags in by_root.get(root, ()):
                if grp:
                    owned_grps.add(grp)
                frags.update(cu_frags)
        for grp in owned_grps:
            frags |= ex_by_grp.get(grp, set())
        return frags

    def entry(spec, req):
        from ffbe_state import State
        out = orig_entry(spec, req)
        player = State.player
        if player is None or not isinstance(out, dict):
            return out
        converted_coins = normalize_raid_coins(player)
        if converted_coins > 0:
            try:
                if getattr(st, 'STATE_FILE', None):
                    player.save(st.STATE_FILE)
            except Exception:
                pass
            print('JP compat: converted %d legacy raid coin(s) -> 20:%d' % (converted_coins, COMMON_RAID_COIN_ID),
                  flush=True)
        req_cat = ''
        if isinstance(req, dict):
            hy = req.get('hyKs6Sn9')
            if isinstance(hy, list) and hy and isinstance(hy[0], dict):
                req_cat = str(hy[0].get('JV8AIH3n') or '')

        details = out.get('F2rNo6qf') or []
        products = out.get('TPrh6Ay3') or []
        counts = out.get('qS62ewjH') or []

        owned_did = shop_meta['owned_did']
        event_dids = shop_meta['event_dids']
        gl_perm_dids = shop_meta['gl_perm_dids']
        did_to_bid = shop_meta['did_to_bid']

        owned_frags = _owned_fragment_ids(player) if (not req_cat or req_cat == '5') else set()

        kept_d = []
        hidden_dids = set()
        owned_pids = set()
        for d in details:
            if req_cat and str(d.get('JV8AIH3n') or '') != req_cat:
                continue
            did = str(d.get('3X1gLufw') or '')
            if did == owned_did:
                # Keep only fragments usable by units currently in the player's roster.
                matched = []
                for p in products:
                    if str(p.get('3X1gLufw')) == did:
                        rew = str(p.get('P4puB2ch') or '').split(':')
                        if len(rew) >= 2 and rew[1] in owned_frags:
                            matched.append(str(p.get('jPV7Xc4N')))
                if not matched:
                    hidden_dids.add(did)
                    continue
                owned_pids = set(matched)
                d = dict(d)
                d['6uvHX2JG'] = '보유 유닛 (%d종)' % len(owned_pids)
            elif did in event_dids or did in gl_perm_dids:
                # Hide past-event fragment shops and GL CoW/Obnixus/Xenostone shops when the player
                # holds 0 of that shop's currency.
                cur = str(d.get('0GgK6ytT') or '').split(':')
                if len(cur) == 2 and cur[0].isdigit():
                    if player.item_count(int(cur[0]), cur[1]) <= 0:
                        hidden_dids.add(did)
                        continue
            title = str(d.get('6uvHX2JG') or '')
            if '\u3000' in title or '메모리 플래그먼트' in title:
                d = dict(d)
                d['6uvHX2JG'] = title.replace('\u3000', ' ').replace('메모리 플래그먼트', '메모리 프래그먼트')
            kept_d.append(d)

        kept_dids = {str(d.get('3X1gLufw') or '') for d in kept_d}
        kept_p = []
        for p in products:
            did = str(p.get('3X1gLufw') or '')
            if did not in kept_dids or did in hidden_dids:
                continue
            if did == owned_did and str(p.get('jPV7Xc4N')) not in owned_pids:
                continue
            kept_p.append(p)
        kept_pids = {str(p.get('jPV7Xc4N')) for p in kept_p}
        kept_c = [c for c in counts if str(c.get('jPV7Xc4N')) in kept_pids]

        for n, d in enumerate(kept_d):
            d['Z0EN6jSh'] = str(n + 1)
        for n, p in enumerate(kept_p):
            p['Z0EN6jSh'] = str(n + 1)
        out = dict(out)
        if converted_coins > 0:
            out['0dNXQa3R'] = player.item_rows()
        out['F2rNo6qf'] = kept_d
        out['TPrh6Ay3'] = kept_p
        out['qS62ewjH'] = kept_c
        schedules = list(out.get('jBL5XNf6') or [])
        seen_bids = {str(s.get('fSxqkF10') or '') for s in schedules}
        for d in kept_d:
            bid = did_to_bid.get(str(d.get('3X1gLufw') or ''))
            if bid and bid not in seen_bids:
                seen_bids.add(bid)
                schedules.append({'fSxqkF10': bid, 'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END})
        for bid in _SHOP_TOP_BANNER_BIDS:
            if bid not in seen_bids:
                seen_bids.add(bid)
                schedules.append({'fSxqkF10': bid, 'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END})
        if schedules:
            out['jBL5XNf6'] = schedules
        return out

    @lru_cache(maxsize=1)
    def labels():
        # Product names for the Frida hook on GachaSelectProductMst (summon_menu.js), in Korean from the JP masters.
        result = {}
        offers = catalogue()[2]
        vc_names = shop_meta.get('vc_names') or {}
        for pid, offer in offers.items():
            texts = []
            for row in offer['rewards']:
                name = names.get('%d:%s' % (row['kind'], row['id']))
                if not name and int(row['kind']) == 27:
                    name = vc_names.get(str(row['id']))
                name = name or str(row['id'])
                if row['count'] > 1:
                    name += ' x' + str(row['count'])
                texts.append(name)
            title = ', '.join(texts)
            result[pid] = {'name': title, 'description': title + '을(를) 교환합니다.'}
        return result

    pay = sc._pay

    def _pay(materials=(), gil=0):
        # The catalogue purchase pays every non-lapis cost through _pay(materials); gil (kind 30) goes to gil=.
        rest = [r for r in materials if int(r['kind']) != 30]
        gil = int(gil) + sum(int(r['count']) for r in materials if int(r['kind']) == 30)
        return pay(rest, gil)

    # Allow v0.2.1 GL permanent-shop & GL-exclusive Gil-shop reward IDs to pass purchase validation
    # even before Track 3 merges the GL master tables into mst_decoded/, while keeping unknown IDs refused.
    gl_shop_reward_keys = set()
    for gshop in list(gl_perm_shops.get('shops') or ()) + list(jp_shops.get('shops') or ()):
        for gprod in (gshop.get('products') or ()):
            for part in str(gprod.get('reward') or '').split(','):
                bits = part.strip().split(':')
                if len(bits) >= 2 and bits[0].isdigit():
                    rk, rid = int(bits[0]), bits[1]
                    if rk == 10 and rid in conflict:
                        continue
                    if known(rk, rid):
                        gl_shop_reward_keys.add((rk, rid))

    import exvius_actions_shops as _eas_ref
    orig_sc_rewards = sc._rewards

    def _v021_sc_rewards(rows):
        for row in rows:
            try:
                orig_sc_rewards([row])
            except _eas_ref.Refused:
                rk, rid = int(row.get('kind', 0) or 0), str(row.get('id', '') or '')
                if (rk, rid) in gl_shop_reward_keys and rk in (20, 21, 22, 23, 26, 27, 30, 50, 51):
                    continue
                raise

    catalogue._jp_shop_wrapped = True
    sc.catalogue = catalogue
    sc.entry = entry
    sc.labels = labels
    sc._pay = _pay
    sc._rewards = _v021_sc_rewards
    try:
        install_jp_gl_reward_guards(valid=valid, conflict=conflict)
    except Exception as exc:  # noqa: BLE001
        print('JP compat: GL reward guards skipped (%r)' % (exc,), flush=True)
    print('JP compat: exchange shop filtered by JP masters (%s), Korean labels %d'
          % (', '.join('%d:%d' % (k, len(v)) for k, v in sorted(valid.items())), len(names)), flush=True)


def install_jp_gl_reward_guards(valid=None, conflict=None):
    """Strip GL-only reward IDs from global_bundles.json and raid_rewards.json."""
    import json as _json, os
    import ffbe_player as fp
    import exvius_raid_progress as rp

    if valid is None or conflict is None:
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, 'jp_valid_ids.json'), encoding='utf-8') as fh:
            data = _json.load(fh)
        valid = {int(k): set(v) for k, v in data['kinds'].items()}
        conflict = set(data['conflict_units'])

    def known(kind, iid):
        kind, iid = int(kind), str(iid)
        if kind == 10 and iid in conflict:
            return False
        ids = valid.get(kind)
        return ids is None or iid in ids

    orig_bundles = fp._global_bundles
    if not getattr(orig_bundles, '_jp_bundles_filtered', False):
        def _filtered_global_bundles():
            out = []
            for b in orig_bundles():
                if not isinstance(b, dict):
                    continue
                contents = []
                for entry in b.get('contents') or ():
                    parts = str(entry).split(':')
                    if len(parts) >= 2 and parts[0].isdigit() and not known(int(parts[0]), parts[1]):
                        continue
                    contents.append(entry)
                if contents:
                    out.append(dict(b, contents=contents))
            return out

        _filtered_global_bundles._jp_bundles_filtered = True
        fp._global_bundles = _filtered_global_bundles

    orig_personal_event = rp.personal_event
    if not getattr(orig_personal_event, '_jp_raid_rewards_filtered', False):
        def _reward_ok(r):
            if not isinstance(r, dict):
                return True
            k = r.get('kind') if r.get('kind') is not None else r.get('type')
            iid = r.get('id') if r.get('id') is not None else r.get('item_id')
            if k is not None and iid is not None and str(k).isdigit():
                return known(int(k), str(iid))
            return True

        def _filtered_personal_event(*args, **kwargs):
            ev = orig_personal_event(*args, **kwargs)
            if not isinstance(ev, dict):
                return ev
            ev = dict(ev)
            for key in ('personal_milestones', 'ranking_rewards'):
                rows = ev.get(key)
                if isinstance(rows, list):
                    kept = []
                    for row in rows:
                        if not isinstance(row, dict):
                            kept.append(row)
                            continue
                        if 'reward' in row and not _reward_ok(row['reward']):
                            continue
                        if isinstance(row.get('rewards'), list):
                            good = [x for x in row['rewards'] if _reward_ok(x)]
                            if not good and row['rewards']:
                                continue
                            if len(good) != len(row['rewards']):
                                row = dict(row, rewards=good)
                        kept.append(row)
                    ev[key] = kept
            return ev

        _filtered_personal_event._jp_raid_rewards_filtered = True
        rp.personal_event = _filtered_personal_event


# --- Event merchants and select prism on JP tables (2026-11-10, docs/plans/2026-11-10-jp-shop.md step B) ----------
# The engine's F_TOWN_STORE_MST, F_STORE_ITEM_MST, F_MEDAL_EXCHANGE_MST, F_SHOP_MST, F_EXCHANGE_SHOP_ITEM_MST and
# F_GACHA_SELECT_UNIT_MST are the JP tables (build/apply_jp_masters.py; Global copies kept as .ndjson.global).
# * archived_store_schedules joined the Global F_GACHA_STORE_MST, which JP does not have. JP: every medal merchant
#   (kaG4xf3I=5) with a linked medal product (136 merchants, one currency each) is open 2020..2099, base = itself.
# * variable_store_check: the hard-coded 7000458 star quartz merchant is not in JP (its stock is the JP 스타쿼츠
#   exchange shop in jp_shops.json); the minister 900122 -> 900105 keeps its Korean lines.
# * Select prism: JP has no F_GACHA_SELECT_PRISM_MST; the request is declined (the engine's own decline row).
STORE_LINES = {'900105': ('내 소장품을 성석의 조각과 기꺼이 바꿔 줄게, 쿠포!',
                          '성석의 조각을 모으면 또 찾아와 줘, 쿠포!')}
FIXED_STORES = (('900122', '900105'),)


def install_stores(server):
    import exvius_actions as ea
    import exvius_actions_shops as sh
    import exvius_gacha_select as gs
    from functools import lru_cache

    @lru_cache(maxsize=1)
    def merchants():
        # {store id: medal currency id} for medal merchants (kaG4xf3I=5) with at least one linked product.
        medals = sh._table('F_MEDAL_EXCHANGE_MST', 'S21FT3L8')
        stores = sh._table('F_TOWN_STORE_MST', 'Z20mNDvL')
        currency = {}
        for row in sh._rows('F_STORE_ITEM_MST'):
            sid = str(row.get('Z20mNDvL'))
            product = medals.get(str(row.get('6uIYE15X'))) if str(row.get('YWF08vZS')) == '50' else None
            if product and stores.get(sid, {}).get('kaG4xf3I') == '5':
                currency.setdefault(sid, str(product['ak2dhKm3']))
        return currency

    def schedule(base, sid):
        hello, bye = STORE_LINES.get(sid, ('', ''))
        return {'Z20mNDvL': base, 'za2xsDj5': sid, 'w7VR6ypY': '0',
                'VjJQ51uG': '2020-01-01 00:00:00', 'm8ivD4NX': '2099-12-31 23:59:59',
                'suR36Jpm': '20:' + merchants()[sid], '89YmCAzo': hello, '0euar5mZ': bye}

    @lru_cache(maxsize=1)
    def archived_store_schedules():
        fixed = {sid for _, sid in FIXED_STORES}
        return [schedule(sid, sid) for sid in sorted(merchants(), key=int) if sid not in fixed]

    @sh._action
    def variable_store_check(spec, req):
        out = sh._reply(spec)
        out['3VS1Bhmf'] = ([schedule(base, sid) for base, sid in FIXED_STORES if sid in merchants()]
                           + [dict(r) for r in archived_store_schedules()])
        return out

    def select_prism(spec, req):
        sh._note('Select prism: JP has no F_GACHA_SELECT_PRISM_MST; declined')
        out = ea._refresh(spec)
        out['tCq8mcNo'] = [{'UJz5QED2': '', 'oY0vAuE9': '0', 'zoU5J3Kq': '1',
                            'X1IuZnj2': '0', 'nqzG3b2v': '0', 'zJ1A6HXm': '0', '2RtVPS3b': '0'}]
        return out

    sh.archived_store_schedules = archived_store_schedules
    sh.variable_store_check = variable_store_check
    gs.select_prism = select_prism
    for rid, fn in (('i0woEP4B', variable_store_check), ('bgast6dR', select_prism)):
        sh.HANDLERS.get(rid) and sh.HANDLERS.__setitem__(rid, fn)
        gs.HANDLERS.get(rid) and gs.HANDLERS.__setitem__(rid, fn)
        ea.HANDLERS[rid] = fn          # exvius_actions merges family handlers only for ids it does not have yet
    print('JP compat: event merchants %d (JP tables, always open), fixed %s, select prism declined'
          % (len(merchants()), ','.join(i for _, i in FIXED_STORES)), flush=True)


# --- Slot expansion (2026-11-10) ---------------------------------------------------------------------------------
# The shop's 枠拡張 screen sends ShopUseRequest {gdR2tJI9: shop id, Qy5EvcK1: slots to add}; the engine only knew the
# orb rows and refused (device log 13:27:19 shop 11, Qy5EvcK1 425/295). Read from JP 11.0.0 libgame:
#   ShopExtensionSelectScene::initialize 0x192f930: shop "10" UNIT, "11" ITEM, "12" EQUIP, "13" ABILITY (materia),
#     "14" FRIEND, "15" MATERIAL; slider max = (GameUtils::getLimitFrameCnt - getMaxFrameCnt) / ShopMst param.
#   updateLabel 0x1930f54: lapis = useDia * n, slots = param * n. ShopExtensionConfirmScene::touchEnded 0x1932adc:
#     Qy5EvcK1 = param * n.
#   GameUtils::getMaxFrameCnt 0x1484df0 = UserLevelMst base + UserTeamInfo *CntAdd;
#     getLimitFrameCnt 0x1484ef0 = base + *CntExt -> Ext is the most slots that can be added.
#   UserTeamInfoResponse::readParam 0x1dd1fec: T1Lm7WdD +0x58 UnitCntAdd, NULFd7v3 +0x5c StorageCntAdd,
#     tsT4vP7w +0x60 FriendCntAdd, Xu7L1dNM +0x64 EquipItemCntAdd, 4BI0WKjQ +0x68 ItemCntAdd,
#     92LoiU76 +0x6c MateriaCntAdd, 9w3Pi6XJ +0x70 MaterialItemCntAdd (getters 0x1d3d00c..0x1d3d06c).
#   UserLevelMstResponse::readParam 0x1dcdff8: F_TEAM_LV_MST base/ext columns below.
# So T1Lm7WdD / NULFd7v3 are expansion amounts, not the roster size the engine sent (it made the unit box +13).
SLOT_SHOPS = {   # shop id: (counts key, team-row token, F_TEAM_LV_MST base, ext)
    '10': ('unit_add', 'T1Lm7WdD', 'Sp8s3BoH', 'Xek7S1An'),
    '11': ('item', '4BI0WKjQ', 'ceL1tE3J', 'V1ye9G7x'),
    '12': ('equip_item', 'Xu7L1dNM', 'ay2D7mA0', 'z1ehN4mk'),
    '13': ('materia', '92LoiU76', '19ykfMgL', '9fwYE75W'),
    '14': ('friend', 'tsT4vP7w', 'Q7Lwvb9q', 'f14WH76D'),
    '15': ('material_item', '9w3Pi6XJ', '3GFW75z9', 'K3oJ2jwP'),
}
BAG_SLOT_LIMIT = 8000
BAG_EXPANDED_SHOPS = frozenset({'10', '11', '12', '13', '15'})  # exclude '14' (friend)


def expand_slots(player, shop_id, slots):
    """Add `slots` to one bag for the shipped lapis price. Returns a short result string; changes nothing on refusal."""
    import player_state as ps
    key, _, base_col, ext_col = SLOT_SHOPS[str(shop_id)]
    row = ps.shop_mst(shop_id) or {}
    try:
        step, price_each, slots = int(row.get(ps.SHOP_PARAM_TOKEN)), int(row.get(ps.SHOP_USE_DIA_TOKEN)), int(slots)
    except (TypeError, ValueError):
        return 'refused: bad row or amount (%r, %r)' % (row, slots)
    # APK/IPA-only updates do not refresh F_SHOP_MST.ndjson inside the data pack; keep server price aligned with client Ver41_1ks9q4Pj.dat (10 lapis).
    if str(shop_id) in SLOT_SHOPS:
        price_each = 10
    lv = ps.team_level_mst((player.data.get('rank') or {}).get('level', 1)) or {}
    base = int(lv.get(base_col) or 0)
    ext = int(lv.get(ext_col) or 0)
    if str(shop_id) in BAG_EXPANDED_SHOPS and base < BAG_SLOT_LIMIT:
        ext = max(ext, BAG_SLOT_LIMIT - base)
    counts = player.data.setdefault('counts', {})
    now = int(counts.get(key, 0) or 0)
    if step <= 0 or slots <= 0 or slots % step:
        return 'refused: %d slots is not a multiple of %d' % (slots, step)
    if now + slots > ext:
        return 'refused: %s +%d over the cap (now +%d, max +%d)' % (key, slots, now, ext)
    price = price_each * slots // step
    if player.mode == 'frozen' or not player.spend_lapis(price):
        return 'refused: %d lapis needed' % price
    counts[key] = now + slots
    player.dirty = True
    return '%s +%d -> +%d (base %s, max +%d), spent %d lapis' % (key, slots, now + slots, lv.get(base_col), ext, price)


def install_slot_expansion(server):
    import json
    import player_state as ps
    cls = ps.PlayerState
    original_use, original_team = cls.apply_shop_use, cls._team_row

    def apply_shop_use(self, spec, reply_id=None, plaintext=None):
        if str(reply_id) == ps.SHOP_USE_REQUEST and plaintext:
            try:
                body = (json.JSONDecoder().raw_decode(plaintext)[0].get('L5Nj3cKE') or [{}])[0]
            except Exception:  # noqa: BLE001 - an unreadable body falls through to the engine's own handling
                body = {}
            shop = str(body.get(ps.SHOP_ID_TOKEN))
            if shop in SLOT_SHOPS:
                print('    slot expansion: shop %s %s' % (shop, expand_slots(self, shop, body.get('Qy5EvcK1'))),
                      flush=True)
                out = dict(spec) if isinstance(spec, dict) else {}
                out['3oU9Ktb7'] = [self._team_row()]   # apply_to_reply projects the team row and lapis
                return out
        return original_use(self, spec, reply_id, plaintext)

    def _team_row(self):
        row = original_team(self)
        counts = self.data.get('counts', {})
        row['T1Lm7WdD'] = str(int(counts.get('unit_add', 0) or 0))
        row['NULFd7v3'] = str(int(counts.get('storage_add', 0) or 0))
        return row

    cls.apply_shop_use, cls._team_row = apply_shop_use, _team_row
    print('JP compat: slot expansion shops %s (JP F_SHOP_MST price, F_TEAM_LV_MST cap)' % ','.join(SLOT_SHOPS),
          flush=True)


# --- Event gate (2026-11-11) ----------------------------------------------------------------------------------
"""JP event gate: open ONE JP event area on the Event tab (draft, 2026-11-11).

PASTE THIS WHOLE FILE into build/engine_overlay/jp_compat.py (append at the end), then add ONE line to
jp_compat.install(): ``install_events(server)`` (next to install_stores / install_slot_expansion).
It does NOT touch any engine file: it rebinds module attributes of the already-imported English engine,
which is the pattern jp_compat already uses (jp_compat.py:140-144, 371-372, 898-900, 1050).

Why the constants must be rebound on the *importing* module, not on ffbe_config
--------------------------------------------------------------------------------
* ffbe_config.py:1083 ``EVENT_GATE_AREAS`` (default "970,888,734"), :1084 ``EVENT_GATE_TAB``,
  :1085 ``EVENT_GATE_KIND``, :1096 ``EVENT_GATE_ART``, :1109 ``EVENT_CURRENCY`` are built at import time.
* ffbe_player.py:19 and ffbe_battle.py:18 both do ``from ffbe_config import *``, which COPIES the names
  into each module's globals. Rebinding ffbe_config.EVENT_GATE_AREAS afterwards does not change those
  copies, so the names that matter are ``ffbe_player.EVENT_GATE_AREAS`` and ``ffbe_battle.EVENT_CURRENCY``.
* The functions read the module global AT CALL TIME, never a baked default argument:
    - ffbe_player.py:2841 ``for area in (EVENT_GATE_AREAS if areas is None else areas)`` (default is None)
    - ffbe_player.py:2886 ``load_policy(DATA_ROOT, EVENT_GATE_AREAS)``
    - ffbe_player.py:2933-2942 tab / kind / window / ``EVENT_GATE_ART`` / ``event_gate_art(area)``
    - ffbe_battle.py:183-189 ``EVENT_CURRENCY``
  So the rebinding below takes effect on the next reply without touching the pipeline.
* ffbe_pipeline.py:21 also star-imports, and :37-54 imports ``serve_event_gate`` BY NAME; its Step
  (:326-329) calls that function object, whose ``__globals__`` is ffbe_player's dict -- constant patches
  are therefore visible with no wrapper. If you ever WRAP ``serve_event_gate``, assign the wrapper on
  BOTH ``ffbe_player`` and ``ffbe_pipeline`` (precedent: jp_compat.py:141-144).

Why the event ARCHIVE must be switched off here
-----------------------------------------------
* local_game.py:39 sets ``os.environ['FFBE_DATA'] = root`` and :45 ``setdefault('EXVIUS_EVENT_ARCHIVE', 1)``.
  So on the JP app DATA_ROOT IS set and the archive path in ffbe_player.py:2890-2894 is live unless a
  ``state/exvius_events.json`` exists. With the stock constants that path serves the GL
  ``event_archive.json`` (757 areas); simulated locally against the JP masters it produced 8,008 gate
  rows / 5,577,501 bytes per RoutineWorldUpdate reply. Setting the env to '0' here is honoured because
  the check reads ``os.environ`` at call time.
* ``load_policy`` is also rebound to the constant list so a leftover policy file can never override
  ``JP_EVENT_AREAS`` (ffbe_player.py:13 imports it; :2886 is its only caller).

Art
---
* ``event_gate_art`` (ffbe_player.py:2861-2865) returns ``event_art.json``'s GL ``Banner-*.png`` without
  checking that JP ships it -- JP ships none of them, so the tile would 404 (blank plate; see
  capture_server.py:557-574 and the operator report quoted there). Returning None falls back to
  ``EVENT_GATE_ART`` = the client's own dummy plate, ``spd_bn_list_dummy.png``, which IS in the JP pack
  (cpk_extract/common_lang/area/Ver11_spdungeon1_common/) and is served by basename
  (capture_server.py:568, roots ffbe_config.py:59-60). If JP_EVENT_RAID is True the raid menu background
  ``raid_king_mog.png`` is used instead and that file is also shipped
  (cpk_extract/common_lang/area/Ver49_raid1_common/). An EMPTY art string would just 404 the same way
  (blank tile, no crash); the dummy is used because it is a file that exists.
"""

# ---------------------------------------------------------------------------------------------------
# The ONE place the JP event tile list is changed.
# JP_EVENT_AREAS_MODE = 'all' opens every area the gate can serve (computed from the JP masters at install
# time, seal chambers excluded); 'legacy' restores the old single-tile tuple in JP_EVENT_AREAS.
JP_EVENT_AREAS_MODE = 'legacy'
JP_EVENT_AREAS = ('734',)                # JP_EVENT_AREAS_MODE == 'legacy' list (pre-2026-11-12 behaviour)
JP_EVENT_AREA_FILTER = {'9Pb24aSy': '2',    # F_AREA_MST world (getAreaMstList reads world 2)
                        'Esxe71j3': '21'}   # sp dungeon (次元の狭間) subtype
JP_EVENT_TAB = '1'                       # qnUhs32P default = 최신 (GATE_TAB_INFO index 0 -> id 1; JP_EVENT_TAB_RULES)
JP_EVENT_KIND = '1'                      # Z0EN6jSh (+0x100 1/2 selector)
JP_EVENT_ART = 'spd_bn_list_00003.png'   # real banner in the JP spdungeon1.cpk TOC (70,072 B); the old
                                         # spd_bn_list_dummy.png is a blank plate (2026-11-12 crash report)
JP_EVENT_CURRENCY = ''                   # GL item 310001240 does not exist in JP F_ITEM_MST -> off
JP_EVENT_RAID = True                     # 734 raid ON; GL-absent reward rows/banner are pruned (_jp_raid_event)
JP_EVENT_MISSION_LIMIT = 0               # 0 = every mission row (see install_mission_cap's warning)

# Gate row end date. The engine sends ffbe_config.EVENT_GATE_WINDOW_END = "2100-01-01 00:00:00"
# (ffbe_config.py:1098 -> ffbe_player.py:2936-2939 `m8ivD4NX`/`V48um7Jw`/`7Gvw6J82`), and the JP client reads
# that CompletedDate as a 32-BIT epoch: SpDungeonCondMst::getRestTime (libgame.so 0x1c89088) does
# `ldr w8,[x19,#0x60]`, so the 2100 epoch 4102444800 wraps to a negative int and the tile's remaining time
# reads 0 (and the tile can drop out of the list). 2037-12-31 23:59:59 = 2145916799 < 2^31-1 fits.
JP_GATE_WINDOW_END = '2037-12-31 23:59:59'

# Rm (map-type event) areas. `jp_rm_areas.json` beside this file lists every area the gate touch branch can
# open as Rm: rm_areas.tsv rows whose FIRST mission subtype is 3 (the 5040 branch, not the subtype-12 parade
# one) that ship both map_files and a cpk (build/make_jp_rm_areas.py -> 56 areas; 725/729 lack a cpk). The
# file is baked into app.imy; a bare engine without it falls back to the original single test area 5040
# (鳴り止まぬ幼雷, notes: build/out/vortex_season/rm_mode/notes.txt 5절, entry.txt 0/1절).
_RM_AREA_FALLBACK = ('5040',)


def _jp_rm_area_list():
    """The sorted Rm area tuple from jp_rm_areas.json (numeric order), or the 5040 fallback."""
    import json as _json
    from pathlib import Path
    path = Path(__file__).resolve().parent / 'jp_rm_areas.json'
    try:
        rows = _json.loads(path.read_text(encoding='utf-8'))
        areas = tuple(sorted({str(a).strip() for a in rows if str(a).strip()} | {'725', '729'}, key=lambda a: int(a)))
    except (OSError, ValueError, TypeError):
        return _RM_AREA_FALLBACK
    return areas or _RM_AREA_FALLBACK


JP_RM_TEST_AREAS = _jp_rm_area_list()
JP_RM_WINDOW = ('2020-01-01 00:00:00', '2037-12-31 23:59:59')  # VjJQ51uG / m8ivD4NX

# The area the client is entering, written by the Frida gate-touch hook (build/frida/jp_offline.js) because
# RmEntryRequest (wx5sg9ye) carries no area id and RmEventInfo is one singleton. The file sits in the engine's
# writable root beside state/ (android: files/exvius/, local_game.py -> FFBE_DATA). JP_RM_AREA_FILE overrides
# it for tests/debug.
JP_RM_AREA_NAME = 'jp_rm_area.txt'


def _jp_rm_area_path(state_file=None):
    """Path of the Frida-written area file: <writable root>/jp_rm_area.txt (files/exvius on device)."""
    import os
    path = os.environ.get('JP_RM_AREA_FILE')
    if path:
        return path
    if not state_file:
        try:
            import ffbe_state
            state_file = ffbe_state.STATE_FILE
        except Exception:
            return None
    if not state_file:
        return None
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(state_file))), JP_RM_AREA_NAME)


def _jp_rm_area_id(state_file=None):
    """The area id the client just entered, or '' when the file is absent/unreadable."""
    path = _jp_rm_area_path(state_file)
    if not path:
        return ''
    try:
        with open(path, encoding='utf-8') as fh:
            return fh.read().strip()
    except OSError:
        return ''

# Every tile-art name that is safe to hand the JP client: files the JP pack actually ships (the client
# resolves CRI names, so a name it lacks makes getOrCreateSpriteBatchNode return null). `event_<area>.png`
# (GL raid art) is NOT in this set; _jp_gate_fix_art serves it under a registered stand-in instead
# (build/make_jp_event_art.py -> jp_event_art.json), falling back to JP_EVENT_ART.
JP_GATE_SAFE_ART = frozenset((
    'spd_bn_list_00003.png',             # JP_EVENT_ART; the 226 row's own art
    'spd_bn_top_00003.png',              # the 899 row's own art
    'spd_bn_list_dummy.png', 'spd_bn_top_dummy.png',
))
# 734's raid background `raid_king_mog.png` lives in raid1.cpk, which the gate list has NOT mounted: on device
# (2026-11-14) the season-1 latest tab drew JP_EVENT_ART_MISS "raid_king_mog.png" and a blank card. The tile
# therefore takes its by_area banner like every other row; the raid screens keep the raid background below.
JP_RAID_RANKING_BG = {'734': 'raid_king_mog.png'}

# GateScene native 5x5 tabs (v0.2.1): 5 main tabs (FFBE | FF 시리즈 | 콜라보 | 육성 | 강적)
# x 5 sub-tabs each = 25 sub-tabs. Wire formula: wire = 11 + 10*main + sub (11..55).
JP_EVENT_TAB_RULES = {
    'exact': {'734': '1'},
    'name_contains': (),
    'default': '1',
}
# 1-based semantic main tab ('1'..'5') -> first wire code for sub=0 (`11 + 10*(tab-1)`).
JP_GATE_WIRE_TAB = {'1': '11', '2': '21', '3': '31', '4': '41', '5': '51'}

# Reward kinds that must resolve in a shipped master before the JP client can draw the mail row. 10/20/22/26/27
# go through the engine's own lookups (player_state.unit_mst/item_mst/emblem_mst/vision_card_mst, _can_credit
# player_state.py:3666); 21/23/60 are the tables _can_credit does not index itself. Kinds not listed here are
# currencies/switches, for which no master row is read, and are left alone.
JP_RAID_MASTER_TABLES = {
    '21': ('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'),
    '22': ('F_MATERIA_MST.ndjson', 'H5jBL0Vf'),
    '23': ('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3'),
    '60': ('F_RECIPE_BOOK_MST.ndjson', 'staFu8U1'),
}
JP_RAID_BANNER_FILE, JP_RAID_BANNER_KEY = 'F_BANNER_MST.ndjson', 'fSxqkF10'
# JP F_BANNER_MST id for each GL raid event whose GL reward banner JP never shipped. `GateMissionScene::
# setLayoutRaid` (0x1bcc124) only draws the Rewards button when a type-3 banner's BannerScheduleMst row
# (`jBL5XNf6`) is inside its period, so '0' means no button at all. 734's GL 900073401 -> JP 60003
# "一周年ありがとうクポ" (w2A76noc=3, bahamut_raid.php?SumallyId=400107).
JP_RAID_BANNERS = {'734': '60003'}
# F_SUMALLY_REWARD_MST (L84eYzxv) behind each raid event's reward screen. 734: the SumallyId in 60003's URL;
# the JP master has no 400107 rows, so build/patch_raid734_sumally.py writes them from the 734 milestones.
JP_RAID_SUMALLY = {'734': '400107'}
_JP_RAID_BASE = None
_JP_RAID_PRUNE_LOGGED = set()


def _jp_event_policy(data_root, fallback_areas=()):
    """load_policy replacement: only the chosen season's areas are served (jp_event_archive, 2026-11-12).

    serve_event_gate calls this per request, so the selection stored by event_archive.menu() takes effect on
    the next gate request without re-entering the scene.
    """
    import ffbe_player as fp
    import jp_event_archive
    player = getattr(fp.State, 'player', None)
    try:
        areas = jp_event_archive.selected_area_ids(player)
    except Exception as exc:            # data file missing/unreadable -> keep the legacy area list
        print('JP compat: season archive unavailable (%r)' % (exc,), flush=True)
        areas = None
    if not areas:
        areas = [str(a) for a in _jp_event_area_ids()]
    try:
        generic_parade = _jp_generic_parade_area_set()
    except Exception:
        generic_parade = frozenset()
    out_areas = [str(a) for a in areas
                 if str(a) not in generic_parade or str(a) in JP_PARADE_FEATURED_AREAS]
    for featured in ('2512', '2008'):
        if featured not in out_areas:
            out_areas.append(featured)
    return {'version': 1, 'areas': out_areas, 'permanent': True}


def _jp_event_gate_art(area):
    """No GL Banner-*.png in JP; None -> EVENT_GATE_ART (dummy) or the raid menu background."""
    return None


def _jp_no_personal_raid(mission_id=None, dungeon_id=None):
    """exvius_raid_progress.personal_event replacement while the raid screen is not ready."""
    return None


def _jp_raid_has_reward(row):
    """True when the JP masters can resolve this reward row (the same routing _can_credit grants by)."""
    import player_state as ps
    try:
        kind = str(int(row.get('kind', 0) or 0))
        iid = str(int(row.get('id', 0) or 0))
        if kind == '10':
            return ps.unit_mst(iid) is not None
        if kind == '20':
            return ps.item_mst(iid) is not None
        if kind == '26':
            return ps.emblem_mst(iid) is not None
        if kind == '27':
            return ps.vision_card_mst(iid) is not None
        table = JP_RAID_MASTER_TABLES.get(kind)
        if table is None:
            return True                 # currency / switch: the client reads no master row for it
        rows = ps._load_ndjson(table[0], table[1])
        if kind == '60':
            master = rows.get(iid)
            return bool(master and str(master.get('gJf3zp8a', '')).isdigit())
        return iid in rows
    except OSError:
        # A missing table cannot be checked; keep the row rather than silently deleting a reward. The JP app
        # ships all of these tables, so this is a build problem, not a normal path.
        print('JP compat: raid reward check cannot read the JP masters; reward %r kept' % (row,), flush=True)
        return True


def _jp_raid_banner_ids():
    import player_state as ps
    try:
        return ps._load_ndjson(JP_RAID_BANNER_FILE, JP_RAID_BANNER_KEY)
    except OSError:
        print('JP compat: raid banner check cannot read %s; banner kept' % JP_RAID_BANNER_FILE, flush=True)
        return None


def _jp_raid_event(event):
    """Deep copy of a GL raid event with every reward row the JP masters cannot resolve removed.

    With JP_EVENT_RAID on, personal_event stays alive so the JP raid menu is served: RaidMenuInfoResponse
    `dg5ZV3kQ` (RaidMenuInfoResponse::readParam 0x1df3430 reads K3P1jcu7/R01Wz7fe/F4gkm9Rt/Yc8Mm6y7/
    Mmex5dU8/xfirgH86/7DTnc2Lt) and UserRaidInfoResponse `71ctQHWm` (52ibRBqw/UbQ26oH4). The level-down
    countdown on the raid screen is `Mmex5dU8` -> RaidMenuInfo::setRestTime (+0x58), rendered by
    getRestTimeStr (0x1d876a4) with format "%02d:%02d:%02d" (hours:minutes:seconds; negative -> "00:00:00");
    the engine's authored 2147483647 seconds is "never level down" -> 596523:14:07, it is not a missing field.

    The GL reconstruction carries ids JP never shipped (734: item 1000000003 Y-Potion, 1000000004 Mega
    Ether, 1209000826 Shard of Kelsus at three thresholds) and reward banner 900073401. JP F_ITEM_MST has
    no Y-Potion / Mega Ether / Shard of Kelsus row to substitute, so the rows are DROPPED rather than
    guessed at; a milestone whose every reward is dropped is dropped whole because
    apply_personal_raid_result needs at least one grantable reward. The original dict is never mutated
    (deepcopy), so the module's loader cache keeps the untouched GL table.
    """
    if not event:
        return event
    import copy
    ev = copy.deepcopy(event)
    removed = []

    def prune(milestones):
        kept = []
        for milestone in milestones:
            if not isinstance(milestone, dict):
                kept.append(milestone)
                continue
            listed = milestone.get('rewards')
            single = listed is None and 'reward' in milestone
            rewards = list(listed) if isinstance(listed, list) else ([milestone['reward']] if single else [])
            good = [row for row in rewards if isinstance(row, dict) and _jp_raid_has_reward(row)]
            if len(good) != len(rewards):
                bad = [row for row in rewards if row not in good]
                removed.append((milestone.get('points', milestone.get('threshold')),
                                [(row.get('kind'), row.get('id')) if isinstance(row, dict) else row
                                 for row in bad]))
            if rewards and not good:
                continue                # nothing grantable here: drop the milestone itself
            if listed is not None:
                milestone['rewards'] = good
            elif single:
                milestone['reward'] = good[0]
            kept.append(milestone)
        return kept

    if isinstance(ev.get('personal_milestones'), list):
        ev['personal_milestones'] = prune(ev['personal_milestones'])
    if isinstance(ev.get('shared_milestones'), list):
        ev['shared_milestones'] = prune(ev['shared_milestones'])
    banners = _jp_raid_banner_ids()
    banner = str(ev.get('reward_banner_id') or '')
    if banners is not None and banner and banner not in banners:
        # fSxqkF10 must be a JP F_BANNER_MST id. A mapped JP banner makes serve_event_gate emit its
        # jBL5XNf6 schedule row, which is what creates the Rewards button; '0' keeps the gate row bare.
        mapped = JP_RAID_BANNERS.get(str(ev.get('event_id')), '0')
        ev['reward_banner_id'] = mapped if mapped in banners else '0'
    if removed and ev.get('event_id') not in _JP_RAID_PRUNE_LOGGED:
        # serve_event_gate asks for every open area on every gate reply: log each event once.
        _JP_RAID_PRUNE_LOGGED.add(ev.get('event_id'))
        print('JP compat: raid %s rewards pruned: %s' % (ev.get('event_id'), removed), flush=True)
    # The raid header (RaidMenuInfo xfirgH86) is event['name'] + ' (Solo)' -- the GL English title.
    # Serve the Korean area title instead (translations/names-ko/names_pass2.json); the suffix is
    # removed by _jp_raid_menu_groups.
    name = JP_RAID_NAMES.get(str(ev.get('event_id')))
    if name:
        ev['name'] = name
    coin_id = JP_RAID_COINS.get(str(ev.get('event_id')))
    if coin_id or isinstance(ev.get('raid_coin'), dict):
        ev['raid_coin'] = {'kind': 20, 'id': COMMON_RAID_COIN_ID}
    # Ensure every JP subtype-2 mission of the event's dungeon(s) (e.g. 60400111..60400113 in 6040)
    # has a point entry so battle completion credits points and coins for all difficulties.
    by_did, _, _ = _jp_raid_missions_by_dungeon()
    mp = ev.get('mission_points')
    if isinstance(mp, dict):
        dids = [str(d) for d in ({ev.get('dungeon_id'), *(ev.get('dungeon_ids') or [])}) if d]
        extra_mids = []
        for did in dids:
            for mid in by_did.get(did, ()):
                if mid not in mp:
                    extra_mids.append(mid)
        if extra_mids:
            defaults = _jp_raid_mission_points(extra_mids)
            mp.update(defaults)
    # The raid menu background (RaidMenuInfo 7DTnc2Lt, also the ranking row) is a CRI file name. The GL
    # archive names `event_<area>.png`, which JP never shipped: the client gets a null batch node and the
    # jp_event_menu.js guard leaves the slot empty (blank backdrop, 6260 on 2026-11-14). Serve the JP
    # raid1.cpk file instead (jp_raid_bg.json, build/make_jp_raid_bg.py).
    background = _jp_raid_backgrounds().get(str(ev.get('event_id')))
    if background:
        ev['menu_background'] = background
    return ev


_JP_RAID_BG = None
JP_RAID_TRACE_PATH = '/storage/emulated/0/Android/data/com.exvius.jpkorean.app/files/jp_raid_menu.log'


def _jp_raid_menu_trace(inner):
    """RoutineRaidMenuUpdateRequest (g0BjrU5D) wrapper: record which dungeon the client asks for.

    2026-11-14: opening 6070 showed 6260's title and background. personal_raid_menu picks the event from
    request 3uy7DzGB[0].U9iHsau3, so this logs the whole 3uy7DzGB list and the event served (stdout and
    JP_RAID_TRACE_PATH, readable with adb pull on a non-debuggable build).
    """
    def traced(spec, request):
        out = inner(spec, request)
        try:
            import time
            rows = (request or {}).get('3uy7DzGB') or []
            asked = [str(r.get('U9iHsau3')) for r in rows if isinstance(r, dict)]
            served = [str(r.get('xfirgH86')) + '|' + str(r.get('7DTnc2Lt'))
                      for r in ((out or {}).get('dg5ZV3kQ') or []) if isinstance(r, dict)]
            line = '%s raid_menu asked=%s keys=%s served=%s' % (
                time.strftime('%H:%M:%S'), asked, sorted((request or {}).keys()), served)
            print('JP compat: ' + line, flush=True)
            import os
            os.makedirs(os.path.dirname(JP_RAID_TRACE_PATH), exist_ok=True)
            with open(JP_RAID_TRACE_PATH, 'a', encoding='utf-8') as fh:
                fh.write(line + '\n')
        except Exception:
            pass
        return out
    return traced


def _jp_raid_backgrounds():
    """{GL raid event id: JP raid1.cpk background file} from jp_raid_bg.json beside this file, or {}."""
    global _JP_RAID_BG
    if _JP_RAID_BG is None:
        import json
        from pathlib import Path
        try:
            document = json.loads((Path(__file__).resolve().parent / 'jp_raid_bg.json').read_text(encoding='utf-8'))
            _JP_RAID_BG = {str(k): str(v) for k, v in (document.get('by_area') or {}).items() if v}
        except (OSError, ValueError):
            _JP_RAID_BG = {}
        print('JP compat: raid backgrounds %d' % len(_JP_RAID_BG), flush=True)
    return _JP_RAID_BG


# Korean raid header per JP raid area id (from Ko F_AREA_MST / F_DUNGEON_MST; dungeon name used for 3011..3013).
JP_RAID_NAMES = {
    '222': '바하무트의 환영',
    '722': '염신 이프리트 토멸전',
    '730': '내습한 암흑의 왕',
    '734': '1주년 고마워 쿠포',
    '738': '강습! 네프 가름드!',
    '742': '사마귀족 습격!',
    '747': '유닛 일러스트 콘테스트 레이드',
    '751': '암신 타이탄 토멸전',
    '757': '초대형 기계생명체 파괴 지령',
    '761': '난신 가루다 토멸전',
    '766': '제국을 향한 반격',
    '771': '빛과 어둠의 세계 룩센다르크',
    '776': '글로벌판 1주년 기념 레이드',
    '781': '지에 리보스를 타도하라!',
    '787': '1일 한정 2주년 기념 레이드',
    '792': '에스타크 챌린지',
    '797': '제2회 유닛 일러스트 콘테스트 레이드',
    '802': '망실도시 디팡',
    '807': '모셔진 신수',
    '813': '은세공사의 유적',
    '819': '엘리먼츠 포메이션',
    '824': '모든 것의 시작이자 끝인 자',
    '829': '오더즈와 마도의 유적',
    '834': '산적의 소굴',
    '839': '다차오 상',
    '843': '초대형 기계생명체 파괴 지령',
    '850': '1일 한정 3주년 기념 레이드',
    '851': '골든 봄 러시!',
    '857': '배리어 탑',
    '862': '하트리스: 가드 아머',
    '868': '마대륙: 상공',
    '874': '모든 것의 시작이자 끝인 자',
    '879': '각성한 위협 웨폰',
    '884': '실크스 탑의 마왕',
    '889': '귀향',
    '3002': '수수께끼의 소녀&바하무트',
    '3011': '염신 이프리트 토멸전',
    '3012': '암신 타이탄 토멸전',
    '3013': '난신 가루다 토멸전',
    '3014': '아스가르드 구릉',
    '3022': '하트리스: 라지 바디',
    '3034': '레이디 리리스 토벌전',
    '3043': '4주년 기념 레이드 「모두 함께 레이드」',
    '3045': 'VS 마도사 우르노가',
    '3067': '최초의 호문클루스',
    '3078': '소환수 헤카톤케이르',
    '3095': '델링 시티 개선문',
    '3111': '다크 바하무트 환영전',
    '3128': '소헨 지하궁전',
    '3159': '우이유베르',
    '3171': '고속비행병기 헬리거너',
    '3187': '크리스탈・그란데',
    '3202': '몰즈의 야회와 힘의 샘',
    '3210': '유구의 바람',
    '3222': '되살아난 전설의 8룡',
    '3231': '환수 바하무트&아수라전',
    '3242': '위대한 혼돈',
    '3249': '다가오는 약속의 날',
    '6000': '모든 것은 왕을 위하여',
    '6010': '소녀의 결의',
    '6020': '운명의 특이점',
    '6030': '왕국 최후의 날',
    '6040': '마물 카니발',
    '6050': '미헨 세션',
    '6060': '고대 도서관',
    '6070': '인간의 분노',
    '6080': '역습의 삼황성',
    '6090': '첫 영화 촬영',
    '6100': '이셰 부대의 토벌 임무',
    '6110': '결전! 귀암성',
    '6120': '식물 오메가종 소탕전',
    '6130': '1일 한정 6주년 기념 「다함께 레이드」',
    '6140': '천양의 고치를 향하여',
    '6150': '길을 막는 대석판',
    '6160': '테라로 이어지는 길',
    '6170': '위대한 힘이 잠든 금단의 땅',
    '6180': '메인 필러의 경비 병기',
    '6190': '빅 브릿지의 공방',
    '6200': '인빈시블 요격 작전',
    '6210': '격투! 아리아한 평원',
    '6220': '노려진 S세포',
    '6230': '유적에 소용돌이치는 원한',
    '6240': '안갯속의 습격',
    '6260': '봉인된 화산',
    '6270': '도피행의 끝에',
    '6290': '마궁의 심장',
    '6310': '아름다운 사막의 빛',
    '6320': '귀족의 긍지에 품은 의심',
    '6340': '왕도성 정문의 공방',
    '6360': '나태한 인조인간',
    '6370': '다가오는 파멸의 힘',
    '6380': '미토콘드리아의 반란',
    '6390': '셰바ト 습격!\u3000아버지의 유산',
    '6400': '거대한 재앙의 내부로',
    '6410': '반인반요의 운명',
    '6420': '신도 습격',
    '6430': '혼돈에서의 탈출',
    '6440': '진실이 있는 곳',
    '6450': '사랑하는 대지의 수호자',
    '6460': '잔해의 탑 수호자',
    '6470': '여정 끝의 진실',
    '6480': '셋이서 떠나는 여행',
    '6490': '소환사 왕국의 위협',
    '6500': '양날검과 거대한 방패를 든 기사',
    '6510': '종언의 엘=마그나',
    '6520': '전설의 G.F.',
    '6530': '감마단의 자객 습격!',
    '6540': '스페셜 매치 개막',
    '6550': '달의 환수신',
    '6560': '습격하는 은룡',
    '6570': '어지러이 흩날리는 혼돈의 모래먼지',
    '6580': '마열차의 정체',
    '6590': '인간을 증오하는 파괴자',
    '6600': '신도 습격',
    '6610': '전설의 G.F.',
}
# JP F_ITEM_MST raid coin ids for 813 (GL 1209000865 -> JP 106305300) and the 47 JP-only raid areas.
JP_RAID_COINS = {
    '813': 106305300,
    '738': 106301700,
    '742': 106302500,
    '747': 106302800,
    '771': 106303700,
    '776': 106303900,
    '787': 106304300,
    '797': 106304700,
    '850': 106306600,
    '874': 106305700,
    '879': 106307600,
    '884': 106307800,
    '3002': 106308300,
    '3011': 106308500,
    '3012': 106308500,
    '3013': 106308500,
    '3043': 106309300,
    '3159': 106311100,
    '6130': 106314900,
    '6150': 106316400,
    '6210': 106318300,
    '6320': 106321400,
    '6340': 106321800,
    '6360': 106322100,
    '6380': 106322600,
    '6390': 106322900,
    '6400': 106323200,
    '6410': 106323600,
    '6420': 106323800,
    '6430': 106324100,
    '6440': 106324400,
    '6450': 106324600,
    '6460': 106324900,
    '6470': 106325200,
    '6480': 106325500,
    '6490': 106326000,
    '6500': 106326100,
    '6510': 106326300,
    '6520': 106326600,
    '6530': 106326700,
    '6540': 106326900,
    '6550': 106327200,
    '6560': 106327500,
    '6570': 106327800,
    '6580': 106328200,
    '6590': 106328400,
    '6600': 106323800,
    '6610': 106326600,
}
COMMON_RAID_COIN_ID = 106301500
# Include 106309500 (ユグノア金貨, raid_archive.json event 3045) whose JP name lacks 'レイド'.
LEGACY_RAID_COIN_IDS = frozenset(
    {int(v) for v in JP_RAID_COINS.values() if int(v) != COMMON_RAID_COIN_ID} | {106309500}
)
_LEGACY_RAID_COIN_IDS_CACHE = None


def _legacy_raid_coin_ids(ps=None) -> frozenset:
    """All legacy JP raid coin item IDs (1063* with 'レイド' in F_ITEM_MST + known raid coins, excluding COMMON_RAID_COIN_ID)."""
    global _LEGACY_RAID_COIN_IDS_CACHE
    if ps is None:
        import player_state as ps
    try:
        from pathlib import Path
        mst_path = Path(str(getattr(ps, 'MST_DIR', '') or '')) / 'F_ITEM_MST.ndjson'
        sig = _file_sig(mst_path)
    except Exception:  # noqa: BLE001
        return LEGACY_RAID_COIN_IDS
    cached = _LEGACY_RAID_COIN_IDS_CACHE
    if cached is not None and cached[0] == sig:
        return cached[1]
    _, mst_raids = _mst_item_meta_and_legacy_raids(ps)
    ids = set(LEGACY_RAID_COIN_IDS)
    for iid_str in mst_raids:
        iid = int(iid_str)
        if iid != COMMON_RAID_COIN_ID:
            ids.add(iid)
    frozen = frozenset(ids)
    _LEGACY_RAID_COIN_IDS_CACHE = (sig, frozen)
    return frozen


def normalize_raid_coins(player) -> int:
    """Convert legacy per-event raid coins in inventory 1:1 into COMMON_RAID_COIN_ID.

    Deduplicates COMMON_RAID_COIN_ID rows and enforces both its per-item cap and the bag slot budget.
    """
    if player is None:
        return 0
    inv = (getattr(player, 'data', None) or {}).get('inventory')
    items = inv.get('items') if isinstance(inv, dict) else None
    if not isinstance(items, list):
        return 0
    import player_state as ps
    legacy_ids = _legacy_raid_coin_ids(ps)
    total = 0
    kept = []
    common_row = None
    common_sum = 0
    changed = False
    for row in items:
        if not isinstance(row, dict):
            kept.append(row)
            continue
        try:
            itype = int(row.get('item_type') or 0)
            iid = int(row.get('item_id') or 0)
            cnt = int(row.get('count') or 0)
        except (TypeError, ValueError):
            kept.append(row)
            continue
        if itype == 20 and iid in legacy_ids:
            changed = True
            if cnt > 0:
                total += cnt
            continue
        if itype == 20 and iid == COMMON_RAID_COIN_ID:
            if common_row is None:
                common_row = row
                common_sum = max(0, cnt)
                kept.append(row)
            else:
                changed = True
                if cnt > 0:
                    common_sum += cnt
            continue
        kept.append(row)
    max_cap = _exchange_currency_max_cap(ps, COMMON_RAID_COIN_ID)
    if total <= 0 and not changed:
        if common_row is not None and common_sum > max_cap:
            common_row['count'] = max_cap
            player.dirty = True
        return 0
    new_total = common_sum + total
    if new_total > max_cap:
        print(
            'JP compat: raid coin merge clamped %d -> %d (20:%d cap)'
            % (new_total, max_cap, COMMON_RAID_COIN_ID),
            flush=True,
        )
        new_total = max_cap
    if common_row is not None:
        common_row['count'] = new_total
    elif new_total > 0:
        kept.append({'item_type': 20, 'item_id': COMMON_RAID_COIN_ID, 'count': new_total})
    inv['items'] = kept
    _enforce_bag_total_slot_budget(ps, inv['items'])
    player.dirty = True
    return total
JP_RAID_COUNTERPARTS = {
    '776': '734',
    '874': '824',
    '3002': '222',
    '3011': '722',
    '3012': '751',
    '3013': '761',
}
JP_RAID_REST_SECONDS = 2400 * 3600       # level-down countdown shown as 2400:00:00


def _jp_raid_ranking_row(area, background=''):
    """One RaidRankingStateInfoResponse row (readParam 0x1df3838) for a raid area, or None.

    `isRankingExist` (0x1d873c0) is `+0x28 not in (0, 4)`, so C8Qf5bs6='1' makes the raid tab's Rewards
    touch build the native GateMissionRaidRewardScene; otherwise the same touch opens the banner URL web
    view (dead offline). +0x24 (L84eYzxv) is the SumallyId that scene passes to
    SumallyRewardMstList::getRewardList (0x1cac648). The client fills this singleton ONLY from this group,
    and both the gate and the raid menu replies carry it so the value is in place before the touch.
    """
    sumally = JP_RAID_SUMALLY.get(str(area))
    if not sumally:
        return None
    return {'L84eYzxv': sumally,     # SumallyId -> F_SUMALLY_REWARD_MST
            'C8Qf5bs6': '1',        # ranking state: 0/4 = none, anything else = exists
            'BGFw7qi4': '', '2oL4dNFy': '', '0dh7yRIN': '',
            '4yT7FUqj': str(background or ''),
            'td06MKEX': '0'}        # exactly the readParam tags; no extra keys


def _jp_gate_raid_ranking(inner):
    """serve_event_gate wrapper: add `rgGd0q21` when the 734 tile is served.

    GateMissionScene::touchEnded reads RaidRankingStateInfo at touch time, but the group may never ride the
    same reply as the touch; answering it on the gate reply (6H1R9WID) and on the raid menu reply (step 4)
    covers both paths. Rows for other areas are left untouched.
    """
    tag = '0xkoNP8U'                    # ffbe_player.EVENT_GATE_TAG

    def serve_event_gate(spec, reply_id):
        out = inner(spec, reply_id)
        if not isinstance(out, dict) or not isinstance(out.get(tag), list):
            return out
        row = next((r for r in out[tag] if isinstance(r, dict)
                    and str(r.get('uv60hgDW')) in JP_RAID_SUMALLY), None)
        if row is None:
            return out
        ranking = _jp_raid_ranking_row(row.get('uv60hgDW'),
                                       JP_RAID_RANKING_BG.get(str(row.get('uv60hgDW'))) or row.get('4yT7FUqj'))
        if ranking is None:
            return out
        out = dict(out)
        out['rgGd0q21'] = [ranking]
        return out

    return serve_event_gate


def install_rm_modes(server=None):
    """exvius_actions_modes picks Rm missions by F_MISSION_MST.gQR24kST == MODE['rm'] ('12', 영문판).

    JP Rm missions (5040: 50400100.., gQR24kST 3/0) never match, so `_rm` fell back to the 영문판 default
    area: RmEntry replied Q4kJKh8b.uv60hgDW=920 and RmAreaScene -> AreaMapManager::setLayoutAreaMap
    (area=920, 2026-11-13 device trace) loaded map920_1.jpg, which JP lacks -> null Texture2D ->
    SIGSEGV in Texture2D::getContentSize. Rebind `_missions`/`_mission` for name 'rm' to "missions whose
    area is a JP_RM_TEST_AREAS area", drop a stale saved area/Q4kJKh8b outside those areas, and serve
    Q4kJKh8b with the JP date-string window (the gate injector's format, RmEventInfoResponse::readParam).

    RmEventInfo is one singleton and RmEntryRequest carries no area id, so the areas now cover every
    jp_rm_areas.json entry but the saved `exvius_rm.area` still holds ONE at a time. The Frida gate-touch
    hook records the touched area in `jp_rm_area.txt`; RmEntry (wx5sg9ye) reads it and switches `area`,
    clearing the previous area's running dungeon state (progress/cleared records are kept).
    """
    import exvius_actions_modes as am
    if getattr(am, '_jp_rm_installed', False):
        return
    areas = {str(a) for a in JP_RM_TEST_AREAS}
    first_area = sorted(areas, key=int)[0]
    def default_area():
        return '5040' if '5040' in areas else first_area

    state_file = getattr(getattr(server, 'st', None), 'STATE_FILE', None)
    base_missions, base_mission, base_rm = am._missions, am._mission, am._rm
    mst = lambda: am._mst('F_MISSION_MST.ndjson', 'qo3PECw6')

    def _missions(name, dungeon=None):
        if name != 'rm':
            return base_missions(name, dungeon)
        return sorted((r for r in mst().values()
                       if str(r.get('uv60hgDW')) in areas
                       and (dungeon is None or str(r.get('U9iHsau3')) == str(dungeon))),
                      key=lambda r: (am._number(r['Z0EN6jSh']), am._number(r['qo3PECw6'])))

    def _mission(name, mid):
        if name != 'rm':
            return base_mission(name, mid)
        row = mst().get(str(mid))
        am._need(row and str(row.get('uv60hgDW')) in areas, 'mission is not in this mode')
        return row

    def _rm(f, player=None):
        groups = f.setdefault('groups', {})
        if f.get('area') is not None and str(f['area']) not in areas:
            for k in ('area', 'dungeon', 'mission', 'last_completed', 'run', 'active'):
                f.pop(k, None)
            groups.pop('Wmr7y9a0', None)
        if not f.get('area'):
            f['area'] = default_area()
        old = (groups.get('Q4kJKh8b') or [{}])[0]
        if str(old.get('uv60hgDW')) not in areas:
            groups.pop('Q4kJKh8b', None)
        # Story nodes whose scene cpk exists nowhere (jp_rm_noscene.json) are NOT passed over here any more:
        # moving the checkpoint past them (2026-11-14) left the client and the run out of step. They now get a
        # stand-in scene on the client (build/make_jp_noscene_stub.py: resource rows -> 999000101.cpk), so
        # the node is entered, plays a one-line notice and ends through the normal RmEnd.
        base_rm(f, player)
        area = str(groups['Q4kJKh8b'][0].get('uv60hgDW'))
        groups['Q4kJKh8b'] = [{'uv60hgDW': area, 'VjJQ51uG': JP_RM_WINDOW[0], 'm8ivD4NX': JP_RM_WINDOW[1]}]

    # JP client's jSC4Tx9H[0].9Tbns0eI and LhVz6aD2[0].9Tbns0eI still send placeholder '100000001'
    # while jp_accounts assigns each save a unique 9-digit identity.user_id, causing _rm_snapshot
    # to refuse every Story Event with "RM snapshot owner mismatch". Normalize matching placeholder/header UID.
    base_rm_snapshot = getattr(am, '_rm_snapshot', None)
    if callable(base_rm_snapshot) and not getattr(base_rm_snapshot, '_jp_rm_uid_wrapped', False):
        def _jp_rm_snapshot(f, req):
            if isinstance(req, dict) and isinstance(req.get('jSC4Tx9H'), list) and req['jSC4Tx9H']:
                node = req['jSC4Tx9H'][0]
                if isinstance(node, dict):
                    player = am.State.player
                    ident = (player.data.get('identity') if player is not None and isinstance(getattr(player, 'data', None), dict) else None) or {}
                    expected_uid = str(ident.get('user_id') or '')
                    sent_uid = str(node.get('9Tbns0eI') or '')
                    hdr_rows = req.get('LhVz6aD2')
                    req_hdr_uid = str(hdr_rows[0].get('9Tbns0eI') or '') if (isinstance(hdr_rows, list) and hdr_rows and isinstance(hdr_rows[0], dict)) else ''
                    if expected_uid and sent_uid != expected_uid and (sent_uid == '100000001' or (req_hdr_uid and sent_uid == req_hdr_uid)):
                        patched_node = dict(node)
                        patched_node['9Tbns0eI'] = expected_uid
                        req = dict(req)
                        req['jSC4Tx9H'] = [patched_node, *req['jSC4Tx9H'][1:]]
            return base_rm_snapshot(f, req)
        _jp_rm_snapshot._jp_rm_uid_wrapped = True
        am._rm_snapshot = _jp_rm_snapshot

    # RmEntry: adopt the area the gate-touch hook recorded. The client reaches RmEntryScene only for the
    # tile it touched, and the request has no area, so the file is the only per-entry source. A missing file or
    # an id outside the list keeps the saved area; no saved area -> 5040 (else the first listed area).
    base_entry = am.HANDLERS['wx5sg9ye']

    def rm_entry(spec, req):
        try:
            player = am.State.player
            data = player.data if player is not None else None
            f = data.get('exvius_rm') if isinstance(data, dict) else None
            if isinstance(f, dict):
                entered = _jp_rm_area_id(state_file)
                print('JP rm: entry, area file says %r (saved area %r)' % (entered, f.get('area')), flush=True)
                if entered not in areas:
                    entered = ''
                old_area = str(f.get('area') or '')
                target = entered or (old_area if old_area in areas else default_area())
                if target and target != old_area:
                    if old_area:      # another area: drop that area's in-flight dungeon, keep progress
                        for key in ('area', 'dungeon', 'mission', 'last_completed', 'run', 'active'):
                            f.pop(key, None)
                        groups = f.get('groups')
                        if isinstance(groups, dict):
                            groups.pop('Wmr7y9a0', None)
                            groups.pop('Q4kJKh8b', None)
                        print('JP rm: area %s -> %s, running dungeon state cleared' % (old_area, target),
                              flush=True)
                    f['area'] = target
                    player.dirty = True
        except Exception as e:  # noqa: BLE001 -- never block RmEntry
            print('JP rm: area switch skipped: %r' % (e,), flush=True)
        return base_entry(spec, req)

    base_helper = am._helper

    def _helper(op):
        # The JP helper picker lists helpers the 영문판 friends.yaml roster does not hold, so the strict
        # roster check refused RmDungeonStart (2026-11-13 device: "helper is not in the offline friend
        # roster"). Normal quests (ffbe_battle) never check the roster; do the same here, keep the log.
        try:
            return base_helper(op)
        except am._Refused as e:
            if 'friend roster' not in str(e):
                raise
            helper = str(op.get('dUX7Pt5i') or op.get('w40YsHIz') or '')
            print('JP rm: helper %s (unit %s) not in friends.yaml; accepted like a normal quest'
                  % (helper, op.get('qLke7K8f')), flush=True)
            return helper

    am._missions, am._mission, am._rm, am._helper = _missions, _mission, _rm, _helper

    # RmStart: the 영문판 chain is strictly linear (f['mission'] = next row by Z0EN6jSh), but the JP map
    # lets the client pick a node -- 2026-11-13 device: after RmDungeonStart 504001 (engine expects
    # 50400100, the opening story node) the client sent RmStart 50400101 -> "no matching RM dungeon
    # checkpoint". Accept any mission of the ACTIVE dungeon: retarget the saved checkpoint, then run the
    # original handler unchanged (its own checks still apply).
    base_start = am.HANDLERS['7FyJS3Zn']
    prior_cleared = {}   # mission id -> challenge ids cleared before the running attempt

    def rm_start(spec, req):
        try:
            op = am._node(req, 'jQsE54Iz') or {}
            mid = str(op.get('qo3PECw6') or '')
            data = am.State.player.data if am.State.player is not None else {}
            f = data.get('exvius_rm') or {}
            row = mst().get(mid)
            stale = f.get('active') or {}
            if f.get('run') and row and mid != str(f.get('mission'))                     and str(row.get('U9iHsau3')) == str(f.get('dungeon')) and str(row.get('uv60hgDW')) in areas:
                if stale:
                    # An attempt the client already left (e.g. a story node whose RmEnd was refused by
                    # an older build): the client moved on to another node, so drop it.
                    print('JP rm: dropping unfinished attempt %s' % stale.get('mission'), flush=True)
                    f['active'] = None
                rows = _missions('rm', f['dungeon'])
                pos = next((i for i, r in enumerate(rows) if str(r['qo3PECw6']) == mid), 0)
                print('JP rm: start %s (checkpoint was %s)' % (mid, f.get('mission')), flush=True)
                f['mission'] = mid
                f['last_completed'] = str(rows[pos - 1]['qo3PECw6']) if pos else '0'
        except Exception as e:  # noqa: BLE001 -- never block the original handler
            print('JP rm: start retarget skipped: %r' % (e,), flush=True)
        # Condition 38 (no continue): JP RmEnd carries an EMPTY L4i4418y (2026-11-13 device, 50400102..105),
        # so jp_mission's own count decides -- but RmStart was not one of its attempt starts, the count stayed
        # on the previous mission and returned None ("challenge 504001022 not witnessed"). Start it here.
        try:
            # Challenges already cleared BEFORE this attempt: rm_end reports (now - this) as "cleared by this
            # battle". The mission-end pipeline pays challenges before the Rm handler runs, so the handler's
            # own fresh list is always empty (2026-11-13 device: "fresh=[]" on a first clear).
            op0 = am._node(req, 'jQsE54Iz') or {}
            mid0 = str(op0.get('qo3PECw6') or '')
            done = am.State.player.data['progress']['cleared_challenges'].get(mid0) or ()
            prior_cleared.clear()
            prior_cleared[mid0] = {str(i) for i in done}
        except Exception as e:  # noqa: BLE001
            print('JP rm: prior challenge snapshot skipped: %r' % (e,), flush=True)
        try:
            import jp_mission
            jp_mission.on_start(req)
        except Exception as e:  # noqa: BLE001
            print('JP rm: continue count not reset: %r' % (e,), flush=True)
        return base_start(spec, req)

    # RmEnd of a story-only node: JP Rm maps mix story nodes (F_MISSION_MST.8xi6Xvyk == '0', no battle;
    # 50400100/50400101/50400105..) with battle nodes, and the client uploads no BattleClear log
    # (2urzfX6d.69ieJGhD) for a story node -- 2026-11-13 device: RmEnd 50400101 -> "no witnessed
    # battle-clear log". For such a node only, hand _challenges a one-wave/one-turn clear entry.
    base_challenges = am._challenges

    def _challenges(mid, run, req, base_result=None):
        row = mst().get(str(mid)) or {}
        meta = am._node(req, '2urzfX6d') if isinstance(req, dict) else None
        if str(row.get('uv60hgDW')) in areas and str(row.get('8xi6Xvyk') or '0') == '0'                 and not str((meta or {}).get('69ieJGhD') or ''):
            from copy import deepcopy
            req = deepcopy(req)
            node = req.get('2urzfX6d')
            if not (isinstance(node, list) and node and isinstance(node[0], dict)):
                node = req['2urzfX6d'] = [{}]
            node[0]['69ieJGhD'] = '1:0:1'
            print('JP rm: story node %s ended (no battle log; story-only mission)' % mid, flush=True)
        out = base_challenges(mid, run, req, base_result)
        return out

    # RmEnd reply: the Rm battle-result screen (RmMissionResultChallengeScene::getChallengeState) reads the
    # challenge state from UserChallengeInfoResponse TQ5AJd2K -- qdhWF7z9 = already cleared, wf5Toh4k =
    # provisional (cleared by THIS battle, settled at the dungeon end). The engine's Rm replies carried no
    # TQ5AJd2K at all, so the per-battle result showed no success and only RmDungeonEnd did (2026-11-13
    # device report). Attach every cleared mission's row; for the mission just ended, this battle's fresh
    # ids go to wf5Toh4k and are kept out of qdhWF7z9 so they read as "just cleared".
    base_end = am.HANDLERS['fyp10Rrc']

    def rm_end(spec, req):
        out = base_end(spec, req)
        try:
            op = am._node(req, 'jQsE54Iz') or {}
            mid = str(op.get('qo3PECw6') or '')
            row = mst().get(mid) or {}
            if isinstance(out, dict) and str(row.get('uv60hgDW')) in areas:
                result = (out.get('09HRWXDf') or [{}])[0] or {}
                cleared = am.State.player.data['progress']['cleared_challenges']
                fresh = {c for c in str(result.get('qdhWF7z9') or '').split(',') if c}
                if mid in prior_cleared:
                    fresh |= {str(i) for i in (cleared.get(mid) or ())} - prior_cleared.pop(mid)
                rows = []
                for m, ids in sorted(cleared.items()):
                    ids = {str(i) for i in ids}
                    if str(m) == mid:
                        rows.append({'qo3PECw6': mid, 'qdhWF7z9': ','.join(sorted(ids - fresh)),
                                     'wf5Toh4k': ','.join(sorted(fresh))})
                    elif ids:
                        rows.append({'qo3PECw6': str(m), 'qdhWF7z9': ','.join(sorted(ids)), 'wf5Toh4k': ''})
                if rows:
                    out['TQ5AJd2K'] = rows
                print('JP rm: end %s challenge info: fresh=%s, %d row(s)' % (mid, sorted(fresh), len(rows)),
                      flush=True)
        except Exception as e:  # noqa: BLE001 -- the reply itself must still go out
            print('JP rm: end challenge info skipped: %r' % (e,), flush=True)
        return out

    # RmRetire from the map menu carries mission 0. The engine accepts that only with no attempt running, so
    # giving up inside a story node that never ends was refused ("retire mission mismatch", 2026-11-14
    # device, 8660101) and the player could not leave. Drop the running attempt, then give up as usual.
    base_retire = am.HANDLERS['e0R3iDm1']

    def rm_retire(spec, req):
        try:
            op = am._node(req, 'jQsE54Iz') or {}
            data = am.State.player.data if am.State.player is not None else {}
            f = data.get('exvius_rm') or {}
            if str(op.get('qo3PECw6') or '0') == '0' and f.get('run') and f.get('active'):
                print('JP rm: map give-up while %s was running; attempt dropped'
                      % (f['active'] or {}).get('mission'), flush=True)
                f['active'] = None
                am.State.player.dirty = True
        except Exception as e:  # noqa: BLE001
            print('JP rm: give-up fix skipped: %r' % (e,), flush=True)
        return base_retire(spec, req)

    am.HANDLERS['e0R3iDm1'] = rm_retire
    try:
        import exvius_actions as _ea
        if _ea.HANDLERS.get('e0R3iDm1') is base_retire:
            _ea.HANDLERS['e0R3iDm1'] = rm_retire
    except Exception as e:  # noqa: BLE001
        print('JP rm: retire handler not patched: %r' % (e,), flush=True)

    am._challenges = _challenges
    am.HANDLERS['wx5sg9ye'] = rm_entry
    am.HANDLERS['7FyJS3Zn'] = rm_start
    am.HANDLERS['fyp10Rrc'] = rm_end
    try:
        import exvius_actions as ea
        if ea.HANDLERS.get('wx5sg9ye') is base_entry:
            ea.HANDLERS['wx5sg9ye'] = rm_entry
        if ea.HANDLERS.get('7FyJS3Zn') is base_start:
            ea.HANDLERS['7FyJS3Zn'] = rm_start
        if ea.HANDLERS.get('fyp10Rrc') is base_end:
            ea.HANDLERS['fyp10Rrc'] = rm_end
    except Exception as e:  # noqa: BLE001
        print('JP rm: exvius_actions.HANDLERS not patched: %r' % (e,), flush=True)
    am._jp_rm_installed = True
    first = _missions('rm')
    print('JP rm: %d area(s), %d mission(s), first %s, area file %s'
          % (len(areas), len(first), first[0]['qo3PECw6'] if first else '-',
             _jp_rm_area_path(state_file) or '?'), flush=True)


def _jp_gate_rm_event(inner):
    """serve_event_gate wrapper: add RmEventInfoResponse `Q4kJKh8b` for a JP_RM_TEST_AREAS tile.

    GateScene::touchEnded (0x1be0594) compares the touched tile's AreaMst.areaId with
    RmEventInfo::getAreaId (RmEventInfo+8) and only then opens RmEntryScene (13000); the engine never serves
    the group (0 of 565 responses.json entries), so RmEventInfo.areaId stays 0 and the tile opens
    GateDungeonScene instead. The group rides the routine world update reply (6H1R9WID) that refreshes the
    gate -- notes.txt 5절 Step 1 names this as the most likely carrier; if the device shows the singleton is
    still 0 at touch time, try lEHBdOEf (boot) / MTf2j9aK (vortex entry) next.

    Fields are exactly what the JP RmEventInfoResponse::readParam (0x1db27ac) reads, no others
    (build/out/vortex_season/rm_mode/requests.tsv:117-119):
      uv60hgDW -> RmEventInfo+8   (str w0,[x23,#8] @0x1db27ac, int)
      VjJQ51uG -> RmEventInfo+0x10 (add x0,x24,#0x10 @0x1db282c, string "YYYY-MM-DD HH:MM:SS")
      m8ivD4NX -> RmEventInfo+0x28 (add x0,x21,#0x28 @0x1db2890, string)
    The struct is a SINGLETON written per row, so several areas would leave only the LAST row in place.
    Serve the saved `exvius_rm.area` when its tile is on this gate reply (the area the player is in), else the
    first Rm area present. Other Rm tiles are opened by the Frida hook (build/frida/jp_offline.js), which
    rewrites the singleton at the touch comparison.
    """
    tag = '0xkoNP8U'                    # ffbe_player.EVENT_GATE_TAG
    areas = tuple(str(a) for a in JP_RM_TEST_AREAS)
    carriers = ('lEHBdOEf', '6H1R9WID', '4kA1Ne05', 'Daud71Hn')

    def running_area():
        try:
            import ffbe_state
            player = ffbe_state.State.player
            return str(((getattr(player, 'data', None) or {}).get('exvius_rm') or {}).get('area') or '')
        except Exception:
            return ''

    def serve_event_gate(spec, reply_id):
        out = inner(spec, reply_id)
        if reply_id not in carriers or not isinstance(out, dict) or not isinstance(out.get(tag), list):
            return out
        present = {str(r.get('uv60hgDW')) for r in out[tag] if isinstance(r, dict)}
        candidates = [a for a in areas if a in present]
        if not candidates:
            return out
        running = running_area()
        area = running if running in candidates else candidates[0]
        out = dict(out)
        out['Q4kJKh8b'] = [{'uv60hgDW': area,            # RmEventInfo+8    (0x1db27ac)
                            'VjJQ51uG': JP_RM_WINDOW[0],  # RmEventInfo+0x10 (0x1db282c)
                            'm8ivD4NX': JP_RM_WINDOW[1]}]  # RmEventInfo+0x28 (0x1db2890)
        return out

    return serve_event_gate


_JP_PARADE_AREAS = None


def _jp_parade_area_set():
    """Areas whose FIRST mission (lowest id) has subtype gQR24kST == 12: GateScene::touchEnded's parade branch.

    MissionUtil::getFirstMissionSubType (0x1be0554) -> jump table 0x25edc10, subtype 12 -> 0x1be07f0.
    86 areas in jp_event_groups.json (2026-11-14): Dark Visions seasons, 954, 961, 965 ... none overlap the Rm
    list (those are subtype 3 and are caught earlier at 0x1be0594).
    """
    global _JP_PARADE_AREAS
    if _JP_PARADE_AREAS is None:
        import player_state as ps
        dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
        first = {}
        for mid, row in ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6').items():
            area = str((dungeons.get(str(row.get('U9iHsau3'))) or {}).get('uv60hgDW') or '')
            if area and (area not in first or int(mid) < int(first[area][0])):
                first[area] = (mid, str(row.get('gQR24kST')))
        _JP_PARADE_AREAS = frozenset(a for a, (_, sub) in first.items() if sub == '12')
        print('JP compat: parade gate areas %d' % len(_JP_PARADE_AREAS), flush=True)
    return _JP_PARADE_AREAS


def _jp_gate_parade_events(inner):
    """serve_event_gate wrapper: ParadeEventInfoResponse `gXrD1h58` rows for the parade tiles on this reply.

    GateScene::touchEnded's subtype-12 branch (0x1be07f0) does ParadeEventInfoList::getObjectWithAreaId(area)
    and returns WITHOUT any feedback when it is null (0x1be07fc cbz -> 0x1be0044): the tile "does nothing"
    (device 2026-11-14, `GATE_TAP area=965`). The engine sends `gXrD1h58` only in its ParadeEntry reply
    (exvius_actions_modes._parade), so no gate tile could reach ParadeEntryScene. With a row present the
    branch checks ParadeUtil::isAvailableToEnter (PARADE_OPEN_TEAM_LV 4 <= rank), then now <= the row's end
    date (+0xa8 = XY5ZfS0w, convertToTime, else notice -3993 and the row is removed), copies RdV4nK8w (+0xf8) to
    UserState+0x1f0 and opens ParadeEntryScene, whose ParadeEntryRequest the engine already serves for any
    subtype-12 area. Row fields = the engine's own _parade() event row (the one 954 has entered with).
    """
    tag = '0xkoNP8U'

    def serve_event_gate(spec, reply_id):
        out = inner(spec, reply_id)
        if not isinstance(out, dict) or not isinstance(out.get(tag), list):
            return out
        try:
            parade = _jp_parade_area_set()
        except Exception as exc:  # noqa: BLE001 - parade rows must never break the gate reply
            print('JP compat: parade gate rows skipped: %r' % (exc,), flush=True)
            return out
        present = []
        for row in out[tag]:
            area = str(row.get('uv60hgDW')) if isinstance(row, dict) else ''
            if area in parade and area not in present:
                present.append(area)
        if not present:
            return out
        out = dict(out)
        try:
            from jp_parade_rewards import parade_schedule_for_area
        except Exception:  # noqa: BLE001
            parade_schedule_for_area = lambda _a: '65000'
        out['gXrD1h58'] = [{'uv60hgDW': area, 'L84eYzxv': '650001', 'D1GdY4Vh': '1',
                            'VjJQ51uG': '2020-01-01 00:00:00', 'm8ivD4NX': JP_GATE_WINDOW_END,
                            'BGFw7qi4': JP_GATE_WINDOW_END, '2oL4dNFy': JP_GATE_WINDOW_END,
                            'uwHx3jk0': JP_GATE_WINDOW_END,
                            # +0xa8 is XY5ZfS0w (ParadeEventInfoResponse::readParam 0x1dc3de0), the date
                            # touchEnded compares with now; empty -> 0 -> notice -3993 "최신 개최 정보..."
                            'XY5ZfS0w': JP_GATE_WINDOW_END, '0dh7yRIN': JP_GATE_WINDOW_END,
                            'RdV4nK8w': '2' if 2000 <= int(area) <= 2008 else '0',
                            'td06MKEX': parade_schedule_for_area(area)}
                           for area in sorted(present, key=lambda a: (0 if a == '2512' else 1 if a == '2008' else 2, int(a)))]
        return out

    return serve_event_gate


JP_PARADE_DECKS = 16


def _jp_pad_parade_decks(inner):
    """PlayerState.special_party wrapper: the parade party ('8') always holds decks 0..15.

    PartyDeckUtil::changePartyType (JP libgame 0x1535db8) checks the type-8 UserPartyDeckList and, when
    getCount() <= 15, APPENDS 16 default decks numbered 0..15 to whatever is there. The engine copies the
    10 main decks, so the list became 0..9,0..15 (26, device 2026-11-14 DECK_DIAG) and GameUtils::isDeckUnit,
    which walks getObject(i) for i < getCount() by deck number, got null at 16 and crashed (SIGSEGV in
    BasePartyInfoList::getCount, ParadeUnitChangeScene). 16 decks -> no padding, numbers contiguous.
    New decks copy main deck i if it exists, else deck 0's members.
    """
    import copy

    def special_party(self, kind):
        party = inner(self, kind)
        if str(kind) == '8' and isinstance(party, dict):
            decks = party.setdefault('decks', [])
            have = {str(d.get('id')) for d in decks if isinstance(d, dict)}
            main = {str(d.get('id')): d for d in (self.data.get('party') or {}).get('decks') or []}
            base = (decks[0] if decks else None) or next(iter(main.values()), None) or {'members': []}
            added = 0
            for i in range(JP_PARADE_DECKS):
                if str(i) in have:
                    continue
                src = main.get(str(i)) or base
                decks.append({'id': i, 'name': 'Party %d' % (i + 1),
                              'members': copy.deepcopy(src.get('members') or [])})
                added += 1
            if added:
                decks.sort(key=lambda d: int(d.get('id', 0)))
                self.dirty = True
                print('JP compat: parade party padded to %d decks (+%d)' % (len(decks), added), flush=True)
        return party

    return special_party


def _jp_raid_menu_groups(inner):
    def personal_menu_groups(player, event):
        out = inner(player, event)
        for row in out.get('dg5ZV3kQ') or []:
            title = row.get('xfirgH86')
            if isinstance(title, str) and title.endswith(' (Solo)') and \
                    str(event.get('event_id')) in JP_RAID_NAMES:
                row['xfirgH86'] = title[:-len(' (Solo)')]
            # Level-down countdown (Mmex5dU8, seconds, shown "%02d:%02d:%02d" hours:min:sec). The engine's
            # 2147483647 "never" reads 596523:14:07; 2400:00:00 still says "it does not drop" (user, 2026-11-12).
            row['Mmex5dU8'] = str(JP_RAID_REST_SECONDS)
        ranking = _jp_raid_ranking_row(event.get('event_id'), event.get('menu_background'))
        if ranking is not None:
            out['rgGd0q21'] = [ranking]
        return out
    return personal_menu_groups


_JP_RAID_MISSIONS_BY_DID = None
_JP_EXTRA_RAIDS = None


def _jp_raid_missions_by_dungeon():
    """Cached ({did: [mid, ...]}, {did: area_id}, {mid: did}) for JP subtype-2 raid missions."""
    global _JP_RAID_MISSIONS_BY_DID
    if _JP_RAID_MISSIONS_BY_DID is None:
        import player_state as ps
        dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
        missions = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
        by_did, did_to_area, mid_to_did = {}, {}, {}
        for mid, row in missions.items():
            if str(row.get('gQR24kST')) != '2':
                continue
            did = str(row.get('U9iHsau3') or '')
            if not did:
                continue
            d_row = dungeons.get(did)
            aid = str(d_row.get('uv60hgDW') or '') if d_row else ''
            if not aid:
                continue
            by_did.setdefault(did, []).append(str(mid))
            did_to_area[did] = aid
            mid_to_did[str(mid)] = did
        for did in by_did:
            by_did[did].sort(key=lambda x: int(x) if x.isdigit() else 0)
        _JP_RAID_MISSIONS_BY_DID = (by_did, did_to_area, mid_to_did)
    return _JP_RAID_MISSIONS_BY_DID


def _jp_raid_mission_points(mids):
    """Standard solo-raid point awards keyed by sorted mission id."""
    tiers = {
        1: [7000],
        2: [2400, 7000],
        3: [800, 2400, 7000],
        4: [800, 1500, 2400, 7000],
    }
    ordered = sorted((str(m) for m in mids), key=lambda x: int(x) if x.isdigit() else 0)
    pts = tiers.get(len(ordered))
    if pts is None:
        pts = [min(10000, 800 * (i + 1)) for i in range(len(ordered) - 1)] + [7000]
    return {mid: p for mid, p in zip(ordered, pts)}


def _jp_extra_raid_index():
    """Synthesize event dicts for the 47 JP raid areas (gQR24kST == '2') absent from raid_archive.json."""
    global _JP_EXTRA_RAIDS
    if _JP_EXTRA_RAIDS is None:
        import copy
        by_did, did_to_area, _ = _jp_raid_missions_by_dungeon()
        missions_map, dungeons_map = {}, {}
        for did, mids in by_did.items():
            if _JP_RAID_BASE is not None and _JP_RAID_BASE(dungeon_id=did) is not None:
                continue
            area = did_to_area[did]
            counterpart_id = JP_RAID_COUNTERPARTS.get(area)
            base_ev = _JP_RAID_BASE(dungeon_id=counterpart_id) if (counterpart_id and _JP_RAID_BASE) else None
            milestones = copy.deepcopy(base_ev.get('personal_milestones') or []) if base_ev else []
            ev = {
                'event_id': area,
                'dungeon_id': did,
                'dungeon_ids': [did],
                'name': JP_RAID_NAMES.get(area) or ('Raid ' + area),
                'menu_background': _jp_raid_backgrounds().get(area) or 'raid_king_mog.png',
                'reward_banner_id': '0',
                'mission_points': _jp_raid_mission_points(mids),
                'raid_coin': {'kind': 20, 'id': COMMON_RAID_COIN_ID},
                'points_per_coin': 10,
                'level_bonus_percent': 8,
                'solo_pacing': {'shared_hp_per_level': 40000000, 'authored': True},
                'personal_milestones': milestones,
            }
            dungeons_map[did] = ev
            dungeons_map[area] = ev
            for mid in mids:
                missions_map[mid] = ev
        _JP_EXTRA_RAIDS = (missions_map, dungeons_map)
    return _JP_EXTRA_RAIDS


def _jp_extra_raid_event(mission_id=None, dungeon_id=None):
    missions_map, dungeons_map = _jp_extra_raid_index()
    return missions_map.get(str(mission_id)) if mission_id is not None else dungeons_map.get(str(dungeon_id))


_JP_PERSONAL_RAID_CACHE = {}


def _jp_personal_raid(mission_id=None, dungeon_id=None):
    """personal_event replacement: the GL event (or synthesized JP raid event), deep-copied and pruned to JP."""
    if _JP_RAID_BASE is None:
        return None
    ckey = (None if mission_id is None else str(mission_id), None if dungeon_id is None else str(dungeon_id))
    if ckey in _JP_PERSONAL_RAID_CACHE:
        return _JP_PERSONAL_RAID_CACHE[ckey]
    base = _JP_RAID_BASE(mission_id=mission_id, dungeon_id=dungeon_id)
    if base is None and mission_id is not None:
        _, _, mid_to_did = _jp_raid_missions_by_dungeon()
        did = mid_to_did.get(str(mission_id))
        if did:
            base = _JP_RAID_BASE(dungeon_id=did)
    if base is None:
        base = _jp_extra_raid_event(mission_id=mission_id, dungeon_id=dungeon_id)
    res = _jp_raid_event(base)
    _JP_PERSONAL_RAID_CACHE[ckey] = res
    return res


# --- open-area list (JP_EVENT_AREAS_MODE = 'all', 2026-11-12) -----------------------------------------------
_JP_AREA_ROWS = None            # F_AREA_MST keyed by uv60hgDW (loaded once from the runtime master dir)
_JP_EVENT_AREAS_ACTIVE = None   # the list install_events served; cached so load_policy is cheap


def _jp_area_master():
    """F_AREA_MST keyed by area id. ps._load_ndjson reads MST_DIR (the runtime master dir, same as the
    rest of this file), and caches the table, so this costs one load per process."""
    global _JP_AREA_ROWS
    if _JP_AREA_ROWS is None:
        import player_state as ps
        _JP_AREA_ROWS = ps._load_ndjson('F_AREA_MST.ndjson', 'uv60hgDW')
    return _JP_AREA_ROWS


JP_PARADE_FEATURED_AREAS = frozenset({'2512', '2008'})
JP_GENERIC_PARADE_NAMES = frozenset({
    'ダークビジョンズ', 'ダークビジョンズアビス',
    '다크 비전즈', '다크 비전즈 어비스',
})
_JP_GENERIC_PARADE_AREAS = None


def _jp_generic_parade_area_set():
    """Return only the generic duplicate Dark Visions / DV Abyss areas (preserving unique Vision World/series events)."""
    global _JP_GENERIC_PARADE_AREAS
    if _JP_GENERIC_PARADE_AREAS is None:
        areas = _jp_area_master()
        _JP_GENERIC_PARADE_AREAS = frozenset(
            a for a in _jp_parade_area_set()
            if str((areas.get(a) or {}).get('G4L0YIB2') or '').strip() in JP_GENERIC_PARADE_NAMES
        )
    return _JP_GENERIC_PARADE_AREAS


def _jp_open_event_areas():
    """Every sp-dungeon area the gate can actually serve, minus the 封印の間 chambers and duplicate Parade seasons.

    An area needs a dungeon row (F_DUNGEON_MST.uv60hgDW == area) that holds a mission
    (F_MISSION_MST.U9iHsau3 == dungeon): serve_event_gate skips an area without that pair because a tile with
    no dungeon takes no tap (ffbe_player.py:2848-2860). The seal chambers are excluded because
    jp_seal_room.install appends their own 0xkoNP8U rows (same area id would double the tiles).
    """
    import player_state as ps
    import jp_seal_room
    areas = _jp_area_master()
    dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
    missions = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
    with_mission = {str(row.get('U9iHsau3') or '') for mid, row in missions.items()
                    if mid and str(row.get('U9iHsau3') or '')}
    servable = {str(row.get('uv60hgDW') or '') for did, row in dungeons.items()
                if str(did) in with_mission and str(row.get('uv60hgDW') or '')}
    chambers = {str(a) for a in jp_seal_room.SEAL_AREAS}
    generic_parade = _jp_generic_parade_area_set()
    candidates = excluded = unservable = 0
    opened = []
    for area_id, row in areas.items():
        area_id = str(area_id)
        if any(str(row.get(key)) != value for key, value in JP_EVENT_AREA_FILTER.items()):
            continue
        candidates += 1
        if area_id in chambers or (area_id in generic_parade and area_id not in JP_PARADE_FEATURED_AREAS):
            excluded += 1
            continue
        if area_id not in servable:
            unservable += 1
            continue
        opened.append(area_id)
    print('JP compat: event gate area scan: %d world-2 subtype-21 areas, %d seal chambers excluded, '
          '%d without a dungeon+mission, %d opened' % (candidates, excluded, unservable, len(opened)),
          flush=True)
    return tuple(opened)


def _jp_event_area_ids():
    """The active gate area list: computed from the masters when JP_EVENT_AREAS_MODE == 'all'."""
    global _JP_EVENT_AREAS_ACTIVE
    if _JP_EVENT_AREAS_ACTIVE is not None:
        return _JP_EVENT_AREAS_ACTIVE
    if str(JP_EVENT_AREAS_MODE).lower() != 'all':
        _JP_EVENT_AREAS_ACTIVE = tuple(str(a) for a in JP_EVENT_AREAS)
        return _JP_EVENT_AREAS_ACTIVE
    try:
        _JP_EVENT_AREAS_ACTIVE = _jp_open_event_areas()
    except OSError as exc:
        print('JP compat: event area masters unavailable (%r); falling back to %s'
              % (exc, JP_EVENT_AREAS), flush=True)
        _JP_EVENT_AREAS_ACTIVE = tuple(str(a) for a in JP_EVENT_AREAS)
    return _JP_EVENT_AREAS_ACTIVE


def _jp_gate_tab(area_row):
    """Semantic GateScene main tab (1/3/4/5) for one tile: the archive's per-area tab, else the fallback rules.

    Callers must pass the result through `_jp_gate_wire_tab` before writing qnUhs32P: the client compares
    sub-tab-derived values (11+ / 21+ / 31+) for 육성/강적/스페셜, never the bare 5/3/4.

    jp_event_groups.json carries the authored tab (build/make_jp_event_groups.py). JP_EVENT_TAB_RULES is only
    the fallback when the data file is absent, so the gate still works with a bare engine build.
    """
    area_row = area_row or {}
    area = str(area_row.get('uv60hgDW') or '')
    try:
        import jp_event_archive as archive
        tab = archive.tab_for(area)
    except Exception:                       # data file missing/unreadable -> fall back below
        tab = None
    if tab:
        return tab
    rules = JP_EVENT_TAB_RULES
    if area in rules['exact']:
        return rules['exact'][area]
    name = str(area_row.get('G4L0YIB2') or '')
    for token, tab in rules['name_contains']:
        if token in name:
            return tab
    return rules['default']


JP_GATE_SUB_TABS = {'1': 5, '2': 5, '3': 5, '4': 5, '5': 5}  # native 5x5 sub-tabs on all 5 main tabs


def _jp_gate_wire_tab(tab, sub=0):
    """Semantic main tab id ('1'..'5') + sub-tab index (0..4) -> wire qnUhs32P (`11 + 10*(tab-1) + sub`, in '11'..'55')."""
    tab = str(tab or '1')
    base = JP_GATE_WIRE_TAB.get(tab, '11')
    try:
        sub = max(0, min(4, int(sub or 0)))
    except (TypeError, ValueError):
        sub = 0
    return str(int(base) + sub)


def _jp_gate_sub(area_row):
    """Per-area sub-tab index from jp_event_groups.json (0 when unknown or the data file is missing)."""
    try:
        import jp_event_archive as archive
        return archive.sub_for(str((area_row or {}).get('uv60hgDW') or ''))
    except Exception:
        return 0


_JP_EVENT_ART_MAP = None
_JP_EVENT_AREA_MAP = None
_JP_EVENT_ART_NOTE = [False]


def _jp_event_document():
    """jp_event_art.json beside this file (baked into app.imy), or {} when unavailable.

    Version 2 maps by JP area id (`by_area`) to a banner file the JP spdungeon CPKs ship; the old
    `by_global` map (Global `event_<area>.png` name -> stand-in) is kept as an empty legacy key. A missing
    file is not fatal: every row then falls back to JP_EVENT_ART.
    """
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parent / 'jp_event_art.json'
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _jp_event_art_map():
    """Legacy `event_<area>.png` -> stand-in map (empty in the JP-only v2 document)."""
    global _JP_EVENT_ART_MAP, _JP_EVENT_AREA_MAP
    if _JP_EVENT_ART_MAP is not None:
        return _JP_EVENT_ART_MAP
    document = _jp_event_document()
    stamp = document.get('stamp') or '-'
    print('JP compat: event art stamp=%s' % stamp, flush=True)
    _JP_EVENT_ART_MAP = {str(k): str(v) for k, v in (document.get('by_global') or {}).items()}
    _JP_EVENT_AREA_MAP = {str(k): str(v) for k, v in (document.get('by_area') or {}).items()}
    if not _JP_EVENT_ART_MAP and not _JP_EVENT_AREA_MAP and not _JP_EVENT_ART_NOTE[0]:
        _JP_EVENT_ART_NOTE[0] = True
        print('JP compat: jp_event_art.json not found; gate tile art -> %s' % JP_EVENT_ART, flush=True)
    return _JP_EVENT_ART_MAP


def _jp_event_area_map():
    """JP area id -> JP-shipped banner file (build/make_jp_event_art.py, v4 map)."""
    _jp_event_art_map()
    return _JP_EVENT_AREA_MAP or {}


def _jp_gate_gl_only(name):
    """True for a name only the Global pack could ship (`event_<area>.png`, `Banner-*.png`).

    Used outside the season selection as a crash-only guard: the seal room's own rows must keep their
    spd_* art, but a GL-only name there would still return a null batch node.
    """
    name = str(name or '')
    if name.startswith('Banner-'):
        return True
    return name.startswith('event_') and name.endswith('.png') and name[6:-4].isdigit()


def _jp_gate_fix_art(row, full=True):
    """Replace every tile-art name the JP pack cannot draw (crash_analysis.md sections 2/4).

    `4yT7FUqj` (BannerInfo) and `A5efbo71` (BannerBg) are used verbatim as CRI image names. The GL raid
    archive puts `event_<area>.png` there; JP ships none of them, so LayoutUtils::getOrCreateSpriteBatchNode
    fails and GameLayer::addChild(null) SEGVs in Ref::retain. Inside the season selection the row takes the
    area's banner from jp_event_art.json (`by_area`, JP spdungeon CPK files only); elsewhere keep names the
    JP pack ships (JP_GATE_SAFE_ART) and fall back to JP_EVENT_ART.
    `full=False` only rewrites a GL-only name (rows outside the season selection).
    Returns (row, changed); the input row is never mutated.
    """
    art_map = _jp_event_art_map()
    area_map = _jp_event_area_map()
    area = str(row.get('uv60hgDW') or '')
    row, changed = row, False
    for key in ('4yT7FUqj', 'A5efbo71'):
        name = str(row.get(key) or '')
        mapped = area_map.get(area) if full else None
        if mapped:
            # Per-area v4 assignment: replace the engine's generic default plate (JP_EVENT_ART) or any
            # name the JP pack may not ship. A deliberate JP-shipped art (899's top plate, 734's raid
            # background) is left alone.
            if name in JP_GATE_SAFE_ART and name != JP_EVENT_ART:
                continue
            target = mapped
        else:
            if name in JP_GATE_SAFE_ART:
                continue
            if not full and not _jp_gate_gl_only(name):
                continue
            target = art_map.get(name) or JP_EVENT_ART
        if name == target:
            continue
        row = dict(row)
        row[key] = target
        changed = True
    return row, changed


def _jp_gate_served_areas(default):
    """Areas this request's policy actually serves: the season archive's selection, else `default`.

    JP_EVENT_AREAS_MODE stays 'legacy' (its tuple is only the fallback); the gate rows that reach the client
    come from jp_event_archive via _jp_event_policy. The tile-art guard must cover exactly those areas, not
    the install-time tuple -- but it must NOT touch rows outside the selection (the seal room's own rows name
    spd_* files the pack ships, which a blanket rewrite would replace with the default plate).
    """
    try:
        import ffbe_player as fp
        import jp_event_archive as archive
        areas = archive.selected_area_ids(getattr(fp.State, 'player', None))
        if areas:
            return {str(a) for a in areas}
    except Exception:
        pass
    return set(default)


_JP_COLLAPSED_DROP_CACHE = None


def _jp_collapsed_drop_to_keep():
    """Return {dropped_mission_id: kept_mission_id} from jp_collapsed_missions.json."""
    global _JP_COLLAPSED_DROP_CACHE
    if _JP_COLLAPSED_DROP_CACHE is None:
        from pathlib import Path
        import json
        p = Path(__file__).with_name('jp_collapsed_missions.json')
        try:
            _JP_COLLAPSED_DROP_CACHE = json.loads(p.read_text(encoding='utf-8')).get('drop_to_keep') or {}
        except OSError:
            _JP_COLLAPSED_DROP_CACHE = {}
    return _JP_COLLAPSED_DROP_CACHE


def install_collapsed_missions(server):
    """Migrate cleared status from collapsed duplicate missions to their kept representative."""
    drop_to_keep = _jp_collapsed_drop_to_keep()
    p = getattr(getattr(server, 'State', None), 'player', None)
    if p is None or not drop_to_keep:
        return
    progress = p.data.get('progress') or {}
    cleared = list(progress.get('cleared_missions') or [])
    cleared_set = {str(m) for m in cleared}
    migrated = []
    dirty = False
    for d_mid in cleared:
        d_mid = str(d_mid)
        k_mid = drop_to_keep.get(d_mid)
        if not k_mid:
            continue
        if k_mid not in cleared_set:
            p.clear_mission(k_mid)
            cleared_set.add(k_mid)
            migrated.append(f'{d_mid}->{k_mid}')
            dirty = True
        d_chals = (getattr(p, 'cleared_challenges', None) or {}).get(d_mid)
        if d_chals:
            for d_cid in sorted(d_chals):
                d_cid = str(d_cid)
                if d_cid.startswith(d_mid):
                    k_cid = k_mid + d_cid[len(d_mid):]
                    if p.mark_challenge_cleared(k_mid, k_cid):
                        p.dirty = True
                        dirty = True
    if dirty:
        p.save(server.st.STATE_FILE, force=True)
        print('JP compat: migrated cleared duplicate missions: %s' % (','.join(migrated) or 'challenges'), flush=True)
    else:
        print('JP compat: collapsed duplicate missions filter active (%d -> %d kept)'
              % (len(drop_to_keep), len(set(drop_to_keep.values()))), flush=True)


def _jp_gate_tab_rows(inner, selected):
    """serve_event_gate wrapper: per-area tab (qnUhs32P) + JP-safe tile art for the served areas.

    serve_event_gate copies every appended row from the area's first template row and never sets a per-area
    tab (ffbe_player.py:2952-2970), so the client would file every tile under EVENT_GATE_TAB. The rows are
    copied before the write (the engine can hand back a shared template dict) and rows for areas outside this
    request's season selection are left exactly as the engine sent them (the seal room's rows are appended
    after this wrapper). The art rewrite runs even when F_AREA_MST is unavailable: the tab can stay as served,
    but a JP-absent image name must never reach the client.
    """
    tag, tab_tag, area_tag = '0xkoNP8U', 'qnUhs32P', 'uv60hgDW'      # cfg.EVENT_GATE_TAG / qnUhs32P / uv60hgDW
    selected = {str(a) for a in selected}
    rm_areas = {str(a) for a in JP_RM_TEST_AREAS}

    def serve_event_gate(spec, reply_id):
        out = inner(spec, reply_id)
        if not isinstance(out, dict) or not isinstance(out.get(tag), list):
            return out
        served = _jp_gate_served_areas(selected)
        drop_to_keep = _jp_collapsed_drop_to_keep()
        try:
            master = _jp_area_master()
        except OSError as exc:
            master = {}
            print('JP compat: gate tab override has no F_AREA_MST (%r); tabs left as served' % (exc,), flush=True)
        try:
            import jp_event_archive as archive
            excluded_areas = archive.excluded_area_ids()
        except Exception:
            archive = None
            excluded_areas = frozenset()
        changed = False
        rows = []
        seen_rm_areas = set()
        for row in out[tag]:
            area = str(row.get(area_tag)) if isinstance(row, dict) else ''
            if not isinstance(row, dict):
                rows.append(row)
                continue
            if area in excluded_areas:
                changed = True
                continue
            if str(row.get('U9iHsau3') or '') == '90009':
                changed = True
                continue
            if str(row.get('qo3PECw6') or '') in drop_to_keep:
                changed = True
                continue
            # Story Events (JP_RM_TEST_AREAS, 58 areas) have ~100 map nodes each, but GateScene only needs the
            # primary (first) row to draw and tap the tile -> drop duplicate sub-mission gate rows.
            if area in rm_areas and area in served:
                if area in seen_rm_areas:
                    changed = True
                    continue
                seen_rm_areas.add(area)
            # Outside the active 960 selection only a GL-only name is rewritten, so the seal room's spd_* art
            # survives while a GL name can never reach the client anywhere.
            row, art_changed = _jp_gate_fix_art(row, full=area in served)
            if area in served:
                wire = archive.wire_for(area) if archive is not None else None
                if not wire:
                    area_row = master.get(area)
                    if area_row is not None:
                        wire = _jp_gate_wire_tab(_jp_gate_tab(area_row), _jp_gate_sub(area_row))
                if wire and row.get(tab_tag) != wire:
                    row = dict(row)
                    row[tab_tag] = wire
                    changed = True
            # PossibleCnt (oY0vAuE9, SpDungeonCondMst+0x174): a broken-piece mission is refused with
            # "挑戦回数が0になりました" when this is not above the challenged count (GateScene::touchEnded
            # 0x1be0768-0x1be0778, MissionUtil::isPassibleBrokenPieceMissionChallenge 0x14fb2c0). The engine
            # writes '0'. LimitType (z0ft1PK8) stays 0, so no other screen reads the count.
            if area in served and str(row.get('oY0vAuE9') or '0') == '0':
                row = dict(row)
                row['oY0vAuE9'] = '99'
                changed = True
            # Tile order inside a sub-tab: contiguous 1..N cluster order (jp_event_archive.order_for).
            if area in served and archive is not None:
                order = str(archive.order_for(area) or '')
                if order and str(row.get('3sv5cRfH') or '') != order:
                    row = dict(row)
                    row['3sv5cRfH'] = order
                    changed = True
            changed = changed or art_changed
            rows.append(row)
        if not changed:
            return out
        out = dict(out)
        out[tag] = rows
        return out

    return serve_event_gate


def install_event_archive():
    """Point the engine's already-imported event_archive at jp_event_archive (no pyc replacement).

    android_game.event_archive() does `from event_archive import menu` at call time, so rebinding the module
    attributes is enough. jp_event_archive reads jp_event_groups.json (build/make_jp_event_groups.py).
    """
    import event_archive as ea
    import jp_event_archive as ja
    for name in ('document', 'events', 'listings', 'area_ids', 'menu', 'activate_mode'):
        setattr(ea, name, getattr(ja, name))
    print('JP compat: event archive menu -> jp_event_archive (%d areas; %s)'
          % (len(ja.area_ids()),
             ','.join('%s:%d' % (g, len(ja.group_area_ids(g))) for g in ja.GROUP_ORDER)), flush=True)


def install_events(server):
    import os
    import ffbe_config as cfg
    import ffbe_player as fp
    import ffbe_battle as fb

    if getattr(fp, '_jp_events_installed', False):
        return
    install_event_archive()
    missing = [n for n in ('EVENT_GATE_AREAS', 'EVENT_GATE_TAB', 'EVENT_GATE_KIND', 'EVENT_GATE_ART',
                           'EVENT_GATE_WINDOW_END', 'event_gate_art', 'load_policy') if not hasattr(fp, n)]
    if missing:
        raise RuntimeError('jp event gate: engine layout changed, missing ' + ','.join(missing))

    areas = tuple(_jp_event_area_ids())

    # 1) The GL archive is ON by default in the JP runtime (local_game.py:45) and would append 757 GL areas.
    os.environ['EXVIUS_EVENT_ARCHIVE'] = '0'

    # 2) The constants the gate functions actually read (see the module docstring).
    for mod in (cfg, fp):
        mod.EVENT_GATE_AREAS = areas
        mod.EVENT_GATE_TAB = JP_EVENT_TAB
        mod.EVENT_GATE_KIND = JP_EVENT_KIND
        mod.EVENT_GATE_ART = JP_EVENT_ART
        # 32-bit end date (see JP_GATE_WINDOW_END): serve_event_gate reads the name in ffbe_player's dict.
        mod.EVENT_GATE_WINDOW_END = JP_GATE_WINDOW_END
        # Pre-populate 0xkoNP8U on Login (Daud71Hn), HomeScene (4kA1Ne05), and item quest search (0D9mpGUR)
        # so GateScene/SealAreaListScene/SearchGetItemMissionListScene have active rows immediately.
        mod.EVENT_GATE_CARRIERS = ('lEHBdOEf', '6H1R9WID', '4kA1Ne05', 'Daud71Hn', '0D9mpGUR')
    fp.load_policy = _jp_event_policy
    fp.event_gate_art = _jp_event_gate_art

    # 3) ffbe_battle has its own copy of EVENT_CURRENCY (from-import at :18, read at :183).
    cfg.EVENT_CURRENCY = JP_EVENT_CURRENCY
    fb.EVENT_CURRENCY = JP_EVENT_CURRENCY

    # 3b) Per-area tab (test build, 2026-11-12): wrap serve_event_gate and overwrite qnUhs32P from the area's
    #     own F_AREA_MST row (JP_EVENT_TAB_RULES). ffbe_pipeline holds its own `serve_event_gate` name
    #     (ffbe_pipeline.py:48), so the wrapper goes on BOTH modules (same pattern as install_mission_cap).
    import ffbe_pipeline as pl
    fp.serve_event_gate = _jp_gate_tab_rows(fp.serve_event_gate, areas)
    pl.serve_event_gate = fp.serve_event_gate

    # 3c) Raid ranking state (RaidRankingStateInfoResponse `rgGd0q21`): the raid tab's Rewards button opens
    #     the native GateMissionRaidRewardScene only when isRankingExist() is true; without the group the
    #     singleton keeps its constructor zeros and the touch falls back to the (offline-dead) banner URL.
    fp.serve_event_gate = _jp_gate_raid_ranking(fp.serve_event_gate)
    pl.serve_event_gate = fp.serve_event_gate

    # 3d) Rm test (2026-11-13): `Q4kJKh8b` for the 5040 tile, chained AFTER the two wrappers above so all
    #     three run (each only adds its own group; none reads the others' keys).
    fp.serve_event_gate = _jp_gate_rm_event(fp.serve_event_gate)
    pl.serve_event_gate = fp.serve_event_gate

    # 3e) Parade tiles (2026-11-14): `gXrD1h58` so the subtype-12 touch branch finds its ParadeEventInfo.
    fp.serve_event_gate = _jp_gate_parade_events(fp.serve_event_gate)
    pl.serve_event_gate = fp.serve_event_gate

    # 3e-fast) Fast availability + cached _event_area_facts + per-season gate bundle cache (2026-11-22)
    import exvius_events as _ee
    if not getattr(_ee, '_jp_fast_avail_installed', False):
        _DATE_START = _ee.DATE_START
        _DATE_END = _ee.DATE_END
        _validate_policy = _ee.validate_policy

        def _fast_native_gate_dates(spec):
            if not isinstance(spec, dict) or not isinstance(spec.get('0xkoNP8U'), list):
                return spec
            rows = spec['0xkoNP8U']
            if not any(isinstance(r, dict) and any(str(r.get(k, '')).isdigit() for k in _DATE_START + _DATE_END) for r in rows):
                return spec
            out = dict(spec)
            new_rows = []
            for row in rows:
                if not isinstance(row, dict):
                    new_rows.append(row)
                    continue
                nr = None
                for key in _DATE_START + _DATE_END:
                    value = str(row.get(key, ''))
                    if value.isdigit():
                        if nr is None:
                            nr = dict(row)
                        nr[key] = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(int(value)))
                new_rows.append(nr if nr is not None else row)
            out['0xkoNP8U'] = new_rows
            return out

        def _fast_apply_availability(spec, policy, now=None, resolved_areas=None):
            clean = _validate_policy(policy)
            if not clean['permanent'] or not isinstance(spec, dict):
                return spec
            rows = spec.get('0xkoNP8U')
            if not isinstance(rows, list):
                return spec
            allowed = set(clean['areas'])
            if resolved_areas is not None:
                allowed &= set(map(str, resolved_areas))
            now_i = int(time.time() if now is None else now)
            start_s = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(max(0, now_i - 86400)))
            end_s = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(now_i + 10 * 366 * 86400))
            out = dict(spec)
            new_rows = []
            for row in rows:
                if not isinstance(row, dict) or str(row.get('uv60hgDW')) not in allowed:
                    new_rows.append(row)
                    continue
                nr = dict(row)
                for key in _DATE_START:
                    nr[key] = start_s
                for key in _DATE_END:
                    nr[key] = end_s
                new_rows.append(nr)
            out['0xkoNP8U'] = new_rows
            return out

        _ee.native_gate_dates = _fast_native_gate_dates
        _ee.apply_availability = _fast_apply_availability
        fp.apply_availability = _fast_apply_availability
        _ee._jp_fast_avail_installed = True

    _EVENT_FACTS_INDEX = None

    def _fast_event_area_facts(areas=None):
        nonlocal _EVENT_FACTS_INDEX
        if _EVENT_FACTS_INDEX is None:
            drows = fp._load_mst_rows('F_DUNGEON_MST.ndjson')['__rows__']
            mrows = fp._load_mst_rows('F_MISSION_MST.ndjson')['__rows__']
            by_dungeon = {}
            for row in mrows:
                if row.get('qo3PECw6'):
                    by_dungeon.setdefault(str(row.get('U9iHsau3')), str(row['qo3PECw6']))
            by_area = {}
            for row in drows:
                dungeon = str(row.get('U9iHsau3') or '')
                if dungeon in by_dungeon:
                    by_area.setdefault(str(row.get('uv60hgDW')), dungeon)
            _EVENT_FACTS_INDEX = (by_area, by_dungeon)
        by_area, by_dungeon = _EVENT_FACTS_INDEX
        out, seen = [], set()
        for area in (fp.EVENT_GATE_AREAS if areas is None else areas):
            sa = str(area)
            if sa in seen:
                continue
            seen.add(sa)
            dungeon = by_area.get(sa, '')
            if not dungeon:
                continue
            mission = by_dungeon.get(dungeon, '')
            if not mission:
                continue
            out.append((sa, dungeon, mission))
        return out

    fp._event_area_facts = _fast_event_area_facts

    _GATE_BUNDLE_CACHE = {}
    _GATE_TAGS = ('0xkoNP8U', 'jBL5XNf6', 'rgGd0q21', 'Q4kJKh8b', 'gXrD1h58')
    _inner_gate = fp.serve_event_gate

    def _cached_serve_event_gate(spec, reply_id):
        if fp.State.player is None or reply_id not in fp.EVENT_GATE_CARRIERS:
            return _inner_gate(spec, reply_id)
        player = fp.State.player
        rm_area = str(((getattr(player, 'data', None) or {}).get('exvius_rm') or {}).get('area') or '')
        in_len = len(spec.get('0xkoNP8U') or ()) if isinstance(spec, dict) else 0
        # 5x5 native Vortex serves all 960 active areas regardless of legacy event_archive selection,
        # so cache key omits season_id for instant 0ms HomeScene / SpDungeonTopScene reuse.
        ckey = (str(reply_id), rm_area, in_len, JP_EVENT_MISSION_LIMIT, len(fp.EVENT_GATE_CARRIERS))
        cached = _GATE_BUNDLE_CACHE.get(ckey)
        if cached is not None:
            out = dict(spec) if isinstance(spec, dict) else {}
            for k, v in cached.items():
                out[k] = list(v) if isinstance(v, list) else v
            return out
        out = _inner_gate(spec, reply_id)
        if isinstance(out, dict):
            scheds = list(out.get('jBL5XNf6') or [])
            seen = {str(s.get('fSxqkF10') or '') for s in scheds}
            for bid in _SHOP_TOP_BANNER_BIDS:
                if bid not in seen:
                    seen.add(bid)
                    scheds.append({'fSxqkF10': bid, 'VjJQ51uG': '2020-01-01 00:00:00', 'm8ivD4NX': '2099-12-31 23:59:59'})
            out['jBL5XNf6'] = scheds
            _GATE_BUNDLE_CACHE[ckey] = {k: list(out[k]) if isinstance(out[k], list) else out[k] for k in _GATE_TAGS if k in out}
        return out

    fp.serve_event_gate = _cached_serve_event_gate
    pl.serve_event_gate = _cached_serve_event_gate

    # 3f) Parade party: 16 decks so the client does not append its own 16 (see _jp_pad_parade_decks).
    import player_state as _ps
    if not getattr(_ps.PlayerState.special_party, '_jp_padded', False):
        _ps.PlayerState.special_party = _jp_pad_parade_decks(_ps.PlayerState.special_party)
        _ps.PlayerState.special_party._jp_padded = True

    # 4) 734 is a raid event: personal_event makes the JP raid menu (RaidMenuInfoResponse `dg5ZV3kQ`,
    #    UserRaidInfoResponse `71ctQHWm`) serve the boss name/level/HP/points and the level-down rest time.
    #    JP lacks 3 of its GL reward ids and reward banner 900073401, so personal_event is WRAPPED: every
    #    caller gets a deep-copied event with the unresolvable rows and the absent banner removed
    #    (_jp_raid_event). JP_EVENT_RAID=False restores the old "no raid screen" behaviour.
    import exvius_raid_progress as rp
    if JP_EVENT_RAID:
        global _JP_RAID_BASE
        _JP_RAID_BASE = rp.personal_event
        rp.personal_event = _jp_personal_raid
        rp.personal_menu_groups = _jp_raid_menu_groups(rp.personal_menu_groups)
        try:
            import exvius_actions as ea
            if 'g0BjrU5D' in ea.HANDLERS:
                ea.HANDLERS['g0BjrU5D'] = _jp_raid_menu_trace(ea.HANDLERS['g0BjrU5D'])
        except Exception as exc:
            print('JP compat: raid menu trace not installed: %r' % (exc,), flush=True)
    else:
        rp.personal_event = _jp_no_personal_raid

    # 5) Optional per-area mission-row cap (default OFF; see install_mission_cap).
    if JP_EVENT_MISSION_LIMIT:
        install_mission_cap(JP_EVENT_MISSION_LIMIT)

    install_home_prewarm(server)
    fp._jp_events_installed = True
    shown = ','.join(areas[:8]) + (',...(%d total)' % len(areas) if len(areas) > 8 else '')
    print('JP compat: event gate areas %s (mode %s), tab %s, currency %r, raid %s, art %s, archive off'
          % (shown, JP_EVENT_AREAS_MODE, JP_EVENT_TAB, JP_EVENT_CURRENCY, JP_EVENT_RAID,
             'raid_king_mog' if JP_EVENT_RAID else JP_EVENT_ART), flush=True)


def install_home_prewarm(server):
    """Warm read-only home caches on a daemon thread right after GetReinforcementInfoRequest (AJhnI37s)."""
    if server is None or getattr(server, '_jp_home_prewarm_installed', False):
        return
    if not hasattr(server, 'reply_pipeline'):
        return
    import threading
    import time as _t

    _lock = threading.Lock()
    _started = False
    _LOGIN_PROF_IDS = frozenset({'75fYdNxq', 'X07iYtp5', '2eK5Vkr8', '4rjw5pnv', 'AJhnI37s', 'Daud71Hn', 'vw9RP3i4'})
    _profiled_ids = set()
    _inner = server.reply_pipeline

    try:
        import ffbe_pipeline as _pl
        _orig_stages = getattr(_pl, 'STAGES', None)
        if isinstance(_orig_stages, (list, tuple)) and not getattr(_pl, '_jp_init1_prof', False):
            _wrapped = []
            for _st in _orig_stages:
                _fn = getattr(_st, 'fn', None)
                _sname = getattr(_st, 'name', str(_st))
                if callable(_fn):
                    def _mk(orig_fn, sname):
                        def _run_stage(ctx, *a, **kw):
                            _rid = getattr(ctx, 'reply_id', None)
                            if _rid in _LOGIN_PROF_IDS and _rid not in _profiled_ids:
                                _t0 = _t.monotonic()
                                _r = orig_fn(ctx, *a, **kw)
                                _ms = (_t.monotonic() - _t0) * 1000.0
                                if _ms >= 30.0:
                                    print('LOGIN_STEP %s %s %.1fms' % (_rid, sname, _ms), flush=True)
                                return _r
                            return orig_fn(ctx, *a, **kw)
                        return _run_stage
                    try:
                        _wrapped.append(_st._replace(fn=_mk(_fn, _sname)))
                        continue
                    except Exception:  # noqa: BLE001
                        pass
                _wrapped.append(_st)
            _pl.STAGES = type(_orig_stages)(_wrapped)
            _pl._jp_init1_prof = True
    except Exception:  # noqa: BLE001
        pass

    def _run():
        t0 = _t.monotonic()
        state_lock = getattr(server, 'STATE_LOCK', None)

        def _step(fn):
            try:
                if state_lock is not None:
                    with state_lock:
                        fn()
                else:
                    fn()
            except Exception as exc:  # noqa: BLE001
                print('JP compat: home prewarm step %s failed: %r' % (getattr(fn, '__name__', fn), exc), flush=True)

        _step(_jp_parade_area_set)
        _step(_jp_extra_raid_index)
        _step(_jp_event_art_map)
        try:
            import ffbe_player as _fp
            for _attr in ('_quest_index', '_event_area_facts'):
                _fn = getattr(_fp, _attr, None)
                if callable(_fn):
                    _step(_fn)
        except Exception as exc:  # noqa: BLE001
            print('JP compat: home prewarm ffbe_player skipped: %r' % (exc,), flush=True)
        try:
            import jp_seal_room as _jsr
            _step(_jsr.build_rows)
            _step(_jsr.parade_rows)
        except Exception as exc:  # noqa: BLE001
            print('JP compat: home prewarm seal_room skipped: %r' % (exc,), flush=True)
        try:
            import jp_login_bonus as _jlb
            for _fn in (_jlb._sp_pool, _jlb._tiers, _jlb._weekly, _jlb._item_meta, _jlb._medal_exchange_currencies):
                _step(_fn)
            _step(lambda: _jlb._window_row(_jlb._dates()[1]))
            for _spec in _jlb.ID_TABLES.values():
                _step(lambda s=_spec: _jlb._id_set(*s))
        except Exception as exc:  # noqa: BLE001
            print('JP compat: home prewarm login_bonus skipped: %r' % (exc,), flush=True)
        print('JP compat: home prewarm done in %.0fms' % ((_t.monotonic() - t0) * 1000.0), flush=True)

    def _reply(spec, *args, **kwargs):
        nonlocal _started
        reply_id = args[0] if args else kwargs.get('reply_id')
        if reply_id in _LOGIN_PROF_IDS and reply_id not in _profiled_ids:
            _t0 = _t.monotonic()
            out = _inner(spec, *args, **kwargs)
            print('LOGIN_REQ %s %.1fms' % (reply_id, (_t.monotonic() - _t0) * 1000.0), flush=True)
            _profiled_ids.add(reply_id)
        else:
            out = _inner(spec, *args, **kwargs)
        if reply_id == 'AJhnI37s' and not _started:
            with _lock:
                if not _started:
                    _started = True
                    threading.Thread(target=_run, name='jp-home-prewarm', daemon=True).start()
        return out

    server.reply_pipeline = _reply
    server._jp_home_prewarm_installed = True


def install_mission_cap(limit):
    """Trim each JP area's gate rows to `limit`. NOT recommended (JP_EVENT_MISSION_LIMIT = 0).

    serve_event_gate appends one `0xkoNP8U` row per mission of the area (ffbe_player.py:2952-2970) because
    GateUtil::isOpenMission needs the mission's OWN row to open its difficulty (the comment at :2952-2954:
    "One row for the first difficulty cannot open ADV, PRO or ELT"). Trimming therefore HIDES difficulties.
    Measured on the JP masters: 734 = 5 rows (~1.5 KB), 888 = 100 rows, and 734+888 = 74,716 bytes;
    adding 5250+746 gives 208 rows / 146,477 bytes. Limit the number of open areas first; use a cap only
    if a single area must be opened partially.
    """
    import ffbe_player as fp
    import ffbe_pipeline as pl
    inner = fp.serve_event_gate
    areas = {str(a) for a in _jp_event_area_ids()}

    def serve_event_gate(spec, reply_id):
        out = inner(spec, reply_id)
        if not isinstance(out, dict):
            return out
        rows = out.get(fp.EVENT_GATE_TAG)
        if not isinstance(rows, list):
            return out
        kept, counts = [], {}
        for row in rows:
            area = str(row.get('uv60hgDW')) if isinstance(row, dict) else ''
            if area in areas:
                seen = counts.get(area, 0)
                if seen >= limit:
                    continue
                counts[area] = seen + 1
            kept.append(row)
        if len(kept) == len(rows):
            return out
        out = dict(out)
        out[fp.EVENT_GATE_TAG] = kept
        return out

    fp.serve_event_gate = serve_event_gate
    pl.serve_event_gate = serve_event_gate     # ffbe_pipeline holds its own name (ffbe_pipeline.py:48)
    print('JP compat: event gate mission cap %d per area (difficulties beyond it stay locked)' % limit,
          flush=True)


# --- Vortex key-item boss drops (Pearl + Brave dungeons) -----------------------------------------------------------
_DUNGEON_KEY_DROPS_CACHE = {}


_JP_CLSM_GRADE3_REWARDS = {
    '30101': ('50:1:500', '20:201000900:20:100'),
    '30102': ('20:106200100:5:100', '20:201001000:20:100'),
    '30103': ('20:106211340:20:100', '20:201000900:30:100'),
    '30104': ('21:404003500:1:100', '20:201001000:30:100'),
    '30105': ('27:900020101:1:100:1', '20:201000900:55:100'),
    '30201': ('50:1:500', '20:201001300:20:100'),
    '30202': ('20:106200100:5:100', '20:201001400:20:100'),
    '30203': ('20:106211340:20:100', '20:201001300:30:100'),
    '30204': ('21:406003800:1:100', '20:201001400:30:100'),
    '30205': ('27:900020101:1:100:1', '20:201001000:55:100'),
    '30301': ('50:1:500', '20:201000900:20:100'),
    '30302': ('20:106200100:5:100', '20:201001200:20:100'),
    '30303': ('20:106211340:20:100', '20:201001400:30:100'),
    '30304': ('21:307002200:1:100', '20:201001300:30:100'),
    '30305': ('27:900020101:1:100:1', '20:201001000:25:100'),
    '30401': ('50:1:500', '20:201001500:20:100'),
    '30402': ('20:106200100:5:100', '20:201001600:20:100'),
    '30403': ('20:106211340:20:100', '20:201000900:20:100'),
    '30404': ('21:302006400:1:100', '20:201001200:20:100'),
    '30405': ('27:900020101:1:100:1', '20:201001400:30:100'),
}
_JP_CLSM_REMOVED_ROUNDS = frozenset({'30501', '30502', '30503', '30504', '30505'})
_CLSM_BYPASS_ORBS = None


def _install_colosseum_fixes():
    """Align Colosseum masters, orb handling, reward parsing, and handler guards with JP 11.0.0.

    1. JP F_CLSM_ROUND_MST Grade 3 (30101..30405) uses valid JP rewards (including 5-field VC
       27:900020101:1:100:1 on 30x05) and omits GL S-rank 30501..30505 (30405 ewPqs8h6 == '0').
    2. JP Colosseum spends NRG=5 (B6kyCQ9M) and ignores Arena 'clsm' orbs; bypass spend_orbs('clsm')
       during ClsmStartRequest (4uCSA3ko) so Arena orb=0 never blocks Colosseum battle start.
    3. Call _ea._all_handlers() first so handler wrapping does not depend on load order, accept
       5-field VC rewards via exvius_rewards.parse (+ 4hPYneL3 projection), and guard 4uCSA3ko
       so it never silently returns an encounter-less battle start.
    """
    global _CLSM_BYPASS_ORBS
    import copy as _copy
    import threading as _threading
    if _CLSM_BYPASS_ORBS is None:
        _CLSM_BYPASS_ORBS = _threading.local()

    try:
        import player_state as ps
        rnd_keyed = ps._load_ndjson('F_CLSM_ROUND_MST.ndjson', 'LiQ36UFf')
        rnd_unkeyed = ps._load_ndjson('F_CLSM_ROUND_MST.ndjson', None)
        for rid, (first_rew, rep_rew) in _JP_CLSM_GRADE3_REWARDS.items():
            row = rnd_keyed.get(rid)
            if isinstance(row, dict):
                row['1x4bG2J8'] = first_rew
                row['dX6cor8j'] = rep_rew
                row['B6kyCQ9M'] = '5'
        for rid in _JP_CLSM_REMOVED_ROUNDS:
            rnd_keyed.pop(rid, None)
        for row in rnd_keyed.values():
            if isinstance(row, dict):
                row.setdefault('B6kyCQ9M', '5')
        if isinstance(rnd_unkeyed.get('__rows__'), list):
            kept_rnd = []
            for row in rnd_unkeyed['__rows__']:
                if not isinstance(row, dict):
                    continue
                rid = str(row.get('LiQ36UFf') or '')
                if rid in _JP_CLSM_REMOVED_ROUNDS:
                    continue
                if rid in _JP_CLSM_GRADE3_REWARDS:
                    first_rew, rep_rew = _JP_CLSM_GRADE3_REWARDS[rid]
                    row['1x4bG2J8'] = first_rew
                    row['dX6cor8j'] = rep_rew
                    row['B6kyCQ9M'] = '5'
                else:
                    row.setdefault('B6kyCQ9M', '5')
                kept_rnd.append(row)
            rnd_unkeyed['__rows__'] = kept_rnd

        prog_keyed = ps._load_ndjson('F_CLSM_PROGRESS_MST.ndjson', 'i5pd8xr3')
        prog_unkeyed = ps._load_ndjson('F_CLSM_PROGRESS_MST.ndjson', None)
        if isinstance(prog_keyed.get('30405'), dict):
            prog_keyed['30405']['ewPqs8h6'] = '0'
        for pid in _JP_CLSM_REMOVED_ROUNDS:
            prog_keyed.pop(pid, None)
        if isinstance(prog_unkeyed.get('__rows__'), list):
            kept_prog = []
            for row in prog_unkeyed['__rows__']:
                if not isinstance(row, dict):
                    continue
                pid = str(row.get('i5pd8xr3') or '')
                if pid in _JP_CLSM_REMOVED_ROUNDS:
                    continue
                if pid == '30405':
                    row['ewPqs8h6'] = '0'
                kept_prog.append(row)
            prog_unkeyed['__rows__'] = kept_prog

        if not getattr(ps.PlayerState.spend_orbs, '_jp_clsm_orb_bypass', False):
            orig_spend_orbs = ps.PlayerState.spend_orbs

            def _spend_orbs(self, family, count, now=None):
                if family == 'clsm' and getattr(_CLSM_BYPASS_ORBS, 'active', False):
                    return True
                return orig_spend_orbs(self, family, count, now)

            _spend_orbs._jp_clsm_orb_bypass = True
            ps.PlayerState.spend_orbs = _spend_orbs
    except Exception as exc:  # noqa: BLE001
        print('JP compat: Colosseum master/orb patch skipped (%r)' % (exc,), flush=True)

    try:
        import exvius_actions as _ea
        import exvius_colosseum as _ec
        import exvius_rewards as _erw
        from ffbe_state import State as _State, _note as _note

        _ea._all_handlers()

        if not getattr(_ec._state, '_jp_clsm_state_sanitized', False):
            orig_state = _ec._state

            def _state_sanitized():
                model = orig_state()
                valid_prog = _ec._mst('F_CLSM_PROGRESS_MST.ndjson', 'i5pd8xr3')
                if not valid_prog:
                    return model
                unlocked = [p for p in (model.get('unlocked') or ()) if p in valid_prog]
                if not unlocked:
                    first = min(valid_prog, key=int)
                    unlocked = [first]
                model['unlocked'] = unlocked
                if model.get('highest') not in valid_prog:
                    model['highest'] = max(unlocked, key=int)
                rounds = model.get('rounds')
                if isinstance(rounds, dict):
                    for k in [k for k in rounds if k not in valid_prog]:
                        rounds.pop(k, None)
                    _ec._progress(model, model['highest'])
                if isinstance(model.get('active'), dict) and model['active'].get('progress') not in valid_prog:
                    model['active'] = None
                if isinstance(model.get('last_battle'), dict) and model['last_battle'].get('progress') not in valid_prog:
                    model['last_battle'] = None
                return model

            _state_sanitized._jp_clsm_state_sanitized = True
            _ec._state = _state_sanitized

        if not getattr(_ec._run, '_jp_clsm_run_wrapped', False):
            orig_run = _ec._run

            def _run_jp(spec, req, action):
                if action == 'start':
                    player = _State.player
                    seq_before = int(((player.data.get('exvius_colosseum') or {}).get('sequence')) or 0) if player is not None else 0
                    _CLSM_BYPASS_ORBS.active = True
                    try:
                        out = orig_run(spec, req, action)
                    finally:
                        _CLSM_BYPASS_ORBS.active = False
                    if (player is not None
                            and player.mode != 'frozen'
                            and isinstance(out, dict)
                            and 'y35YvQjZ' in out):
                        seq_after = int(((player.data.get('exvius_colosseum') or {}).get('sequence')) or 0)
                        if seq_after > seq_before:
                            node = _ec._node(req, 'wPBq3it9') or {}
                            progress = str(node.get('i5pd8xr3', ''))
                            cost = 5
                            try:
                                _, rrow = _ec._masters(progress)
                                cost = int(rrow.get('B6kyCQ9M') or 5)
                            except Exception:
                                cost = 5
                            rank = player.data.get('rank')
                            if isinstance(rank, dict) and cost > 0:
                                cur_nrg = int(rank.get('nrg', 0))
                                if cur_nrg >= cost:
                                    rank['nrg'] = cur_nrg - cost
                                    player.dirty = True
                                    out = dict(out)
                                    out['3oU9Ktb7'] = [player._team_row()]
                    return out
                if action != 'end':
                    return orig_run(spec, req, action)
                player = _State.player
                if player is None or player.mode == 'frozen':
                    return spec
                before, dirty = _copy.deepcopy(player.data), player.dirty
                try:
                    node = _ec._node(req, 'wPBq3it9') or {}
                    progress = str(node.get('i5pd8xr3', ''))
                    model = _ec._state()
                    if progress not in model['unlocked']:
                        raise ValueError('Colosseum round is not unlocked')
                    source, round_row = _ec._masters(progress)
                    saved = _ec._progress(model, progress)
                    active = model.get('active')
                    result = str(node.get('VR3DuS2M', ''))
                    if result not in ('1', '2'):
                        raise ValueError('Invalid Colosseum battle result')
                    if active is None:
                        previous = model.get('last_battle')
                        return _ec._reply(spec, model, battle=previous if previous and previous['progress'] == progress else None)
                    if active['progress'] != progress:
                        raise ValueError('Colosseum result does not match the pending battle')
                    win = result == '2'
                    player.record_archive({
                        'CLSM_BATTLE_CNT': 1,
                        'CLSM_WIN_CNT': int(win),
                        'CLSM_TOTAL_GET_POINT': max(0, active['win_points'] - saved['points']) if win else 0,
                    })
                    saved['battles'] += 1
                    saved['wins'] += int(win)
                    saved['points'] = active['win_points'] if win else active['lose_points']
                    granted_vc = False
                    if win and active['boss']:
                        reward_text = round_row['1x4bG2J8' if saved['boss_wins'] == 0 else 'dX6cor8j']
                        rewards = _erw.parse(reward_text)
                        if not rewards or any(not player._can_credit(r) for r in rewards):
                            raise ValueError('Original Colosseum reward has no inventory projection')
                        if player._grant_items(rewards) != rewards:
                            raise ValueError('Colosseum reward was not granted completely')
                        granted_vc = any(int(r.get('kind', 0)) == 27 for r in rewards)
                        saved['boss_wins'] += 1
                        following = source.get('ewPqs8h6')
                        if (following in _ec._mst('F_CLSM_PROGRESS_MST.ndjson', 'i5pd8xr3')
                                and _ec._available(following) and following not in model['unlocked']):
                            model['unlocked'].append(following)
                            model['highest'] = following
                            _ec._progress(model, following)
                    saved['selection'] = None
                    model['active'] = None
                    model['last_battle'] = active
                    _ec._save(model)
                    out = _ec._reply(spec, model, battle=active)
                    if granted_vc:
                        out['4hPYneL3'] = player.vision_card_rows()
                    return out
                except (ValueError, KeyError, StopIteration, OSError) as error:
                    player.data, player.dirty = before, dirty
                    _note('Colosseum refused: ' + str(error))
                    return spec

            _run_jp._jp_clsm_run_wrapped = True
            _ec._run = _run_jp

        for rid in ('4uCSA3ko', '3zgbapQ7', 'Un16HuNI'):
            orig = _ea.HANDLERS.get(rid)
            if not callable(orig) or getattr(orig, '_jp_clsm_safe', False):
                continue

            def _clsm_safe(spec, req, _inner=orig, _rid=rid):
                res = _inner(spec, req)
                if _rid == '4uCSA3ko':
                    if isinstance(res, dict) and 'y35YvQjZ' in res:
                        return res
                    player = _State.player
                    if player is not None and player.mode != 'frozen':
                        node = _ea._node(req, 'wPBq3it9') or {}
                        progress = str(node.get('i5pd8xr3', ''))
                        restart = str(node.get('Jnt7cCV5', '0')) == '1'
                        model = _ec._state()
                        if not restart and progress in model.get('unlocked', ()) and _ec._available(progress):
                            if model.get('active') and model['active'].get('progress') != progress:
                                model['active'] = None
                                _ec._save(model)
                            if model.get('active') is None and _ec._progress(model, progress).get('selection') is None:
                                _ec.lottery(spec, req)
                            res = _inner(spec, req)
                            if isinstance(res, dict) and 'y35YvQjZ' in res:
                                return res
                    return res
                if isinstance(res, dict) and res:
                    return res
                model = _ec._state()
                if _rid == '3zgbapQ7' and model.get('active') is not None:
                    model['active'] = None
                    _ec._save(model)
                return _ec._reply(spec if isinstance(spec, dict) else {}, model)

            _clsm_safe._jp_clsm_safe = True
            _ea.HANDLERS[rid] = _clsm_safe
        print('JP compat: Colosseum JP Grade 3 masters + orb bypass + VC reward + encounter guard installed', flush=True)
    except Exception as exc:  # noqa: BLE001
        print('JP compat: Colosseum handler guard skipped (%r)' % (exc,), flush=True)


GIL_POSSESSION_LIMIT = 500_000_000


def _clamp_gil(val) -> int:
    """Clamp gil balance to [0, GIL_POSSESSION_LIMIT] (JP F_DEFINE_MST 500,000,000)."""
    return max(0, min(int(val or 0), GIL_POSSESSION_LIMIT))


def _install_gil_cap_patch():
    """Enforce JP GIL_POSSESSION_LIMIT (500,000,000) to prevent client int32/obfuscation overflow."""
    try:
        import player_state as ps
        cls = ps.PlayerState
        if getattr(cls, '_jp_gil_capped', False):
            return

        orig_add = cls.add_currency
        orig_sell = cls.sell_units
        orig_team_row = cls._team_row

        def _add_currency(self, kind: str, amount: int) -> int:
            res = orig_add(self, kind, amount)
            if kind == 'gil':
                capped = _clamp_gil(self.currencies.get('gil', 0))
                self.currencies['gil'] = capped
                return capped
            return res

        def _sell_units(self, ids, gil):
            res = orig_sell(self, ids, gil)
            cur = int(self.currencies.get('gil', 0) or 0)
            capped = _clamp_gil(cur)
            if cur != capped:
                self.currencies['gil'] = capped
                self.dirty = True
            return res

        def _team_row(self) -> dict:
            cur = int(self.currencies.get('gil', 0) or 0)
            if cur < 0 or cur > GIL_POSSESSION_LIMIT:
                self.currencies['gil'] = _clamp_gil(cur)
                self.dirty = True
            return orig_team_row(self)

        cls.add_currency = _add_currency
        cls.sell_units = _sell_units
        cls._team_row = _team_row
        cls._jp_gil_capped = True
    except Exception as exc:  # noqa: BLE001
        print('JP compat: gil cap patch skipped (%r)' % (exc,), flush=True)


def _install_beast_piece_guard():
    """Ensure UserBeastPieceInfoResponse (1S8P2u9f) emits a valid row for every owned esper id.

    PartyDeckUtil::setPartyDeckLinkedInfo(int) dereferences getObjectWithBeastID()+0x28 without a null check.
    """
    try:
        import player_state as ps
        if getattr(ps.PlayerState._beast_piece_rows, '_jp_beast_guard', False):
            return
        orig = ps.PlayerState._beast_piece_rows

        def _beast_piece_rows(self):
            rows = orig(self)
            out = []
            for row in rows or ():
                if not isinstance(row, dict):
                    continue
                eid = str(row.get('Iwfx42Wo') or '')
                if not eid.isdigit() or int(eid) <= 0:
                    continue
                out.append(row)
            return out

        _beast_piece_rows._jp_beast_guard = True
        ps.PlayerState._beast_piece_rows = _beast_piece_rows
    except Exception as exc:  # noqa: BLE001
        print('JP compat: beast piece guard skipped (%r)' % (exc,), flush=True)


def _dungeon_key_drop_table():
    """Return {mission_id: '20:<item_id>:<count>:100'} for pearl and brave key-item dungeons."""
    cached = _DUNGEON_KEY_DROPS_CACHE.get('table')
    if cached is not None:
        return cached
    import json
    import os
    from player_state import MST_DIR, _load_ndjson

    dungeons = _load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
    missions = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
    open_missions_by_did = {}
    for mid, mrow in missions.items():
        if not isinstance(mrow, dict) or not str(mid).isdigit():
            continue
        if str(mrow.get('1C7GDEv4') or '') != '':
            continue
        did = str(mrow.get('U9iHsau3') or '')
        if did:
            open_missions_by_did.setdefault(did, []).append(str(mid))

    table = {}
    for did, drow in dungeons.items():
        if not isinstance(drow, dict):
            continue
        ki = str(drow.get('4TMf2Kjy') or '').strip()
        if not ki:
            continue
        iid = None
        for entry in ki.split(','):
            parts = entry.strip().split(':')
            if len(parts) >= 2 and parts[0] == '20' and parts[1].isdigit():
                cand = int(parts[1])
                if 260_000_000 <= cand < 261_000_000 or 360_000_000 <= cand < 361_000_000:
                    iid = cand
                    break
        if iid is None:
            continue
        mids = open_missions_by_did.get(str(did), ())
        if not mids:
            continue
        if 360_000_000 <= iid < 361_000_000:
            for mid in mids:
                count = 1 if int(mid) % 100 <= 1 else 20
                table[mid] = '20:%d:%d:100' % (iid, count)
        elif 260_000_000 <= iid < 261_000_000:
            open_count = len(mids)
            for mid in mids:
                count = 20 if (int(mid) % 100 >= 2 or open_count == 1) else 10
                table[mid] = '20:%d:%d:100' % (iid, count)

    # Second pass: 19 心技の試練 areas (3173..3253) and クラフト素材 areas carry no 4TMf2Kjy and no
    # mission 1x4bG2J8 completion drop; their Brave/Pearl ids live in F_CHALLENGE_MST.dX6cor8j. Stream lines
    # instead of _load_ndjson(..., 'qo3PECw6'), which keeps only the last of the 4 challenges per mission.
    chal_path = os.path.join(MST_DIR, 'F_CHALLENGE_MST.ndjson')
    if os.path.isfile(chal_path):
        with open(chal_path, encoding='utf-8') as fh:
            for line in fh:
                if '260' not in line and '360' not in line:
                    continue
                crow = json.loads(line)
                mid = str(crow.get('qo3PECw6') or '')
                if not mid.isdigit() or mid in table:
                    continue
                mrow = missions.get(mid)
                if not isinstance(mrow, dict):
                    continue
                if str(mrow.get('1C7GDEv4') or '') != '' or str(mrow.get('1x4bG2J8') or '') != '':
                    continue
                for entry in str(crow.get('dX6cor8j') or '').split(','):
                    parts = entry.strip().split(':')
                    if len(parts) < 2 or parts[0] != '20' or not parts[1].isdigit():
                        continue
                    iid = int(parts[1])
                    if not (260_000_000 <= iid < 261_000_000 or 360_000_000 <= iid < 361_000_000):
                        continue
                    if len(parts) >= 3 and parts[2].isdigit() and int(parts[2]) > 0:
                        count = int(parts[2])
                    else:
                        count = 1 if iid >= 360_000_000 else 10
                    table[mid] = '20:%d:%d:100' % (iid, count)
                    break

    _DUNGEON_KEY_DROPS_CACHE['table'] = table
    return table


_SPECIAL_ENHANCE_DROPS = {
    '8180101': '10:904000101:1:100',
    '8180105': '20:106200100:5:100',
    '8180106': '10:900010401:1:100',
    '8180116': '10:900020301:1:100',
    '8180117': ('10:900000101:1:100,10:900001101:1:100,10:900002101:1:100,'
                '10:900003101:1:100,10:900004101:1:100,10:900005101:1:100'),
    '8180118': '10:904000101:5:100',
    '8180124': '10:900020401:1:100',
    '65040101': '10:900020301:1:100',
    '65040102': '10:900020301:2:100',
    '65040103': '10:900020401:1:100',
    '65040104': '10:900020401:2:100',
    '31520101': '20:260000010:10:100',
    '31520102': '20:260000010:20:100',
    # Rain & Lasswell Blue Orb (360005400) repeatable farming (DCInside #118157);
    # 32990101 preserves FFBE 5th Brave (260000450) alongside 360005400.
    '32990101': '20:260000450:20:100,20:360005400:20:100',
    '15999902': '20:360005400:20:100',
    '21010101': '20:360005400:20:100',
    '21010102': '20:360005400:20:100',
    '21010103': '20:360005400:20:100',
    '21010104': '20:360005400:20:100',
    '21010202': '20:360005400:20:100',
    **{f'71601{i:02d}': '10:900010401:2:100,10:900010501:1:100' for i in range(1, 14)},
}

_APPEND_ENHANCE_DROPS = {
    # 晶石の間 HARD (2290102~2290802): add 超晶石 x4 + 神晶石 x2 to last wave
    '2290102': '20:270000900:4:100,20:270001000:2:100',  # 黒
    '2290202': '20:270001400:4:100,20:270001500:2:100',  # 緑
    '2290302': '20:270000400:4:100,20:270000500:2:100',  # 白
    '2290402': '20:270002900:4:100,20:270003000:2:100',  # 攻め
    '2290502': '20:270004900:4:100,20:270005000:2:100',  # 技巧
    '2290602': '20:270003400:4:100,20:270003500:2:100',  # 守り
    '2290702': '20:270003900:4:100,20:270004000:2:100',  # 癒し
    '2290802': '20:270004400:4:100,20:270004500:2:100',  # 支援
    # 輝石の間 HARD (22801..22806, stages 02/04/06/08): add 大輝石 x3
    **{
        f'2280{elem}0{st}': f'20:{item}:3:100'
        for elem, item in (
            (1, '271000300'),  # 真紅の大輝石
            (2, '271000600'),  # 黄橙の大輝石
            (3, '271000900'),  # 青藍の大輝石
            (4, '271001200'),  # 碧緑の大輝石
            (5, '271001500'),  # 雪白の大輝石
            (6, '271001800'),  # 紫紺の大輝石
        )
        for st in (2, 4, 6, 8)
    },
}

# 魔石の間 (2111101~2111107): exact per-run target totals across all waves (v0.2.1-hotfix3 offline buff).
# Applied by topping up / merging into the last wave so wave 1~3 drops + wave 4 sum cleanly to round totals
# with zero duplicate item IDs inside any wave.
_ALL_8_MAGICITE_IDS = (
    '107001100', '107001200', '107001300', '107001400',
    '107001500', '107002100', '107002200', '107002300',
)
_ALL_8_MEGACITE_IDS = (
    '107001600', '107001700', '107001800', '107001900',
    '107002000', '107002400', '107002500', '107002600',
)
_ENHANCE_DROP_TARGETS = {
    # 초급 (5 EN): 마석 조각 15 + 마석 10 + 무색 환광석 5
    '2111101': (
        ('20', '107000100', 15),
        ('20', '107000200', 10),
        ('20', '106210200', 5),
    ),
    # 중급 (10 EN): 마석 15 + 8색 마석 각 5 + 무색 환광석 10
    '2111102': (
        ('20', '107000200', 15),
        *(('20', iid, 5) for iid in _ALL_8_MAGICITE_IDS),
        ('20', '106210200', 10),
    ),
    # 상급 (15 EN): 8색 대마석 각 5 + 무색 환광석 20 (waves 1~3 native 8색 마석 각 3 유지)
    '2111103': (
        *(('20', iid, 5) for iid in _ALL_8_MEGACITE_IDS),
        ('20', '106210200', 20),
    ),
    # 백·흑 (20 EN): 백/흑 초마석 각 20 + 백/흑 대마석 각 15 + 백/흑 환광석 각 60 + 무색 환광석 40
    '2111104': (
        ('20', '107003000', 20),  # 白の超魔石
        ('20', '107003100', 20),  # 黒の超魔石
        ('20', '107001900', 15),  # 白の大魔石
        ('20', '107002000', 15),  # 黒の大魔石
        ('20', '106210600', 60),  # 白幻鉱
        ('20', '106210700', 60),  # 黒幻鉱
        ('20', '106210200', 40),  # 幻鉱
    ),
    # 녹·등 (20 EN): 녹/등 초마석 각 20 + 녹/등 대마석 각 15 + 녹/등 환광석 각 60 + 무색 환광석 40
    '2111105': (
        ('20', '107002900', 20),  # 緑の超魔石
        ('20', '107003300', 20),  # 橙の超魔石
        ('20', '107001800', 15),  # 緑の大魔石
        ('20', '107002500', 15),  # 橙の大魔石
        ('20', '106210500', 60),  # 緑幻鉱
        ('20', '106210900', 60),  # 橙幻鉱
        ('20', '106210200', 40),  # 幻鉱
    ),
    # 황·청 (20 EN): 황/청 초마석 각 20 + 황/청 대마석 각 15 + 황/청 환광석 각 60 + 무색 환광석 40
    '2111106': (
        ('20', '107003200', 20),  # 黄の超魔石
        ('20', '107002800', 20),  # 青の超魔石
        ('20', '107002400', 15),  # 黄の大魔石
        ('20', '107001700', 15),  # 青の大魔石
        ('20', '106210800', 60),  # 黄幻鉱
        ('20', '106210400', 60),  # 青幻鉱
        ('20', '106210200', 40),  # 幻鉱
    ),
    # 적·자 (20 EN): 적/자 초마석 각 20 + 적/자 대마석 각 15 + 적/자 환광석 각 60 + 무색 환광석 40
    '2111107': (
        ('20', '107002700', 20),  # 赤の超魔石
        ('20', '107003400', 20),  # 紫の超魔石
        ('20', '107001600', 15),  # 赤の大魔石
        ('20', '107002600', 15),  # 紫の大魔石
        ('20', '106210300', 60),  # 赤幻鉱
        ('20', '106211000', 60),  # 紫幻鉱
        ('20', '106210200', 40),  # 幻鉱
    ),
}

_PER_WAVE_ENHANCE_DROPS = frozenset({'8180101'})

_NO_DROP_ENHANCE_MISSIONS = frozenset({
    '2110401', '2110402', '2110403', '2110404', '2110405',
    '3040101', '3040102',
    '2111001', '2111002', '2111003', '2111004', '2111005',
    '8180103',
})

_FRAGMENT_TRIAL_COUNTS = {
    '9500101': 5,
    '32680101': 10,
    '32880101': 5,
    '32980101': 5,
    '33000101': 5,
}
_FRAGMENT_TRIAL_MAP_CACHE = {}


def _iter_frag_ids(kc_val, prefixes=('250',), allowed_310=None):
    for part in str(kc_val or '').split(','):
        ps = part.strip().split(':')
        if len(ps) < 2 or ps[0] != '20':
            continue
        iid = ps[1]
        if not iid.startswith(prefixes):
            continue
        if allowed_310 is not None and iid.startswith('310') and iid not in allowed_310:
            continue
        yield iid


def _first_frag_id(kc_val, prefixes=('250',), allowed_310=None):
    return next(_iter_frag_ids(kc_val, prefixes=prefixes, allowed_310=allowed_310), '')


def _unit_fragment_item_map():
    """Return (by_uid_frag, by_root_frag) mapping unit master/root ids to NV/NVA fragment item id (250*/310*)."""
    import player_state as ps_mod
    mst_dir = str(getattr(ps_mod, 'MST_DIR', '') or '')
    cached = _FRAGMENT_TRIAL_MAP_CACHE.get(mst_dir)
    if cached is not None:
        return cached
    from player_state import _load_ndjson

    unit_rows = _load_ndjson('F_UNIT_MST.ndjson', '3HriTp6B')
    cu_rows = _load_ndjson('F_UNIT_CLASS_UP_MST.ndjson', '3HriTp6B')
    ex_rows = _load_ndjson('F_NV_EX_CLASS_UP_MST.ndjson', 'JPW8Vs40')
    ex_by_grp = {}
    ex_frag_ids = set()
    for grp, row in ex_rows.items():
        if not grp or grp == '0' or not isinstance(row, dict):
            continue
        fid = _first_frag_id(row.get('KCk8u0am'), prefixes=('250', '310'))
        if fid:
            ex_by_grp[str(grp)] = fid
            ex_frag_ids.add(fid)

    by_uid, by_root = {}, {}
    for uid, row in unit_rows.items():
        if not isinstance(row, dict):
            continue
        grp = str(row.get('JPW8Vs40') or '')
        fid = ex_by_grp.get(grp, '') if (grp and grp != '0') else ''
        if not fid:
            cu = cu_rows.get(str(uid))
            if isinstance(cu, dict):
                fid = _first_frag_id(cu.get('KCk8u0am'), prefixes=('250', '310'), allowed_310=ex_frag_ids)
        if fid:
            by_uid[str(uid)] = fid
            root = str(row.get('woghJa61') or uid)
            by_root.setdefault(root, fid)
    res = (by_uid, by_root)
    _FRAGMENT_TRIAL_MAP_CACHE[mst_dir] = res
    return res


def _fragment_trial_drop(mid_str, player=None):
    """Build dynamic NV fragment drop string for Fragment Trial missions from the active party."""
    per_unit = _FRAGMENT_TRIAL_COUNTS.get(str(mid_str))
    if not per_unit:
        return ''
    if player is None:
        try:
            import ffbe_battle as fb
            player = getattr(getattr(fb, 'State', None), 'player', None)
        except Exception:  # noqa: BLE001
            player = None
    if player is None:
        return '20:106213510:1:100'
    from player_state import unit_mst

    by_uid, by_root = _unit_fragment_item_map()
    roster_by_id = {
        str(u.get('instance_id')): u
        for u in (player.data.get('roster') or [])
        if isinstance(u, dict) and u.get('instance_id') is not None
    }
    seen_iids = set()
    counts = {}
    for iid in (player.party_instance_ids(str(mid_str)) or ()):
        siid = str(iid)
        if not siid or siid in seen_iids:
            continue
        seen_iids.add(siid)
        u = roster_by_id.get(siid)
        if not u:
            continue
        mid = str(u.get('master_id') or '')
        fid = by_uid.get(mid)
        if not fid:
            m = unit_mst(mid) or {}
            root = str(m.get('woghJa61') or mid)
            fid = by_root.get(root, '')
        if fid:
            counts[fid] = counts.get(fid, 0) + per_unit
    if not counts:
        return '20:106213510:1:100'
    return ','.join('20:%s:%d:100' % (fid, cnt) for fid, cnt in counts.items())


def install_dungeon_key_drops(server):
    """Wrap roll_drops in both ffbe_battle and ffbe_pipeline to inject missing pearl/brave and enhance drops."""
    import ffbe_battle as fb
    import ffbe_pipeline as pl

    if getattr(fb.roll_drops, '_jp_key_drops_wrapped', False):
        return
    orig_roll_drops = fb.roll_drops

    def _last_wave_idx(rows):
        wave_nums = [
            int(r['6v7y3QcJ'])
            for r in rows
            if isinstance(r, dict) and str(r.get('6v7y3QcJ') or '').isdigit()
        ]
        if wave_nums:
            max_wave = max(wave_nums)
            return next(
                i for i, r in enumerate(rows)
                if isinstance(r, dict) and str(r.get('6v7y3QcJ') or '').isdigit()
                and int(r['6v7y3QcJ']) == max_wave
            )
        return len(rows) - 1

    def roll_drops(spec, mid=None, is_battle_bundle=False):
        if isinstance(spec, dict):
            rows = spec.get('y35YvQjZ')
            if isinstance(rows, list) and rows:
                mid_str = str(mid or (rows[0].get('qo3PECw6') if isinstance(rows[0], dict) else '') or '')
                if all(isinstance(r, dict) and not str(r.get('9BetM2Ds') or '').strip() for r in rows):
                    if mid_str in _NO_DROP_ENHANCE_MISSIONS:
                        spec = dict(spec)
                        new_rows = []
                        for row in rows:
                            r = dict(row)
                            r.pop('9BetM2Ds', None)
                            new_rows.append(r)
                        spec['y35YvQjZ'] = new_rows
                        return orig_roll_drops(spec, mid=mid, is_battle_bundle=is_battle_bundle)
                    drop = _fragment_trial_drop(mid_str) or _SPECIAL_ENHANCE_DROPS.get(mid_str) or _dungeon_key_drop_table().get(mid_str)
                    if drop:
                        spec = dict(spec)
                        new_rows = [dict(r) for r in rows]
                        target_idx = _last_wave_idx(new_rows)
                        per_wave = mid_str in _PER_WAVE_ENHANCE_DROPS
                        for i, row in enumerate(new_rows):
                            if per_wave or i == target_idx:
                                row['9BetM2Ds'] = drop
                            elif not str(row.get('9BetM2Ds') or '').strip():
                                row.pop('9BetM2Ds', None)
                        spec['y35YvQjZ'] = new_rows
                else:
                    target_drops = _ENHANCE_DROP_TARGETS.get(mid_str)
                    if target_drops:
                        spec = dict(spec)
                        new_rows = [dict(r) if isinstance(r, dict) else r for r in rows]
                        target_idx = _last_wave_idx(new_rows)
                        if isinstance(new_rows[target_idx], dict):
                            prior_counts = {}
                            for i, r in enumerate(new_rows):
                                if i == target_idx or not isinstance(r, dict):
                                    continue
                                for tok in str(r.get('9BetM2Ds') or '').split(','):
                                    ps = tok.strip().split(':')
                                    if len(ps) >= 3 and ps[2].isdigit():
                                        k = (ps[0], ps[1])
                                        prior_counts[k] = prior_counts.get(k, 0) + int(ps[2])
                            last_tokens = []
                            last_idx = {}
                            for tok in str(new_rows[target_idx].get('9BetM2Ds') or '').split(','):
                                tok = tok.strip()
                                if not tok:
                                    continue
                                ps = tok.split(':')
                                if len(ps) >= 3:
                                    k = (ps[0], ps[1])
                                    if k not in last_idx:
                                        last_idx[k] = len(last_tokens)
                                        last_tokens.append(ps)
                                    elif ps[2].isdigit() and last_tokens[last_idx[k]][2].isdigit():
                                        last_tokens[last_idx[k]][2] = str(int(last_tokens[last_idx[k]][2]) + int(ps[2]))
                            for cat, iid, target_total in target_drops:
                                need = int(target_total) - prior_counts.get((cat, iid), 0)
                                if need <= 0:
                                    continue
                                k = (cat, iid)
                                if k in last_idx:
                                    ps = last_tokens[last_idx[k]]
                                    cur_cnt = int(ps[2]) if ps[2].isdigit() else 0
                                    ps[2] = str(max(cur_cnt, need))
                                    if len(ps) >= 4:
                                        ps[3] = '100'
                                    else:
                                        ps.append('100')
                                else:
                                    last_idx[k] = len(last_tokens)
                                    last_tokens.append([cat, iid, str(need), '100'])
                            new_rows[target_idx]['9BetM2Ds'] = ','.join(':'.join(ps) for ps in last_tokens)
                        spec['y35YvQjZ'] = new_rows
                    else:
                        append_drop = _APPEND_ENHANCE_DROPS.get(mid_str)
                        if append_drop:
                            existing_ids = {
                                ':'.join(tok.strip().split(':')[:2])
                                for r in rows if isinstance(r, dict)
                                for tok in str(r.get('9BetM2Ds') or '').split(',')
                                if tok.strip()
                            }
                            extra = [
                                tok for tok in append_drop.split(',')
                                if ':'.join(tok.split(':')[:2]) not in existing_ids
                            ]
                            if extra:
                                spec = dict(spec)
                                new_rows = [dict(r) if isinstance(r, dict) else r for r in rows]
                                target_idx = _last_wave_idx(new_rows)
                                if isinstance(new_rows[target_idx], dict):
                                    cur = str(new_rows[target_idx].get('9BetM2Ds') or '').strip()
                                    new_rows[target_idx]['9BetM2Ds'] = (cur + ',' if cur else '') + ','.join(extra)
                                spec['y35YvQjZ'] = new_rows
        return orig_roll_drops(spec, mid=mid, is_battle_bundle=is_battle_bundle)

    roll_drops._jp_key_drops_wrapped = True
    fb.roll_drops = roll_drops
    pl.roll_drops = roll_drops

    if not getattr(fb.mission_end_echo, '_jp_drop_echo_wrapped', False):
        import copy as _copy
        import json as _json
        orig_mission_end_echo = fb.mission_end_echo

        def mission_end_echo(spec, plaintext):
            out = orig_mission_end_echo(spec, plaintext)
            if not isinstance(out, dict) or not isinstance(out.get('09HRWXDf'), list) or not plaintext:
                return out
            try:
                req = _json.JSONDecoder().raw_decode(plaintext)[0]
            except Exception:
                return out
            rows = req.get('09HRWXDf') if isinstance(req, dict) else None
            if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
                return out
            src = rows[0]
            reported = fb._reported_drops(src)
            typed_kinds = set(getattr(fb, 'TYPED_RESULT_DROPS', {}).keys())
            has_generic_drop = any(
                entry and entry.split(':', 1)[0] not in typed_kinds
                for entry in reported.split(',')
            )
            if not has_generic_drop:
                out = _copy.deepcopy(out)
                for r in out.get('09HRWXDf', []):
                    if isinstance(r, dict):
                        r.pop(fb.RESULT_DROP_TOKEN, None)
            return out

        mission_end_echo._jp_drop_echo_wrapped = True
        fb.mission_end_echo = mission_end_echo
        pl.mission_end_echo = mission_end_echo

    print('JP compat: pearl (37), brave (10), and enhance dungeon drops enabled', flush=True)


# --- Battle steal rewards (2026-12-02) ------------------------------------------------------------------------
# MissionResultInfoBase::toJsonGroup (0x1d71124) reports stolen items/gil on MissionEndRequest 09HRWXDf:
#   Sp7fF6I9 -> itemType 20 (consumables/materials), Iyx9Bos7 -> 21 (equipment),
#   E6kmo39Q -> 22 (materia/abilities), 3ueDCf8Y -> 23 (important items), Syar71nw -> stolen gil.
# MissionResultResponse::readParam (0x1ddc168) reads back the same 4 item tokens into addItem(type, 2, csv)
# (3-field 'kind:id:count' CSV) and kWb1Q7NT via atoi into addGil(val, 2).
# Wrapping fb._credit_mission_rewards runs inside upstream claim_mission_rewards' one-time guard + rollback
# and writes only actually-credited items/gil into the reply rows (avoiding echo/grant divergence).
_STEAL_ITEM_CHANNELS = (
    ('Sp7fF6I9', 20),
    ('Iyx9Bos7', 21),
    ('E6kmo39Q', 22),
    ('3ueDCf8Y', 23),
)
_STEAL_GIL_REQ_TOKEN = 'Syar71nw'
_STEAL_GIL_REP_TOKEN = 'kWb1Q7NT'
_STEAL_ENTRY_COUNT_CAP = 999
_STEAL_MAX_ENTRIES = 100
_STEAL_GIL_CAP = 9_999_999


def _parse_steal_request(src):
    items_by_token = {}
    total_entries = 0
    for token, expected_kind in _STEAL_ITEM_CHANNELS:
        raw = str(src.get(token) or '').strip()
        if not raw:
            continue
        parsed = []
        for entry in raw.split(','):
            if total_entries >= _STEAL_MAX_ENTRIES:
                break
            f = [p.strip() for p in entry.split(':')]
            if len(f) < 3 or not all(p.isascii() and p.isdigit() for p in f[:3]):
                continue
            kind, item_id, count = int(f[0]), int(f[1]), int(f[2])
            if kind != expected_kind or item_id <= 0 or count <= 0:
                continue
            parsed.append({'kind': kind, 'id': item_id, 'count': min(count, _STEAL_ENTRY_COUNT_CAP)})
            total_entries += 1
        if parsed:
            items_by_token[token] = parsed
    raw_gil = str(src.get(_STEAL_GIL_REQ_TOKEN) or '').strip()
    steal_gil = (
        min(int(raw_gil), _STEAL_GIL_CAP)
        if raw_gil and raw_gil.isascii() and raw_gil.isdigit() and int(raw_gil) > 0
        else 0
    )
    return items_by_token, steal_gil


_STEAL_MASTER_TABLES = {
    20: ('F_ITEM_MST.ndjson', 'tL6G9egd'),
    21: ('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'),
    22: ('F_MATERIA_MST.ndjson', 'H5jBL0Vf'),
    23: ('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3'),
}


def _known_steal_item(ps, kind, item_id):
    meta = _STEAL_MASTER_TABLES.get(kind)
    if meta is None:
        return False
    fname, key = meta
    return str(item_id) in ps._load_ndjson(fname, key)


def install_steal_rewards(server):
    """Credit stolen items (Sp7fF6I9/Iyx9Bos7/E6kmo39Q/3ueDCf8Y) and gil (Syar71nw -> kWb1Q7NT) once per battle."""
    import json as _json
    import ffbe_battle as fb
    import player_state as ps

    if getattr(fb._credit_mission_rewards, '_jp_steal_wrapped', False):
        return
    orig_credit = fb._credit_mission_rewards

    def _credit_mission_rewards_with_steal(plaintext, spec=None, mid=None):
        out = orig_credit(plaintext, spec, mid)
        player = fb.State.player
        if (player is None or player.mode == 'frozen' or not plaintext
                or (out is spec and spec is not None)
                or not isinstance(out, dict) or fb.RESULT_TAG not in out):
            return out
        try:
            req = _json.JSONDecoder().raw_decode(plaintext)[0]
        except (ValueError, TypeError):
            return out
        rows = req.get(fb.RESULT_TAG) if isinstance(req, dict) else None
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            return out
        src = rows[0]
        items_by_token, steal_gil = _parse_steal_request(src)

        result_rows = out.get(fb.RESULT_TAG)
        if isinstance(result_rows, list):
            for r in result_rows:
                if isinstance(r, dict):
                    for tok, _ in _STEAL_ITEM_CHANNELS:
                        r.pop(tok, None)
                    r.pop(_STEAL_GIL_REP_TOKEN, None)

        credited_csv_by_token = {}
        credited_kinds = set()
        for tok, _expected_kind in _STEAL_ITEM_CHANNELS:
            entries = items_by_token.get(tok) or []
            credited_parts = []
            for reward in entries:
                if _known_steal_item(ps, reward['kind'], reward['id']) and player._can_credit(reward):
                    granted = player._grant_items([reward])
                    if granted:
                        g0 = granted[0]
                        credited_parts.append(f"{int(g0['kind'])}:{int(g0['id'])}:{int(g0['count'])}")
                        credited_kinds.add(int(g0['kind']))
            if credited_parts:
                credited_csv_by_token[tok] = ','.join(credited_parts)

        gil_added = 0
        if steal_gil > 0:
            before_gil = int(player.currencies.get('gil', 0))
            after_gil = int(player.add_currency('gil', steal_gil))
            gil_added = max(0, after_gil - before_gil)

        if isinstance(result_rows, list):
            for r in result_rows:
                if not isinstance(r, dict):
                    continue
                for tok, csv_val in credited_csv_by_token.items():
                    r[tok] = csv_val
                if gil_added > 0:
                    r[_STEAL_GIL_REP_TOKEN] = str(gil_added)

        if credited_kinds or gil_added > 0 or getattr(player, '_jp_autosold', False):
            if getattr(player, '_jp_autosold', False):
                player._jp_autosold = False
            player.dirty = True
            # Trigger apply_to_reply full player-group projection (0dNXQa3R, MBPCGT84, rL81fVUI,
            # Md0N5abE, 3oU9Ktb7, B71MekS8) so stolen/auto-sold items and gil sync immediately after battle.
            out.setdefault('B71MekS8', [])
            if 28 in credited_kinds:
                from exvius_actions_shops import _point_rows
                out['z36FApms'] = _point_rows()
        return out

    _credit_mission_rewards_with_steal._jp_steal_wrapped = True
    fb._credit_mission_rewards = _credit_mission_rewards_with_steal
    print('JP compat: battle steal rewards (Sp7fF6I9/Iyx9Bos7/E6kmo39Q/3ueDCf8Y + Syar71nw->kWb1Q7NT) enabled', flush=True)


_DOOR_UNIT_IDS = frozenset({
    903001101, 903001102,
    903001201, 903001202,
    903001301, 903001302,
    903001401, 903001402,
    903001501, 903001502,
    903001601, 903001602,
})


def _credit_mission_clear_1x4(player, mid, spec):
    """Credit F_MISSION_MST.1x4bG2J8 clear rewards into player, emit REB5tAL9, and project state.

    Repeatability policy:
    - Repeatable every clear: Lapis (50), items/materials (20, incl. Red Star Quartz 106211240),
      and the 12 Door units (10:903001101..903001602).
    - One-time only (tracked in player.data['exvius_mission_1x4_claims'] as '<mid>:<idx>'):
      7/9-field moogles, regular units, and kind in {21, 22, 23, 26, 27, 60}.
    """
    import copy as _copy
    import exvius_repeat as er
    from ffbe_config import LAPIS_AWARD, RESULT_TAG
    from ffbe_state import State, _note
    from player_state import _load_ndjson

    mid_str = str(mid or '')
    if not mid_str:
        return spec
    mrow = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6').get(mid_str)
    raw = str((mrow or {}).get('1x4bG2J8') or '').strip()
    if not raw:
        return spec

    claims = player.data.setdefault('exvius_mission_1x4_claims', [])
    granted_rows = []
    for idx, entry in enumerate(raw.split(',')):
        entry = entry.strip()
        if not entry:
            continue
        try:
            parsed = er.parse_rewards(entry)
        except ValueError as exc:
            _note('mission 1x4bG2J8 skipped (%s#%d): %s' % (mid_str, idx, exc))
            continue
        if not parsed:
            continue
        row = parsed[0]
        kind = int(row['kind'])
        iid = int(row['id'])
        if kind == 50 and not LAPIS_AWARD:
            continue
        is_repeatable = (kind == 50) or (kind == 20) or (kind == 10 and iid in _DOOR_UNIT_IDS)
        claim_key = '%s:%d' % (mid_str, idx)
        if not is_repeatable and claim_key in claims:
            continue
        if not player._can_credit(row):
            continue
        granted = player._grant_items([row])
        if granted:
            granted_rows.extend(granted)
            if not is_repeatable:
                claims.append(claim_key)

    if not granted_rows:
        return spec

    player.dirty = True
    State.state_dirty = True
    out = _copy.deepcopy(spec)
    tokens = [
        '0@%d:%d:%d@0' % (int(r['kind']), 1 if int(r['kind']) == 50 else int(r['id']), int(r['count']))
        for r in granted_rows
    ]
    suffix = ','.join(tokens)
    for row in out.get(RESULT_TAG) or ():
        if isinstance(row, dict):
            cur = str(row.get('REB5tAL9') or '').strip()
            row['REB5tAL9'] = (cur + ',' + suffix) if cur else suffix

    kinds = {int(r['kind']) for r in granted_rows}
    if 10 in kinds:
        out['B71MekS8'] = player._unit_rows()
    if 20 in kinds:
        out['0dNXQa3R'] = player.item_rows()
    if 21 in kinds:
        out['MBPCGT84'] = _wire_equip_item_rows(player)
    if 22 in kinds:
        out['rL81fVUI'] = player.materia_rows()
    if 23 in kinds:
        out['Md0N5abE'] = player.important_item_rows()
    if 26 in kinds:
        out['3Ys8WPS6'] = player.emblem_rows()
    if 27 in kinds:
        out['4hPYneL3'] = player.vision_card_rows()
    if 50 in kinds:
        out['J3pAG0I5'] = [{'T7sah9rc': str(player.currencies['lapis_free']),
                            'cb3WmiD0': str(player.currencies['lapis_paid'])}]
        out['3oU9Ktb7'] = [player._team_row()]
    if 60 in kinds:
        out['ZrDPm3j5'] = player.recipe_book_rows()
    if 28 in kinds:
        from exvius_actions_shops import _point_rows
        out['z36FApms'] = _point_rows()
    if kinds.intersection((90, 91)):
        from exvius_actions_shops import _switches
        out = _switches(out)
    return out


def install_challenge_item_sync(server):
    """Wrap repeat_challenge_rewards to credit F_MISSION_MST.1x4bG2J8 and sync updated player groups."""
    import exvius_repeat as er
    import ffbe_pipeline as pl
    from ffbe_config import RESULT_TAG
    from ffbe_state import State

    if getattr(er.repeat_challenge_rewards, '_jp_item_sync_wrapped', False):
        return
    orig_repeat = er.repeat_challenge_rewards

    def repeat_challenge_rewards(spec, mid, plaintext):
        player = State.player
        before_items = player.item_rows() if player is not None else None
        attempt_before = (
            dict((player.data.get('exvius_repeat') or {}).get('attempt') or {})
            if player is not None else {}
        )
        out = orig_repeat(spec, mid, plaintext)
        if player is not None and isinstance(out, dict):
            attempt_after = (player.data.get('exvius_repeat') or {}).get('attempt') or {}
            if (getattr(player, 'mode', '') != 'frozen'
                    and RESULT_TAG in out
                    and mid
                    and attempt_before.get('mid') == str(mid)
                    and attempt_before.get('status') == 'pending'
                    and attempt_after.get('mid') == str(mid)
                    and attempt_after.get('status') == 'completed'
                    and attempt_after.get('cleared') is True
                    and not attempt_after.get('mission_1x4_paid')):
                attempt_after['mission_1x4_paid'] = True
                out = _credit_mission_clear_1x4(player, mid, out)
            if '0dNXQa3R' not in out:
                after_items = player.item_rows()
                if after_items != before_items:
                    out = dict(out)
                    out['0dNXQa3R'] = after_items
        return out

    repeat_challenge_rewards._jp_item_sync_wrapped = True
    er.repeat_challenge_rewards = repeat_challenge_rewards
    pl.repeat_challenge_rewards = repeat_challenge_rewards

    # Mode _finish (exvius_actions_modes.py) calls repeat_challenge_rewards (which appends 1x4bG2J8
    # tokens to REB5tAL9) and then _challenges, which overwrites result['REB5tAL9'] when mode
    # challenges pay rewards. Preserve any REB5tAL9 already present on base_result and merge cleanly.
    try:
        import exvius_actions_modes as _eam
        if not getattr(_eam._challenges, '_jp_reb_merge_wrapped', False):
            orig_challenges = _eam._challenges

            def _challenges_preserve_reb(mid, run, req, base_result=None):
                base_reb = ''
                clean_base = base_result
                if isinstance(base_result, list) and base_result and isinstance(base_result[0], dict):
                    base_reb = str(base_result[0].get('REB5tAL9') or '').strip()
                    if base_reb:
                        first = dict(base_result[0])
                        first.pop('REB5tAL9', None)
                        clean_base = [first] + list(base_result[1:])
                out = orig_challenges(mid, run, req, clean_base)
                if base_reb and isinstance(out, list) and out and isinstance(out[0], dict):
                    mode_reb = str(out[0].get('REB5tAL9') or '').strip()
                    base_tokens = [t.strip() for t in base_reb.split(',') if t.strip()]
                    mode_tokens = [t.strip() for t in mode_reb.split(',') if t.strip()]
                    if mode_tokens:
                        base_set = set(base_tokens)
                        merged = list(base_tokens) + [t for t in mode_tokens if t not in base_set]
                        out[0]['REB5tAL9'] = ','.join(merged)
                    elif base_tokens:
                        out[0]['REB5tAL9'] = ','.join(base_tokens)
                return out

            _challenges_preserve_reb._jp_reb_merge_wrapped = True
            _eam._challenges = _challenges_preserve_reb
    except Exception as exc:  # noqa: BLE001
        print('JP compat: mode _challenges REB5tAL9 preservation skipped (%r)' % (exc,), flush=True)


_BEAST_BY_OPEN_SWITCH_CACHE = {}


def _beast_by_open_switch():
    if 'table' in _BEAST_BY_OPEN_SWITCH_CACHE:
        return _BEAST_BY_OPEN_SWITCH_CACHE['table']
    import player_state as ps
    table = {}
    rows = ps._load_ndjson('F_BEAST_STATUS_MST.ndjson').get('__rows__', [])
    for row in rows:
        if not isinstance(row, dict):
            continue
        w = str(row.get('W2hq4UaG') or '').strip()
        rar = str(row.get('9fW0TePj') or '').strip()
        bid = str(row.get('Iwfx42Wo') or '').strip()
        if len(w) == 8 and w.startswith('820') and w.endswith('10') and rar.isdigit() and bid.isdigit():
            table[(w[:-2] + '00', int(rar))] = int(bid)
    _BEAST_BY_OPEN_SWITCH_CACHE['table'] = table
    return table


def _has_mission_switch(ps, player, sid):
    pos = ps.switch_position(str(sid))
    if not pos:
        return False
    stype, idx = pos
    return int(idx) in (player.switches.get(str(stype)) or ())


def _repair_swapped_ramuh_carbuncle(player):
    """Repair saves where Ramuh (1135505->82004100) granted Carbuncle (4) or vice versa."""
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return False
    import player_state as ps
    ramuh_cleared = _has_mission_switch(ps, player, '10043500')
    carbuncle_cleared = _has_mission_switch(ps, player, '10078500')
    changed = False
    pairs = []
    if ramuh_cleared:
        pairs.append((7, 4, not carbuncle_cleared))
    if carbuncle_cleared:
        pairs.append((4, 7, not ramuh_cleared))
    for right_id, wrong_id, may_remove_wrong in pairs:
        if not player.owns_beast(right_id):
            player.grant_beast(right_id, rarity=1, level=1)
            changed = True
            if may_remove_wrong:
                b_row = next(
                    (b for b in (player.data.get('beasts') or [])
                     if isinstance(b, dict) and int(b.get('esper_id') or 0) == wrong_id),
                    None,
                )
                if (b_row is not None
                        and int(b_row.get('rarity') or 1) == 1
                        and int(b_row.get('level') or 1) == 1
                        and int(b_row.get('exp') or 0) == 0
                        and str(b_row.get('board') or '') in ('', '0')):
                    player.remove_beast(wrong_id)
    if changed:
        player.dirty = True
    return changed


def install_esper_switch_fix(server):
    """Derive mission esper IDs from F_BEAST_STATUS_MST.W2hq4UaG (fixes Ramuh 7 <-> Carbuncle 4)."""
    import player_state as ps
    import ffbe_battle as fb
    from ffbe_state import State

    if not getattr(ps.story_beast_for_mission, '_jp_esper_sw_wrapped', False):
        orig_story_beast = ps.story_beast_for_mission

        def story_beast_for_mission(mission_id, rarity=1):
            sw = ps.mission_open_switch(mission_id)
            if sw:
                table = _beast_by_open_switch()
                rar = int(rarity)
                for raw in str(sw).split(','):
                    sid = raw.strip()
                    bid = table.get((sid, rar))
                    if bid is not None and ps.beast_status(str(bid), rar) is not None:
                        return bid
            return orig_story_beast(mission_id, rarity)

        story_beast_for_mission._jp_esper_sw_wrapped = True
        ps.story_beast_for_mission = story_beast_for_mission
        fb.story_beast_for_mission = story_beast_for_mission

    if not getattr(ps.PlayerState.load, '_jp_esper_load_wrapped', False):
        orig_load = ps.PlayerState.load.__func__

        @classmethod
        def load_with_esper_repair(cls, *args, **kwargs):
            loaded = orig_load(cls, *args, **kwargs)
            if _repair_swapped_ramuh_carbuncle(loaded):
                print('JP compat: repaired Ramuh/Carbuncle esper ownership on save load', flush=True)
            if _sync_bahamut_1star(loaded):
                print('JP compat: repaired Bahamut 1★ esper ownership on save load', flush=True)
            converted = normalize_raid_coins(loaded)
            if converted > 0:
                print('JP compat: load converted %d legacy raid coin(s) -> 20:%d'
                      % (converted, COMMON_RAID_COIN_ID), flush=True)
            bf = backfill_cleared_mission_switches(loaded)
            if bf > 0:
                print('JP compat: load backfilled %d cleared mission switch(es)' % bf, flush=True)
            return loaded

        load_with_esper_repair._jp_esper_load_wrapped = True
        ps.PlayerState.load = load_with_esper_repair

    if State.player is not None and _repair_swapped_ramuh_carbuncle(State.player):
        State.state_dirty = True
        print('JP compat: repaired Ramuh/Carbuncle esper ownership from mission switches', flush=True)
    if State.player is not None and _sync_bahamut_1star(State.player):
        State.state_dirty = True
        print('JP compat: repaired Bahamut 1★ esper ownership from mission switches', flush=True)
    print('JP compat: esper switch table fix enabled (Ramuh 7 <-> Carbuncle 4)', flush=True)


_ESPER_ORE_SELL_GIL = '400'


def install_esper_ore_sell_price():
    """Allow selling esper ores (106210200..106211000) for 400 gil each in ItemSellRequest."""
    import exvius_actions_shops as eas

    if getattr(eas._product, '_jp_esper_ore_sell_wrapped', False):
        return
    orig_product = eas._product

    def _product(kind, item_id):
        row = orig_product(kind, item_id)
        if not isinstance(row, dict):
            return row
        try:
            if int(kind) == 20 and 106210200 <= int(str(item_id)) <= 106211000:
                if int(str(row.get('bz6RS3pI') or '0')) <= 0:
                    out = dict(row)
                    out['bz6RS3pI'] = _ESPER_ORE_SELL_GIL
                    return out
        except (TypeError, ValueError):
            pass
        return row

    _product._jp_esper_ore_sell_wrapped = True
    eas._product = _product
    print('JP compat: esper ore sell price enabled (400 gil)', flush=True)


_EXCHANGE_CURRENCY_MAX_SLOTS = 100
_EXCHANGE_CURRENCY_MAX_CAP = 99_999 * _EXCHANGE_CURRENCY_MAX_SLOTS  # 9,999,900 (exact 100 slots of 99,999)
_BAG_TOTAL_SLOT_SAFE_BUDGET = 6000  # 2,000-slot cushion below client BAG_SLOT_LIMIT = 8,000
_DEFAULT_BAG_SLOT_STEP = 9999
_FRAGMENT_SELECT_TICKET_ID = '106213510'
# Fallback mirror of jp_gacha.EXTRA_TICKETS type-20 entries if jp_gacha is unavailable.
_EXTRA_GACHA_TICKET_20_FALLBACK = frozenset({
    '106224700', '106223500', '106232020', '106232010',
    '106212250', '106223100', '106212210', '106216600',
    '106216800', '106231620', '106212660',
})
_ITEM_META_CACHE: tuple[tuple[str, int | None, int | None], dict[str, tuple[int | None, int]], frozenset[str]] | None = None
_EXCHANGE_CURRENCY_IDS_CACHE: tuple[tuple, frozenset[str]] | None = None


def _file_sig(path) -> tuple[str, int | None, int | None]:
    resolved = str(path.resolve())
    try:
        st = path.stat()
        return (resolved, st.st_mtime_ns, st.st_size)
    except OSError:
        return (resolved, None, None)


def _iter_ndjson_file(path):
    """Stream NDJSON dicts directly from disk without touching player_state._TABLES."""
    import json as _json
    try:
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = _json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row
    except OSError:
        return


def _mst_item_meta_and_legacy_raids(ps) -> tuple[dict[str, tuple[int | None, int]], frozenset[str]]:
    """Direct-streamed (effective_stack_cap, sell_price_gil) table and legacy raid IDs keyed by F_ITEM_MST stat."""
    global _ITEM_META_CACHE
    from pathlib import Path
    mst_path = Path(str(getattr(ps, 'MST_DIR', '') or '')) / 'F_ITEM_MST.ndjson'
    sig = _file_sig(mst_path)
    cached = _ITEM_META_CACHE
    if cached is not None and cached[0] == sig:
        return cached[1], cached[2]
    meta: dict[str, tuple[int | None, int]] = {}
    legacy_raids: set[str] = set()
    for row in _iter_ndjson_file(mst_path):
        iid_str = str(row.get('tL6G9egd') or '').strip()
        if not (iid_str.isascii() and iid_str.isdigit()):
            continue
        raw_stack = str(row.get('9J6uRe8f') or '').strip()
        if raw_stack.isascii() and raw_stack.isdigit() and int(raw_stack) > 0:
            cap = 9999 if raw_stack == '999' else int(raw_stack)
        else:
            cap = None
        raw_price = str(row.get('bz6RS3pI') or '0').strip()
        price = int(raw_price) if (raw_price.isascii() and raw_price.isdigit()) else 0
        iid_int = int(iid_str)
        if price <= 0 and 106210200 <= iid_int <= 106211000:
            price = int(_ESPER_ORE_SELL_GIL)
        meta[iid_str] = (cap, max(0, price))
        if iid_str.startswith('1063') and 'レイド' in str(row.get('G4L0YIB2') or '') and iid_int != COMMON_RAID_COIN_ID:
            legacy_raids.add(iid_str)
    frozen_raids = frozenset(legacy_raids)
    _ITEM_META_CACHE = (sig, meta, frozen_raids)
    return meta, frozen_raids


def _collect_gacha_item_cost_ids(doc) -> set[str]:
    """Collect item_type=20 cost item_ids from a gacha JSON document (banners/secondary_offer/steps)."""
    out: set[str] = set()
    banners = doc.get('banners') if isinstance(doc, dict) else (doc if isinstance(doc, list) else ())
    if not isinstance(banners, list):
        return out

    def _scan_cost(cost_obj):
        entries = cost_obj if isinstance(cost_obj, list) else ([cost_obj] if isinstance(cost_obj, dict) else ())
        for c in entries:
            if not isinstance(c, dict):
                continue
            if str(c.get('kind') or '') in ('item', '20'):
                cid = str(c.get('item_id') or '').strip()
                if cid.isascii() and cid.isdigit():
                    out.add(cid)

    for b in banners:
        if not isinstance(b, dict):
            continue
        _scan_cost(b.get('cost'))
        sec = b.get('secondary_offer')
        if isinstance(sec, dict):
            _scan_cost(sec.get('cost'))
        for step in (b.get('steps') or ()):
            if isinstance(step, dict):
                _scan_cost(step.get('cost'))
    return out


def _exchange_currency_master_ids(ps) -> frozenset[str]:
    """Cached set of active item_type=20 exchange/summon/raid currencies derived strictly from real spending sources.

    Streams files directly from Path(ps.MST_DIR) and overlay JSONs keyed by (resolved_path, mtime_ns, size),
    never relying on player_state._TABLES so switching MST_DIR stays completely consistent.
    """
    global _EXCHANGE_CURRENCY_IDS_CACHE
    import json as _json
    from pathlib import Path

    mst_root = Path(str(getattr(ps, 'MST_DIR', '') or ''))
    p_medal = mst_root / 'F_MEDAL_EXCHANGE_MST.ndjson'
    p_ticket = mst_root / 'F_TICKET_MST.ndjson'
    p_item = mst_root / 'F_ITEM_MST.ndjson'
    here = Path(__file__).resolve().parent
    p_shops = here / 'jp_shops.json'
    p_gl_shops = here / 'gl_permanent_shops.json'
    p_gacha = here / 'gacha_authored.json'

    key = (_file_sig(p_medal), _file_sig(p_ticket), _file_sig(p_item), _file_sig(p_shops), _file_sig(p_gl_shops), _file_sig(p_gacha))
    cached = _EXCHANGE_CURRENCY_IDS_CACHE
    if cached is not None and cached[0] == key:
        return cached[1]

    ids: set[str] = {
        str(COMMON_RAID_COIN_ID), _FRAGMENT_SELECT_TICKET_ID,
        # v0.2.1 GL CoW / crafting orbs / Corundum Helm materials — never auto-sell
        '1209001426', '1209001428', '1209002019', '1209001380', '1209001163',
        '1209001433', '1209001434', '1209001435', '1209001436',
    }
    ids.update(str(x) for x in LEGACY_RAID_COIN_IDS)
    _, mst_raids = _mst_item_meta_and_legacy_raids(ps)
    ids.update(mst_raids)

    try:
        import jp_gacha
        for row in getattr(jp_gacha, 'EXTRA_TICKETS', {}).values():
            if isinstance(row, (tuple, list)) and len(row) >= 2 and int(row[0]) == 20:
                tid = str(row[1]).strip()
                if tid.isascii() and tid.isdigit():
                    ids.add(tid)
    except Exception:  # noqa: BLE001
        ids.update(_EXTRA_GACHA_TICKET_20_FALLBACK)

    for row in _iter_ndjson_file(p_medal):
        cid = str(row.get('ak2dhKm3') or '').strip()
        if cid.isascii() and cid.isdigit():
            ids.add(cid)

    for row in _iter_ndjson_file(p_ticket):
        if str(row.get('89EvGKHx') or '').strip() == '20':
            tid = str(row.get('tL6G9egd') or '').strip()
            if tid.isascii() and tid.isdigit():
                ids.add(tid)

    for shop_path in (p_shops, p_gl_shops):
        try:
            shops_doc = _json.loads(shop_path.read_text(encoding='utf-8'))
            for shop in (shops_doc.get('shops') or ()) if isinstance(shops_doc, dict) else ():
                cur = shop.get('currency') if isinstance(shop, dict) else None
                if isinstance(cur, (list, tuple)) and len(cur) == 2 and str(cur[0]) == '20':
                    cid = str(cur[1]).strip()
                    if cid.isascii() and cid.isdigit():
                        ids.add(cid)
        except Exception:  # noqa: BLE001
            pass

    try:
        gacha_doc = _json.loads(p_gacha.read_text(encoding='utf-8'))
        ids.update(_collect_gacha_item_cost_ids(gacha_doc))
    except Exception:  # noqa: BLE001
        pass

    frozen = frozenset(ids)
    _EXCHANGE_CURRENCY_IDS_CACHE = (key, frozen)
    return frozen


def _is_exchange_or_currency_item(ps, item_id) -> bool:
    """Return True if item_type=20 item_id is an active exchange/summon/raid currency that must not auto-sell."""
    iid_str = str(item_id).strip()
    if not (iid_str.isascii() and iid_str.isdigit()):
        return False
    return iid_str in _exchange_currency_master_ids(ps)


def _item_stack_cap_and_price(ps, item_id) -> tuple[int | None, int]:
    """Return (effective_max_stack, sell_price_gil) for an item_type=20 master row.

    Mirrors jp_qol.c's 999 -> 9999 stack expansion and 400-gil esper ore sell price.
    """
    meta, _ = _mst_item_meta_and_legacy_raids(ps)
    return meta.get(str(item_id).strip(), (None, 0))


def _exchange_currency_max_cap(ps, item_id) -> int:
    """Exact 100-slot safety ceiling (100 * slot_size) for exchange/summon currencies."""
    cap, _ = _item_stack_cap_and_price(ps, item_id)
    if cap is not None and cap > 0:
        return min(_EXCHANGE_CURRENCY_MAX_CAP, cap * _EXCHANGE_CURRENCY_MAX_SLOTS)
    return _EXCHANGE_CURRENCY_MAX_CAP


def _item_slot_step(ps, item_id) -> int:
    cap, _ = _item_stack_cap_and_price(ps, item_id)
    return cap if (cap is not None and cap > 0) else _DEFAULT_BAG_SLOT_STEP


def _item_slot_count(count: int, step: int) -> int:
    if count <= 0:
        return 0
    return (count + step - 1) // step


def _dedupe_type20_items(items: list, target_id: str | None = None) -> bool:
    """Merge duplicate item_type=20 rows (same item_id) in-place into one row with summed count."""
    if not isinstance(items, list) or len(items) < 2:
        return False
    first_by_id: dict[str, dict] = {}
    kept = []
    merged = False
    for it in items:
        if not isinstance(it, dict) or str(it.get('item_type')) != '20':
            kept.append(it)
            continue
        iid_str = str(it.get('item_id') or '').strip()
        if not iid_str or (target_id is not None and iid_str != target_id):
            kept.append(it)
            continue
        try:
            cnt = int(it.get('count', 0) or 0)
        except (TypeError, ValueError):
            kept.append(it)
            continue
        primary = first_by_id.get(iid_str)
        if primary is None:
            first_by_id[iid_str] = it
            kept.append(it)
        else:
            base_cnt = max(0, int(primary.get('count', 0) or 0))
            primary['count'] = base_cnt + max(0, cnt)
            merged = True
    if merged:
        items[:] = kept
    return merged


def _bag_total_slots(ps, items: list, exclude_item_id: str | None = None) -> int:
    """Total bag slots occupied by item_type=20 rows (aggregating any duplicate item_ids)."""
    if not isinstance(items, list):
        return 0
    totals: dict[str, int] = {}
    for it in items:
        if not isinstance(it, dict) or str(it.get('item_type')) != '20':
            continue
        iid_str = str(it.get('item_id') or '').strip()
        if not iid_str or (exclude_item_id is not None and iid_str == exclude_item_id):
            continue
        try:
            cnt = int(it.get('count', 0) or 0)
        except (TypeError, ValueError):
            continue
        if cnt > 0:
            totals[iid_str] = totals.get(iid_str, 0) + cnt
    return sum(_item_slot_count(cnt, _item_slot_step(ps, iid_str)) for iid_str, cnt in totals.items())


def _enforce_bag_total_slot_budget(ps, items: list, budget: int = _BAG_TOTAL_SLOT_SAFE_BUDGET) -> int:
    """Clamp multi-slot item_type=20 stacks so total bag slots stay <= budget (default 6,000).

    Uses fair water-filling across multi-slot (>1 slot) stacks so every item keeps at least 1 full slot.
    Returns the number of item rows clamped.
    """
    if not isinstance(items, list):
        return 0
    _dedupe_type20_items(items)
    fixed_slots = 0
    multi: list[tuple[dict, str, int, int, int]] = []  # (row, iid_str, step, slots, count)
    for it in items:
        if not isinstance(it, dict) or str(it.get('item_type')) != '20':
            continue
        iid_str = str(it.get('item_id') or '').strip()
        if not iid_str:
            continue
        try:
            cnt = int(it.get('count', 0) or 0)
        except (TypeError, ValueError):
            continue
        if cnt <= 0:
            continue
        step = _item_slot_step(ps, iid_str)
        slots = _item_slot_count(cnt, step)
        if slots <= 1:
            fixed_slots += slots
        else:
            multi.append((it, iid_str, step, slots, cnt))
    total_slots = fixed_slots + sum(m[3] for m in multi)
    if total_slots <= budget:
        return 0
    if not multi:
        print(
            'JP compat: WARNING bag total slots (%d) exceeds safe budget (%d) with single-slot items only'
            % (total_slots, budget),
            flush=True,
        )
        return 0
    lo, hi = 1, max(m[3] for m in multi)
    while lo < hi:
        mid = (lo + hi) // 2
        if fixed_slots + sum(min(m[3], mid) for m in multi) >= budget:
            hi = mid
        else:
            lo = mid + 1
    level = lo
    multi.sort(key=lambda m: (-m[3], -m[4], m[1]))
    new_slots = [min(m[3], level) for m in multi]
    cur_total = fixed_slots + sum(new_slots)
    rem = max(0, cur_total - budget)
    if rem > 0 and level > 1:
        for i in range(len(multi)):
            if rem <= 0:
                break
            if new_slots[i] == level:
                new_slots[i] -= 1
                rem -= 1
    clamped = 0
    for (it, _iid_str, step, orig_s, orig_cnt), target_s in zip(multi, new_slots):
        if target_s < orig_s:
            new_cnt = min(orig_cnt, target_s * step)
            if new_cnt < orig_cnt:
                it['count'] = new_cnt
                clamped += 1
    final_slots = fixed_slots + sum(new_slots)
    print(
        'JP compat: WARNING bag total slot budget (%d) exceeded (%d -> %d slots); clamped %d stack(s)'
        % (budget, total_slots, final_slots, clamped),
        flush=True,
    )
    return clamped


_LOGIN_READONLY_BURST_IDS = frozenset(('X07iYtp5', '2eK5Vkr8', '4rjw5pnv', 'AJhnI37s'))


def _install_groups_fastpath_and_cache():
    """Cache PlayerState.groups() across the consecutive read-only login burst (X07iYtp5..AJhnI37s).

    Every state mutation (_mutate()) or non-readonly request increments player._mut_seq and clears
    the cache, guaranteeing stale groups can never be served after any mutation.
    """
    import player_state as ps

    if not getattr(ps.PlayerState._mutate, '_jp_mut_seq_wrapped', False):
        orig_mutate = ps.PlayerState._mutate

        def _mutate(self):
            self._mut_seq = getattr(self, '_mut_seq', 0) + 1
            self._jp_groups_cache = None
            return orig_mutate(self)

        _mutate._jp_mut_seq_wrapped = True
        ps.PlayerState._mutate = _mutate

    if not getattr(ps.PlayerState.groups, '_jp_groups_cache_wrapped', False):
        orig_groups = ps.PlayerState.groups

        def _freeze(val):
            if isinstance(val, dict):
                return tuple((str(k), _freeze(v)) for k, v in sorted(val.items(), key=lambda kv: str(kv[0])))
            if isinstance(val, list):
                return tuple(_freeze(x) for x in val)
            if isinstance(val, (set, frozenset)):
                return tuple(sorted((_freeze(x) for x in val), key=repr))
            return val

        def _decks_fp(decks):
            if not isinstance(decks, list):
                return None
            return (
                len(decks),
                tuple(
                    (
                        d.get('id'),
                        d.get('name'),
                        tuple(
                            (m.get('member_type'), m.get('disp_order'), m.get('instance_id'))
                            if isinstance(m, dict) else repr(m)
                            for m in (d.get('members') or ())
                        ),
                    ) if isinstance(d, dict) else repr(d)
                    for d in decks
                ),
            )

        def _clone_groups(res):
            return {
                k: [dict(r) if isinstance(r, dict) else r for r in v] if isinstance(v, list) else v
                for k, v in res.items()
            }

        def _state_cache_key(player):
            data = player.data
            mut_seq = getattr(player, '_mut_seq', 0)
            if not isinstance(data, dict):
                return (id(data), mut_seq)
            cur = data.get('currencies')
            cur_fp = (
                cur.get('gil'),
                cur.get('lapis_free'),
                cur.get('lapis_paid'),
                cur.get('friend_point'),
            ) if isinstance(cur, dict) else None
            rank = data.get('rank')
            rank_fp = (
                rank.get('level'),
                rank.get('exp'),
                rank.get('nrg'),
                rank.get('nrg_regen_anchor_utc'),
            ) if isinstance(rank, dict) else None
            prof = data.get('profile')
            prof_fp = (
                prof.get('serial_login_count'),
                prof.get('player_emblem_id'),
                prof.get('message'),
                prof.get('decorate_home_vc_id'),
                prof.get('gift_id'),
            ) if isinstance(prof, dict) else None
            counts = data.get('counts')
            counts_fp = _freeze(counts) if isinstance(counts, dict) else None
            orbs = data.get('orbs')
            orbs_fp = _freeze(orbs) if isinstance(orbs, dict) else None
            ident = data.get('identity')
            ident_fp = (ident.get('user_id'), ident.get('handle_name')) if isinstance(ident, dict) else None

            roster = data.get('roster')
            roster_fp = (
                len(roster),
                tuple(
                    (
                        u.get('instance_id'), u.get('master_id'), u.get('level'),
                        u.get('exp'), u.get('total_exp'), u.get('lb_level'), u.get('lb_exp'),
                        u.get('nv_ex_level'), u.get('limit_ex_lv'), u.get('unique_ex_lv'),
                        u.get('storage_state'), u.get('brave_shift'),
                        u.get('vision_card'), u.get('shift_vision_card'), u.get('skin_id'),
                        u.get('first_get_unit_id'),
                        _freeze(u.get('equipment')),
                        _freeze(u.get('shift_equipment')),
                        _freeze(u.get('materia')),
                        _freeze(u.get('shift_materia')),
                        _freeze(u.get('stat_pots')),
                        _freeze(u.get('stat_doors')),
                        _freeze(u.get('exbonus_stats')),
                        _freeze(u.get('affinity_points')),
                        _freeze(u.get('affinity_info')),
                    ) if isinstance(u, dict) else repr(u)
                    for u in roster
                ),
            ) if isinstance(roster, list) else None

            inv = data.get('inventory')
            if isinstance(inv, dict):
                raw_items = inv.get('items')
                if isinstance(raw_items, list):
                    # Covers type-20 bag items, type-22 materia, type-23 important items, and type-60 recipes.
                    items_all_fp = (
                        len(raw_items),
                        tuple(
                            (str(it.get('item_type')), str(it.get('item_id')), it.get('count'))
                            if isinstance(it, dict) else repr(it)
                            for it in raw_items
                        ),
                    )
                else:
                    items_all_fp = None
                equip = inv.get('equipment')
                equip_fp = (
                    len(equip),
                    tuple(
                        (str(e.get('item_id')), e.get('count')) if isinstance(e, dict) else repr(e)
                        for e in equip
                    ),
                ) if isinstance(equip, list) else None
                carry = inv.get('carry_items')
                carry_fp = (
                    len(carry),
                    tuple(
                        (c.get('disp_order'), c.get('item_id'), c.get('count'))
                        if isinstance(c, dict) else repr(c)
                        for c in carry
                    ),
                ) if isinstance(carry, list) else None
            else:
                items_all_fp = equip_fp = carry_fp = None

            party = data.get('party')
            if isinstance(party, dict):
                special = party.get('special')
                special_fp = (
                    tuple(
                        (
                            str(kind),
                            sp.get('active_deck'),
                            _decks_fp(sp.get('decks')),
                            _freeze(sp.get('beast_decks')),
                        ) if isinstance(sp, dict) else (str(kind), repr(sp))
                        for kind, sp in sorted(special.items(), key=lambda kv: str(kv[0]))
                    )
                    if isinstance(special, dict) else None
                )
                party_fp = (party.get('active_deck'), _decks_fp(party.get('decks')), special_fp)
            else:
                party_fp = None

            vcs = data.get('vision_cards')
            vc_fp = (
                len(vcs),
                tuple(
                    (
                        c.get('user_vc_id'), c.get('vc_id'), c.get('level'),
                        c.get('exp'), c.get('total_exp'), c.get('favourite'),
                    ) if isinstance(c, dict) else repr(c)
                    for c in vcs
                ),
            ) if isinstance(vcs, list) else None

            emap = data.get('exvius_map')
            quests = emap.get('quests') if isinstance(emap, dict) else None
            quests_fp = (len(quests), _freeze(quests)) if isinstance(quests, dict) else None

            beasts = data.get('beasts')
            beasts_fp = (
                len(beasts),
                tuple(
                    (
                        b.get('esper_id'), b.get('rarity'), b.get('level'),
                        b.get('exp'), b.get('cp'), b.get('reset_count'),
                        b.get('board'), b.get('board_unlocked'),
                    ) if isinstance(b, dict) else repr(b)
                    for b in beasts
                ),
            ) if isinstance(beasts, list) else None

            extra_fp = (
                _freeze(data.get('beast_decks')),
                _freeze((data.get('exvius_medal_exchange') or {}).get('counts'))
                if isinstance(data.get('exvius_medal_exchange'), dict) else None,
                _freeze((data.get('exvius_party_register') or {}).get('slots'))
                if isinstance(data.get('exvius_party_register'), dict) else None,
                _freeze((data.get('exvius_exbonus') or {}).get('units'))
                if isinstance(data.get('exvius_exbonus'), dict) else None,
                _freeze(data.get('exvius_sublimation'))
                if isinstance(data.get('exvius_sublimation'), dict) else None,
                _freeze((data.get('exvius_craft') or {}).get('books'))
                if isinstance(data.get('exvius_craft'), dict) else None,
                _freeze(data.get('exvius_equip_grow'))
                if isinstance(data.get('exvius_equip_grow'), dict) else None,
                _freeze(data.get('jp_explore'))
                if isinstance(data.get('jp_explore'), dict) else None,
            )

            return (
                id(data),
                mut_seq,
                ident_fp,
                cur_fp,
                rank_fp,
                prof_fp,
                counts_fp,
                orbs_fp,
                roster_fp,
                items_all_fp,
                equip_fp,
                carry_fp,
                party_fp,
                vc_fp,
                quests_fp,
                beasts_fp,
                extra_fp,
            )

        def groups(self):
            if not getattr(self, '_jp_in_readonly_burst', False):
                return orig_groups(self)
            if getattr(self, 'dirty', False):
                self._jp_groups_cache = None
                return orig_groups(self)
            key = _state_cache_key(self)
            cached = getattr(self, '_jp_groups_cache', None)
            if cached is not None and cached[0] == key:
                return _clone_groups(cached[1])
            res = orig_groups(self)
            if getattr(self, 'dirty', False):
                self._jp_groups_cache = None
                return res
            post_key = _state_cache_key(self)
            self._jp_groups_cache = (post_key, res)
            return _clone_groups(res)

        groups._jp_groups_cache_wrapped = True
        ps.PlayerState.groups = groups

    if not getattr(ps.PlayerState.apply_to_reply, '_jp_groups_cache_wrapped', False):
        orig_apply = ps.PlayerState.apply_to_reply

        def apply_to_reply(self, spec, reply_id=None):
            rid_s = str(reply_id) if reply_id is not None else ''
            if rid_s not in _LOGIN_READONLY_BURST_IDS:
                self._mut_seq = getattr(self, '_mut_seq', 0) + 1
                self._jp_groups_cache = None
                return orig_apply(self, spec, reply_id)
            prev_flag = getattr(self, '_jp_in_readonly_burst', False)
            self._jp_in_readonly_burst = True
            try:
                return orig_apply(self, spec, reply_id)
            finally:
                self._jp_in_readonly_burst = prev_flag

        apply_to_reply._jp_groups_cache_wrapped = True
        ps.PlayerState.apply_to_reply = apply_to_reply


def _items_need_overflow_scan(items) -> bool:
    """Fast O(N) pre-check (<0.2ms) before loading F_ITEM_MST / F_MEDAL_EXCHANGE_MST / jp_shops.

    Every item in F_ITEM_MST has effective cap >= 9999 (9999 or 99999). When no type-20 item
    exceeds 9999, no duplicate item_ids exist, and unique count <= bag budget, no trim is possible.
    """
    if not isinstance(items, list) or not items:
        return False
    seen_ids: set[str] = set()
    for it in items:
        if not isinstance(it, dict) or str(it.get('item_type')) != '20':
            continue
        iid_str = str(it.get('item_id') or '').strip()
        if iid_str:
            if iid_str in seen_ids:
                return True
            seen_ids.add(iid_str)
        try:
            if int(it.get('count', 0) or 0) > 9999:
                return True
        except (TypeError, ValueError):
            return True
    return len(seen_ids) > _BAG_TOTAL_SLOT_SAFE_BUDGET


def _trim_overflow_item_stacks(ps, data: dict) -> tuple[int, int]:
    """Consolidate duplicate type-20 rows, clamp sellable stacks to 1 slot (crediting gil),
    clamp exchange/summon currencies to 100 slots (0 gil), and enforce the 6,000-slot total bag budget.

    Unsellable (0-gil) items such as keys/Star Quartz/fragments are preserved unless total bag slots
    exceed _BAG_TOTAL_SLOT_SAFE_BUDGET (6,000). Returns (trimmed_item_rows, total_gil_credited).
    """
    if not isinstance(data, dict):
        return 0, 0
    inv = data.get('inventory')
    items = inv.get('items') if isinstance(inv, dict) else None
    if not isinstance(items, list):
        return 0, 0
    if not _items_need_overflow_scan(items):
        return 0, 0
    _dedupe_type20_items(items)
    trimmed = 0
    gil_gain = 0
    for it in items:
        if not isinstance(it, dict) or str(it.get('item_type')) != '20':
            continue
        try:
            cnt = int(it.get('count', 0) or 0)
        except (TypeError, ValueError):
            continue
        if cnt <= 0:
            continue
        item_id = it.get('item_id')
        if _is_exchange_or_currency_item(ps, item_id):
            max_cap = _exchange_currency_max_cap(ps, item_id)
            if cnt > max_cap:
                it['count'] = max_cap
                trimmed += 1
            continue
        cap, price = _item_stack_cap_and_price(ps, item_id)
        if cap is None or price <= 0 or cnt <= cap:
            continue
        overflow = cnt - cap
        it['count'] = cap
        trimmed += 1
        gil_gain += overflow * price
    trimmed += _enforce_bag_total_slot_budget(ps, items)
    if gil_gain > 0:
        cur = data.setdefault('currencies', {})
        before = int(cur.get('gil', 0) or 0)
        after = _clamp_gil(before + gil_gain)
        cur['gil'] = after
        gil_gain = max(0, after - before)
    return trimmed, gil_gain


def install_item_stack_autosell():
    """Prevent sellable item_type=20 bag overflow by auto-selling excess beyond one stack slot (9999/99999)."""
    import player_state as ps
    import ffbe_state as fs

    cls = ps.PlayerState
    if getattr(cls.grant_item, '_jp_stack_autosell_wrapped', False):
        return

    orig_grant = cls.grant_item

    def grant_item_with_autosell(self, item_type, item_id, count: int) -> int:
        try:
            cnt_int = int(count)
        except (TypeError, ValueError):
            return orig_grant(self, item_type, item_id, count)
        if not self._mutate() or str(item_type) != '20' or cnt_int <= 0:
            return orig_grant(self, item_type, item_id, count)

        iid_str = str(item_id).strip()
        items = self._items()
        if _dedupe_type20_items(items, target_id=iid_str):
            self.dirty = True

        def _set_count(new_cnt: int) -> None:
            for it in items:
                if str(it.get('item_type')) == '20' and str(it.get('item_id') or '').strip() == iid_str:
                    it['count'] = new_cnt
                    self.dirty = True
                    return
            if new_cnt > 0:
                orig_grant(self, 20, item_id, new_cnt)

        before = int(self.item_count(20, item_id))
        total = before + cnt_int
        step = _item_slot_step(ps, item_id)
        old_slots = _item_slot_count(before, step)

        def _apply_budget_limit(desired: int) -> int:
            new_slots = _item_slot_count(desired, step)
            if new_slots <= old_slots:
                return desired
            other_slots = _bag_total_slots(ps, items, exclude_item_id=iid_str)
            if other_slots + new_slots <= _BAG_TOTAL_SLOT_SAFE_BUDGET:
                return desired
            if other_slots >= _BAG_TOTAL_SLOT_SAFE_BUDGET:
                _enforce_bag_total_slot_budget(ps, items)
                other_slots = _bag_total_slots(ps, items, exclude_item_id=iid_str)
            allowed_slots = max(0, _BAG_TOTAL_SLOT_SAFE_BUDGET - other_slots)
            capped = min(desired, allowed_slots * step)
            print(
                'JP compat: WARNING grant_item(20:%s, +%d) clamped by bag slot budget %d (other=%d, allowed=%d -> count=%d)'
                % (iid_str, cnt_int, _BAG_TOTAL_SLOT_SAFE_BUDGET, other_slots, allowed_slots, capped),
                flush=True,
            )
            return capped

        if _is_exchange_or_currency_item(ps, item_id):
            max_cap = _exchange_currency_max_cap(ps, item_id)
            target = _apply_budget_limit(min(total, max_cap))
            cur_before = int(self.item_count(20, item_id))
            if target == total and cur_before == before:
                return orig_grant(self, item_type, item_id, count)
            if target > cur_before:
                return orig_grant(self, 20, item_id, target - cur_before)
            if target < cur_before:
                _set_count(target)
            return target

        cap, price = _item_stack_cap_and_price(ps, item_id)
        if cap is None or price <= 0:
            target = _apply_budget_limit(total)
            cur_before = int(self.item_count(20, item_id))
            if target == total and cur_before == before:
                return orig_grant(self, item_type, item_id, count)
            if target > cur_before:
                return orig_grant(self, 20, item_id, target - cur_before)
            if target < cur_before:
                _set_count(target)
            return target

        target = _apply_budget_limit(min(total, cap))
        cur_before = int(self.item_count(20, item_id))
        if target == total and cur_before == before:
            return orig_grant(self, item_type, item_id, count)
        overflow = max(0, total - target)
        if target > cur_before:
            orig_grant(self, 20, item_id, target - cur_before)
        elif target < cur_before:
            _set_count(target)
        if overflow > 0:
            self.add_currency('gil', overflow * price)
            self._jp_autosold = True
            self.dirty = True
        return target

    grant_item_with_autosell._jp_stack_autosell_wrapped = True
    cls.grant_item = grant_item_with_autosell

    orig_normalise = ps._normalise

    def _normalise_with_autosell(data: dict) -> dict:
        out = orig_normalise(data)
        if isinstance(out, dict):
            try:
                trimmed, gil_gain = _trim_overflow_item_stacks(ps, out)
                if trimmed:
                    if gil_gain > 0:
                        print('JP compat: auto-sold %d overflow item stack(s) on load (+%d gil)' % (trimmed, gil_gain), flush=True)
                    else:
                        print('JP compat: clamped %d overflow item stack(s) on load' % (trimmed,), flush=True)
            except Exception as exc:  # noqa: BLE001
                print('JP compat: item stack autosell on load skipped (%r)' % (exc,), flush=True)
        return out

    ps._normalise = _normalise_with_autosell

    # Also repair an already-loaded live player save if present.
    player = getattr(fs.State, 'player', None)
    if player is not None and getattr(player, 'mode', 'live') != 'frozen':
        try:
            inv_items = (player.data.get('inventory') or {}).get('items')
            before_len = len(inv_items) if isinstance(inv_items, list) else 0
            trimmed, gil_gain = _trim_overflow_item_stacks(ps, player.data)
            after_len = len(inv_items) if isinstance(inv_items, list) else 0
            if trimmed or after_len != before_len:
                player.dirty = True
            if trimmed:
                if gil_gain > 0:
                    print('JP compat: auto-sold %d overflow item stack(s) on active save (+%d gil)' % (trimmed, gil_gain), flush=True)
                else:
                    print('JP compat: clamped %d overflow item stack(s) on active save' % (trimmed,), flush=True)
        except Exception as exc:  # noqa: BLE001
            print('JP compat: item stack autosell on active save skipped (%r)' % (exc,), flush=True)

    print('JP compat: item stack overflow auto-sell enabled (single-slot cap 9999/99999, active exchange currencies exempt up to 100 slots / 9,999,900, bag budget 6,000 slots)', flush=True)


# ============================================================================================================
# v0.2.1 GL Events, CoW Offline Economy, Vengeful 963/991, EP Milestones, GL-906/1074 & GL Challenge Evaluator
# ============================================================================================================
_GL_COW_REWARDS_CACHE = None
_GL_MILESTONES_CACHE = None
_GL_USC_MST_CACHE = None


def _load_gl_cow_rewards() -> dict:
    global _GL_COW_REWARDS_CACHE
    if _GL_COW_REWARDS_CACHE is None:
        import json as _json
        from pathlib import Path
        path = Path(__file__).resolve().parent / 'gl_cow_rewards.json'
        try:
            _GL_COW_REWARDS_CACHE = _json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _GL_COW_REWARDS_CACHE = {}
    return _GL_COW_REWARDS_CACHE


def _load_gl_event_milestones() -> dict:
    global _GL_MILESTONES_CACHE
    if _GL_MILESTONES_CACHE is None:
        import json as _json
        from pathlib import Path
        path = Path(__file__).resolve().parent / 'gl_event_milestones.json'
        try:
            _GL_MILESTONES_CACHE = _json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _GL_MILESTONES_CACHE = {}
    return _GL_MILESTONES_CACHE


def _usc_tiers_for_mission(mid_str: str) -> list:
    """Return sorted Unit Series Challenge tiers for `mid_str` (Area 963 & 991)."""
    global _GL_USC_MST_CACHE
    mid_s = str(mid_str)
    # Prefer live F_UNIT_SERIES_CHALLENGE_MST.ndjson when available, falling back to gl_event_milestones.json.
    try:
        import player_state as ps
        mst_dir = str(getattr(ps, 'MST_DIR', '') or '')
        if _GL_USC_MST_CACHE is None or _GL_USC_MST_CACHE[0] != mst_dir:
            rows = ps._load_ndjson('F_UNIT_SERIES_CHALLENGE_MST.ndjson', None).get('__rows__') or []
            by_mid = {}
            for r in rows:
                if not isinstance(r, dict):
                    continue
                m = str(r.get('qo3PECw6') or '')
                if not m or m == '0':
                    continue
                try:
                    thresh = int(r.get('Pzn5h0Ga') or 0)
                except (TypeError, ValueError):
                    continue
                rew = str(r.get('dX6cor8j') or '').strip()
                cid = str(r.get('V36ygRYs') or '')
                if thresh > 0 and rew and cid:
                    by_mid.setdefault(m, []).append({
                        'id': cid, 'threshold': thresh, 'reward': rew,
                        'label': str(r.get('G4L0YIB2') or ''),
                    })
            for m in by_mid:
                by_mid[m].sort(key=lambda x: (x['threshold'], int(x['id']) if x['id'].isdigit() else 0))
            _GL_USC_MST_CACHE = (mst_dir, by_mid)
        tiers = _GL_USC_MST_CACHE[1].get(mid_s)
        if tiers:
            return tiers
    except Exception:  # noqa: BLE001
        pass
    return list((_load_gl_event_milestones().get('unit_series_challenges') or {}).get(mid_s) or ())


def _grant_v021_reward_list(player, reward_dicts: list, force_known_materias: frozenset = frozenset()) -> list:
    """Credit creditable reward dicts into `player`, returning the list of actually granted rows."""
    if not reward_dicts or player is None or getattr(player, 'mode', '') == 'frozen':
        return []
    granted = []
    for row in reward_dicts:
        if not isinstance(row, dict) or 'kind' not in row:
            continue
        kind = int(row['kind'])
        iid = int(row.get('id', 0) or 0)
        count = int(row.get('count', 0) or 0)
        if count <= 0:
            continue
        if player._can_credit(row):
            res = player._grant_items([row])
            if res:
                granted.extend(res)
        elif kind == 22 and str(iid) in force_known_materias:
            # Explicit fallback for transferred materia (e.g. GL-906 1500000005) on unmerged test MSTs.
            player.grant_item(22, iid, count)
            granted.append({'kind': 22, 'id': iid, 'count': count})
    return granted


def _coalesce_item_rewards(rows: list) -> list:
    """Merge adjacent/duplicate simple kind-20 item rewards so bag writes and REB5tAL9 tokens stay compact."""
    by_item = {}
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        if int(r.get('kind', 0)) == 20 and set(r.keys()) <= {'kind', 'id', 'count'}:
            key = int(r['id'])
            if key in by_item:
                by_item[key]['count'] += int(r.get('count', 0) or 0)
            else:
                entry = {'kind': 20, 'id': key, 'count': int(r.get('count', 0) or 0)}
                by_item[key] = entry
                out.append(entry)
        else:
            out.append(dict(r))
    return out


def award_cow_clear_rewards(player, mid: str) -> list:
    """Grant CoW Tier 1~5 milestone rewards (x5 Xenostone, x6 Obnixus, Tier 4/5 bonuses) + repeatable drops."""
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return []
    doc = _load_gl_cow_rewards()
    m_map = doc.get('mission_to_cow') or {}
    mid_s = str(mid)
    info = m_map.get(mid_s)
    if not isinstance(info, dict):
        return []

    served_aid = str(info['served_area_id'])
    # Defensive area guard: never grant CoW rewards for a JP mission (e.g. JP Behemoth area 7100)
    # or any mission whose F_MISSION_MST area disagrees with served_area_id.
    try:
        from player_state import mission_row
        mrow = mission_row(mid_s)
        if isinstance(mrow, dict):
            m_area = str(mrow.get('uv60hgDW') or '')
            if m_area and (m_area == '7100' or m_area != served_aid):
                return []
    except Exception:  # noqa: BLE001
        pass
    tier = max(1, min(5, int(info['tier'])))
    target_level = int(info.get('target_level') or {1: 15, 2: 35, 3: 60, 4: 80, 5: 99}[tier])
    obnixus_id = str(info.get('obnixus_id') or '')
    season = (doc.get('seasons') or {}).get(served_aid) or {}
    levels = season.get('levels') or {}

    rules = doc.get('offline_balance_rule') or {}
    rule_a = rules.get('rule_a_one_time_milestones') or {}
    rule_b = rules.get('rule_b_repeatable_clear_drops') or {}
    cur_cfg = doc.get('currencies') or {}

    xeno_id = str(cur_cfg.get('xenostone_shard') or '1209001426')
    volt_id = str(cur_cfg.get('obnixus_volt') or '1209002133')
    fractal_id = str(cur_cfg.get('fractal_orb') or '1209001428')
    celestite_id = str(cur_cfg.get('high_celestite_orb') or '1209002019')
    ex_coin_id = str(cur_cfg.get('ex_coin') or '1209001380')
    daily_coin_id = str(cur_cfg.get('daily_coin') or '1209001163')
    active_ob_set = set(str(x) for x in (cur_cfg.get('obnixus_active_variants') or ()))

    xeno_mult = int(rule_a.get('xenostone_multiplier') or 5)
    ob_mult = int(rule_a.get('obnixus_multiplier_12_active_variants') or 6)
    t4_fractal_bonus = int(rule_a.get('fractal_orb_tier4_lv80_first_clear_bonus') or 1)
    t5_volt_bonus = int(rule_a.get('obnixus_volt_tier5_lv99_first_clear_bonus') or 2000)
    t5_celestite_bonus = int(rule_a.get('high_celestite_orb_tier5_lv99_first_clear_bonus') or 2)

    cow_state = player.data.setdefault('v021_cow', {})
    s_state = cow_state.setdefault(served_aid, {'rewarded_level': 0, 'first_clear_tiers': []})
    prev_level = int(s_state.get('rewarded_level') or 0)
    first_tiers = list(s_state.get('first_clear_tiers') or [])

    to_grant = []
    emblems_to_grant = []

    # 1. Rule A: One-time level milestone rewards from prev_level+1 .. target_level
    if target_level > prev_level:
        for lv in range(prev_level + 1, target_level + 1):
            ldata = levels.get(str(lv))
            if not isinstance(ldata, dict):
                continue
            for rew in ldata.get('rewards') or ():
                if not isinstance(rew, dict) or 'kind' not in rew:
                    continue
                r = dict(rew)
                k = int(r['kind'])
                iid_s = str(r.get('id', ''))
                cnt = int(r.get('count', 1) or 1)
                if k == 20 and iid_s == xeno_id:
                    r['count'] = cnt * xeno_mult
                elif k == 20 and iid_s in active_ob_set:
                    r['count'] = cnt * ob_mult
                to_grant.append(r)
            for emb in ldata.get('emblems') or ():
                emblems_to_grant.append(emb)
        s_state['rewarded_level'] = target_level

    # 2. Rule A: Tier 4 & Tier 5 one-time first-clear bonuses
    if tier not in first_tiers:
        if tier == 4 and t4_fractal_bonus > 0:
            to_grant.append({'kind': 20, 'id': int(fractal_id), 'count': t4_fractal_bonus})
        if tier == 5:
            if t5_volt_bonus > 0:
                to_grant.append({'kind': 20, 'id': int(volt_id), 'count': t5_volt_bonus})
            if t5_celestite_bonus > 0:
                to_grant.append({'kind': 20, 'id': int(celestite_id), 'count': t5_celestite_bonus})
        first_tiers.append(tier)
        s_state['first_clear_tiers'] = sorted(set(first_tiers))

    # 3. Rule B: Repeatable clear drops (Tier 1..5)
    rep_xeno = (rule_b.get('cow_tier_1_to_5_xenostone') or [100, 200, 400, 700, 1000])[tier - 1]
    rep_ob = (rule_b.get('cow_tier_1_to_5_season_obnixus') or [200, 400, 800, 1400, 2000])[tier - 1]
    rep_volt = int(rule_b.get('cow_tier_5_bonus_volt_obnixus') or 500)
    rep_ex = (rule_b.get('cow_tier_1_to_5_ex_coins') or [300, 500, 750, 1000, 1500])[tier - 1]
    rep_daily = int(rule_b.get('cow_or_vengeful_clear_daily_coins') or 5)

    if rep_xeno > 0:
        to_grant.append({'kind': 20, 'id': int(xeno_id), 'count': int(rep_xeno)})
    if rep_ob > 0 and obnixus_id.isdigit():
        to_grant.append({'kind': 20, 'id': int(obnixus_id), 'count': int(rep_ob)})
    if tier == 5 and rep_volt > 0:
        to_grant.append({'kind': 20, 'id': int(volt_id), 'count': rep_volt})
    if rep_ex > 0:
        to_grant.append({'kind': 20, 'id': int(ex_coin_id), 'count': int(rep_ex)})
    if rep_daily > 0:
        to_grant.append({'kind': 20, 'id': int(daily_coin_id), 'count': rep_daily})

    granted = _grant_v021_reward_list(player, _coalesce_item_rewards(to_grant))
    for emb in emblems_to_grant:
        try:
            if player.grant_emblem(emb):
                granted.append({'kind': 26, 'id': int(emb), 'count': 1})
        except Exception:  # noqa: BLE001
            pass
    if granted:
        player.dirty = True
    return granted


def award_special_first_clears(player, mid: str) -> list:
    """Grant one-time special GL fallback rewards (GL-906 9000405 -> 1500000005, GL-1074 GL-1066 -> Corundum)."""
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return []
    doc = _load_gl_event_milestones()
    spec_map = doc.get('special_first_clears') or {}
    entry = spec_map.get(str(mid))
    if not isinstance(entry, dict):
        return []
    claim_id = str(entry.get('id') or f'special_{mid}')
    claims = player.data.setdefault('v021_special_claims', [])
    if claim_id in claims:
        return []
    rewards = [dict(r) for r in (entry.get('rewards') or ()) if isinstance(r, dict)]
    granted = _grant_v021_reward_list(player, rewards, force_known_materias=frozenset(('1500000005',)))
    if granted:
        claims.append(claim_id)
        player.dirty = True
    return granted


def award_unit_series_challenges(player, mid: str, party_unit_ids=None) -> list:
    """Track distinct party units clearing Area 963 (Vengeful) / 991 missions and grant cumulative tiers."""
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return []
    mid_s = str(mid)
    tiers = _usc_tiers_for_mission(mid_s)
    if not tiers:
        return []

    from player_state import unit_mst
    unit_ids = []
    if party_unit_ids is not None:
        raw_mids = [str(u) for u in party_unit_ids if str(u)]
    else:
        roster_by_id = {
            str(u.get('instance_id')): u
            for u in (player.data.get('roster') or ())
            if isinstance(u, dict) and u.get('instance_id') is not None
        }
        raw_mids = []
        try:
            iids = player.party_instance_ids(mid_s) or ()
        except Exception:  # noqa: BLE001
            iids = ()
        for iid in iids:
            u = roster_by_id.get(str(iid))
            if u and u.get('master_id'):
                raw_mids.append(str(u['master_id']))
    for uid in raw_mids:
        m = unit_mst(uid) or {}
        root = str(m.get('woghJa61') or uid)
        if root:
            unit_ids.append(root)

    v_map = player.data.setdefault('vengeful_clears', {})
    state = v_map.setdefault(mid_s, {'units': [], 'claimed': []})
    seen_units = set(str(x) for x in (state.get('units') or ()))
    seen_units.update(unit_ids)
    state['units'] = sorted(seen_units)
    claimed = set(str(x) for x in (state.get('claimed') or ()))

    unique_count = len(seen_units)
    to_grant = []
    newly_claimed = []
    for tier in tiers:
        tid = str(tier.get('id') or '')
        thresh = int(tier.get('threshold') or 0)
        if not tid or tid in claimed or unique_count < thresh:
            continue
        parsed = _parse_sp_reward_string(str(tier.get('reward') or ''))
        if parsed:
            to_grant.extend(parsed)
        newly_claimed.append(tid)

    # Rule B: Area 963 (Vengeful) clears also grant +5 Daily Coins
    if mid_s.startswith('963'):
        cow_doc = _load_gl_cow_rewards()
        daily_id = int(((cow_doc.get('currencies') or {}).get('daily_coin')) or '1209001163')
        daily_amt = int(((cow_doc.get('offline_balance_rule') or {}).get('rule_b_repeatable_clear_drops') or {}).get('cow_or_vengeful_clear_daily_coins') or 5)
        if daily_amt > 0:
            to_grant.append({'kind': 20, 'id': daily_id, 'count': daily_amt})

    granted = _grant_v021_reward_list(player, _coalesce_item_rewards(to_grant))
    if newly_claimed:
        claimed.update(newly_claimed)
        state['claimed'] = sorted(claimed)
    if granted or unit_ids:
        player.dirty = True
    return granted


def _resolve_served_area_for_mission(mid_str: str) -> str:
    """Resolve served area ID for `mid_str` using F_MISSION_MST, gl_remap, or numeric prefix."""
    mid_s = str(mid_str)
    area = ''
    try:
        from player_state import mission_row
        row = mission_row(mid_s)
        if isinstance(row, dict) and row.get('uv60hgDW'):
            area = str(row['uv60hgDW'])
    except Exception:  # noqa: BLE001
        pass
    if not area:
        try:
            import jp_battle_source as _jbs
            rm = _jbs._load_gl_remap()
            orig_mid = rm['mission_new_to_orig'].get(mid_s, mid_s)
            if len(orig_mid) >= 7 and orig_mid.isdigit():
                cand_raw = orig_mid[:-4]
                area = rm['area_orig_to_new'].get(cand_raw, cand_raw)
        except Exception:  # noqa: BLE001
            pass
    if area:
        try:
            import jp_event_archive as _jea
            raw_to_served, _ = _jea.gl_area_remap()
            if area in raw_to_served and area not in _jea.gl_area_ids():
                area = raw_to_served[area]
        except Exception:  # noqa: BLE001
            pass
    return area


def award_gl_ep_milestones(player, mid: str, area_override: str | None = None) -> list:
    """Accumulate EP on non-CoW GL event clear and grant reached milestone tiers automatically."""
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return []
    doc = _load_gl_event_milestones()
    area_to_scheds = doc.get('area_to_schedules') or {}
    schedules = doc.get('schedules') or {}

    served_aid = str(area_override) if area_override else _resolve_served_area_for_mission(str(mid))
    sids = area_to_scheds.get(served_aid) or ()
    if not sids:
        return []

    ep_state = player.data.setdefault('v021_ep_progress', {})
    to_grant = []
    touched = False
    for sid in sids:
        sched = schedules.get(str(sid))
        if not isinstance(sched, dict):
            continue
        st = ep_state.setdefault(str(sid), {'points': 0, 'claimed': []})
        pts = int(st.get('points') or 0) + int(sched.get('points_per_clear') or 10000)
        st['points'] = pts
        claimed = set(str(x) for x in (st.get('claimed') or ()))
        touched = True
        for tier in sched.get('tiers') or ():
            tid = str(tier.get('id') or '')
            req_pts = int(tier.get('points') or 0)
            if not tid or tid in claimed or pts < req_pts:
                continue
            parsed = _parse_sp_reward_string(str(tier.get('reward') or ''))
            if parsed:
                to_grant.extend(parsed)
            claimed.add(tid)
        st['claimed'] = sorted(claimed)

    granted = _grant_v021_reward_list(player, _coalesce_item_rewards(to_grant))
    if granted or touched:
        player.dirty = True
    return granted


def award_daily_vortex_coins(player, mid: str) -> list:
    """Grant +10 Daily Coins on the first Vortex mission clear each device-local day."""
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return []
    today = time.strftime('%Y-%m-%d', _local(time.time()))
    if player.data.get('v021_daily_vortex_date') == today:
        return []
    is_vortex = False
    row = None
    try:
        from player_state import mission_row
        row = mission_row(str(mid))
        if isinstance(row, dict) and str(row.get('9Pb24aSy') or '') == '2':
            is_vortex = True
    except Exception:  # noqa: BLE001
        pass
    if not is_vortex:
        cow_doc = _load_gl_cow_rewards()
        cow_info = (cow_doc.get('mission_to_cow') or {}).get(str(mid))
        if isinstance(cow_info, dict):
            m_area = str(row.get('uv60hgDW') or '') if isinstance(row, dict) else ''
            expected_aid = str(cow_info.get('served_area_id') or '')
            if not m_area or (m_area != '7100' and m_area == expected_aid):
                is_vortex = True
        elif str(mid).startswith(('963', '991', '980000')):
            is_vortex = True
    if not is_vortex:
        return []
    cow_doc = _load_gl_cow_rewards()
    daily_id = int(((cow_doc.get('currencies') or {}).get('daily_coin')) or '1209001163')
    daily_amt = int(((cow_doc.get('offline_balance_rule') or {}).get('rule_b_repeatable_clear_drops') or {}).get('first_daily_vortex_clear_daily_coins') or 10)
    if daily_amt <= 0:
        return []
    granted = _grant_v021_reward_list(player, [{'kind': 20, 'id': daily_id, 'count': daily_amt}])
    if granted:
        player.data['v021_daily_vortex_date'] = today
        player.dirty = True
    return granted


def process_v021_mission_clear(player, mid: str, spec: dict, party_unit_ids=None) -> dict:
    """Run all v0.2.1 GL mission-clear rewards (CoW, GL-906/1074, Vengeful 963/991, EP, Daily Vortex) and project."""
    import copy as _copy
    from ffbe_config import RESULT_TAG
    from ffbe_state import State

    if player is None or getattr(player, 'mode', '') == 'frozen' or not mid:
        return spec

    granted = []
    granted.extend(award_cow_clear_rewards(player, str(mid)))
    granted.extend(award_special_first_clears(player, str(mid)))
    granted.extend(award_unit_series_challenges(player, str(mid), party_unit_ids=party_unit_ids))
    granted.extend(award_gl_ep_milestones(player, str(mid)))
    granted.extend(award_daily_vortex_coins(player, str(mid)))

    if not granted:
        return spec

    player.dirty = True
    State.state_dirty = True
    out = _copy.deepcopy(spec) if isinstance(spec, dict) else {}
    tokens = [
        '0@%d:%d:%d@0' % (int(r['kind']), 1 if int(r['kind']) == 50 else int(r['id']), int(r['count']))
        for r in granted
    ]
    suffix = ','.join(tokens)
    for row in out.get(RESULT_TAG) or ():
        if isinstance(row, dict):
            cur = str(row.get('REB5tAL9') or '').strip()
            row['REB5tAL9'] = (cur + ',' + suffix) if cur else suffix
    out = _project_reward_groups_to_reply(player, granted, out)
    return out


def install_gl_challenge_evaluator():
    """Ensure all GL mission challenge condition codes (incl. multi-clause code 21) are installed on ffbe_battle."""
    try:
        import ffbe_battle as fb
        import exvius_challenges as ec
        if getattr(fb.CONDITION_CHECKS.get('21'), '_jp_gl_eval_wrapped', False):
            return
        # Ensure all exvius_challenges predicates are registered
        ec.install(fb.CONDITION_CHECKS)
        # Also support multi-clause comma parameters on code '21' (special skill used), which
        # upstream exvius_challenges._evaluate handles but omitted from its `codes` tuple.
        orig_21 = fb.CONDITION_CHECKS.get('21')

        def _check_21_gl(ctx, param):
            clauses = str(param).split(',')
            if len(clauses) == 1:
                res = ec._evaluate('21', ctx, clauses[0])
                if res is not None:
                    return res
                return orig_21(ctx, param) if callable(orig_21) else None
            results = []
            for idx, clause in enumerate(clauses):
                other, sep, val = clause.partition(':')
                if idx and sep and other in fb.CONDITION_CHECKS:
                    results.append(fb.CONDITION_CHECKS[other](ctx, val))
                else:
                    results.append(ec._evaluate('21', ctx, clause))
            return None if any(r is None for r in results) else all(results)

        _check_21_gl._jp_gl_eval_wrapped = True
        fb.CONDITION_CHECKS['21'] = _check_21_gl
        # Support gl_remap unit aliases on code '36' (bring named unit in party)
        orig_36 = fb.CONDITION_CHECKS.get('36')

        def _check_36_gl(ctx, param):
            res = orig_36(ctx, param) if callable(orig_36) else None
            if res is True:
                return True
            try:
                import jp_battle_source as _jbs
                u_map = (_jbs._load_gl_remap().get('reward_by_kind') or {}).get(10) or {}
                alt = u_map.get(str(param))
                if alt and callable(orig_36):
                    alt_res = orig_36(ctx, alt)
                    if alt_res is True:
                        return True
            except Exception:  # noqa: BLE001
                pass
            return res

        _check_36_gl._jp_gl_eval_wrapped = True
        fb.CONDITION_CHECKS['36'] = _check_36_gl
    except Exception as exc:  # noqa: BLE001
        print('JP compat: GL challenge evaluator hook skipped (%r)' % (exc,), flush=True)


def backfill_cleared_mission_switches(player) -> int:
    """Retroactively turn ON type-101 clear switches for already-cleared missions (e.g. CoW / GL Story)."""
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return 0
    import player_state as ps
    cleared = (player.data.get('progress') or {}).get('cleared_missions') or ()
    if not cleared:
        return 0
    mst_dir = getattr(ps, 'MST_DIR', '')
    existing = player.switches.get('101') or set()
    sig = (len(cleared), str(cleared[-1]), len(existing), mst_dir)
    if getattr(player, '_v021_clear_sw_sig', None) == sig:
        return 0
    added = 0
    for mid in cleared:
        sw = ps.mission_open_switch(str(mid))
        if not sw:
            continue
        for raw in str(sw).split(','):
            sid = raw.strip()
            if not sid:
                continue
            pos = ps.switch_position(sid)
            if pos and str(pos[0]) == '101' and int(pos[1]) not in existing:
                player.grant_switch('101', int(pos[1]))
                existing = player.switches.get('101') or set()
                added += 1
    player._v021_clear_sw_sig = (len(cleared), str(cleared[-1]), len(existing), mst_dir)
    if added:
        player.dirty = True
    return added


def install_v021_gl_events(server):
    """Install v0.2.1 GL challenge evaluator + CoW/Vengeful/EP/GL-906/GL-1074 mission-end reward settlement."""
    import exvius_repeat as er
    import ffbe_player as fp
    import ffbe_pipeline as pl
    from ffbe_config import RESULT_TAG
    from ffbe_state import State

    install_gl_challenge_evaluator()

    # Retroactively grant type-101 clear switches for previously cleared missions before serving switches.
    for _mod in (fp, pl):
        _orig_sw = getattr(_mod, 'serve_switches', None)
        if callable(_orig_sw) and not getattr(_orig_sw, '_jp_v021_clear_sw_wrapped', False):
            def _make_sw_wrapper(_fn):
                def _serve_switches_v021(spec, reply_id=None):
                    p = fp.State.player
                    if p is not None and backfill_cleared_mission_switches(p) > 0:
                        fp.State.state_dirty = True
                    return _fn(spec, reply_id)
                _serve_switches_v021._jp_v021_clear_sw_wrapped = True
                return _serve_switches_v021
            _mod.serve_switches = _make_sw_wrapper(_orig_sw)
    if State.player is not None:
        if backfill_cleared_mission_switches(State.player) > 0:
            State.state_dirty = True

    if getattr(er.repeat_challenge_rewards, '_jp_v021_gl_wrapped', False):
        return
    orig_repeat = er.repeat_challenge_rewards

    def repeat_challenge_rewards_v021(spec, mid, plaintext):
        player = State.player
        attempt_before = (
            dict((player.data.get('exvius_repeat') or {}).get('attempt') or {})
            if player is not None else {}
        )
        out = orig_repeat(spec, mid, plaintext)
        if player is not None and isinstance(out, dict):
            attempt_after = (player.data.get('exvius_repeat') or {}).get('attempt') or {}
            if (getattr(player, 'mode', '') != 'frozen'
                    and RESULT_TAG in out
                    and mid
                    and attempt_before.get('mid') == str(mid)
                    and attempt_before.get('status') == 'pending'
                    and attempt_after.get('mid') == str(mid)
                    and attempt_after.get('status') == 'completed'
                    and attempt_after.get('cleared') is True
                    and not attempt_after.get('v021_gl_paid')):
                attempt_after['v021_gl_paid'] = True
                out = process_v021_mission_clear(player, str(mid), out)
        return out

    repeat_challenge_rewards_v021._jp_v021_gl_wrapped = True
    er.repeat_challenge_rewards = repeat_challenge_rewards_v021
    pl.repeat_challenge_rewards = repeat_challenge_rewards_v021
    print('JP compat: v0.2.1 GL events (CoW Tier 1-5 economy, Vengeful 963/991, EP milestones, GL-906/1074, GL challenges) enabled', flush=True)


def _vc_safe_int(val, default=None):
    if val in (None, ''):
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _vc_snapshot(player) -> tuple:
    if player is None or not isinstance(getattr(player, 'data', None), dict):
        return ()
    snap = []
    for c in (player.data.get('vision_cards') or ()):
        if not isinstance(c, dict):
            continue
        vc_id = str(c.get('vc_id') or '').strip()
        if not vc_id:
            continue
        uid = str(c.get('user_vc_id') or vc_id)
        snap.append((
            uid,
            vc_id,
            max(1, _vc_safe_int(c.get('level'), 1)),
            _vc_safe_int(c.get('exp')),
            _vc_safe_int(c.get('total_exp')),
            bool(c['favourite']) if 'favourite' in c else None,
        ))
    return tuple(snap)


def _next_unique_vc_id(occupied) -> str:
    import time as _t
    nums = [int(k) for k in occupied if str(k).isdigit()]
    cand = max(nums + [int(_t.time() * 1000)]) + 1
    while str(cand) in occupied:
        cand += 1
    return str(cand)


def install_vision_card_live_sync(server=None):
    """Guarantee live client sync (`4hPYneL3` + `ap9do2GX`) and unique `user_vc_id`s for all Vision Card grants."""
    import sys
    import capture_server as cs
    import exvius_actions_shops as sh
    import ffbe_pipeline as pl
    import ffbe_player as fp
    import player_state as ps

    # 1. Harden exvius_actions_shops._grant (and exvius_shop_catalogue._grant): handle non-numeric
    #    existing user_vc_id values without crashing and preserve reward `level` (e.g. EX/shop 5-field tuples).
    if not getattr(sh._grant, '_jp_vc_sync_wrapped', False):
        orig_shop_grant = sh._grant

        def _safe_shop_grant(rows):
            vc_rows = [r for r in (rows or ()) if isinstance(r, dict) and _vc_safe_int(r.get('kind'), 0) == 27]
            if not vc_rows:
                return orig_shop_grant(rows)
            other_rows = [r for r in rows if not (isinstance(r, dict) and _vc_safe_int(r.get('kind'), 0) == 27)]
            if other_rows:
                orig_shop_grant(other_rows)
            player = sh.State.player
            cards = player.data.setdefault('vision_cards', [])
            occupied = {
                str(c.get('user_vc_id'))
                for c in cards
                if isinstance(c, dict) and c.get('user_vc_id') is not None
            }
            for row in vc_rows:
                lv = max(1, _vc_safe_int(row.get('level'), 1))
                cnt = max(0, _vc_safe_int(row.get('count'), 0))
                for _ in range(cnt):
                    key = _next_unique_vc_id(occupied)
                    occupied.add(key)
                    entry = {'user_vc_id': key, 'vc_id': str(row['id']), 'level': lv}
                    if lv == 1:
                        entry['exp'] = 0
                        entry['total_exp'] = 0
                    cards.append(entry)
            player.dirty = True

        _safe_shop_grant._jp_vc_sync_wrapped = True
        sh._grant = _safe_shop_grant
        cat_mod = sys.modules.get('exvius_shop_catalogue')
        if cat_mod is None:
            try:
                import exvius_shop_catalogue as cat_mod
            except Exception:  # noqa: BLE001
                cat_mod = None
        if cat_mod is not None and hasattr(cat_mod, '_grant'):
            cat_mod._grant = _safe_shop_grant

    # 2. Prevent user_vc_id collisions in PlayerState.roll_gacha (grant_unit only checks roster IDs,
    #    so sacrificed NV IDs or batch EX/shop grants ahead of epoch-ms can collide with vision_cards).
    if not getattr(ps.PlayerState.roll_gacha, '_jp_vc_sync_wrapped', False):
        orig_roll_gacha = ps.PlayerState.roll_gacha

        def _roll_gacha_unique_vc(self, *args, **kwargs):
            vcs_before = self.data.get('vision_cards') if isinstance(getattr(self, 'data', None), dict) else None
            before_len = len(vcs_before) if isinstance(vcs_before, list) else 0
            occupied = {
                str(c.get('user_vc_id'))
                for c in (vcs_before or ())
                if isinstance(c, dict) and c.get('user_vc_id') is not None
            }
            res = orig_roll_gacha(self, *args, **kwargs)
            if not isinstance(res, dict):
                return res
            vcs = self.data.get('vision_cards') if isinstance(getattr(self, 'data', None), dict) else None
            if isinstance(vcs, list) and len(vcs) > before_len:
                nv_cards = res.get('nv_cards') if isinstance(res.get('nv_cards'), list) else []
                nv_used = set()
                all_known = occupied | {
                    str(c.get('user_vc_id'))
                    for c in vcs[before_len:]
                    if isinstance(c, dict) and c.get('user_vc_id') is not None
                }
                for card in vcs[before_len:]:
                    if not isinstance(card, dict):
                        continue
                    old_key = str(card.get('user_vc_id') or '').strip()
                    vc_id = str(card.get('vc_id') or '').strip()
                    if not old_key or old_key in occupied:
                        new_key = _next_unique_vc_id(all_known)
                        card['user_vc_id'] = new_key
                        for idx, nc in enumerate(nv_cards):
                            if idx in nv_used or not isinstance(nc, dict):
                                continue
                            if str(nc.get('user_vc_id') or '') == old_key and str(nc.get('vc_id') or '') == vc_id:
                                nc['user_vc_id'] = new_key
                                nv_used.add(idx)
                                break
                        occupied.add(new_key)
                        all_known.add(new_key)
                        self.dirty = True
                    else:
                        occupied.add(old_key)
            return res

        _roll_gacha_unique_vc._jp_vc_sync_wrapped = True
        ps.PlayerState.roll_gacha = _roll_gacha_unique_vc

    # 3. Outermost reply_pipeline delta-sync: if ANY endpoint adds or modifies player.data['vision_cards']
    #    without projecting matching 4hPYneL3 rows (e.g. daily quest, battle drop, CoW/Fortuna, field
    #    treasure, arena, or early-return apply_to_reply paths), inject non-destructive 4hPYneL3 + ap9do2GX.
    #    Preserves intentional partial 4hPYneL3 replies (e.g. vision_card_mix) when changed cards already match.
    if not getattr(cs.reply_pipeline, '_jp_vc_live_sync_wrapped', False):
        inner_pipeline = cs.reply_pipeline

        def _sync_vision_cards_live(spec, *args, **kwargs):
            before_player = fp.State.player
            before_vcs = _vc_snapshot(before_player)
            out = inner_pipeline(spec, *args, **kwargs)
            after_player = fp.State.player
            if (not isinstance(out, dict)
                    or after_player is None
                    or after_player is not before_player):
                return out
            after_vcs = _vc_snapshot(after_player)
            if after_vcs == before_vcs:
                return out
            before_set = set(before_vcs)
            changed = [e for e in after_vcs if e not in before_set]
            removed = {e[0] for e in before_vcs} - {e[0] for e in after_vcs}
            if not changed and not removed:
                return out
            need_replace_tag = bool(removed) and 'oh5yce1m' not in out and '2Xi0wuGA' not in out
            need_vc_tag = False
            if changed and not need_replace_tag and '2Xi0wuGA' not in out:
                existing_rows = out.get('4hPYneL3')
                already_synced = False
                if isinstance(existing_rows, list) and existing_rows:
                    by_uid = {}
                    for r in existing_rows:
                        if isinstance(r, dict) and r.get('gXb32xzQ'):
                            fav_raw = r.get('8zE6w9RP')
                            fav_val = bool(_vc_safe_int(fav_raw, 0)) if fav_raw not in (None, '') else None
                            by_uid[str(r['gXb32xzQ'])] = (
                                str(r.get('5giCMUd2') or ''),
                                _vc_safe_int(r.get('7wV3QZ80'), 0),
                                _vc_safe_int(r.get('B6H34Mea')),
                                _vc_safe_int(r.get('X9ABM7En')),
                                fav_val,
                            )
                    already_synced = all(by_uid.get(e[0]) == e[1:] for e in changed)
                need_vc_tag = not already_synced
            new_vc_ids = {e[1] for e in after_vcs} - {e[1] for e in before_vcs}
            need_dict_tag = bool(new_vc_ids) and 'ap9do2GX' not in out
            if not need_replace_tag and not need_vc_tag and not need_dict_tag:
                return out
            out = dict(out)
            if need_replace_tag:
                out['2Xi0wuGA'] = after_player.vision_card_rows()
            elif need_vc_tag:
                out['4hPYneL3'] = after_player.vision_card_rows()
            if need_dict_tag:
                try:
                    was_dirty = after_player.dirty
                    dgroups = dictionary_groups(after_player)
                    if 'ap9do2GX' in dgroups:
                        out['ap9do2GX'] = dgroups['ap9do2GX']
                    if not was_dirty and after_player.dirty:
                        cs.st.save_state()
                except Exception:  # noqa: BLE001
                    pass
            return out

        _sync_vision_cards_live._jp_vc_live_sync_wrapped = True
        cs.reply_pipeline = _sync_vision_cards_live
        pl.reply_pipeline = _sync_vision_cards_live
        print('JP compat: Vision Card live-sync (4hPYneL3/ap9do2GX + unique user_vc_id) enabled', flush=True)


# --- Field player character ID synchronization (`LhVz6aD2.GBjEs49R`) ---------------------------------------
# JP 11.0.0 client `UserInfoResponse::readParam` reads `LhVz6aD2[0].GBjEs49R` into `UserInfo::characterId`
# (offset +0x170; "0" normalizes to "1"). `MapManager::setPlayer` spawns `MapParty::activeCharacter` using
# `UserInfo::characterId`, and `MapScriptData::getActor()` resolves `actorType == 0` opcodes (0x07 move/warp,
# 0x0b dir, 0x0c visible, 0x46 emote, 0x09 camera) by character ID in `MapParty`. When `GBjEs49R` is never
# sent (stays "1" Rain), Season 2-4 / event `map.bin` scripts that target protagonist `12` (Lasswell 2nd),
# `18` (Raegen 2nd), `33` (3rd Fina), or `50` (4th Rain) spawn an inactive ghost at (0,0) instead of moving
# the active player -- e.g. Naturia (`13102`, `550320200.cpk` `tarzan_l`) freezes/fails to cross the vine to
# Leviathan's Shrine switch. Every emitted ID is verified against `F_CHARACTER_MST` and `map_common.cpk`.
_WORLD_DEFAULT_CHARACTER_ID = {
    '3': '12',  # Season 2 Paladia: Lasswell 2nd (ラスウェル2nd)
    '4': '33',  # Season 3 Farplane: 3rd Fina (3rdフィーナ)
    '5': '50',  # Season 4 Levonia Part 1: 4th Rain (4thレイン)
    '6': '50',  # Season 4 Levonia Part 2: 4th Rain
    '7': '50',  # Season 5 Lapis: 4th Rain
}

# World 3 (Season 2) towns whose `map.bin` scripts target Raegen 2nd (`18`) instead of Lasswell 2nd (`12`).
_TOWN_CHARACTER_ID_OVERRIDES = {
    '12104': '18',  # ドルムドリー工場都市 (550220400.cpk)
    '13101': '18',  # エスタヴィラの都 (550320100.cpk)
    '13104': '18',  # テュケの町 (550320400.cpk)
    '14201': '18',  # 灰の街アナベス (550420100.cpk)
    '14203': '18',  # イルテアの町 (550420300.cpk)
    '14204': '18',  # 失意の都ヘレスティア (550420400.cpk)
}

# Missions whose `map.bin` scripts target a specific non-default protagonist (audited across all 448
# Y4VoF8yu==2 explorations and all map.bin-bearing story/Vortex CPKs).
_MISSION_CHARACTER_ID_OVERRIDES = {
    # World 3 (Season 2) Raegen-team explorations:
    '11211706': '18',  # ジオールバリア発生施設・探索 (550210900.cpk)
    '11311506': '18',  # エネルギー変換施設・探索 (550310800.cpk)
    '11420806': '18',  # ルーンフェリア城・探索 (550410600.cpk)
    # World 2 (Vortex) event explorations authored for Lasswell 2nd (`12`):
    '7490101': '12',   # 化生のプリンセス(HARD) (749010100.cpk)
    '7490102': '12',   # 化生のプリンセス(EASY) (749010100.cpk)
    '63440101': '12',  # 化生のプリンセス・探索 (749010100.cpk)
    '7540101': '12',   # アレクサンドリア城脱出(HARD) (754010100.cpk)
    '7540102': '12',   # アレクサンドリア城脱出(EASY) (754010100.cpk)
    '7590101': '12',   # ガガゼト山・探索(HARD) (759010100.cpk)
    '7590102': '12',   # ガガゼト山・探索(EASY) (759010100.cpk)
    '7640101': '12',   # グランス城・探索(HARD) (764010100.cpk)
    '7640102': '12',   # グランス城・探索(EASY) (764010100.cpk)
    '7690101': '12',   # 大砂海ナム・エンサ・探索(HARD) (769010100.cpk)
    '7690102': '12',   # 大砂海ナム・エンサ・探索(EASY) (769010100.cpk)
    '7790101': '12',   # ニブル山・探索(HARD) (779010100.cpk)
    '7790102': '12',   # ニブル山・探索(EASY) (779010100.cpk)
    # World 2 (Vortex) event exploration authored for 3rd Fina (`33`):
    '30870101': '33',  # ルナティックパンドラ・探索HARD (3087010100.cpk)
    '30870102': '33',  # ルナティックパンドラ・探索EASY (3087010100.cpk)
}

_FIELD_CHAR_TOWN_IN = '8EYGrg76'         # TownInRequest (JcxS6A8N[0].Gh92V3Tx)
_FIELD_CHAR_TOWN_OUT = 'sJcMPy04'        # TownOutRequest (reset to "1")
_FIELD_CHAR_MISSION_START = '29JRaDbd'   # MissionStartRequest (jQsE54Iz[0].qo3PECw6)
_FIELD_CHAR_WAVE_START = 'BSq28mwY'      # MissionWaveStartRequest (jQsE54Iz[0].qo3PECw6)
_FIELD_CHAR_MISSION_CONT = 'LuCN4tU5'    # MissionContinueRequest (jQsE54Iz[0].qo3PECw6)
_FIELD_CHAR_RESOURCE_LOAD = 'jnw49dUq'   # ResourceLoad (1zTjkp5B[0].6uIYE15X / jQsE54Iz[0].qo3PECw6)


def _parse_req_dict(plaintext):
    import json as _json
    if isinstance(plaintext, dict):
        return plaintext
    if not isinstance(plaintext, str) or not plaintext:
        return {}
    try:
        obj = _json.JSONDecoder().raw_decode(plaintext.lstrip())[0]
        return obj if isinstance(obj, dict) else {}
    except (ValueError, TypeError):
        return {}


def _req_field(req: dict, group: str, key: str) -> str:
    rows = req.get(group)
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        val = rows[0].get(key)
        if val is not None:
            return str(val).strip()
    return ''


def field_character_id_for_town(town_id) -> str:
    """Return the verified `F_CHARACTER_MST.GBjEs49R` player character ID for a town (default '1')."""
    tid = str(town_id or '').strip()
    if not tid:
        return '1'
    ov = _TOWN_CHARACTER_ID_OVERRIDES.get(tid)
    if ov:
        return ov
    try:
        from player_state import _load_ndjson
        row = _load_ndjson('F_TOWN_MST.ndjson', 'Gh92V3Tx').get(tid)
        if isinstance(row, dict):
            wid = str(row.get('9Pb24aSy') or '').strip()
            return _WORLD_DEFAULT_CHARACTER_ID.get(wid, '1')
    except Exception:  # noqa: BLE001
        pass
    return '1'


def field_character_id_for_mission(mission_id) -> str:
    """Return the verified `F_CHARACTER_MST.GBjEs49R` player character ID for a mission (default '1')."""
    mid = str(mission_id or '').strip()
    if not mid:
        return '1'
    ov = _MISSION_CHARACTER_ID_OVERRIDES.get(mid)
    if ov:
        return ov
    try:
        from player_state import _load_ndjson
        row = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6').get(mid)
        if isinstance(row, dict):
            wid = str(row.get('9Pb24aSy') or '').strip()
            return _WORLD_DEFAULT_CHARACTER_ID.get(wid, '1')
    except Exception:  # noqa: BLE001
        pass
    return '1'


def _resolve_field_character_id(reply_id, plaintext=None, mid=None):
    """Determine `GBjEs49R` to inject on town/mission entry/exit/load replies, or None if not applicable."""
    rid = str(reply_id or '')
    if rid == _FIELD_CHAR_TOWN_IN:
        req = _parse_req_dict(plaintext)
        tid = _req_field(req, 'JcxS6A8N', 'Gh92V3Tx') or _req_field(req, '1zTjkp5B', '6uIYE15X')
        return field_character_id_for_town(tid)
    if rid == _FIELD_CHAR_TOWN_OUT:
        return '1'
    if rid in (_FIELD_CHAR_MISSION_START, _FIELD_CHAR_WAVE_START):
        req = _parse_req_dict(plaintext)
        mission_id = (
            str(mid or '').strip()
            or _req_field(req, 'jQsE54Iz', 'qo3PECw6')
            or _req_field(req, '1zTjkp5B', '6uIYE15X')
        )
        return field_character_id_for_mission(mission_id)
    if rid == _FIELD_CHAR_MISSION_CONT:
        req = _parse_req_dict(plaintext)
        mission_id = str(mid or '').strip() or _req_field(req, 'jQsE54Iz', 'qo3PECw6')
        if not mission_id:
            return None
        return field_character_id_for_mission(mission_id)
    if rid == _FIELD_CHAR_RESOURCE_LOAD:
        req = _parse_req_dict(plaintext)
        loc = (
            _req_field(req, '1zTjkp5B', '6uIYE15X')
            or _req_field(req, 'jQsE54Iz', 'qo3PECw6')
            or str(mid or '').strip()
        )
        if not loc:
            return None
        if loc in _TOWN_CHARACTER_ID_OVERRIDES:
            return _TOWN_CHARACTER_ID_OVERRIDES[loc]
        if loc in _MISSION_CHARACTER_ID_OVERRIDES:
            return _MISSION_CHARACTER_ID_OVERRIDES[loc]
        try:
            from player_state import _load_ndjson
            trow = _load_ndjson('F_TOWN_MST.ndjson', 'Gh92V3Tx').get(loc)
            if isinstance(trow, dict):
                return _WORLD_DEFAULT_CHARACTER_ID.get(str(trow.get('9Pb24aSy') or '').strip(), '1')
            mrow = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6').get(loc)
            if isinstance(mrow, dict):
                return _WORLD_DEFAULT_CHARACTER_ID.get(str(mrow.get('9Pb24aSy') or '').strip(), '1')
        except Exception:  # noqa: BLE001
            pass
        return None
    return None


def install_field_character_id(server=None):
    """Synchronize `LhVz6aD2[0].GBjEs49R` on TownIn/TownOut/MissionStart/MissionContinue/ResourceLoad replies."""
    import capture_server as cs
    import ffbe_pipeline as pl

    if getattr(cs.reply_pipeline, '_jp_field_char_id_wrapped', False):
        return
    inner_pipeline = cs.reply_pipeline

    def _sync_field_character_id(spec, *args, **kwargs):
        out = inner_pipeline(spec, *args, **kwargs)
        if not isinstance(out, dict) or not out:
            return out
        reply_id = kwargs.get('reply_id')
        plaintext = kwargs.get('plaintext')
        mid = kwargs.get('mid')
        if reply_id is None and len(args) >= 1:
            reply_id = args[0]
        if plaintext is None and len(args) >= 2:
            plaintext = args[1]
        if mid is None and len(args) >= 3:
            mid = args[2]
        cid = _resolve_field_character_id(reply_id, plaintext=plaintext, mid=mid)
        if not cid:
            return out
        out = dict(out)
        existing = out.get('LhVz6aD2')
        if isinstance(existing, list) and existing and isinstance(existing[0], dict):
            rows = [dict(r) if isinstance(r, dict) else r for r in existing]
            rows[0]['GBjEs49R'] = cid
            out['LhVz6aD2'] = rows
        else:
            out['LhVz6aD2'] = [{'GBjEs49R': cid}]
        return out

    _sync_field_character_id._jp_field_char_id_wrapped = True
    cs.reply_pipeline = _sync_field_character_id
    pl.reply_pipeline = _sync_field_character_id
    print(
        'JP compat: field character ID sync (GBjEs49R) enabled '
        f'(worlds={len(_WORLD_DEFAULT_CHARACTER_ID)}, town_ov={len(_TOWN_CHARACTER_ID_OVERRIDES)}, '
        f'mission_ov={len(_MISSION_CHARACTER_ID_OVERRIDES)})',
        flush=True,
    )


# --- Outermost non-empty reply safety net (prevents LocalLoad:empty_cipher / -3997) ------------------------
_FALLBACK_REFUSAL_MESSAGES = {
    'Q7jV6pno': '저장된 파티를 불러올 수 없습니다.',
    'CE98eghN': '파티를 저장할 수 없습니다.',
    'w6Z9a6tD': '구매할 수 없는 상품입니다.',
}


def install_nonempty_reply_guard(server=None):
    """Eliminate None replies across client endpoints (prevents empty_cipher -> -3997).

    In capture_server.py, `{}` already encrypts to a non-empty cipher (`json.dumps({}) == "{}"`);
    only `out is None` yields `qrVcDe48 == ""`. Intentional `{}` replies (e.g. NoticeReadUpdateRequest
    `pC3a2JWU`, SpChallengeRewardGetRequest `2G7ZVs4A`) are therefore left untouched, while `out is None`
    returns a lightweight `LhVz6aD2` + `bCf65yoK` refusal without calling `player.apply_to_reply` (no
    `B71MekS8` full-roster projection).
    """
    import capture_server as cs
    import exvius_actions as ea
    import ffbe_pipeline as pl
    import ffbe_player as fp
    import ffbe_state as fs

    # 1. Guard serve_lapis_shop (BundlePurchaseRequest w6Z9a6tD) against ValueError on empty/unknown offer.
    if hasattr(fp, 'serve_lapis_shop') and not getattr(fp.serve_lapis_shop, '_jp_safe_lapis_wrapped', False):
        _orig_lapis_shop = fp.serve_lapis_shop

        def _safe_lapis_shop(spec, reply_id, plaintext):
            try:
                return _orig_lapis_shop(spec, reply_id, plaintext)
            except ValueError as exc:
                if str(reply_id or '') == 'w6Z9a6tD':
                    fs._note(f'serve_lapis_shop refused w6Z9a6tD: {exc}')
                    out = dict(spec) if isinstance(spec, dict) else {}
                    out.setdefault('LhVz6aD2', [{}])
                    out['bCf65yoK'] = [{
                        'D8aznm56': '1',
                        '5oHZM9zK': '2',
                        'Wk1v6upb': _FALLBACK_REFUSAL_MESSAGES['w6Z9a6tD'],
                        '8o6GLMTw': '',
                    }]
                    return out
                raise

        _safe_lapis_shop._jp_safe_lapis_wrapped = True
        fp.serve_lapis_shop = _safe_lapis_shop
        if hasattr(pl, 'serve_lapis_shop'):
            pl.serve_lapis_shop = _safe_lapis_shop

    # 2. Guard exvius_actions.serve_actions when plaintext is empty/whitespace so registered handlers still run.
    if hasattr(ea, 'serve_actions') and not getattr(ea.serve_actions, '_jp_empty_pt_wrapped', False):
        _orig_serve_actions = ea.serve_actions

        def _safe_serve_actions(spec, reply_id, plaintext):
            if (plaintext is None or (isinstance(plaintext, str) and not plaintext.strip())) and ea._all_handlers().get(str(reply_id)) is not None:
                return _orig_serve_actions(spec, reply_id, '{}')
            return _orig_serve_actions(spec, reply_id, plaintext)

        _safe_serve_actions._jp_empty_pt_wrapped = True
        ea.serve_actions = _safe_serve_actions
        if hasattr(pl, 'serve_actions'):
            pl.serve_actions = _safe_serve_actions

    # 3. Outermost reply_pipeline None safety net.
    if getattr(cs.reply_pipeline, '_jp_nonempty_guard_wrapped', False):
        return
    inner_pipeline = cs.reply_pipeline

    def _nonempty_reply_pipeline(spec, *args, **kwargs):
        out = inner_pipeline(spec, *args, **kwargs)
        if out is not None:
            return out
        reply_id = kwargs.get('reply_id')
        if reply_id is None and len(args) >= 1:
            reply_id = args[0]
        rid = str(reply_id or '').strip()
        if not rid:
            return out
        fs._note(f'reply_pipeline guard: materialized refusal fallback for {rid} (was None)')
        msg = _FALLBACK_REFUSAL_MESSAGES.get(rid, '요청을 처리할 수 없습니다.')
        return {
            'LhVz6aD2': [{}],
            'bCf65yoK': [{
                'D8aznm56': '1',
                '5oHZM9zK': '2',
                'Wk1v6upb': msg,
                '8o6GLMTw': '',
            }],
        }

    _nonempty_reply_pipeline._jp_nonempty_guard_wrapped = True
    cs.reply_pipeline = _nonempty_reply_pipeline
    pl.reply_pipeline = _nonempty_reply_pipeline
    print('JP compat: outermost non-empty reply_pipeline safety net enabled', flush=True)
