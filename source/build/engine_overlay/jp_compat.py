import time

SCHEDULE_TAG, TICKER_TAG = 'NI12Hvxy', 'cT7S0ikb'
GROUP, NAME = 'zF6QIY2r', 'G4L0YIB2'
DISP_TYPE, RESET_TYPE, PERSISTENT = '8s9wNSpd', 'sa1IipR6', 'BbnAH74Z'
START, END, REWARD_LIMIT = 'VjJQ51uG', 'm8ivD4NX', '9yEe4dt6'
TAB_FLAGS = {'beginner': ('3', '0', '0'), 'permanent': ('0', '0', '0'), 'regular': ('0', '1', '0'),
             'event': ('0', '0', '1'), 'character': ('5', '0', '0')}
GROUPS = (
    [('1001', 'beginner', '초심자 퀘스트'),
     ('6005', 'beginner', '기본 미션'),
     ('9001', 'beginner', '추억의 방 미션'),
     ('91001', 'beginner', '초보자 패널 I [GL]'),
     ('91002', 'beginner', '초보자 패널 II [GL]'),
     ('91003', 'beginner', '초보자 패널 III [GL]'),
     ('91004', 'beginner', '초보자 패널 IV [GL]'),
     ('92001', 'beginner', '글로벌 콘텐츠 입문 가이드 [GL]')]
    + [('1101', 'permanent', '상급 퀘스트'), ('1201', 'permanent', '전문가 퀘스트'),
       ('4001', 'permanent', '파라미터 퀘스트'),
       ('1501', 'permanent', '시련 미션'), ('1502', 'permanent', '전투 미션'),
       ('1503', 'permanent', '어빌리티 미션'),
       ('5247', 'permanent', '시즌4 스토리 미션 1-1'), ('5269', 'permanent', '시즌4 스토리 미션 1-2'),
       ('5382', 'permanent', '시즌4 스토리 미션 2'), ('5412', 'permanent', '시즌4 스토리 미션 3'),
       ('5479', 'permanent', '시즌5 스토리 미션'), ('6001', 'permanent', '스토리 미션'),
       ('20003', 'permanent', '퀘스트 미션'),
       ('99074', 'permanent', '신뢰의 창조물 I [GL]'),
       ('99075', 'permanent', '신뢰의 창조물 II [GL]'),
       ('99013', 'permanent', '강림의 틈 재도전 [GL]'),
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
    + [(str(3000 + i), 'regular', '정기 퀘스트 %d' % i) for i in range(1, 8)]
    + [(str(7000 + i), 'event', '크로니클 배틀 미션 %d' % i) for i in range(1, 20)]
    + [('91005', 'event', '5주년 패널 I [GL]'),
       ('91006', 'event', '5주년 패널 II [GL]'),
       ('99089', 'event', '8주년 스페셜 [GL]'),
       ('92002', 'event', '이계의 결전 정복 [GL]')]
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

ROTATION_FILE = 'jp_sp_rotation.json'
ROTATION_NAME = '기간 한정 미션 %s'
_ROTATION_DOC = None
_ROTATION_ORDER = None
_ROTATION_CLOCK = None


HOME_ARENA_BADGE_KEY = 'HOME_MAINMENU_ARENA_ICON'


def _strip_home_arena_badge(rows):
    """Remove the arena HOME tile badge record so setIcon uses the home.plist atlas.

    ``merqbE18`` is a comma-joined list of ``KEY:...:file:...`` records. Any
    ``HOME_MAINMENU_ARENA_ICON`` record makes ``HomeMainMenuIcon::setIcon`` load
    the image asynchronously from ``campaign_ui.cpk``; removing it forces the
    synchronous ``resources.cpk`` ``home.plist`` frame (``homeBanner_01_blank.png``)
    fallback. Other badge records are preserved.
    """
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return rows
    rows = [dict(r) if isinstance(r, dict) else r for r in rows]
    row = rows[0]
    raw = row.get('merqbE18')
    records = [r.strip() for r in str(raw or '').split(',') if r.strip()]
    kept = [rec for rec in records if rec.split(':')[0] != HOME_ARENA_BADGE_KEY]
    if len(kept) == len(records):
        return rows
    row['merqbE18'] = ','.join(kept)
    return rows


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
    doc = _rotation_document()
    span = max(1, int(doc.get('window_days') or 3)) * 86400
    off = _utc_offset()
    index = (int(_sp_now()) + off) // span
    start = index * span - off
    return index, start, start + span


def _rotation_group_set():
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
    t = _local(time.time())
    return '%s-%d' % (time.strftime('%Y-%m-%d', t), t.tm_hour // RESET_HOURS)


def _window_bounds():
    off = _utc_offset()
    span = RESET_HOURS * 3600
    start = (int(time.time()) + off) // span * span - off
    return start, start + span


def _fmt(epoch):
    return time.strftime('%Y-%m-%d %H:%M:%S', _local(epoch))


def reset_regular(player):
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


def install_pushed_switch_fix():
    try:
        import ffbe_battle as fb
    except Exception as exc:
        print('JP compat: pushed switch fix skipped (%r)' % (exc,), flush=True)
        return
    orig = getattr(fb, 'record_pushed_switches', None)
    if not callable(orig):
        return
    if getattr(orig, '_jp_pushed_switch_wrapped', False):
        wrapper = orig
        orig = getattr(wrapper, '_jp_pushed_switch_orig', orig)
    else:
        def _record_pushed_switches_wrapped(plaintext):
            try:
                from ffbe_state import State
                player = getattr(State, 'player', None)
            except Exception:
                State = None
                player = None
            if player is None or getattr(player, 'mode', None) == 'frozen':
                return orig(plaintext)
            if not plaintext or not isinstance(plaintext, str):
                return orig(plaintext)
            import json as _json
            try:
                req = _json.JSONDecoder().raw_decode(plaintext)[0]
            except Exception:
                return orig(plaintext)
            if not isinstance(req, dict):
                return orig(plaintext)
            mission_rows = req.get('jQsE54Iz')
            if not isinstance(mission_rows, list):
                return orig(plaintext)
            parsed_rows = []
            any_switches = False
            for row in mission_rows:
                if not isinstance(row, dict):
                    continue
                row_mid = str(row.get('qo3PECw6') or '').strip()
                tokens = []
                for raw in str(row.get('dIPkNn61') or '').split(','):
                    sid = raw.strip()
                    if sid:
                        tokens.append(sid)
                parsed_rows.append((row_mid, tokens))
                if tokens:
                    any_switches = True
            if not parsed_rows or not any_switches:
                return orig(plaintext)
            pdata = getattr(player, 'data', None)
            if not isinstance(pdata, dict):
                pdata = {}
            repeat = pdata.get('exvius_repeat')
            attempt = repeat.get('attempt') if isinstance(repeat, dict) else None
            if not isinstance(attempt, dict):
                attempt = {}
            attempt_mid = str(attempt.get('mid') or '').strip()
            attempt_cleared = attempt.get('cleared') is True
            progress = pdata.get('progress')
            cleared_raw = progress.get('cleared_missions') if isinstance(progress, dict) else None
            cleared_set = {str(x).strip() for x in cleared_raw} if isinstance(cleared_raw, list) else set()
            ctx_cleared = None
            try:
                ctx_cleared = fb.mission_result_from(plaintext).get('cleared')
            except Exception:
                ctx_cleared = None

            def _snapshot():
                snap = set()
                try:
                    cur = player.switches
                except Exception:
                    cur = {}
                if isinstance(cur, dict):
                    for stype, indices in cur.items():
                        try:
                            for idx in indices or ():
                                snap.add((str(stype), int(idx)))
                        except (TypeError, ValueError):
                            continue
                return snap

            try:
                orig(plaintext)
            except Exception:
                pass
            try:
                from player_state import switch_position
                try:
                    from exvius_field_treasures import catalogue
                    chest_switches = {str(r['switch']) for r in catalogue().values()}
                except Exception as exc:
                    print('JP compat: pushed MissionEnd switch supplement aborted (%r)' % (exc,), flush=True)
                    return
                after = _snapshot()
                added = False
                dropped_mids = []
                dropped_waves = []
                dropped_switches = []
                for row_mid, tokens in parsed_rows:
                    if not tokens:
                        continue
                    try:
                        waves = fb.mission_wave_count(row_mid)
                    except Exception:
                        waves = None
                    if waves != 0 and ctx_cleared is False:
                        allowed = False
                    elif row_mid and row_mid in cleared_set:
                        allowed = True
                    elif waves == 0:
                        allowed = True
                    elif row_mid and row_mid == attempt_mid and attempt_cleared:
                        allowed = True
                    else:
                        allowed = False
                    if not allowed:
                        if row_mid:
                            dropped_mids.append(row_mid)
                        dropped_waves.append(waves)
                        for sid in tokens:
                            if sid not in dropped_switches:
                                dropped_switches.append(sid)
                        continue
                    for sid in tokens:
                        if sid in chest_switches:
                            continue
                        try:
                            pos = switch_position(sid)
                        except Exception:
                            pos = None
                        if not pos:
                            print('    record_pushed_switches: %s has no F_SWITCH_MST row -- cannot place its bit' % sid, flush=True)
                            continue
                        stype, idx = str(pos[0]), int(pos[1])
                        if (stype, idx) in after:
                            continue
                        try:
                            bucket = player.switches.setdefault(stype, set())
                        except Exception:
                            continue
                        if isinstance(bucket, set):
                            if idx in bucket:
                                after.add((stype, idx))
                                continue
                            bucket.add(idx)
                        elif isinstance(bucket, list):
                            if idx in bucket:
                                after.add((stype, idx))
                                continue
                            bucket.append(idx)
                        else:
                            continue
                        after.add((stype, idx))
                        added = True
                        print('    switch: client granted %s -> recorded (type %s index %s)' % (sid, stype, idx), flush=True)
                if added and State is not None:
                    State.state_dirty = True
                if dropped_switches:
                    shown = dropped_switches[:8]
                    suffix = ' (+%d more)' % (len(dropped_switches) - 8) if len(dropped_switches) > 8 else ''
                    print('JP compat: pushed MissionEnd switch row(s) dropped: qo3PECw6=%s, attempt_mid=%s, attempt_status=%s, attempt_cleared=%s, normal_rewards_recorded=%s, waves=%s, ctx_cleared=%s, switches=%s%s' % (','.join(dropped_mids), attempt_mid, attempt.get('status'), attempt_cleared, attempt.get('normal_rewards_recorded'), ','.join(str(w) for w in dropped_waves), ctx_cleared, ','.join(shown), suffix), flush=True)
            except Exception as exc:
                print('JP compat: pushed MissionEnd switch supplement aborted (%r)' % (exc,), flush=True)
                return

        _record_pushed_switches_wrapped._jp_pushed_switch_wrapped = True
        _record_pushed_switches_wrapped._jp_pushed_switch_orig = orig
        wrapper = _record_pushed_switches_wrapped
        print('JP compat: pushed MissionEnd switch gate enabled', flush=True)
    fb.record_pushed_switches = wrapper
    try:
        import ffbe_pipeline as pl
    except Exception:
        pl = None
    if pl is not None and getattr(pl, 'record_pushed_switches', None) is not wrapper:
        if not getattr(getattr(pl, 'record_pushed_switches', None), '_jp_pushed_switch_wrapped', False):
            pl.record_pushed_switches = wrapper


_COW_GAMBIT_MASTER_SPECS = (
    ('PCm9K3no', 'yFr6Kj3P', 'ai_rows', '8a6gAwN9'),
    ('B9K8ULHc', 'p6iXmLh4', 'skill_set_rows', 'A5x02C6a'),
    ('sd1a2bPL', 'GP2Y87Xt', 'field_effect_rows', 'Kj4V1iGe'),
)
_COW_DAT_IV = b'dZMjkk8gFDzKHlsx'


def _cow_dat_decrypt_layer(line, key):
    import base64 as _b64
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    raw_key = key.encode('utf-8')[:16]
    k = raw_key + b'\x00' * (16 - len(raw_key))
    data = _b64.b64decode(line.strip(), validate=True)
    dec = Cipher(algorithms.AES(k), modes.CBC(_COW_DAT_IV)).decryptor()
    out = dec.update(data) + dec.finalize()
    if not out or not 1 <= out[-1] <= 16 or out[-out[-1]:] != bytes([out[-1]]) * out[-1]:
        raise ValueError('bad PKCS7 padding')
    return out[:-out[-1]]


def _cow_dat_decode_row(line, key):
    import json as _json
    raw = _cow_dat_decrypt_layer(line, key)
    for _ in range(3):
        try:
            obj = _json.loads(raw.decode('utf-8'))
            return obj if isinstance(obj, dict) else None
        except (UnicodeDecodeError, ValueError):
            pad = raw[-1] if raw else 0
            if not 1 <= pad <= 16 or raw[-pad:] != bytes([pad]) * pad:
                return None
            raw = raw[:-pad]
    return None


def _cow_dat_encrypt_row(row, key, double_pad):
    import base64 as _b64
    import json as _json
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    raw_key = key.encode('utf-8')[:16]
    k = raw_key + b'\x00' * (16 - len(raw_key))
    plain = _json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    pad = 16 - (len(plain) % 16)
    data = plain + bytes([pad]) * pad
    if double_pad:
        data += bytes([0x10]) * 16
    enc = Cipher(algorithms.AES(k), modes.CBC(_COW_DAT_IV)).encryptor()
    return _b64.b64encode(enc.update(data) + enc.finalize()).decode('ascii')


def install_cow_gambit_ai_master(server):
    """Append missing CoW Type 7 gambit AI / skill-set rows to runtime master .dat files.

    The v0.2.1 master pack predates Type 7 gambit AI references (port_gl_events now adds them
    for future packs). Existing installations get the rows injected once at startup, with a
    lightweight stamp fast-path so unchanged masters skip decryption/scanning on later boots.
    """
    import hashlib as _hashlib
    import json as _json
    from pathlib import Path
    try:
        import jp_battle_source as _jbs
        import jp_korean as _jk
    except Exception:  # noqa: BLE001
        return 0
    data = _jbs._load_cow_gambit_ai() if callable(getattr(_jbs, '_load_cow_gambit_ai', None)) else {}
    if not isinstance(data, dict) or not data:
        return 0
    native_files = _jk._resolve_native_files(server)
    if native_files is None:
        return 0
    native_files = Path(native_files)
    dirs = (
        native_files / 'res' / 'mst',
        native_files / 'ffbe' / 'mst_ko',
        native_files / 'ffbe' / 'mst',
        native_files,
    )
    bundle_sha = _hashlib.sha256(
        _json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()

    prepared = []
    all_targets = []
    for token, key, payload_key, id_field in _COW_GAMBIT_MASTER_SPECS:
        payload = data.get(payload_key)
        wanted = []
        if isinstance(payload, dict):
            for val in payload.values():
                if isinstance(val, dict):
                    wanted.append(val)
                elif isinstance(val, list):
                    wanted.extend(r for r in val if isinstance(r, dict))
        elif isinstance(payload, list):
            wanted = [r for r in payload if isinstance(r, dict)]
        wanted = [r for r in wanted if str(r.get(id_field) or '')]
        if not wanted:
            continue
        targets = []
        seen = set()
        for folder in dirs:
            if not folder.is_dir():
                continue
            for p in sorted(folder.glob('Ver*_' + token + '.dat')):
                rp = str(p.resolve())
                if rp not in seen:
                    seen.add(rp)
                    targets.append(p)
        if not targets:
            continue
        prepared.append((token, key, id_field, wanted, targets))
        all_targets.extend(targets)

    if not prepared:
        return 0

    stamp_dir = None
    for candidate in dirs:
        if candidate.is_dir():
            stamp_dir = candidate
            break
    if stamp_dir is None:
        return 0
    stamp_path = stamp_dir / '.cow_gambit_ai_stamp.json'

    def _target_stats():
        stats = {}
        for target in all_targets:
            try:
                st = target.stat()
            except OSError:
                return None
            stats[str(target.resolve())] = [st.st_size, st.st_mtime_ns]
        return stats

    current_stats = _target_stats()
    if current_stats is not None:
        try:
            stamp = _json.loads(stamp_path.read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError):
            stamp = None
        if (
            isinstance(stamp, dict)
            and stamp.get('bundle_sha256') == bundle_sha
            and stamp.get('files') == current_stats
        ):
            return 0

    total = 0
    all_ok = True
    for token, key, id_field, wanted, targets in prepared:
        token_additions = 0
        wrote = 0
        for target in targets:
            try:
                raw_bytes = target.read_bytes()
                eol = b'\r\n' if b'\r\n' in raw_bytes else b'\n'
                raw = raw_bytes.decode('ascii')
            except (OSError, UnicodeDecodeError):
                all_ok = False
                continue
            lines = [ln for ln in raw.splitlines() if ln.strip()]
            if not lines:
                continue
            try:
                first_inner = _cow_dat_decrypt_layer(lines[0], key)
                pad = first_inner[-1] if first_inner else 0
                double_pad = bool(first_inner) and 1 <= pad <= 16 and first_inner[-pad:] == bytes([pad]) * pad
            except Exception:  # noqa: BLE001
                double_pad = False
            existing_ids = set()
            for ln in lines:
                try:
                    row = _cow_dat_decode_row(ln, key)
                except Exception:  # noqa: BLE001
                    continue
                if isinstance(row, dict):
                    rid = str(row.get(id_field) or '')
                    if rid:
                        existing_ids.add(rid)
            additions = [
                dict(r) for r in wanted
                if str(r.get(id_field) or '') not in existing_ids
            ]
            if not additions:
                continue
            try:
                new_lines = [_cow_dat_encrypt_row(r, key, double_pad) for r in additions]
            except Exception as exc:  # noqa: BLE001
                all_ok = False
                print('JP compat: cow gambit master encrypt skipped (%r)' % (exc,), flush=True)
                continue
            out_bytes = eol.join(ln.encode('ascii') for ln in lines + new_lines) + eol
            try:
                _jk._write_dat_atomic(target, out_bytes)
                _jk._unlink_index_files(native_files, token, target.name)
                wrote += 1
                token_additions = max(token_additions, len(additions))
            except OSError as exc:
                all_ok = False
                print('JP compat: cow gambit master write failed %s (%r)' % (target.name, exc), flush=True)
        if wrote:
            total += token_additions
            _jk._LAST_MST_SCAN_SIG.pop(str(native_files.resolve()), None)
            print(
                'JP compat: cow gambit AI master injected token=%s rows=%d files=%d'
                % (token, token_additions, wrote),
                flush=True,
            )
    if all_ok:
        final_stats = _target_stats()
        if final_stats is not None:
            try:
                stamp = {'bundle_sha256': bundle_sha, 'files': final_stats}
                _jk._write_dat_atomic(
                    stamp_path,
                    (_json.dumps(stamp, sort_keys=True) + '\n').encode('utf-8'),
                )
            except OSError:
                pass
    else:
        try:
            stamp_path.unlink(missing_ok=True)
        except OSError:
            pass
    return total


def install(server):
    if id(server) in _INSTALLED_SERVERS:
        return
    _INSTALLED_SERVERS.add(id(server))
    try:
        install_fast_save_state(server)
    except Exception as _exc:
        print(f'JP compat: install_fast_save_state skipped ({_exc!r})', flush=True)
    try:
        install_release_request_optimizations(server)
    except Exception as _exc:
        print(f'JP compat: install_release_request_optimizations skipped ({_exc!r})', flush=True)
    try:
        from jp_fast_index import install_sqlite_ndjson_hook
        install_sqlite_ndjson_hook()
    except Exception as _exc:
        print(f'JP compat: install_sqlite_ndjson_hook skipped ({_exc!r})', flush=True)
    import ffbe_player as fp
    import ffbe_pipeline as pl
    flags = {g: TAB_FLAGS[tab] for g, tab, _ in GROUPS}
    names = {g: n for g, _, n in GROUPS}
    v021_overlay = _v021_sp_challenge_overlay()

    # The engine builds both dictionaries in-place. Serialize only those
    # builders so a simultaneous home request cannot observe partial data.
    import threading
    from functools import wraps
    _quest_lock = threading.RLock()

    def _master_builder(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            with _quest_lock:
                return fn(*args, **kwargs)
        return wrapped

    _sp_tables_cache = {}
    _orig_sp_challenge_tables = fp.sp_challenge_tables

    @_master_builder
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

    _orig_quest_index = fp._quest_index
    _v021_index_applied = [False]

    @_master_builder
    def _v021_quest_index():
        idx = _orig_quest_index()
        if not _v021_index_applied[0]:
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
        elif gid in rot:
            row[DISP_TYPE], row[RESET_TYPE], row[PERSISTENT] = TAB_FLAGS['event']
        if gid in REGULAR:
            row[START], row[END], row[REWARD_LIMIT] = w_start_s, w_end_s, w_end_s
        elif gid in rot:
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
                    for r in rewards:
                        if r not in creditable:
                            _mail_orphan_reward(player, r)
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
        reset_regular(fp.State.player)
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
    install_pushed_switch_fix()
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
        install_cow_gambit_ai_master(server)
    except Exception as exc:  # noqa: BLE001
        print('JP compat: cow gambit AI master injection skipped (%r)' % (exc,), flush=True)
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
    import jp_seal_room
    jp_seal_room.install(server)
    import jp_survival
    jp_survival.install(server)
    import jp_story_scene
    jp_story_scene.install(server)
    install_rm_modes(server)
    try:
        import jp_unit_fixes
        jp_unit_fixes.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP unit fixes NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_missing_handlers
        jp_missing_handlers.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP missing handlers NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_unit_refusals
        jp_unit_refusals.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP unit refusals NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_multi_lb
        jp_multi_lb.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP multi-LB NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_battle_growth
        jp_battle_growth.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP battle growth NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_repeat_end
        jp_repeat_end.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP repeat-end NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_equip_grow
        jp_equip_grow.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP equip-grow NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_friends
        jp_friends.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP friends NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_explore
        jp_explore.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP explore NOT installed (%r)' % (exc,), flush=True)
    try:
        import jp_home_features
        jp_home_features.install(server)
    except Exception as exc:  # noqa: BLE001
        print('JP home features NOT installed (%r)' % (exc,), flush=True)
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
            out['QB47tpMF'] = _strip_home_arena_badge(rows)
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
        except Exception:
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
            return orig(spec, plaintext)
        out = dict(spec) if isinstance(spec, dict) else {}
        out.update(latest)
        out[mix_tag] = replies
        print('JP compat: unit mix fused %d/%d row(s) from one request' % (fused, len(rows)), flush=True)
        return out

    fp.serve_unit_mix = serve_unit_mix
    pl.serve_unit_mix = serve_unit_mix
    print('JP compat: unit fusion handles every row of a batch request', flush=True)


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
_PLACE = {}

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
_SIX_REALMS_MIDS = ('11720101', '11720201', '11720301', '11720401', '11720501', '11720601')
_SIX_REALMS_MID_SET = frozenset(_SIX_REALMS_MIDS)
_SIX_REALMS_TEMPLE_MIDS = ('11720701', '11720702', '11720703')
_SIX_REALMS_ALL_MIDS = frozenset(_SIX_REALMS_MIDS + _SIX_REALMS_TEMPLE_MIDS)

_BLUE_ORB_EXPLORATION_MIDS = frozenset((
    '15999902', '21010101', '21010102', '21010103', '21010104', '21010202',
))


def _scenario_drop_row(ja07xgLF: str, battle_group: str, monster_id: str, drop_csv: str, order: str = '1') -> dict:
    return {
        'ja07xgLF': ja07xgLF,
        '2fY1IomW': battle_group,
        'Z0EN6jSh': str(order),
        'xqartN26': monster_id,
        '6Yc4RkdM': '1',
        '9BetM2Ds': drop_csv,
        'MZn8LC6H': '',
        'g4voc2Aw': '',
        'Vf5DGw07': '',
    }


_BLUE_ORB_SCENARIO_DROPS = (
    _scenario_drop_row('15999902', '159999021', '403201103', '20:360005400:20:100'),
    _scenario_drop_row('22010102', '210104020', '302161001', '20:360005400:20:100'),
    *(_scenario_drop_row(str(jid), '210102014', '312055000', '20:360005400:20:100') for jid in range(21010112, 21010117)),
    _scenario_drop_row('21010207', '210101015', '406054001', '20:360005400:20:100'),
    _scenario_drop_row('21010304', '210103014', '307217000', '20:360005400:20:100'),
    *(_scenario_drop_row(str(jid), '210104010', '401233000', '20:360005400:20:100') for jid in (21010416, *range(21010461, 21010467))),
    *(_scenario_drop_row(str(jid), '210104011', '401238000', '20:360005400:20:100') for jid in (21010417, *range(21010467, 21010473))),
    *(_scenario_drop_row(str(jid), '210104009', '401235000', '20:360005400:20:100') for jid in (21010418, *range(21010473, 21010479))),
)


def _clear_dragon_king_ephemeral_switches(player):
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


LEGACY_VC_REMAP = {'401011601': '401020801', '401011701': '401020901'}


def _legacy_vc(vc_id):
    new = LEGACY_VC_REMAP.get(str(vc_id))
    if new is None:
        return vc_id
    return int(new) if isinstance(vc_id, int) else new


def remap_legacy_vc_text(text):
    import re as _re
    return _re.sub(
        r'(^|,)(\s*27:)(\d+)(?=[:,\s]|$)',
        lambda m: m.group(1) + m.group(2) + str(_legacy_vc(m.group(3))),
        str(text or ''),
    )


def _remap_legacy_vc_rows(items):
    for it in items or ():
        if isinstance(it, dict) and str(it.get('kind')) == '27' and str(it.get('id')) in LEGACY_VC_REMAP:
            it['id'] = _legacy_vc(it['id'])


def migrate_legacy_vc(player):
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        return 0
    n = 0
    for row in (data.get('vision_cards') or ()):
        if isinstance(row, dict) and str(row.get('vc_id')) in LEGACY_VC_REMAP:
            row['vc_id'] = _legacy_vc(row['vc_id'])
            n += 1
    for mail in (data.get('mailbox') or ()):
        for it in ((mail.get('items') if isinstance(mail, dict) else None) or ()):
            if isinstance(it, dict) and str(it.get('item_type')) == '27' and str(it.get('item_id')) in LEGACY_VC_REMAP:
                it['item_id'] = _legacy_vc(it['item_id'])
                n += 1
    if n:
        player.dirty = True
    return n


def install_legacy_vc_remap(player=None):
    import player_state as _ps

    cls = _ps.PlayerState
    if not getattr(cls.vision_card_rows, '_jp_vc_legacy_wrapped', False):
        orig_rows = cls.vision_card_rows

        def vision_card_rows(self, *args, **kwargs):
            migrate_legacy_vc(self)
            return orig_rows(self, *args, **kwargs)

        vision_card_rows._jp_vc_legacy_wrapped = True
        cls.vision_card_rows = vision_card_rows
    for name in ('_grant_items', '_can_credit'):
        orig = getattr(cls, name)
        if getattr(orig, '_jp_vc_legacy_wrapped', False):
            continue

        def wrapped(self, arg, _orig=orig):
            _remap_legacy_vc_rows(arg if isinstance(arg, (list, tuple)) else [arg])
            return _orig(self, arg)

        wrapped._jp_vc_legacy_wrapped = True
        setattr(cls, name, wrapped)
    if not getattr(cls.load, '_jp_vc_legacy_wrapped', False):
        orig_load = cls.load.__func__

        def load_with_vc_remap(klass, *args, **kwargs):
            loaded = orig_load(klass, *args, **kwargs)
            if migrate_legacy_vc(loaded):
                print('JP compat: remapped legacy Vision Card ids on save load', flush=True)
            return loaded

        load_with_vc_remap._jp_vc_legacy_wrapped = True
        cls.load = classmethod(load_with_vc_remap)
    import exvius_rewards as _er
    if not getattr(_er.parse, '_jp_vc_legacy_wrapped', False):
        orig_parse = _er.parse

        def parse(raw):
            return orig_parse(remap_legacy_vc_text(raw))

        parse._jp_vc_legacy_wrapped = True
        _er.parse = parse
    if player is not None:
        migrate_legacy_vc(player)


def install_jp_nv_vision_card_guard(server=None):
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
    install_legacy_vc_remap(player)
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
    try:
        with open(os.path.join(here, 'jp_field_treasure_ghosts.json'), encoding='utf-8') as fh:
            _ghost_ids = [str(x) for x in (_json.load(fh).get('ghost_row_ids') or [])]
    except (OSError, ValueError, AttributeError, TypeError):
        _ghost_ids = []
    _ghost_hit = [g for g in _ghost_ids if cat_init.pop(g, None) is not None]
    if _ghost_hit:
        print(f'JP compat: dropped {len(_ghost_hit)} ghost field treasure(s)', flush=True)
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
            _is_me_req = _is_map_event_request(plaintext, req_loc or None)
            if _is_me_req:
                pass
            elif _rid_s == 'BSq28mwY' and (req_loc in _DRAGON_KING_MID_SET or _att_mid in _DRAGON_KING_MID_SET):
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
        loc, files = _extract_request_loc_and_cpks(plaintext, with_ext=False)
        cat = ft.catalogue()
        if loc in _DRAGON_KING_MID_SET and not _is_map_event_request(plaintext, loc):
            keep = set(dk_treasures) & set(cat)
        else:
            keep = {iid for iid, row in cat.items() if belongs(row, loc, files)}
            if len(loc) in (7, 8):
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
                    if (
                        (isinstance(_rm_st, dict) and (_rm_st.get('active') or _rm_st.get('run')))
                        or (isinstance(_parade_st, dict) and _parade_st.get('active'))
                    ):
                        return res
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

    import ffbe_battle as fb
    from ffbe_config import SWITCH_TYPE_FIELD, SWITCH_BITS_FIELD, SWITCH_CONTAINER_MIN
    from player_state import switch_position
    original_switches = pl.serve_switches
    scoped = ('400', '410', '500')

    def _chest_owners(iid, row):
        owners = {str(row['mission'])} if row.get('mission') else set(map(str, row.get('missions') or []))
        if len(iid) in (9, 10) and iid[:-2] in owners:
            return {iid[:-2]}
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
        if (reply_id == RESOURCE_LOAD and isinstance(out, dict)
                and not _is_map_event_request(plaintext)):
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


STORY_LOCKED = ('10005001',)
STORY_PREREQ = {'10005001': '10004001'}
RANK_SWITCHES = (('10333000', 108),)


def _rank_switch_bits(player):
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return {}
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        return {}
    rank = data.get('rank')
    if not isinstance(rank, dict):
        return {}
    level = rank.get('level')
    if isinstance(level, bool) or level is None:
        return {}
    try:
        level_value = int(level)
    except (TypeError, ValueError, OverflowError):
        return {}
    if level_value < 0:
        return {}
    try:
        from player_state import switch_position
    except Exception:
        return {}
    bits = {}
    for sid, need in RANK_SWITCHES:
        if level_value < need:
            continue
        try:
            pos = switch_position(sid)
        except Exception:
            continue
        if not pos:
            continue
        try:
            stype = str(pos[0])
            index = int(pos[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if not stype or index < 0:
            continue
        bits.setdefault(stype, set()).add(index)
    return bits
STORY_RECIPE_GRANTS = (
    ('901000500', '1110703', ('10010300', '10010002')),
)


def sync_story_recipes(player):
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


STORY_UNIT_JOINS = (
    ('1120704', ('100000302',)),
    ('1210701', ('100000503',)),
    ('1310805', ('100000403',)),
    ('1410806', ('100000703',)),
    ('1425105', ('100000603',)),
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
                        return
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
        if p is not None and hasattr(p, 'add_volatile_switches'):
            try:
                rank_bits = _rank_switch_bits(p)
                if rank_bits:
                    p.add_volatile_switches(rank_bits)
            except Exception as exc:
                print('JP compat: rank switch injection skipped (%r)' % (exc,), flush=True)
        tls.in_serve_switches = getattr(tls, 'in_serve_switches', 0) + 1
        try:
            return original(spec, reply_id)
        finally:
            tls.in_serve_switches -= 1

    fp.serve_switches = serve_switches
    pl.serve_switches = serve_switches
    p = getattr(getattr(server, 'State', None), 'player', None) or fp.State.player
    cleared = []
    granted_recipes = []
    synced_story = []
    synced_boundary = []
    if p is not None:
        for sid, pos in locked.items():
            pre = switch_position(STORY_PREREQ[sid])
            if pos and pre and pos[1] in p.switches.get(pos[0], set()) and pre[1] not in p.switches.get(pre[0], set()):
                p.switches[pos[0]].discard(pos[1]); p.dirty = True; cleared.append(sid)
        granted_recipes = sync_story_recipes(p)
        def _pending_snapshot(player):
            pdata = getattr(player, 'data', None)
            raw = pdata.get(STORY_MAP_EVENT_PENDING_KEY) if isinstance(pdata, dict) else None
            if not isinstance(raw, dict):
                return {'__raw__': raw} if raw is not None else {}
            return {k: dict(v) if isinstance(v, dict) else v for k, v in raw.items()}

        pending_before = _pending_snapshot(p)
        try:
            synced_story = _sync_story_map_event_switches(p)
        except Exception as exc:
            print('JP compat: story map-event switch sync skipped (%r)' % (exc,), flush=True)
            synced_story = []
        try:
            synced_boundary = _sync_story_sub_boundary_switches(p)
        except Exception as exc:
            print('JP compat: story sub boundary switch sync skipped (%r)' % (exc,), flush=True)
            synced_boundary = []
        pending_after = _pending_snapshot(p)
        state_file = getattr(getattr(server, 'st', None), 'STATE_FILE', None)
        if (cleared or granted_recipes or synced_story or synced_boundary or pending_before != pending_after) and state_file:
            p.save(state_file, force=True)
    print('JP compat: story switch %s not pre-granted (Vortex), cleared from save: %s; story recipes granted: %s; story map-event switches synced: %s; story sub boundary switches synced: %s'
          % (','.join(STORY_LOCKED), ','.join(cleared) or '-', ','.join(granted_recipes) or '-', ','.join(synced_story) or '-', ','.join(synced_boundary) or '-'), flush=True)


QUEST_SUB_TAGS = {'hQKAwj18': 'XoPQ5Rs3', 'JG96kr5C': 'mk5fza4r'}


def _set_player_switches(player, switch_ids):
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


STORY_MAP_EVENT_SYNC_PAIRS = (('10313500', '10313002'), ('20530002', '10313004'))
STORY_MAP_EVENT_SYNC_REQ_TYPES = {'10313500': '101', '20530002': '201'}
STORY_MAP_EVENT_EVIDENCE_MISSIONS = {
    '10313002': ('11710801', '11710506'),
    '10313004': ('11720101', '11720201', '11720301', '11720401', '11720501', '11720601', '11720701', '11720702', '11720703'),
}
STORY_MAP_EVENT_EVIDENCE_SWITCHES = {
    '10313002': ('10314001', '10314002'),
    '10313004': ('10333001',),
}
STORY_MAP_EVENT_PENDING_KEY = 'jp_story_map_event_pending'
STORY_MAP_EVENT_PENDING_MIN_AGE = 24 * 3600


STORY_SUB_BOUNDARY_RULES = (
# Same-dungeon F_STORY_SUB_MST segment boundaries: grant switch is not held by any
# mission (dIPkNn61) but gates the next segment. Grant it only after every story
# mission of the dungeon is cleared and the required switch is already set.
# (required_switch, grant_switch, required_missions) - derived from mst_decoded,
# digest/jump (closed-marker) missions are never required anchors.
    ('10087600', '10087006', ('1410801', '1410802', '1410803', '1410804', '1410805', '1410806', '1410807')),
    ('10124002', '10124004', ('1610801', '1610802', '1610803', '1610804', '1610805', '1610806')),
    ('10132002', '10132004', ('1620801', '1620802', '1620803', '1620804', '1620805', '1620806')),
    ('10143002', '10143004', ('1710801', '1710802', '1710803', '1710804', '1710805', '1710806')),
    ('10152500', '10152004', ('1810801', '1810802', '1810803', '1810804', '1810805')),
    ('10203500', '10203003', ('11310701', '11310702', '11310703', '11310704', '11310705')),
    ('10308003', '10308004', ('11621401', '11621402')),
    ('10316004', '10316005', ('11710701', '11710702', '11710703', '11710704', '11710705')),
    ('10324001', '10324002', ('11711501', '11711502', '11711503', '11711504', '11711505')),
    ('10344002', '10344003', ('11712001', '11712002', '11712003', '11712004', '11712005')),
    ('10349006', '10349007', ('11712501', '11712502', '11712503', '11712504', '11712505', '11712506')),
    ('10357002', '10357003', ('11120801',)),
    ('10364003', '10364004', ('11130701', '11130702', '11130703', '11130704', '11130705')),
    ('10376001', '10376002', ('11810701', '11810702', '11810703')),
    ('10384003', '10384004', ('12110701', '12110702', '12110703', '12110704', '12110705')),
    ('10391002', '10391003', ('12101401', '12101402', '12101403', '12101404', '12101405')),
    ('10460002', '10460003', ('12200701', '12200702', '12200703', '12200704', '12200705')),
    ('10540003', '10540004', ('12211401', '12211402', '12211403', '12211404', '12211405')),
    ('10610002', '10610003', ('12310701', '12310702', '12310703')),
    ('10760002', '10760003', ('12410801', '12410802', '12410803', '12410804')),
    ('10830501', '10830502', ('12411501', '12411502', '12411503', '12411504', '12411505')),
    ('10910004', '10910007', ('12510701', '12510702')),
    ('10980501', '10980601', ('12511401', '12511402', '12511403', '12511404', '12511405')),
    ('11060401', '11060501', ('12512001', '12512002', '12512003', '12512004')),
    ('11130401', '11130601', ('12610701', '12610702', '12610703', '12610704', '12610705')),
    ('11137501', '11137701', ('12611401', '12611402', '12611403', '12611404', '12611405', '12611406')),
    ('11146501', '11146601', ('12710701', '12710702', '12710703', '12710704', '12710705')),
    ('11153501', '11153601', ('12711401', '12711402', '12711403', '12711404', '12711405', '12711406')),
    ('11160501', '11160502', ('12712101', '12712102', '12712103', '12712104', '12712105')),
    ('11167501', '11167502', ('12810701', '12810702', '12810703', '12810704', '12810705')),
    ('11174501', '11174502', ('12811401', '12811402', '12811403', '12811404', '12811405')),
    ('11181501', '11181502', ('12910701', '12910702', '12910703', '12910704', '12910705')),
    ('11188501', '11188502', ('12911401', '12911402', '12911403', '12911404', '12911405')),
    ('11195501', '11195701', ('13010701', '13010702', '13010703', '13010704', '13010705', '13010706', '13010707')),
    ('11210301', '11210501', ('14011001', '14011002', '14011003')),
    ('11217301', '11217601', ('14011901', '14011902', '14011903')),
    ('11224301', '11224401', ('14013101', '14013102', '14013103')),
    ('11277301', '11279001', ('14017301', '14017302', '14017303')),
    ('11290101', '11290301', ('14018401', '14018402', '14018403')),
    ('11299101', '11302001', ('14019301',)),
    ('11312301', '11313001', ('14020501', '14020502', '14020503')),
    ('11322301', '11325001', ('14021401', '14021402', '14021403')),
    ('11347001', '11347002', ('14022901', '14022902', '14022903')),
    ('11350301', '11350002', ('14023801', '14023802', '14023803')),
    ('11354301', '11354302', ('14024201', '14024202', '14024203')),
    ('11358301', '11358302', ('14024601', '14024602', '14024603')),
    ('11355401', '11355402', ('14024301', '14024302', '14024303', '14024304')),
    ('11368301', '11368302', ('14025601', '14025602', '14025603')),
    ('11378201', '11378001', ('14026601', '14026602')),
    ('11390101', '11390102', ('14027801',)),
    ('11397101', '11397001', ('14028501',)),
    ('11400401', '11400402', ('14028801', '14028802', '14028803', '14028804')),
    ('11410101', '11410001', ('14029801',)),
    ('11417301', '11417001', ('14030501', '14030502', '14030503')),
    ('11424201', '11425001', ('14031201', '14031202')),
    ('11432301', '11433001', ('14031901', '14031902', '14031903')),
    ('11438401', '11439001', ('14032401', '14032402', '14032403', '14032404')),
    ('11444401', '11444601', ('14032901', '14032902', '14032903', '14032904', '14032905')),
    ('11449401', '11450001', ('14033401', '14033402')),
    ('11455101', '11456001', ('14033901',)),
    ('11461401', '11462001', ('14034401', '14034402')),
    ('11506401', '11507001', ('15010501', '15010502', '15010503', '15010504')),
    ('11512401', '11513001', ('15011001', '15011002', '15011003', '15011004')),
    ('11518401', '11519001', ('15011501', '15011502', '15011503', '15011504')),
    ('11524401', '11525101', ('15012001', '15012002', '15012003', '15012004')),
    ('11530301', '11531101', ('15012501', '15012502', '15012503')),
    ('11534101', '11535101', ('15012801',)),
    ('11538401', '11539101', ('15013101', '15013102', '15013103', '15013104')),
    ('11542401', '11543101', ('15013401', '15013402', '15013403', '15013404')),
)


# Chapter 4 part 12 (F_STORY_SUB_MST 0J2VIT8w=41, dungeons 140305-140319)
# map-event cutscene switches: a missed cutscene push leaves the *01 switch
# off, and F_STORY_SUB_MST / the next dungeon entry (F_DUNGEON_MST
# juA0Z4m7) cannot proceed. Grant it only after every story mission of the
# preceding dungeon is cleared and its mission-clear switch (*00, also the
# rule's required switch) is set. Chained rules fire in the same pass
# (e.g. 11424200 -> 11424201 -> 11425001).
# (required_switch, grant_switch, required_missions) - derived from
# F_MISSION_MST / F_MAP_EVENT_MST / F_DUNGEON_MST (mst_decoded).
STORY_SUB_CUTSCENE_RULES = (
    # 140304 -> 140305 entrance (11416301 is the 140305 entry switch)
    ('11416300', '11416301', ('14030401', '14030402', '14030403')),
    # 140305 -> 140306 (11417301 then chains into 11417301 -> 11417001)
    ('11417300', '11417301', ('14030501', '14030502', '14030503')),
    ('11418200', '11418201', ('14030601', '14030602')),
    ('11419300', '11419301', ('14030701', '14030702', '14030703')),
    ('11420300', '11420301', ('14030801', '14030802', '14030803')),
    ('11421300', '11421301', ('14030901', '14030902', '14030903')),
    ('11422300', '11422301', ('14031001', '14031002', '14031003')),
    ('11423300', '11423301', ('14031101', '14031102', '14031103')),
    ('11424200', '11424201', ('14031201', '14031202')),
    ('11426300', '11426301', ('14031301', '14031302', '14031303')),
    ('11427300', '11427301', ('14031401', '14031402', '14031403')),
    ('11428100', '11428101', ('14031501',)),
    ('11429300', '11429301', ('14031601', '14031602', '14031603')),
    ('11430300', '11430301', ('14031701', '14031702', '14031703')),
    ('11431100', '11431101', ('14031801',)),
    ('11432300', '11432301', ('14031901', '14031902', '14031903')),
)


def _sync_story_map_event_switches(player):
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return []
    try:
        from player_state import switch_position
        positions = []
        for req, grant in STORY_MAP_EVENT_SYNC_PAIRS:
            req_pos = switch_position(req)
            grant_pos = switch_position(grant)
            if req_pos is None or grant_pos is None or str(req_pos[0]) != STORY_MAP_EVENT_SYNC_REQ_TYPES.get(req, ''):
                continue
            child_positions = []
            for child in STORY_MAP_EVENT_EVIDENCE_SWITCHES.get(grant, ()):
                child_pos = switch_position(child)
                if child_pos is not None:
                    child_positions.append((str(child_pos[0]), int(child_pos[1])))
            positions.append((grant, (str(req_pos[0]), int(req_pos[1])),
                              (str(grant_pos[0]), int(grant_pos[1])), tuple(child_positions)))
    except Exception as exc:
        print('JP compat: story map-event switch sync skipped (%r)' % (exc,), flush=True)
        return []
    data = getattr(player, 'data', None)
    if not positions or not isinstance(data, dict):
        return []
    try:
        current = player.switches
    except Exception:
        current = {}
    snapshot = set()
    if isinstance(current, dict):
        for stype, indices in current.items():
            for idx in indices or ():
                try:
                    snapshot.add((str(stype), int(idx)))
                except (TypeError, ValueError):
                    continue
    pending = data.get(STORY_MAP_EVENT_PENDING_KEY)
    if not isinstance(pending, dict):
        pending = {}
    now = int(_sp_now())
    progress = data.get('progress')
    cleared_raw = progress.get('cleared_missions') if isinstance(progress, dict) else None
    cleared_set = {str(x).strip() for x in cleared_raw} if isinstance(cleared_raw, list) else set()
    exvius_map = data.get('exvius_map')
    if not isinstance(exvius_map, dict):
        exvius_map = {}
    quests_saved = exvius_map.get('quests')
    quest_row = quests_saved.get('104400101') if isinstance(quests_saved, dict) else None
    if quest_row is None and isinstance(quests_saved, dict):
        quest_row = quests_saved.get(104400101)
    quest_evidence = isinstance(quest_row, dict) and str(quest_row.get('4kcAD9fW') or '') in ('1', '2')
    town_value = exvius_map.get('town')
    town_evidence = not isinstance(town_value, (dict, list)) and str(town_value or '') == '17101'
    to_enable = []
    changed = False
    for grant, req_pos, grant_pos, child_positions in positions:
        if grant_pos in snapshot or req_pos not in snapshot:
            if grant in pending:
                del pending[grant]
                changed = True
            continue
        evidence = False
        if any(m in cleared_set for m in STORY_MAP_EVENT_EVIDENCE_MISSIONS.get(grant, ())):
            evidence = True
        elif grant == '10313002' and (quest_evidence or town_evidence):
            evidence = True
        elif any(pos in snapshot for pos in child_positions):
            evidence = True
        if evidence:
            if grant in pending:
                del pending[grant]
                changed = True
            to_enable.append(grant)
            continue
        entry = pending.get(grant)
        count = 0
        first_seen = None
        valid = False
        if isinstance(entry, dict):
            raw_count = entry.get('count')
            raw_first_seen = entry.get('first_seen')
            count_valid = isinstance(raw_count, int) and not isinstance(raw_count, bool) and raw_count >= 0
            first_seen_valid = (isinstance(raw_first_seen, int) and not isinstance(raw_first_seen, bool)
                                and 0 < raw_first_seen <= now)
            if count_valid:
                count = raw_count
            if first_seen_valid:
                first_seen = raw_first_seen
            valid = count_valid and first_seen_valid
        if valid and max(count, 1) >= 1 and now - first_seen >= STORY_MAP_EVENT_PENDING_MIN_AGE:
            del pending[grant]
            changed = True
            to_enable.append(grant)
            continue
        if valid:
            pending[grant] = {'count': max(count, 1), 'first_seen': first_seen, 'last_seen': now}
        else:
            pending[grant] = {'count': 1, 'first_seen': now, 'last_seen': now}
        changed = True
    if pending:
        data[STORY_MAP_EVENT_PENDING_KEY] = pending
    elif STORY_MAP_EVENT_PENDING_KEY in data:
        del data[STORY_MAP_EVENT_PENDING_KEY]
    if changed:
        player.dirty = True
    if not to_enable:
        return []
    if not _set_player_switches(player, to_enable):
        return []
    print('JP compat: synced story map-event switch(es) %s' % ','.join(to_enable), flush=True)
    return to_enable


def _sync_story_sub_boundary_switches(player):
    """Grant same-dungeon story-segment boundary switches (e.g. 10376002)
    and missed chapter 4 part 12 map-event cutscene switches (e.g. 11424201).

    A rule fires only when every required mission is cleared and the
    required switch is already set; already-granted rules are skipped
    without touching dirty, so repeated calls are idempotent. Rules are
    re-evaluated after each grant so chained switches (e.g. 140312:
    11424200 -> 11424201 -> 11425001) unlock in one call.
    """
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return []
    try:
        from player_state import switch_position
    except Exception:
        return []
    data = getattr(player, 'data', None)
    progress = data.get('progress') if isinstance(data, dict) else None
    cleared_raw = progress.get('cleared_missions') if isinstance(progress, dict) else None
    cleared = {str(x).strip() for x in cleared_raw} if isinstance(cleared_raw, (list, tuple, set, frozenset)) else set()
    if not cleared:
        return []
    try:
        current = player.switches
    except Exception:
        current = {}
    snapshot = set()
    if isinstance(current, dict):
        for stype, indices in current.items():
            for idx in indices or ():
                try:
                    snapshot.add((str(stype), int(idx)))
                except (TypeError, ValueError):
                    continue
    to_enable = []
    rules = STORY_SUB_CUTSCENE_RULES + STORY_SUB_BOUNDARY_RULES
    progressed = True
    while progressed:
        progressed = False
        for req, grant, missions in rules:
            grant_pos = switch_position(grant)
            if grant_pos is None:
                continue
            grant_key = (str(grant_pos[0]), int(grant_pos[1]))
            if grant_key in snapshot:
                continue
            req_pos = switch_position(req)
            if req_pos is None or (str(req_pos[0]), int(req_pos[1])) not in snapshot:
                continue
            if not all(str(m) in cleared for m in missions):
                continue
            to_enable.append(grant)
            snapshot.add(grant_key)
            progressed = True
    if not to_enable:
        return []
    if not _set_player_switches(player, to_enable):
        return []
    print('JP compat: synced story sub boundary switch(es) %s' % ','.join(to_enable), flush=True)
    return to_enable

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

    def trace(line):
        try:
            import os, time as _t
            path = os.path.join(os.path.dirname(os.path.dirname(server.st.STATE_FILE)), 'jp_quest_trace.log')
            with open(path, 'a', encoding='utf-8') as f:
                f.write(_t.strftime('%H:%M:%S ') + line + chr(10))
        except Exception as e:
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
    was = getattr(cs, 'reply_pipeline', None)
    cs.reply_pipeline = reply_pipeline
    trace('installed: capture_server.reply_pipeline was %s' % ('the pipeline one' if was is original else repr(was)))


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
        # Never forget an entry because a master row is temporarily missing: the response above is already
        # filtered by `idx`, so keeping the id in `seen` leaks nothing to the client.
        remembered = sorted(set(map(str, seen.get(kind, []))) | set(ids))
        if remembered != sorted(map(str, seen.get(kind, []))):
            seen[kind] = remembered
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
    for key in ('nar74pDu', 'Dq4V7FtU'):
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
                except Exception as e:
                    print('JP compat: dictionary failed %r' % (e,), flush=True)
            elif has_waves:
                try:
                    out = dict(out); out[MONSTER_TAG] = dictionary_groups(fp.State.player)[MONSTER_TAG]
                except Exception as e:
                    print('JP compat: encounter dictionary failed %r' % (e,), flush=True)
        return out

    cs.reply_pipeline = reply_pipeline
    print('JP compat: collection (도감) groups for units, items, equipment, materia, vision cards, monsters', flush=True)


RESOURCE_ALL = ('i0d5n1Dp', 'Lx8F2iU0')


def install_resource_all(server):
    import battle_content
    replies = server.State.replies
    for rid in RESOURCE_ALL:
        if rid not in replies and 'jnw49dUq' in replies:
            replies[rid] = battle_content.story_event_bundle(replies['jnw49dUq'])
    try:
        from player_state import mission_row
    except Exception:
        mission_row = None
    if mission_row is not None:
        carrier = replies.get('jnw49dUq') or {'LhVz6aD2': [{}]}
        for mid in ('9180101',):
            key = 'jnw49dUq@' + mid
            if key not in replies:
                row = mission_row(mid)
                if isinstance(row, dict) and row:
                    replies[key] = battle_content.story_mission_bundle(carrier, row)
    print('JP compat: %s answered with the resource-load carrier' % ','.join(RESOURCE_ALL), flush=True)


_MAP_EVENT_RES_CACHE = None
_MISSION_MULTI_RES_CACHE = None
_CUTSCENE_EXPLORATION_MIDS = frozenset(('1910800', '11315101'))

_SCENE_MAP_OVERRIDES = {
    '182010801.cpk': '182010800.cpk',
    '182010802.cpk': '182010810.cpk',
    '182010803.cpk': '182010820.cpk',
    '182010804.cpk': '182010830.cpk',
    '182010805.cpk': '182010800.cpk',
    '733080801.cpk': '111010200.cpk',
    '733080802.cpk': '151010300.cpk',
    '733080803.cpk': '131010900.cpk',
    '733080804.cpk': '121020200.cpk',
    '733080805.cpk': '122010100.cpk',
    '733100101.cpk': '111010200.cpk',
    '733100102.cpk': '111010100.cpk',
    '725010101.cpk': '142010300.cpk',
    '725010102.cpk': '112010600.cpk',
    '725010103.cpk': '121020200.cpk',
    '725010104.cpk': '131020100.cpk',
    '725010105.cpk': '142020200.cpk',
    '746080801.cpk': '112010600.cpk',
    '746080802.cpk': '111020200.cpk',
    '760020101.cpk': '760010100.cpk',
    '760020102.cpk': '151010500.cpk',
    '550411006.cpk': '550411100.cpk',
    '554141108.cpk': '554140200.cpk',
    '555070801.cpk': '555070500.cpk',
    # Story Event 796/866 Stage 8 Finale (7960808 / 8660808: 803=550410300, 804=550510600#2, 805=550410300)
    '397960804.cpk': '550510600.cpk',
    # Area 770 음모의 대관식 (event 7700701: scene CPK 397700702 -> map CPK 29770100)
    '397700702.cpk': '29770100.cpk',
    # Area 801 삐걱거리는 빛 (mission 8010501: 398100501=121020100.cpk sm28, 398100502=29810100.cpk sm0)
    '398100501.cpk': '121020100.cpk',
    '398100502.cpk': '29810100.cpk',
    # Area 765 군간의 지보 (7650101: 101=550320200, 102=29765100; 7650808: 803=29765100, 804=550320200)
    '397650101.cpk': '550320200.cpk',
    '397650102.cpk': '29765100.cpk',
    '397650803.cpk': '29765100.cpk',
    '397650804.cpk': '550320200.cpk',
    # 7800807 uses slots 17, 18 and 19 in the restored map, including the plaza and manor.
    '397800802.cpk': '29780100.cpk',
    '397800803.cpk': '29780100.cpk',
    '397800804.cpk': '29780100.cpk',
    # Area 755 무사의 삶의 방식 (7550606: 602=29755100; 7550608: 603=29755100, 604=29755100)
    '397550602.cpk': '29755100.cpk',
    '397550603.cpk': '29755100.cpk',
    '397550604.cpk': '29755100.cpk',
    # Area 711 기억의 회랑 (7110101: 397110101 -> custom 29711900; 7110102..105 stay on 711010100)
    '397110101.cpk': '29711900.cpk',
}


_JP_HIDDEN_DUNGEON_IDS = frozenset({'71102'})  # 711 empty duplicate dungeon: never expose/enter (missions 7110111-7110115 crash)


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
        if override_map:
            base = maps_by_name.get(override_map) or {'dX0SkK3j': '200', 'pJ56sAEo': override_map}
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


_STORY_EVENT_BY_MID_CACHE = None


def _load_resource_lookup():
    global _MAP_EVENT_RES_CACHE
    import player_state as ps
    mst_dir = getattr(ps, 'MST_DIR', '')
    if _MAP_EVENT_RES_CACHE is None or _MAP_EVENT_RES_CACHE[0] != mst_dir:
        map_events = ps._load_ndjson('F_MAP_EVENT_MST.ndjson', '4SWuwc0M')
        resources = {
            **ps._load_ndjson('F_RESOURCE_MST.ndjson', '9ZCEWn0z'),
            **ps._load_ndjson('F_RESOURCE_MAP_MST.ndjson', 'Nnb20keZ'),
        }
        _MAP_EVENT_RES_CACHE = (mst_dir, map_events, resources)
    return _MAP_EVENT_RES_CACHE[1], _MAP_EVENT_RES_CACHE[2]


def _load_story_events_by_mid():
    global _STORY_EVENT_BY_MID_CACHE
    import player_state as ps
    mst_dir = getattr(ps, 'MST_DIR', '')
    if _STORY_EVENT_BY_MID_CACHE is None or _STORY_EVENT_BY_MID_CACHE[0] != mst_dir:
        by_mid = {}
        rows = (ps._load_ndjson('F_STORY_EVENT_MST.ndjson').get('__rows__') or ())
        for r in rows:
            if isinstance(r, dict) and str(r.get('Lxj5u3WB')) == '1' and r.get('6uIYE15X'):
                by_mid.setdefault(str(r['6uIYE15X']), []).append(r)
        _STORY_EVENT_BY_MID_CACHE = (mst_dir, by_mid)
    return _STORY_EVENT_BY_MID_CACHE[1]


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


def _parse_jnw_request(plaintext):
    """Parse the fields of a `jnw49dUq` resource-load request that distinguish
    a story map-event load from a colliding exploration mission load."""
    import json as _json
    try:
        if isinstance(plaintext, str) and plaintext.strip():
            req = _json.JSONDecoder().raw_decode(plaintext.lstrip())[0]
        else:
            req = {}
    except (ValueError, TypeError, AttributeError):
        req = {}
    if not isinstance(req, dict):
        return '', [], ''
    mid = ''
    kind_flag = ''
    rows = req.get('1zTjkp5B')
    if isinstance(rows, (list, tuple)):
        row0 = next((r for r in rows if isinstance(r, dict)), None)
        if row0 is not None:
            if row0.get('6uIYE15X'):
                mid = str(row0['6uIYE15X'])
            kind_flag = str(row0.get('89EvGKHx') or '').strip()
    if not mid:
        rows = req.get('jQsE54Iz')
        if isinstance(rows, (list, tuple)):
            row0 = next((r for r in rows if isinstance(r, dict)), None)
            if row0 is not None and row0.get('qo3PECw6'):
                mid = str(row0['qo3PECw6'])
    rids = []
    seen = set()
    req_rows = req.get('XTz8dp5A')
    if isinstance(req_rows, (list, tuple)):
        for row in req_rows:
            if isinstance(row, dict) and row.get('Nnb20keZ'):
                rid = str(row['Nnb20keZ']).strip()
                if rid and rid not in seen:
                    seen.add(rid)
                    rids.append(rid)
    return mid, rids, kind_flag


def _is_map_event_request(plaintext, mid=None):
    """True only for an F_MAP_EVENT_MST load, never for a colliding mission load.

    Map event id 1920101 (chapter 4-12) collides with Dragon King exploration
    mission 1920101. The request's XTz8dp5A resource ids / 89EvGKHx flag tell
    them apart even though both use `1zTjkp5B.6uIYE15X = 1920101`.
    """
    req_mid, req_rids, kind_flag = _parse_jnw_request(plaintext)
    mid_s = str(mid or req_mid or '')
    if not mid_s or (not req_rids and kind_flag != '2'):
        return False
    map_events, _resources = _load_resource_lookup()
    req_rid_set = set(req_rids)
    row = map_events.get(mid_s)
    if not isinstance(row, dict):
        return False
    row_rids = {r.strip() for r in str(row.get('q4f9IdMs') or '').split(',') if r.strip()}
    if req_rid_set & row_rids:
        return True
    if kind_flag == '2':
        from player_state import _load_ndjson
        mrow = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6').get(mid_s) or {}
        m_rids = {r.strip() for r in str(mrow.get('q4f9IdMs') or '').split(',') if r.strip()}
        if not (req_rid_set & m_rids):
            return True
    return False


def _map_event_resources(event_id: str, request_rids=None) -> list[dict]:
    map_events, resources = _load_resource_lookup()
    row = map_events.get(str(event_id))
    if not isinstance(row, dict):
        return []
    rids = []
    seen = set()

    def _add_rid(raw):
        rid = str(raw or '').strip()
        if rid and rid not in seen:
            seen.add(rid)
            rids.append(rid)

    for tok in str(row.get('q4f9IdMs') or '').split(','):
        _add_rid(tok)
    if request_rids is not None:
        from player_state import _load_ndjson
        dungeons = _load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
        drow = dungeons.get(str(row.get('6uIYE15X') or '')) or {}
        for tok in str(drow.get('q4f9IdMs') or '').split(','):
            _add_rid(tok)
    if request_rids is not None:
        for tok in request_rids:
            _add_rid(tok)
    maps, scenes, common = _resolve_assets(rids, resources)
    if request_rids is None or len(scenes) >= 2:
        return _build_progress_resources(str(event_id), maps, scenes, common, roundtrip=True)
    groups = []
    if scenes:
        for idx, scene in enumerate(scenes):
            stem = _cpk_stem(scene)
            base = None
            for m in maps:
                mstem = _cpk_stem(m)
                if (len(stem) >= 3 and len(mstem) >= 3 and stem.isdecimal()
                        and mstem.isdecimal() and mstem[:-2] == stem[:-2]):
                    base = m
                    break
            if base is None and maps:
                base = maps[idx] if idx < len(maps) else maps[0]
            groups.append(([base] if base else []) + [scene] + common)
    elif maps:
        groups = [[m] + common for m in maps]
    elif common:
        groups = [list(common)]
    return [
        {
            '6uIYE15X': str(event_id),
            '0G7J2vfD': str(progress),
            'dX0SkK3j': str(res.get('dX0SkK3j') or ''),
            'pJ56sAEo': res.get('pJ56sAEo') or '',
        }
        for progress, group in enumerate(groups)
        for res in group
        if res.get('pJ56sAEo')
    ]


def _mission_multi_scene_resources(mission_id: str) -> tuple[list[dict], bool]:
    global _MISSION_MULTI_RES_CACHE
    from player_state import _load_ndjson

    _, resources = _load_resource_lookup()
    if _MISSION_MULTI_RES_CACHE is None:
        missions = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
        dungeons = _load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
        ext_by_mid = {}
        for erow in (_load_ndjson('F_MAP_EXT_RESOURCE_MST.ndjson').get('__rows__') or ()):
            if isinstance(erow, dict) and str(erow.get('Lxj5u3WB')) == '1' and erow.get('6uIYE15X'):
                ext_by_mid.setdefault(str(erow['6uIYE15X']), []).append(erow)
        _MISSION_MULTI_RES_CACHE = (missions, dungeons, ext_by_mid)
    missions, dungeons, ext_by_mid = _MISSION_MULTI_RES_CACHE

    mid = str(mission_id)
    mrow = missions.get(mid)
    if not isinstance(mrow, dict):
        return [], False
    if str(mrow.get('U9iHsau3') or '') in _JP_HIDDEN_DUNGEON_IDS:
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
    if mid in _SIX_REALMS_ALL_MIDS:
        ext_rows = list(ext_by_mid.get(mid) or [])
        general_rows = [r for r in ext_rows if str(r.get('a3u6d1re') or '0') in ('', '0')]
        cond_rows = [r for r in ext_rows if str(r.get('a3u6d1re') or '') not in ('', '0')]
        drow = dungeons.get(str(mrow.get('U9iHsau3') or '')) or {}
        own_maps, _, _ = _resolve_assets(str(drow.get('q4f9IdMs') or '').split(','), resources)
        if mid in _SIX_REALMS_TEMPLE_MIDS:
            if not ext_rows or not own_maps:
                return [], False
            temple_rids = []
            for erow2 in ext_rows:
                temple_rids.extend(str(erow2.get('Y4PER0gB') or '').split(','))
            temple_rids.extend(str(mrow.get('q4f9IdMs') or '').split(','))
            _, temple_scenes, temple_common = _resolve_assets(temple_rids, resources)
            if not temple_scenes:
                return [], False
            temple_group = [own_maps[0]] + temple_scenes + temple_common
            return [
                {
                    '6uIYE15X': mid,
                    '0G7J2vfD': '0',
                    'dX0SkK3j': str(res.get('dX0SkK3j') or ''),
                    'pJ56sAEo': res.get('pJ56sAEo') or '',
                }
                for res in temple_group
                if res.get('pJ56sAEo')
            ], False
        if not general_rows:
            for sib_mid in _SIX_REALMS_MIDS:
                sib_rows = ext_by_mid.get(sib_mid) or []
                general_rows = [r for r in sib_rows if str(r.get('a3u6d1re') or '0') in ('', '0')]
                if general_rows:
                    break
        if not general_rows or not own_maps:
            return [], False
        general_rids = []
        for grow in general_rows:
            general_rids.extend(str(grow.get('Y4PER0gB') or '').split(','))
        maps, scenes, _ = _resolve_assets(general_rids, resources)
        start = int(mid[4:6]) - 1
        if len(maps) != len(scenes) or start >= len(maps) or maps[start].get('pJ56sAEo') != own_maps[0].get('pJ56sAEo'):
            return [], False
        _, _, common = _resolve_assets(str(mrow.get('q4f9IdMs') or '').split(','), resources)
        import ffbe_player as _fp
        import player_state as _ps
        _player = _fp.State.player

        def _switch_on(sid):
            return (_player is not None and getattr(_player, 'mode', '') != 'frozen'
                    and _has_mission_switch(_ps, _player, sid))

        if not cond_rows:
            for sib_mid in _SIX_REALMS_MIDS:
                sib_cond = [
                    r for r in (ext_by_mid.get(sib_mid) or [])
                    if str(r.get('a3u6d1re') or '') not in ('', '0')
                ]
                if sib_cond:
                    cond_rows = sib_cond
                    break
        active_cond_rows = [
            r for r in cond_rows
            if _switch_on(str(r.get('a3u6d1re') or ''))
            and not _switch_on(str(r.get('ECcDwp14') or ''))
        ]
        cond_rids = []
        for crow in active_cond_rows:
            cond_rids.extend(str(crow.get('Y4PER0gB') or '').split(','))
        _, cond_scenes, cond_common = _resolve_assets(cond_rids, resources)
        pair_count = len(maps)
        groups = []
        for progress in range(pair_count):
            pair_idx = (start + progress) % pair_count
            if pair_idx == 0 and cond_scenes:
                group = [maps[pair_idx]] + list(cond_scenes) + common + cond_common
            else:
                group = [maps[pair_idx], scenes[pair_idx]] + common
            groups.append(group)
        if groups:
            groups.append(groups[0])
        sr_rows = []
        for progress, group in enumerate(groups):
            for res in group:
                if res.get('pJ56sAEo'):
                    sr_rows.append({
                        '6uIYE15X': mid,
                        '0G7J2vfD': str(progress),
                        'dX0SkK3j': str(res.get('dX0SkK3j') or ''),
                        'pJ56sAEo': res.get('pJ56sAEo') or '',
                    })
        return sr_rows, False
    extra_ext_rows = ext_by_mid.get(mid) or []
    gqr = str(mrow.get('gQR24kST') or '')
    y4v = str(mrow.get('Y4VoF8yu') or '')
    erow = extra_ext_rows[-1] if extra_ext_rows else None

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

    if y4v == '2' and gqr == '0':
        maps, scenes, common = _resolve_assets(str(mrow.get('q4f9IdMs') or '').split(','), resources)
        scene_cpk = (scenes[0].get('pJ56sAEo') or '') if len(scenes) == 1 else ''
        if scene_cpk in _SCENE_MAP_OVERRIDES:
            ov_map = _SCENE_MAP_OVERRIDES[scene_cpk]
            by_name = {m.get('pJ56sAEo'): m for m in maps if m.get('pJ56sAEo')}
            base = by_name.get(ov_map) or {'dX0SkK3j': '200', 'pJ56sAEo': ov_map}
            rows = [
                {
                    '6uIYE15X': mid,
                    '0G7J2vfD': '0',
                    'dX0SkK3j': str(res.get('dX0SkK3j') or ''),
                    'pJ56sAEo': res.get('pJ56sAEo') or '',
                }
                for res in [base, scenes[0]] + common
                if res.get('pJ56sAEo')
            ]
            return rows, False

    return [], False


_PORTED_GL_IMPORT_WARNED = False


def _is_ported_gl_mission_id(mid: str) -> bool:
    global _PORTED_GL_IMPORT_WARNED
    if not mid:
        return False
    try:
        import jp_battle_source as _jbs
        return bool(_jbs._is_ported_gl_mission(str(mid), _jbs._load_gl_remap()))
    except ImportError:
        return False
    except Exception as exc:  # noqa: BLE001
        if not _PORTED_GL_IMPORT_WARNED:
            _PORTED_GL_IMPORT_WARNED = True
            print('JP compat: _is_ported_gl_mission_id failed (%r)' % (exc,), flush=True)
        return False


def story_mission_phases_v022(mission: str, orig_fn=None) -> list[dict]:
    """Resolve non-combat story phases, scoping F_STORY_EVENT_MST overrides to ported GL missions.

    Binary-verified in JP libgame.so:
      - WaveBattleScene::progressWaveBattlePhase (0x162d77c) checks MissionPhaseMst::getRerunPermitFlg (+0xd8,
        read from Us0znif6 @ 0x1ddbff4): if 0 on an already-cleared mission, the cutscene is skipped!
      - MissionPhaseMst() leaves m_turnLimit (+0xdc <- k6Y8ysMA) uninitialized unless present on the wire.
      - Ported GL story missions must always read merged F_STORY_EVENT_MST so JP F_MISSION_PHASE_MST never intercepts.
      - Standard JP missions delegate directly to `orig_fn` and preserve explicit JP flags (e.g. Us0znif6='0'
        on Area 3020 battle/event phases such as 30200605/30200705) via setdefault only.
    """
    mid = str(mission)
    is_ported_gl = _is_ported_gl_mission_id(mid)

    if not is_ported_gl and callable(orig_fn):
        orig_rows = orig_fn(mid) or []
        if orig_rows:
            normalized = []
            for row in orig_rows:
                out_r = dict(row)
                out_r.setdefault('2fY1IomW', '')
                out_r.setdefault('V2mCH5UR', '')
                out_r.setdefault('juA0Z4m7', '')
                out_r.setdefault('1C7GDEv4', '')
                out_r.setdefault('k6Y8ysMA', '0')
                out_r.setdefault('wTMK0x5p', '0:0:0:0')
                out_r.setdefault('Us0znif6', '1' if str(out_r.get('gou39JeI') or '') == '1' else '0')
                normalized.append(out_r)
            return normalized

    scenes = _load_story_events_by_mid().get(mid) or ()
    return [
        {
            'qo3PECw6': mid,
            '6v7y3QcJ': str(i + 1),
            'gou39JeI': '1',
            '6uIYE15X': str(scene['4SWuwc0M']),
            'T03qgLWA': '1',
            'J9gafF0t': '1',
            'YS9kfCX7': '400005',
            'i2ar9yXM': '0',
            '5LZN8C9I': '0',
            '2fY1IomW': '',
            'V2mCH5UR': '',
            'juA0Z4m7': '',
            '1C7GDEv4': '',
            'Us0znif6': '1',
            'k6Y8ysMA': '0',
            'wTMK0x5p': '0:0:0:0',
        }
        for i, scene in enumerate(scenes)
    ]


def story_mission_resources_v022(mission: dict, orig_fn=None) -> list[dict]:
    """Resolve 1IfDqR4n resource groups for ported GL story missions (delegating JP missions to orig_fn)."""
    mid = str((mission or {}).get('qo3PECw6') or '')
    if not _is_ported_gl_mission_id(mid) and callable(orig_fn):
        orig_rows = orig_fn(mission) or []
        if orig_rows:
            return orig_rows
    _, resources = _load_resource_lookup()
    rids = [rid.strip() for rid in str((mission or {}).get('q4f9IdMs') or '').split(',') if rid.strip()]
    maps, scenes, common = _resolve_assets(rids, resources)
    groups = []
    for scene in scenes:
        stem = _cpk_stem(scene)
        preceding = [
            m for m in maps
            if stem.isdecimal() and _cpk_stem(m).isdecimal()
            and int(_cpk_stem(m)) <= int(stem)
        ]
        base = max(preceding, key=lambda m: int(_cpk_stem(m))) if preceding else (maps[0] if maps else None)
        groups.append(([base] if base else []) + [scene] + common)
    if not groups:
        groups = [[base] + common for base in maps]
    if not groups and not maps and common:
        groups = [list(common)]
    return [
        {
            '6uIYE15X': mid,
            '0G7J2vfD': str(progress),
            'dX0SkK3j': str(res.get('dX0SkK3j') or ''),
            'pJ56sAEo': res.get('pJ56sAEo') or '',
        }
        for progress, group in enumerate(groups)
        for res in group
        if res.get('pJ56sAEo')
    ]


def install_map_event_resources(server):
    import battle_content as bc
    import capture_server as cs
    from ffbe_battle import mission_id_from

    if not getattr(bc.story_mission_phases, '_jp_v022_story_wrapped', False):
        _orig_story_phases = bc.story_mission_phases

        def _story_mission_phases(mission):
            return story_mission_phases_v022(mission, orig_fn=_orig_story_phases)

        _story_mission_phases._jp_v022_story_wrapped = True
        bc.story_mission_phases = _story_mission_phases

    if not getattr(bc.story_mission_resources, '_jp_v022_story_wrapped', False):
        _orig_story_resources = bc.story_mission_resources

        def _story_mission_resources(mission):
            return story_mission_resources_v022(mission, orig_fn=_orig_story_resources)

        _story_mission_resources._jp_v022_story_wrapped = True
        bc.story_mission_resources = _story_mission_resources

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
        try:
            from player_state import mission_row as _jp_mission_row
            _jp_row = _jp_mission_row(str(mid))
        except Exception as exc:  # noqa: BLE001
            print('JP compat: hidden-dungeon check failed for %s: %s' % (mid, exc), flush=True)
            _jp_row = None
        if _jp_row is not None and str(_jp_row.get('U9iHsau3') or '') in _JP_HIDDEN_DUNGEON_IDS:
            out = dict(out)
            out['1IfDqR4n'] = []
            return out
        plaintext = kwargs.get('plaintext') if 'plaintext' in kwargs else (args[1] if len(args) > 1 else None)
        if _is_map_event_request(plaintext, mid):
            _req_mid, _req_rids, _flag = _parse_jnw_request(plaintext)
            rows = _map_event_resources(str(mid), request_rids=_req_rids)
            out = dict(out)
            if rows:
                out['1IfDqR4n'] = rows
            # A story map event must never inherit exploration battle/encounter,
            # harvest, treasure or scenario-drop tags from a colliding mission
            # bundle (e.g. Dragon King 1920101). Match the normal story event
            # carrier shape: encounter groups present but empty.
            import battle_content as _bc
            for _tag in getattr(_bc, 'ENCOUNTER_GROUPS', ()):
                if _tag != '1IfDqR4n':
                    out[_tag] = []
            for _tag in ('JR7jZci2', '6v0LPiRe', 'vM21k0do', 'pDFgB3i0',
                         'BJ6A0KTt', '7KCkJd1E'):
                out.pop(_tag, None)
            return out
        has_real_res = any(isinstance(r, dict) and r.get('pJ56sAEo') for r in (out.get('1IfDqR4n') or ()))
        rows = _map_event_resources(str(mid)) if not has_real_res else []
        if not rows:
            m_rows, is_story_only = _mission_multi_scene_resources(str(mid))
            if m_rows and (not has_real_res or is_story_only or str(mid) in _DRAGON_KING_MID_SET or str(mid) in _SIX_REALMS_ALL_MIDS):
                rows = m_rows
        if rows:
            out = dict(out)
            out['1IfDqR4n'] = rows
        return out

    reply_pipeline._jp_map_event_res_wrapped = True
    cs.reply_pipeline = reply_pipeline
    print('JP compat: multi-scene map event, story phase (Us0znif6=1) & 1IfDqR4n resource groups enabled', flush=True)


ENCOUNT_TAG = '6v0LPiRe'
ENCOUNT_FIELDS = (10, 11, 12, 13, 14, 20, 21, 22, 30, 31, 32, 40, 50, 60, 61, 62, 63, 64, 65, 66, 67, 70, 71, 72, 73, 74,
                  75, 110, 120, 130, 140, 150, 210, 211, 212, 220, 221, 222, 230, 231, 232, 240, 241, 242, 250, 251,
                  252, 260, 261, 262, 270, 271, 272, 280, 281, 282)


_TOP_HP, _SIZE, _BIND, _BAD_GROUPS, _WAVE_INFO = {}, {}, {}, set(), None
_REPAIRED_HP: dict[str, int] = {}


def register_repaired_parts(hp_by_id) -> None:
    _REPAIRED_HP.update({str(k): int(v) for k, v in hp_by_id.items()})
    if _TOP_HP:
        _TOP_HP.clear()
        _SIZE.clear()
        _BAD_GROUPS.clear()


def _content():
    import os
    import battle_content
    return os.path.join(os.path.dirname(os.path.abspath(battle_content.__file__)), 'content')


def group_top_hp():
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
    if mid in _SIX_REALMS_MID_SET:
        sr_dun = mid[:6]
        sr_pool = sorted(
            g for g in top
            if g.startswith(sr_dun) and len(g) == 9
            and g not in bosses and g not in scen_all and g not in boss_only
        )
        sr_med = _median(top[g] for g in sr_pool)
        if sr_med:
            sr_pool = [g for g in sr_pool if top[g] <= 5 * sr_med]
        return sr_pool, 'six realms own dungeon pool'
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
    if not isinstance(row, dict) or str(row.get('gQR24kST') or '') != '1':
        return False
    return any(s.strip().startswith('820') and len(s.strip()) == 8
               for s in str(row.get('dIPkNn61') or '').split(','))


_PARTS_DROPS = None

# MA-X Maniple (406121000..406121003) parts carry no drop row in the shipped
# table even though the higher tiers drop the Maniple victory token
# (20:235055100, マニプルス討伐の証) -- NOT 20:260000260.
_PART_DROP_OVERRIDES = {
    '406121000': '20:235055100:1:100',
    '406121001': '20:235055100:1:100',
    '406121002': '20:235055100:1:100',
    '406121003': '20:235055100:1:100',
}


def _monster_parts_drops():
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
        for mon_id, drop_csv in _PART_DROP_OVERRIDES.items():
            cur = list(drops.get((mon_id, '1')) or ())
            for tok in drop_csv.split(','):
                tok = tok.strip()
                if tok and tok not in cur:
                    cur.append(tok)
            drops[(mon_id, '1')] = tuple(cur)
        _PARTS_DROPS = drops
    return _PARTS_DROPS


_BATTLE_GROUP_SLOTS = None
_SIX_REALMS_DROPS_CACHE = None


def _battle_group_slots():
    global _BATTLE_GROUP_SLOTS
    if _BATTLE_GROUP_SLOTS is None:
        import json as _json, os
        slots = {}
        tsv_path = os.path.join(_content(), 'battle', 'F_BATTLE_GROUP_MST.tsv')
        idx_group, idx_mon, idx_order = 0, 1, 3
        with open(tsv_path, encoding='utf-8') as fh:
            first = fh.readline()
            if first.startswith(chr(35)):
                try:
                    meta = _json.loads(first.lstrip(chr(35) + ' ').strip())
                    fields = meta.get('fields') or []
                    if '2fY1IomW' in fields and 'xqartN26' in fields and 'Z0EN6jSh' in fields:
                        idx_group = fields.index('2fY1IomW')
                        idx_mon = fields.index('xqartN26')
                        idx_order = fields.index('Z0EN6jSh')
                except (ValueError, TypeError):
                    pass
            else:
                fh.seek(0)
            need = max(idx_group, idx_mon, idx_order)
            for line in fh:
                if not line or line.startswith(chr(35)):
                    continue
                c = line.rstrip('\r\n').split('\t')
                if len(c) <= need:
                    continue
                grp = c[idx_group].strip()
                mon = c[idx_mon].strip()
                order = c[idx_order].strip() or '1'
                if grp and mon:
                    slots.setdefault(grp, []).append((order, mon))
        for grp in slots:
            slots[grp] = sorted(slots[grp], key=lambda it: (int(it[0]) if it[0].isdigit() else 0, it[1]))
        _BATTLE_GROUP_SLOTS = slots
    return _BATTLE_GROUP_SLOTS


def _six_realms_scenario_drops():
    global _SIX_REALMS_DROPS_CACHE
    if _SIX_REALMS_DROPS_CACHE is not None:
        return _SIX_REALMS_DROPS_CACHE
    import ffbe_state as fs
    scen_ids = set(_SIX_REALMS_MIDS) | {m[:-2] + '02' for m in _SIX_REALMS_MIDS}
    pairs = []
    seen_pairs = set()
    replies = getattr(fs.State, 'replies', None) or {}
    for row in (replies.get('29JRaDbd') or {}).get('YjHhvN65') or []:
        if not isinstance(row, dict):
            continue
        scen = str(row.get('ja07xgLF') or '')
        grp = str(row.get('2fY1IomW') or '')
        if scen in scen_ids and grp and (scen, grp) not in seen_pairs:
            seen_pairs.add((scen, grp))
            pairs.append((scen, grp))
    if not pairs:
        fix = _exploration_fix().get('mission_scenario_groups') or {}
        for realm_mid in _SIX_REALMS_MIDS:
            for scen in (realm_mid, realm_mid[:-2] + '02'):
                for grp in fix.get(realm_mid, ()):
                    grp_s = str(grp)
                    if (scen, grp_s) not in seen_pairs:
                        seen_pairs.add((scen, grp_s))
                        pairs.append((scen, grp_s))
    slots = _battle_group_slots()
    parts = _monster_parts_drops()
    drops = []
    for scen, grp in pairs:
        for order, mon in slots.get(grp, ()):
            drop_entries = parts.get((mon, '1')) or ()
            drops.append(_scenario_drop_row(scen, grp, mon, ','.join(drop_entries), order))
    _SIX_REALMS_DROPS_CACHE = tuple(drops)
    return _SIX_REALMS_DROPS_CACHE


def _roll_drop_entries(entries, rng):
    rolled = []
    for it in entries:
        f = it.split(':')
        rate = int(f[3]) if len(f) > 3 and f[3].isdigit() else 100
        if rng.randint(1, 100) <= rate:
            rolled.append(it)
    return rolled


def encount_rows(mid, out, rng=None):
    import random as _random
    import capture_server as cs
    rng = rng if rng is not None else _random
    row = cs.mission_row(mid) if hasattr(cs, 'mission_row') else None
    if str((row or {}).get('Y4VoF8yu')) != '2' or _is_esper_boss(row):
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
                disp, mon_id, pnum = slot_targets[0] if slot_targets else ('0', '0', '0')
                rows.append({
                    'qo3PECw6': mid_s, 'YzGa63QM': f_s, '2fY1IomW': g, 'h4Sjf96p': '0',
                    'Z0EN6jSh': disp, 'xqartN26': mon_id, '6Yc4RkdM': pnum,
                    'MZn8LC6H': '', 'g4voc2Aw': '', 'Vf5DGw07': '',
                    '4K8t5dVh': '0', 'V2mCH5UR': '', '14FMQseU': '0',
                })
    return rows


def _strip_broken_field_replies(replies):
    if not isinstance(replies, dict):
        return 0
    from player_state import mission_row
    removed = []
    for key in list(replies.keys()):
        if not isinstance(key, str) or not key.startswith('jnw49dUq@'):
            continue
        mid = key.split('@', 1)[1]
        spec = replies.get(key)
        if not isinstance(spec, dict):
            continue
        row = mission_row(mid)
        if row is not None and str(row.get('U9iHsau3') or '') in _JP_HIDDEN_DUNGEON_IDS:
            replies.pop(key, None)
            removed.append(mid)
            continue
        if spec.get('1IfDqR4n'):
            continue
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
            if sbid[:-2] in _JP_HIDDEN_DUNGEON_IDS:
                continue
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
        mid = str(mission.get('qo3PECw6'))
        dun = str(mission.get('U9iHsau3') or '')
        if dun in _JP_HIDDEN_DUNGEON_IDS:
            print('JP compat: blocked hidden dungeon %s mission %s entry' % (dun, mid), flush=True)
            return {}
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
        plaintext = kwargs.get('plaintext') if 'plaintext' in kwargs else (args[1] if len(args) > 1 else None)
        mid = kwargs.get('mid')
        if not mid:
            from ffbe_battle import mission_id_from
            mid = mission_id_from(plaintext)
        mid_s = str(mid or '')
        _is_me_req = _is_map_event_request(plaintext, mid_s or None)
        if (reply_id == 'jnw49dUq' and mid_s and not _is_me_req and isinstance(out, dict)
                and isinstance(out.get('Bi6hVv34'), list)):
            try:
                rows = encount_rows(mid_s, out)
                if rows:
                    out = dict(out); out[ENCOUNT_TAG] = rows
                    n_groups = len({r['2fY1IomW'] for r in rows})
                    print('JP compat: encounters for %s: %d groups x %d fields (%d rows)' % (mid_s, n_groups, len(ENCOUNT_FIELDS), len(rows)), flush=True)
            except Exception as e:
                print('JP compat: encounters failed %r' % (e,), flush=True)
        if (reply_id in ('jnw49dUq', '29JRaDbd', 'BSq28mwY') and mid_s in _DRAGON_KING_MID_SET
                and not _is_me_req and isinstance(out, dict)):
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
        if reply_id in ('jnw49dUq', '29JRaDbd', 'BSq28mwY') and mid_s in _SIX_REALMS_MID_SET and isinstance(out, dict):
            existing = list(out.get('JR7jZci2') or []) if isinstance(out.get('JR7jZci2'), list) else []
            seen = {
                (
                    str(r.get('ja07xgLF') or ''),
                    str(r.get('2fY1IomW') or ''),
                    str(r.get('Z0EN6jSh') or ''),
                    str(r.get('xqartN26') or ''),
                )
                for r in existing if isinstance(r, dict)
            }
            added = [
                dict(r) for r in _six_realms_scenario_drops()
                if (r['ja07xgLF'], r['2fY1IomW'], r['Z0EN6jSh'], r['xqartN26']) not in seen
            ]
            if added:
                out = dict(out)
                out['JR7jZci2'] = existing + added
        return out

    cs.reply_pipeline = reply_pipeline
    print('JP compat: exploration random encounters (EncountInfo) enabled', flush=True)


def install_fast_save_state(server):
    """Keep overlay and force semantics. State.state_dirty can be set independently."""
    import hashlib as _hl
    import json as _json
    import os as _os
    import threading as _th

    # Share capture_server's reentrant request lock with state mutations.
    _lock = getattr(server, 'STATE_LOCK', None) or _th.RLock()
    _last_digest = {}

    try:
        import player_state as _ps
        _cls = getattr(_ps, 'PlayerState', None)
        _serialise = getattr(_ps, '_serialise', None)
        if _cls is not None and callable(_serialise):
            _orig_save = getattr(_cls, 'save', None)
            if callable(_orig_save) and not getattr(_orig_save, '_jp_fast_save_wrapped', False):
                def _fast_ps_save(self, path, force=False):
                    try:
                        with _lock:
                            if self.mode != 'live' and not force:
                                return False
                            norm_path = _os.path.abspath(_os.fspath(path))
                            payload = _serialise(self._persist_view(force=force))
                            raw = _json.dumps(payload, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
                            digest = _hl.blake2b(raw, digest_size=16).hexdigest()
                            if not force and _last_digest.get(norm_path) == digest and _os.path.isfile(path):
                                # Account restore can replace a slot without changing its name.
                                with open(path, 'rb') as current:
                                    if current.read() == raw:
                                        self.dirty = False
                                        return True  # CoW interprets False as a persistence failure.
                            _os.makedirs(_os.path.dirname(path) or '.', exist_ok=True)
                            tmp = _os.fspath(path) + '.tmp'
                            try:
                                with open(tmp, 'wb') as fh:
                                    fh.write(raw)
                                    fh.flush()
                                    _os.fsync(fh.fileno())
                                _os.replace(tmp, path)
                                tmp = None
                            finally:
                                if tmp is not None:
                                    try:
                                        _os.remove(tmp)
                                    except OSError:
                                        pass
                            _last_digest[norm_path] = digest
                            self.dirty = False
                            return True
                    except Exception as exc:  # noqa: BLE001
                        print(f'state: could NOT write {path} ({exc!r})', flush=True)
                        return False

                _fast_ps_save._jp_fast_save_wrapped = True
                _cls.save = _fast_ps_save
    except Exception:  # noqa: BLE001
        pass

    # Safe save_state wrapper: the engine's save_state() discards save()'s
    # False return and clears state_dirty, losing the pending write forever.
    # Wrap it so a failed save keeps state_dirty set for the next retry.
    try:
        _st = getattr(server, 'st', None)
        _orig_save_state = getattr(_st, 'save_state', None) if _st is not None else None
        if (callable(_orig_save_state)
                and not getattr(_orig_save_state, '_jp_safe_save_state_wrapped', False)
                and hasattr(_st, 'State') and hasattr(_st, 'STATE_FILE')
                and hasattr(_st, 'STATE_PERSIST')):
            def _safe_save_state(*args, **kwargs):
                _state = _st.State
                if not _st.STATE_PERSIST:
                    _state.state_dirty = False
                    return True
                _player = getattr(_state, 'player', None)
                _state_dirty = getattr(_state, 'state_dirty', False)
                if _player is not None and (getattr(_player, 'dirty', False) or _state_dirty):
                    try:
                        _ok = _player.save(_st.STATE_FILE)
                    except Exception as _exc:  # noqa: BLE001
                        print(f'JP compat: WARNING save_state save failed ({_exc!r}); state_dirty kept', flush=True)
                        _state.state_dirty = True
                        return False
                    if _ok is False and getattr(_player, 'mode', 'live') == 'live':
                        _state.state_dirty = True
                        return False
                else:
                    _orig_save_state(*args, **kwargs)
                _state.state_dirty = False
                return True

            _safe_save_state._jp_safe_save_state_wrapped = True
            _st.save_state = _safe_save_state
            if getattr(server, 'save_state', None) is _orig_save_state:
                server.save_state = _safe_save_state
    except Exception:  # noqa: BLE001
        pass


def install_release_request_optimizations(server):
    """Skip the development source scan in the packaged app."""
    import os as _os
    if _os.environ.get('EXVKR_DEBUG_WARN_NEWER') != '1' and _os.environ.get('EXVKR_RELEASE') == '1':
        try:
            import ffbe_state as _fs
            if hasattr(_fs, 'warn_if_source_is_newer') and not getattr(_fs.warn_if_source_is_newer, '_jp_noop', False):
                def _noop_warn(*args, **kwargs):
                    return None
                _noop_warn._jp_noop = True
                _fs.warn_if_source_is_newer = _noop_warn
        except Exception:  # noqa: BLE001
            pass


def install_skill_names(server):
    import capture_server as cs
    from jp_korean import _monster_table
    inner = cs.reply_pipeline

    def reply_pipeline(spec, *args, **kwargs):
        out = inner(spec, *args, **kwargs)
        rows = out.get('Wp39QX52') if isinstance(out, dict) else None
        if isinstance(rows, list) and rows:
            skills = _monster_table('skills')
            new = []
            for r in rows:
                e = skills.get(str(r.get('6E5u1xrs'))) if isinstance(r, dict) else None
                if e and r.get('G4L0YIB2') != e['translation']:
                    r = dict(r, G4L0YIB2=e['translation'])
                new.append(r)
            out = dict(out); out['Wp39QX52'] = new
        for g in ('bV34YIJQ', 'wbet57nF'):
            rows = out.get(g) if isinstance(out, dict) else None
            if isinstance(rows, list) and rows:
                names = _monster_table('names')
                out = dict(out)
                out[g] = [dict(r, G4L0YIB2=names[r['G4L0YIB2']]) if isinstance(r, dict) and r.get('G4L0YIB2') in names else r
                          for r in rows]
        return out

    cs.reply_pipeline = reply_pipeline


_SHOP_TOP_BANNER_BIDS = ('49901', '49919', '80254', '80255', '80256', '80258', '80159', '80157')
VIP_DETAIL_ID = '850001000'

# v0.2.3-hotfix3: only consumable stock stays unlimited. The pot/door list is the
# same 999 whitelist the static patch uses (build/static_patch/src/jp_qol.c).
POT_DOOR_UNIT_IDS = frozenset({
    905000102, 905000103, 905000104,
    903001101, 903001102, 903001201, 903001202, 903001301, 903001302,
    903001401, 903001402, 903001501, 903001502, 903001601, 903001602,
})
# F_ITEM_MST series that hold enhancement/awakening stock (Alcryst/Milcryst/Purecryst,
# Forticite, awakening orbs, NV awakening pearls), never event currency or gear.
CONSUMABLE_ITEM_SERIES = ('2020', '2700', '2710', '2800', '2920', '2930')
ESPER_ORE_RANGE = (106210200, 106211000)
_POT_DOOR_UNIT_IDS_STR = frozenset(str(i) for i in POT_DOOR_UNIT_IDS)
_CONSUMABLE_REWARD_CACHE = {}


def _exchange_reward_is_consumable(kind, iid):
    """One judgement for every exchange surface (catalogue, medal, Trust Coin).

    kind 10: F_UNIT_MST 2odVXyT8 == '1' marks EXP/Trust/LB enhancement units
             (pots, doors, metal cactuars, moogles); the pot/door 999 whitelist
             is accepted as a second, static source of truth.
    kind 20: F_ITEM_MST use type 2odVXyT8 in 1..3 (recovery/status/revive),
             the enhancement item series, esper ore, and crystal-category items.
    Everything else is not consumable and keeps its original limit.
    """
    try:
        kind, iid = int(kind), str(iid)
    except (TypeError, ValueError):
        return False
    key = (kind, iid)
    cached = _CONSUMABLE_REWARD_CACHE.get(key)
    if cached is not None:
        return cached
    result = False
    try:
        import exvius_actions_shops as sh
        if kind == 10:
            row = sh._table('F_UNIT_MST', '3HriTp6B').get(iid)
            result = iid in _POT_DOOR_UNIT_IDS_STR or bool(
                row and str(row.get('2odVXyT8') or '') == '1')
        elif kind == 20:
            if iid.isdigit():
                number = int(iid)
                if ESPER_ORE_RANGE[0] <= number <= ESPER_ORE_RANGE[1]:
                    result = True
            if not result:
                result = iid.startswith(CONSUMABLE_ITEM_SERIES)
            if not result:
                row = sh._table('F_ITEM_MST', 'tL6G9egd').get(iid)
                if row:
                    if str(row.get('2odVXyT8') or '') in ('1', '2', '3'):
                        result = True
                    else:
                        name = str(row.get('G4L0YIB2') or '')
                        result = (str(row.get('H27Vr9UD') or '') == '2'
                                  and ('Crystal' in name or 'クリスタル' in name))
    except Exception:
        result = False
    _CONSUMABLE_REWARD_CACHE[key] = result
    return result


def _exchange_rewards_are_consumable(rewards):
    """A product stays unlimited only when every reward is consumable stock."""
    rows = list(rewards or ())
    return bool(rows) and all(
        isinstance(r, dict) and _exchange_reward_is_consumable(r.get('kind'), r.get('id'))
        for r in rows)


def _exchange_reward_text_is_consumable(text):
    try:
        from exvius_rewards import parse
        rewards = parse(text)
    except Exception:
        return False
    return _exchange_rewards_are_consumable(rewards)


def install_shop(server):
    import json as _json, os, shutil as _sh
    from functools import lru_cache
    import exvius_shop_catalogue as sc
    here = os.path.dirname(os.path.abspath(__file__))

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
            with open(sp, 'rb') as sf:
                sdata = sf.read()
            need = True
            if os.path.isfile(dp) and os.path.getsize(dp) == len(sdata):
                with open(dp, 'rb') as df:
                    need = df.read() != sdata
            if need:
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
        return ids is None or iid in ids

    shop_meta = {'owned_did': '851000100', 'event_dids': set(), 'did_to_bid': {}, 'gl_perm_dids': set()}

    @lru_cache(maxsize=1)
    def catalogue():
        details, products, offers = original()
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
                kept_offers[pid] = dict(offer)
        kept_products = [dict(p) for p in products if str(p['jPV7Xc4N']) in kept_offers]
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
                d['JV8AIH3n'] = '4'
        print('JP compat: exchange shops %d/%d, offers %d/%d kept (dropped %d: %s)'
              % (len(kept_details), len(details), len(kept_offers), len(offers), len(dropped),
                 ', '.join('%s=%s' % (pid, bad) for pid, bad in list(dropped.items())[:12])), flush=True)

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
                    pid = str(row['pid'] if row.get('pid') is not None else (960000000 + s_idx * 1000 + pos))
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
                    pid = str(row['pid'] if row.get('pid') is not None else (960000000 + s_idx * 1000 + pos))
                    rew_str = str(row['reward'])
                    limit = int(row['limit'])
                    gl_perm_p.append({'jPV7Xc4N': pid, '3X1gLufw': did, 'P4puB2ch': rew_str,
                                      'e4mG8jTc': str(row['price']), 'uYcL8IQ1': str(-1 if limit == 2147483647 else limit),
                                      'Z0EN6jSh': '0', '6uvHX2JG': '', 'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END,
                                      'fbcj5Aq9': '', 'JasF1S3u': ''})
                    kept_offers[pid] = {'detail': did, 'rewards': sc.parse(rew_str), 'cost': (cur_kind, cur_id),
                                        'price': int(row['price']), 'limit': limit, 'monthly': monthly}
                gl_perm_count += 1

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
        # P2-11: fragment-select ticket (20:106213510) is also sold in the
        # always-on gil shop (kind-30 currency shop from jp_shops) so the
        # ticket supply is not limited to the weekly login grant.
        for _s_idx, _shop in enumerate(jp_shops['shops']):
            _kind, _cur = _shop['currency']
            if int(_kind) == 30:
                _gil_did = str(851000000 + _s_idx)
                if not any(str(_p.get('3X1gLufw')) == _gil_did
                           and str(_p.get('P4puB2ch') or '').startswith('20:106213510:')
                           for _p in add_p):
                    _ticket_pid = '953213510'
                    add_p.append({'jPV7Xc4N': _ticket_pid, '3X1gLufw': _gil_did,
                                  'P4puB2ch': '20:106213510:1',
                                  'e4mG8jTc': '50000', 'uYcL8IQ1': '-1',
                                  'Z0EN6jSh': '0', '6uvHX2JG': '',
                                  'VjJQ51uG': sc.START, 'm8ivD4NX': sc.END,
                                  'fbcj5Aq9': '', 'JasF1S3u': ''})
                    kept_offers[_ticket_pid] = {
                        'detail': _gil_did, 'rewards': sc.parse('20:106213510:1'),
                        'cost': (30, '0'), 'price': 50000,
                        'limit': 2147483647, 'monthly': False}
                break

        all_d = add_d + kept_details + gl_perm_d
        all_p = add_p + kept_products + gl_perm_p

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

        vc_names_mst = {}
        for row in sh._rows('F_VISION_CARD_MST'):
            vid = str(row.get('5giCMUd2') or '').strip()
            vname = str(row.get('G4L0YIB2') or '').strip()
            if vid and vname:
                vc_names_mst[vid] = vname
        shop_meta['vc_names'] = vc_names_mst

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
            '851000000': ('1600000', '49901'),
            '851000001': ('1500059', '49919'),
            '851000002': ('1500314', '80254'),
            '850001000': ('1500315', '80255'),
            '850001001': ('1500316', '80256'),
            '850001002': ('1500318', '80258'),
            '851000003': ('1500218', '80157'),
            '851000004': ('1500016', '49943'),
        }
        cow_fixed_map = {
            '852000014': ('1500319', '80259'),
            '852000015': ('1500349', '80289'),
            '852000016': ('1500350', '80290'),
            '852000001': ('1500320', '80260'),
            '852000002': ('1500321', '80261'),
            '852000003': ('1500323', '80263'),
            '852000004': ('1500324', '80264'),
            '852000005': ('1500325', '80265'),
            '852000006': ('1500326', '80266'),
            '852000007': ('1500327', '80267'),
            '852000008': ('1500328', '80268'),
            '852000009': ('1500329', '80269'),
            '852000010': ('1500330', '80270'),
            '852000011': ('1500331', '80271'),
            '852000012': ('1500332', '80272'),
            '852000013': ('1500334', '80274'),
        }
        used_urls = {u for u, _ in fixed_map.values()} | {u for u, _ in cow_fixed_map.values()}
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
            elif old_did in cow_fixed_map:
                new_did, bid = cow_fixed_map[old_did]
                gl_perm_dids.add(new_did)
            elif old_did.startswith('8510001') and k_idx < len(kakera_pool):
                new_did, bid = kakera_pool[k_idx]
                k_idx += 1
                used_urls.add(new_did)
                if old_did == '851000100':
                    owned_did = new_did
            elif old_did.startswith('852000'):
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

        cow_order = ['852000014', '852000015', '852000016'] + ['8520000%02d' % i for i in range(1, 14)]
        cow_rank = {did_remap.get(old_did, old_did): idx for idx, old_did in enumerate(cow_order)}
        all_d = (
            [d for d in all_d if str(d.get('JV8AIH3n') or '') != '7']
            + sorted(
                [d for d in all_d if str(d.get('JV8AIH3n') or '') == '7'],
                key=lambda d: cow_rank.get(str(d.get('3X1gLufw') or ''), 999),
            )
        )
        # P2-12 (measured): ShopUseRequest (73SD2aMR) is the orb-recharge
        # request keyed by gdR2tJI9 (F_SHOP_MST id) -- it never reads
        # Z0EN6jSh/jPV7Xc4N/3X1gLufw. Special-shop purchases key on
        # jPV7Xc4N (product id). Z0EN6jSh is therefore only a display sort
        # key: keep the stable enumeration renumber below, which guarantees
        # a globally unique, gap-free order within each list.
        for n, d in enumerate(all_d):
            d['Z0EN6jSh'] = str(n + 1)
        for n, p in enumerate(all_p):
            p['Z0EN6jSh'] = str(n + 1)
        print('JP compat: JP exchange shops added: %s; fragment select groups: %s; banners mapped %d/%d; targetLv fixed %d'
              % (', '.join('%s(cat %s, %d)' % (s['key'], s['category'], len(s['products'])) for s in jp_shops['shops']),
                 ', '.join('%s(%d)' % (d['3X1gLufw'], sum(1 for p in frag_p if p['3X1gLufw'] == d['3X1gLufw'])) for d in frag_d),
                 len(did_to_bid), len(all_d), vc_lv_fixed),
              flush=True)
        unlimited = 0
        for pid, offer in list(kept_offers.items()):
            if offer['limit'] == 2147483647:
                continue
            if not _exchange_rewards_are_consumable(offer['rewards']):
                continue
            kept_offers[pid] = dict(offer, limit=2147483647)
            unlimited += 1
        for p in all_p:
            offer = kept_offers.get(str(p['jPV7Xc4N']))
            if offer and offer['limit'] == 2147483647:
                p['uYcL8IQ1'] = '-1'
        print('JP compat: consumable exchange stock unlimited on %d product(s)' % unlimited, flush=True)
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
        import player_state as ps
        import jp_craft_recovery as jcr

        req_cat = ''
        if isinstance(req, dict):
            hy = req.get('hyKs6Sn9')
            if isinstance(hy, list) and hy and isinstance(hy[0], dict):
                req_cat = str(hy[0].get('JV8AIH3n') or '')
        player = State.player
        if player is not None and req_cat in ('', '4', '7'):
            try:
                offer_limits = {str(pid): offer['limit'] for pid, offer in catalogue()[2].items()}
                jcr.recover_xenostone_counts(
                    player,
                    ps,
                    offer_limits=offer_limits,
                    state_file=getattr(st, 'STATE_FILE', None),
                )
            except Exception:
                pass
        out = orig_entry(spec, req)
        player = State.player
        if player is None or not isinstance(out, dict):
            return out
        converted_coins = normalize_raid_coins(player)
        if converted_coins > 0:
            _raid_save_reason = None
            _raid_save_ok = True
            _raid_state_file = getattr(st, 'STATE_FILE', None)
            if not _raid_state_file:
                _raid_save_ok = False
                _raid_save_reason = 'no STATE_FILE'
            else:
                try:
                    if player.save(_raid_state_file) is False:
                        _raid_save_ok = False
                        _raid_save_reason = 'save returned False'
                except Exception as _exc:
                    _raid_save_ok = False
                    _raid_save_reason = repr(_exc)
            if _raid_save_ok:
                print('JP compat: converted %d legacy raid coin(s) -> 20:%d' % (converted_coins, COMMON_RAID_COIN_ID),
                      flush=True)
            else:
                player.dirty = True
                try:
                    st.State.state_dirty = True
                except Exception:
                    pass
                print('JP compat: WARNING raid coin conversion save failed (%s)' % (_raid_save_reason,),
                      flush=True)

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
            elif (did in event_dids or did in gl_perm_dids) and not (
                req_cat == '7' and str(d.get('JV8AIH3n') or '') == '7'
            ):
                cur = str(d.get('0GgK6ytT') or '').split(':')
                if len(cur) == 2 and cur[0].isdigit():
                    if player.item_count(int(cur[0]), cur[1]) <= 0:
                        hidden_dids.add(did)
                        continue
            title = str(d.get('6uvHX2JG') or '')
            if '\u3000' in title or '메모리 플래그먼트' in title:
                d = dict(d)
                d['6uvHX2JG'] = title.replace('\u3000', ' ').replace('메모리 플래그먼트', '메모리 프래그먼트')
            kept_d.append(dict(d))

        kept_dids = {str(d.get('3X1gLufw') or '') for d in kept_d}
        kept_p = []
        for p in products:
            did = str(p.get('3X1gLufw') or '')
            if did not in kept_dids or did in hidden_dids:
                continue
            if did == owned_did and str(p.get('jPV7Xc4N')) not in owned_pids:
                continue
            kept_p.append(dict(p))
        kept_pids = {str(p.get('jPV7Xc4N')) for p in kept_p}
        kept_c = [c for c in counts if str(c.get('jPV7Xc4N')) in kept_pids]
        # Restored limits: a save that bought past the original limit during the
        # unlimited build reports at most the limit, so remaining stock is 0 and
        # never negative. The saved counts themselves are not rewritten.
        offer_limits = {str(pid): offer['limit'] for pid, offer in catalogue()[2].items()}
        for index, c in enumerate(kept_c):
            if not isinstance(c, dict):
                continue
            limit = offer_limits.get(str(c.get('jPV7Xc4N')))
            if limit is None or limit == 2147483647:
                continue
            try:
                bought = int(c.get('Q8GLK1pz') or 0)
            except (TypeError, ValueError):
                continue
            if bought > limit:
                kept_c[index] = dict(c, Q8GLK1pz=str(limit))

        def _stable_pos(item, key):
            try:
                return (0, int(str(item.get(key) or '0')))
            except (TypeError, ValueError):
                return (1, 0)

        kept_d.sort(key=lambda d: (_stable_pos(d, 'Z0EN6jSh'), str(d.get('3X1gLufw') or '')))
        kept_p.sort(key=lambda p: (_stable_pos(p, 'Z0EN6jSh'), str(p.get('jPV7Xc4N') or '')))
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
        rest = [r for r in materials if int(r['kind']) != 30]
        gil = int(gil) + sum(int(r['count']) for r in materials if int(r['kind']) == 30)
        return pay(rest, gil)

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
                # Swallow only for kinds whose GRANT path ignores the master (bag / equipment / materia /
                # vision card / currency). kind 26 (emblem) is deliberately absent: `grant_emblem` validates
                # against F_EMBLEM_ITEM_MST and returns False silently, which used to charge the price and
                # record the purchase while granting nothing.
                if (rk, rid) in gl_shop_reward_keys and rk in (20, 21, 22, 23, 27, 30, 50, 51):
                    print(f'JP compat: shop reward {rk}:{rid} missing from masters -- purchase checks skipped',
                          flush=True)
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


STORE_LINES = {
    '900105': ('내 소장품을 성석의 조각과 기꺼이 바꿔 줄게, 쿠포!',
               '성석의 조각을 모으면 또 찾아와 줘, 쿠포!'),
    '900202': ('『「덧없는 주미의 운명」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「덧없는 주미의 운명」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900215': ('『「이질적인 톱니바퀴」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「이질적인 톱니바퀴」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900217': ('『「비섹트람 정상결전」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「비섹트람 정상결전」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900221': ('『「대소환사의 발자취」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「대소환사의 발자취」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900227': ('『「마황도시에서 싸우는 자들」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「마황도시에서 싸우는 자들」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900228': ('『「SeeD가 짊어진 숙명」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「SeeD가 짊어진 숙명」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900229': ('『「낙원으로부터의 추방」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「낙원으로부터의 추방」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900230': ('『「다이의 대모험」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「다이의 대모험」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900231': ('『「왕자들의 여정」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「왕자들의 여정」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900232': ('『「극한의 강적들」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「극한의 강적들」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900233': ('『「『신』의 해방」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「『신』의 해방」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900234': ('『「로토의 문장의 인도」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「로토의 문장의 인도」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900235': ('『「클라이브 로즈필드라는 남자」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「클라이브 로즈필드라는 남자」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900236': ('『「왕도 결전」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「왕도 결전」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
    '900238': ('『「별을 둘러싼 자들의 사투」의 메모리 프래그먼트』를 내 소장품과 교환하는 쿠포!',
               '『「별을 둘러싼 자들의 사투」의 메모리 프래그먼트』를 모으면 또 찾아와 줘, 쿠포!'),
}
FIXED_STORES = (('900122', '900105'),)
KING_MOG_BASE_STORES = ('900104', '900113', '900160')
VW_AREA_STORES = {
    '947': '900202',   # 儚き珠魅の運命 (235039900)
    '951': '900215',   # 異質なる歯車 (235041600)
    '954': '900217',   # ヴィセクトラム頂上決戦 (235044000)
    '957': '900230',   # ドラゴンクエスト ダイの大冒険 (235053700)
    '961': '900221',   # 大召喚士の足跡 (235048400)
    '965': '900227',   # 魔晄都市で闘う者達 (235051300)
    '970': '900228',   # SeeDが背負う宿命 (235052100)
    '973': '900229',   # 楽園からの追放 (235053100)
    '975': '900230',   # ドラゴンクエスト ダイの大冒険 (235053700)
    '977': '900231',   # 王子たちの旅路 (235055400)
    '979': '900232',   # 極まりし強敵たち (235055800)
    '981': '900233',   # 『神』の解放 (235057400)
    '984': '900234',   # ロトの紋章の導き (235058800)
    '986': '900235',   # クライヴ・ロズフィールドという男 (235059800)
    '995': '900236',   # 王都決戦 (235061200)
    '2504': '900238',  # 星を巡る者たちの死闘 (235062900)
}
VW_DEFAULT_STORE = '900231'


def install_stores(server):
    import exvius_actions as ea
    import exvius_actions_shops as sh
    import exvius_gacha_select as gs
    from functools import lru_cache

    DM_CURRENCY = '235018200'
    DM_ANCHOR_STORE = '900225'
    DM_PLACEHOLDER_MAP = {
        '900191': '900164',        # 다크 감반테인
        '900192': '900169',        # 다크 마사무네
        '900193': '900170',        # 다크 간디바
        '900194': '900177',        # 다크 라이징 선
        '900195': '900178',        # 다크 카이저 너클
        '900196': '900197',        # 다크 하르페
        '900198': '900199',        # 다크 포차드
        '900200': '900201',        # 다크 셉터
        '900203': '900204',        # 다크 도르히
        '900205': '900206',        # 다크 액스트
        '900207': '900208',        # 다크 알데바란
        '900209': '900210',        # 다크 샤르울
        '900211': '900212',        # 다크 마이티 해머
        '900213': '900214',        # 다크 미스티 뷰트
        '900179': DM_ANCHOR_STORE,
        '900180': DM_ANCHOR_STORE,
        '900224': DM_ANCHOR_STORE, # 모그리 위병대장 어비스 20종
    }
    DM_PLACEHOLDER_STORES = frozenset(DM_PLACEHOLDER_MAP.keys())
    DM_GUARD_STORES = frozenset(('900122', *KING_MOG_BASE_STORES))

    if getattr(sh._rows, '_jp_dm_union', False):
        snapshot_rows = list(sh._rows._jp_dm_orig_rows('F_STORE_ITEM_MST'))
    else:
        snapshot_rows = list(sh._rows('F_STORE_ITEM_MST'))

    @lru_cache(maxsize=1)
    def merchants():
        medals = sh._table('F_MEDAL_EXCHANGE_MST', 'S21FT3L8')
        stores = sh._table('F_TOWN_STORE_MST', 'Z20mNDvL')
        currency = {}
        for row in snapshot_rows:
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
        return [schedule(sid, sid) for sid in sorted(merchants(), key=int)
                if sid not in fixed and sid not in DM_PLACEHOLDER_STORES]

    medals_for_union = sh._table('F_MEDAL_EXCHANGE_MST', 'S21FT3L8')
    stores_for_union = sh._table('F_TOWN_STORE_MST', 'Z20mNDvL')
    native_currency = {}
    native_products = {}
    for row in snapshot_rows:
        if str(row.get('YWF08vZS')) != '50':
            continue
        sid = str(row.get('Z20mNDvL'))
        product = medals_for_union.get(str(row.get('6uIYE15X')))
        if product and stores_for_union.get(sid, {}).get('kaG4xf3I') == '5':
            native_currency.setdefault(sid, str(product['ak2dhKm3']))
            native_products.setdefault(sid, []).append(str(row.get('6uIYE15X')))
    dm_completed = sorted((sid for sid, curr in native_currency.items()
                           if curr == DM_CURRENCY and sid not in DM_GUARD_STORES
                           and sid not in DM_PLACEHOLDER_STORES), key=int)
    dm_universe = sorted((set(dm_completed) | set(DM_PLACEHOLDER_STORES)) - DM_GUARD_STORES, key=int)
    dm_union = []
    dm_seen = set()
    for sid in dm_completed:
        for pid in native_products.get(sid, []):
            product = medals_for_union.get(pid)
            if product and str(product.get('ak2dhKm3')) == DM_CURRENCY and pid not in dm_seen:
                dm_seen.add(pid)
                dm_union.append(pid)
    dm_existing = {sid: set(native_products.get(sid, [])) for sid in dm_universe}

    if not getattr(sh._rows, '_jp_dm_union', False):
        orig_dm_rows = sh._rows

        def _dm_union_rows(name):
            rows = orig_dm_rows(name)
            if name != 'F_STORE_ITEM_MST':
                return rows
            out = list(rows)
            for sid in dm_universe:
                for pid in dm_union:
                    if pid not in dm_existing.get(sid, set()):
                        out.append({'Z20mNDvL': sid, 'YWF08vZS': '50',
                                    '6uIYE15X': pid, 'B4iVZ1CM': '0'})
            return out

        _dm_union_rows._jp_dm_union = True
        _dm_union_rows._jp_dm_orig_rows = orig_dm_rows
        sh._rows = _dm_union_rows

    def _resolve_king_mog_store(state, m):
        if not isinstance(m, dict):
            return None
        data = getattr(state, 'data', None)
        if not isinstance(data, dict):
            data = state if isinstance(state, dict) else None
        if isinstance(data, dict):
            parade = data.get('exvius_parade')
            if isinstance(parade, dict):
                area = parade.get('area')
                if area is not None:
                    sid = VW_AREA_STORES.get(str(area))
                    if sid and sid in m:
                        return sid
        best_key = None
        best_sid = None
        for sid in sorted(set(VW_AREA_STORES.values()), key=int):
            if sid not in m:
                continue
            curr = str(m[sid])
            qty = 0
            if state is not None and callable(getattr(state, 'item_count', None)):
                try:
                    qty = int(state.item_count(20, int(curr)) or 0)
                except (TypeError, ValueError):
                    qty = 0
            elif isinstance(data, dict):
                _inv = data.get('inventory')
                items = (_inv.get('items') or ()) if isinstance(_inv, dict) else ()
                for it in items if isinstance(items, (list, tuple)) else ():
                    if not isinstance(it, dict):
                        continue
                    if str(it.get('item_type')) == '20' and str(it.get('item_id')) == curr:
                        try:
                            qty += int(it.get('count') or 0)
                        except (TypeError, ValueError):
                            pass
            if qty > 0:
                key = (qty, int(sid))
                if best_key is None or key > best_key:
                    best_key = key
                    best_sid = sid
        if best_sid is not None:
            return best_sid
        return VW_DEFAULT_STORE if VW_DEFAULT_STORE in m else None

    def king_mog_store_schedules(state=None):
        m = merchants()
        if state is None:
            state = getattr(sh.State, 'player', None)
        target_sid = _resolve_king_mog_store(state, m)
        if not target_sid:
            return []
        return [schedule(base, target_sid) for base in KING_MOG_BASE_STORES]

    def _dm_placeholder_schedules():
        m = merchants()
        rows = []
        for ph in sorted(DM_PLACEHOLDER_MAP, key=int):
            target = DM_PLACEHOLDER_MAP[ph]
            if target not in m:
                target = DM_ANCHOR_STORE if DM_ANCHOR_STORE in m else None
            if target:
                rows.append(schedule(ph, target))
        return rows

    @sh._action
    def variable_store_check(spec, req):
        out = sh._reply(spec)
        m = merchants()
        out['3VS1Bhmf'] = ([schedule(base, sid) for base, sid in FIXED_STORES if sid in m]
                           + [dict(r) for r in archived_store_schedules()]
                           + _dm_placeholder_schedules()
                           + king_mog_store_schedules())
        return out

    def select_prism(spec, req):
        sh._note('Select prism: JP has no F_GACHA_SELECT_PRISM_MST; declined')
        out = ea._refresh(spec)
        out['tCq8mcNo'] = [{'UJz5QED2': '', 'oY0vAuE9': '0', 'zoU5J3Kq': '1',
                            'X1IuZnj2': '0', 'nqzG3b2v': '0', 'zJ1A6HXm': '0', '2RtVPS3b': '0'}]
        return out

    sh.archived_store_schedules = archived_store_schedules
    sh.king_mog_store_schedules = king_mog_store_schedules
    sh._dm_placeholder_schedules = _dm_placeholder_schedules
    sh._resolve_king_mog_store = _resolve_king_mog_store
    sh.variable_store_check = variable_store_check
    gs.select_prism = select_prism

    orig_table = sh._table
    if not getattr(orig_table, '_jp_unlimited_stock', False):
        def _unlimited_table(name, key=None):
            rows = orig_table(name, key)
            if name == 'F_MEDAL_EXCHANGE_MST' and isinstance(rows, dict):
                for row in rows.values():
                    if not isinstance(row, dict) or str(row.get('kR4n5DxP')) != '1':
                        continue
                    if _exchange_reward_text_is_consumable(row.get('7iJpH5zZ')):
                        row['kR4n5DxP'] = '2'
            return rows

        _unlimited_table._jp_unlimited_stock = True
        sh._table = _unlimited_table

    orig_service_master = sh._service_master
    if not getattr(orig_service_master, '_jp_unlimited_stock', False):
        def _unlimited_service_master(name):
            rows = orig_service_master(name)
            if name == 'trust_exchange' and isinstance(rows, dict):
                for row in rows.values():
                    if not isinstance(row, dict) or str(row.get('Hp54A9JM')) == '-1':
                        continue
                    if _exchange_reward_text_is_consumable(row.get('7iJpH5zZ')):
                        row['Hp54A9JM'] = '-1'
            return rows

        _unlimited_service_master._jp_unlimited_stock = True
        sh._service_master = _unlimited_service_master

    import player_state as ps_mod
    orig_groups = ps_mod.PlayerState.groups
    medal_limits = {}

    def _restored_medal_limits():
        if medal_limits:
            return medal_limits
        rows = sh._table('F_MEDAL_EXCHANGE_MST', 'S21FT3L8')
        medal_limits.update({str(iid): int(row.get('x0NDnEC9') or 0)
                             for iid, row in rows.items()
                             if isinstance(row, dict) and str(row.get('kR4n5DxP')) == '1'})
        return medal_limits

    if not getattr(orig_groups, '_jp_limit_clamped', False):
        def _clamped_groups(self, *args, **kwargs):
            out = orig_groups(self, *args, **kwargs)
            rows = out.get('R5kozET8') if isinstance(out, dict) else None
            if not isinstance(rows, list):
                return out
            try:
                limits = _restored_medal_limits()
            except Exception:
                return out
            if not limits:
                return out
            fixed = []
            for row in rows:
                if not isinstance(row, dict):
                    fixed.append(row)
                    continue
                cap = limits.get(str(row.get('S21FT3L8') or ''))
                try:
                    count = int(row.get('ngQX7a3N') or 0)
                except (TypeError, ValueError):
                    fixed.append(row)
                    continue
                fixed.append(dict(row, ngQX7a3N=str(min(count, cap)))
                             if cap is not None and count > cap else row)
            out = dict(out)
            out['R5kozET8'] = fixed
            return out

        _clamped_groups._jp_limit_clamped = True
        ps_mod.PlayerState.groups = _clamped_groups

    orig_exchange_list = sh.shop_exchange_list
    if not getattr(orig_exchange_list, '_jp_limit_clamped', False):
        def _clamped_exchange_list(spec, req):
            out = orig_exchange_list(spec, req)
            rows = out.get('ibt8aCI7') if isinstance(out, dict) else None
            if not isinstance(rows, list):
                return out
            try:
                limits = {str(iid): int(row.get('Hp54A9JM'))
                          for iid, row in sh._service_master('trust_exchange').items()
                          if isinstance(row, dict) and str(row.get('Hp54A9JM', '')).isdigit()}
            except Exception:
                return out
            fixed = []
            for row in rows:
                if not isinstance(row, dict):
                    fixed.append(row)
                    continue
                cap = limits.get(str(row.get('d9gKeu0T') or ''))
                try:
                    count = int(row.get('0zBQbX4N') or 0)
                except (TypeError, ValueError):
                    fixed.append(row)
                    continue
                fixed.append(dict(row, **{'0zBQbX4N': str(min(count, cap))})
                             if cap is not None and count > cap else row)
            out = dict(out)
            out['ibt8aCI7'] = fixed
            return out

        _clamped_exchange_list._jp_limit_clamped = True
        sh.shop_exchange_list = _clamped_exchange_list

    for rid, fn in (('i0woEP4B', variable_store_check), ('bgast6dR', select_prism),
                    ('syKz34cE', sh.shop_exchange_list)):
        sh.HANDLERS.get(rid) and sh.HANDLERS.__setitem__(rid, fn)
        gs.HANDLERS.get(rid) and gs.HANDLERS.__setitem__(rid, fn)
        ea.HANDLERS[rid] = fn
    print('JP compat: event merchants (lazy), fixed %s, select prism declined'
          % ','.join(i for _, i in FIXED_STORES), flush=True)


SLOT_SHOPS = {
    '10': ('unit_add', 'T1Lm7WdD', 'Sp8s3BoH', 'Xek7S1An'),
    '11': ('item', '4BI0WKjQ', 'ceL1tE3J', 'V1ye9G7x'),
    '12': ('equip_item', 'Xu7L1dNM', 'ay2D7mA0', 'z1ehN4mk'),
    '13': ('materia', '92LoiU76', '19ykfMgL', '9fwYE75W'),
    '14': ('friend', 'tsT4vP7w', 'Q7Lwvb9q', 'f14WH76D'),
    '15': ('material_item', '9w3Pi6XJ', '3GFW75z9', 'K3oJ2jwP'),
}
BAG_SLOT_LIMIT = 8000
BAG_EXPANDED_SHOPS = frozenset({'10', '11', '12', '13', '15'})


def expand_slots(player, shop_id, slots):
    import player_state as ps
    key, _, base_col, ext_col = SLOT_SHOPS[str(shop_id)]
    row = ps.shop_mst(shop_id) or {}
    try:
        step, price_each, slots = int(row.get(ps.SHOP_PARAM_TOKEN)), int(row.get(ps.SHOP_USE_DIA_TOKEN)), int(slots)
    except (TypeError, ValueError):
        return 'refused: bad row or amount (%r, %r)' % (row, slots)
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
                out['3oU9Ktb7'] = [self._team_row()]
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

JP_EVENT_AREAS_MODE = 'legacy'
JP_EVENT_AREAS = ('734',)
JP_EVENT_AREA_FILTER = {'9Pb24aSy': '2',
                        'Esxe71j3': '21'}
JP_EVENT_TAB = '1'
JP_EVENT_KIND = '1'
JP_EVENT_ART = 'spd_bn_list_00003.png'
JP_EVENT_CURRENCY = ''
JP_EVENT_RAID = True
JP_EVENT_MISSION_LIMIT = 0

JP_GATE_WINDOW_END = '2037-12-31 23:59:59'

_RM_AREA_FALLBACK = ('5040',)


def _jp_rm_area_list():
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
JP_RM_WINDOW = ('2020-01-01 00:00:00', '2037-12-31 23:59:59')

JP_RM_AREA_NAME = 'jp_rm_area.txt'


def _jp_exvius_root(state_file=None):
    """Writable engine root beside state/ (android: files/exvius/, local_game.py -> FFBE_DATA)."""
    import os
    if not state_file:
        try:
            import ffbe_state
            state_file = ffbe_state.STATE_FILE
        except Exception:
            state_file = None
    if state_file:
        return os.path.dirname(os.path.dirname(os.path.abspath(state_file)))
    env_root = os.environ.get('FFBE_DATA')
    return os.path.abspath(env_root) if env_root else None


def _jp_rm_area_path(state_file=None):
    import os
    path = os.environ.get('JP_RM_AREA_FILE')
    if path:
        return path
    root = _jp_exvius_root(state_file)
    return os.path.join(root, JP_RM_AREA_NAME) if root else None


def _jp_rm_area_id(state_file=None):
    """Claim one native tap. A failed request must not redirect a later entry."""
    import os
    import threading
    path = _jp_rm_area_path(state_file)
    if not path:
        return ''
    claimed = '%s.read-%d-%d' % (path, os.getpid(), threading.get_ident())
    try:
        os.replace(path, claimed)
    except OSError:
        return ''
    try:
        with open(claimed, encoding='utf-8') as fh:
            return fh.read(32).strip()
    except (OSError, UnicodeError):
        return ''
    finally:
        try:
            os.unlink(claimed)
        except OSError:
            pass


# Every tile-art name that is safe to hand the JP client: files the JP pack actually ships (the client
# resolves CRI names, so a name it lacks makes getOrCreateSpriteBatchNode return null). `event_<area>.png`
# (GL raid art) is NOT in this set; _jp_gate_fix_art serves it under a registered stand-in instead
# (build/make_jp_event_art.py -> jp_event_art.json), falling back to JP_EVENT_ART.
JP_GATE_SAFE_ART = frozenset((
    'spd_bn_list_00003.png',
    'spd_bn_top_00003.png',
    'spd_bn_list_dummy.png', 'spd_bn_top_dummy.png',
))
JP_RAID_RANKING_BG = {'734': 'raid_king_mog.png'}

JP_EVENT_TAB_RULES = {
    'exact': {'734': '1'},
    'name_contains': (),
    'default': '1',
}
JP_GATE_WIRE_TAB = {'1': '11', '2': '21', '3': '31', '4': '41', '5': '51'}

JP_RAID_MASTER_TABLES = {
    '21': ('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'),
    '22': ('F_MATERIA_MST.ndjson', 'H5jBL0Vf'),
    '23': ('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3'),
    '60': ('F_RECIPE_BOOK_MST.ndjson', 'staFu8U1'),
}
JP_RAID_BANNER_FILE, JP_RAID_BANNER_KEY = 'F_BANNER_MST.ndjson', 'fSxqkF10'
JP_RAID_BANNERS = {'734': '60003'}
JP_RAID_SUMALLY = {'734': '400107'}
_JP_RAID_BASE = None
_JP_RAID_PRUNE_LOGGED = set()


def _jp_event_policy(data_root, fallback_areas=()):
    import ffbe_player as fp
    import jp_event_archive
    player = getattr(fp.State, 'player', None)
    try:
        areas = jp_event_archive.selected_area_ids(player)
    except Exception as exc:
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
    return None


def _jp_no_personal_raid(mission_id=None, dungeon_id=None):
    return None


def _jp_raid_has_reward(row):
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
            return True
        rows = ps._load_ndjson(table[0], table[1])
        if kind == '60':
            master = rows.get(iid)
            return bool(master and str(master.get('gJf3zp8a', '')).isdigit())
        return iid in rows
    except OSError:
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
                continue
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
        mapped = JP_RAID_BANNERS.get(str(ev.get('event_id')), '0')
        ev['reward_banner_id'] = mapped if mapped in banners else '0'
    if removed and ev.get('event_id') not in _JP_RAID_PRUNE_LOGGED:
        _JP_RAID_PRUNE_LOGGED.add(ev.get('event_id'))
        print('JP compat: raid %s rewards pruned: %s' % (ev.get('event_id'), removed), flush=True)
    name = JP_RAID_NAMES.get(str(ev.get('event_id')))
    if name:
        ev['name'] = name
    ev['raid_coin'] = {'kind': 20, 'id': raid_coin_id_for_event(ev.get('event_id'), ev.get('raid_coin'))}
    try:
        _ppc = int(ev.get('points_per_coin') or 0)
    except (TypeError, ValueError):
        _ppc = 0
    if _ppc <= 0:
        ev['points_per_coin'] = 10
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
    background = _jp_raid_backgrounds().get(str(ev.get('event_id')))
    if background:
        ev['menu_background'] = background
    return ev


_JP_RAID_BG = None
JP_RAID_TRACE_PATH = '/storage/emulated/0/Android/data/com.exvius.jpkorean.app/files/jp_raid_menu.log'


def _jp_raid_menu_trace(inner):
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
    '948': '팬 페스타 2018 레이드',
    '972': '투기장의 사투',
    '988': 'FFBE NYC 라이브스트림 레이드',
    '1004': '장밋빛 가시밭길',
    '1083': '툼 레이더: 잃어버린 계곡',
    '9913': '기계생명체를 파괴하라 (2022)',
    '9920': '붕괴에 대비하라!',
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
    '6390': '셰바트 습격!\u3000아버지의 유산',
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
GL_PORTED_RAID_COIN_IDS = frozenset({
    1209000825, 1209000865, 1209001140, 1209001472, 1209001748,
})


def raid_coin_id_for_event(event_id, raw_coin=None) -> int:
    eid = str(event_id or '').strip()
    mapped = JP_RAID_COINS.get(eid)
    if mapped:
        return int(mapped)
    if isinstance(raw_coin, dict):
        try:
            rid = int(raw_coin.get('id') or 0)
        except (TypeError, ValueError):
            rid = 0
        if rid > 0:
            return rid
    return COMMON_RAID_COIN_ID


LEGACY_RAID_COIN_IDS = frozenset(
    {int(v) for v in JP_RAID_COINS.values() if int(v) != COMMON_RAID_COIN_ID} | {106309500}
)
_LEGACY_RAID_COIN_IDS_CACHE = None


def _legacy_raid_coin_ids(ps=None) -> frozenset:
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
    """개별 레이드 코인 복원 이후에는 개별 코인을 공통 모그리 코인으로 흡수하지 않는다.
    중복된 공통 모그리 코인 행 병합 및 상한 클램프만 안전하게 수행한다.
    """
    if player is None:
        return 0
    inv = (getattr(player, 'data', None) or {}).get('inventory')
    items = inv.get('items') if isinstance(inv, dict) else None
    if not isinstance(items, list):
        return 0
    import player_state as ps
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
    if not changed:
        if common_row is not None and common_sum > max_cap:
            common_row['count'] = max_cap
            player.dirty = True
        return 0
    if common_sum > max_cap:
        print(
            'JP compat: raid coin merge clamped %d -> %d (20:%d cap)'
            % (common_sum, max_cap, COMMON_RAID_COIN_ID),
            flush=True,
        )
        common_sum = max_cap
    if common_row is not None:
        common_row['count'] = common_sum
    inv['items'] = kept
    _enforce_bag_total_slot_budget(ps, inv['items'])
    player.dirty = True
    return 0
JP_RAID_COUNTERPARTS = {
    '776': '734',
    '874': '824',
    '3002': '222',
    '3011': '722',
    '3012': '751',
    '3013': '761',
}
JP_RAID_REST_SECONDS = 2400 * 3600


def _jp_raid_ranking_row(area, background=''):
    sumally = JP_RAID_SUMALLY.get(str(area))
    if not sumally:
        return None
    return {'L84eYzxv': sumally,
            'C8Qf5bs6': '1',
            'BGFw7qi4': '', '2oL4dNFy': '', '0dh7yRIN': '',
            '4yT7FUqj': str(background or ''),
            'td06MKEX': '0'}


def _jp_gate_raid_ranking(inner):
    tag = '0xkoNP8U'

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


def _rm_has_idle_cow_level(data, rm_mid=None):
    # CoW depart() writes the scaler's level into exvius_tfa.active even
    # without a native TFA run. Only recognise that exact, redundant record.
    tfa = data.get('exvius_tfa')
    active = tfa.get('active') if isinstance(tfa, dict) else None
    if not isinstance(active, dict) or set(active) not in (
            {'mission_id', 'boss_level', 'season'}, {'mission_id', 'boss_level', 'season', 'mission'}):
        return False
    mid, level, season = active['mission_id'], active['boss_level'], active['season']
    if not isinstance(mid, str) or not mid.isdecimal() or active.get('mission', mid) != mid:
        return False
    if type(level) is not int or not 1 <= level <= 99 or type(season) is not int:
        return False
    # depart() does not write an unchanged level. A season that has
    # never been adjusted therefore has no entry and defaults to Lv.1.
    levels = data.get('cow_levels', {})
    if not isinstance(levels, dict):
        return False
    selected = levels.get(str(season), 1)
    if type(selected) is not int or selected != level:
        return False
    repeat = data.get('exvius_repeat', {})
    if not isinstance(repeat, dict):
        return False
    attempt = repeat.get('attempt')
    if attempt is not None:
        # serve_switches() initializes a missing attempt to {} on login.
        # Only that empty mapping is idle without a terminal status.
        if not isinstance(attempt, dict):
            return False
        if attempt and attempt.get('status') not in ('completed', 'retired'):
            # Older clients could leave a bare attempt for this exact RM
            # request. begin_attempt reuses its sequence on retry.
            if (not rm_mid or set(attempt) != {'mid', 'sequence', 'status'} or
                    attempt['status'] != 'pending' or attempt['mid'] != rm_mid or
                    type(attempt['sequence']) is not int or attempt['sequence'] < 1):
                return False
    import jp_cow_ui
    info = jp_cow_ui._tfa_mission_info(mid)
    return bool(info and info[1] == season and info[2] == jp_cow_ui.tier_for_level(level))


def install_rm_modes(server=None):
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

    base_begin = am._begin

    def _begin(name, f, row, op, extra=None):
        # Run inside the upstream _handler rollback boundary. Refused starts
        # restore the selection. Native TFA runs and pending attempts still block.
        if name == 'rm' and not f.get('active') and str(row.get('uv60hgDW')) in areas:
            data = am.State.player.data
            if _rm_has_idle_cow_level(data, str(row['qo3PECw6'])):
                data['exvius_tfa']['active'] = None
        return base_begin(name, f, row, op, extra)

    am._begin = _begin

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

    import threading
    entry = threading.local()
    base_feature = am._feature
    # Ignore any unconsumed tap from a previous launch before accepting requests.
    _jp_rm_area_id(state_file)

    def _select_area(f, entered=''):
        groups = f.setdefault('groups', {})
        old = str(f.get('area') or '')
        target = entered if entered in areas else (old if old in areas else default_area())
        if target != old:
            for key in ('dungeon', 'mission', 'last_completed', 'run', 'active'):
                f.pop(key, None)
            groups.pop('Wmr7y9a0', None)
        f['area'] = target
        header = (groups.get('Q4kJKh8b') or [{}])[0]
        if str(header.get('uv60hgDW')) != target:
            groups.pop('Q4kJKh8b', None)

    def _feature(name, spec):
        entered = getattr(entry, 'area', None)
        if name != 'rm' or entered is None:
            f = base_feature(name, spec)
            # Retarget only the working copy owned by the upstream handler.
            # A refusal must leave the original checkpoint and active run intact.
            if name == 'rm' and getattr(entry, 'map_retire', False) and f.get('run'):
                # A map-level give-up reports mission 0 even on an interrupted
                # battle. Do not drop the live run before the handler accepts.
                f['active'] = None
            mid = getattr(entry, 'start_mid', None) if name == 'rm' else None
            if mid and f.get('run') and mid != str(f.get('mission')):
                row = _mission('rm', mid)
                am._need(str(row['U9iHsau3']) == str(f.get('dungeon')), 'RM dungeon mismatch')
                rows = _missions('rm', f['dungeon'])
                pos = next(i for i, r in enumerate(rows) if str(r['qo3PECw6']) == mid)
                f.update(active=None, mission=mid,
                         last_completed=str(rows[pos - 1]['qo3PECw6']) if pos else '0')
            return f
        # A reply template is not a checkpoint. Only persisted RM state may
        # resume a dungeon. Select on the working copy, before snapshot checks.
        seed = dict(spec)
        seed.pop('Wmr7y9a0', None)
        seed.pop('Q4kJKh8b', None)
        f = base_feature(name, seed)
        _select_area(f, entered)
        return f

    def _rm(f, player=None):
        _select_area(f)
        groups = f['groups']
        base_rm(f, player)
        area = str(groups['Q4kJKh8b'][0].get('uv60hgDW'))
        groups['Q4kJKh8b'] = [{'uv60hgDW': area, 'VjJQ51uG': JP_RM_WINDOW[0], 'm8ivD4NX': JP_RM_WINDOW[1]}]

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

    base_entry = am.HANDLERS['wx5sg9ye']

    def rm_entry(spec, req):
        previous = getattr(entry, 'area', None)
        try:
            entered = _jp_rm_area_id(state_file)
            entry.area = entered if entered in areas else ''
            print('JP rm: entry, selected area %r' % entry.area, flush=True)
            return base_entry(spec, req)
        finally:
            entry.area = previous

    base_helper = am._helper

    def _helper(op):
        try:
            return base_helper(op)
        except am._Refused as e:
            if 'friend roster' not in str(e):
                raise
            helper = str(op.get('dUX7Pt5i') or op.get('w40YsHIz') or '')
            print('JP rm: helper %s (unit %s) not in friends.yaml; accepted like a normal quest'
                  % (helper, op.get('qLke7K8f')), flush=True)
            return helper

    am._feature = _feature
    am._missions, am._mission, am._rm, am._helper = _missions, _mission, _rm, _helper

    base_start = am.HANDLERS['7FyJS3Zn']
    prior_cleared = {}

    def rm_start(spec, req):
        prepared = getattr(entry, 'prepared', None)
        if prepared is not None:
            # The pipeline already started this mission. Preserve unrelated
            # response fields added by the steps preceding serve_actions.
            return am._refresh({**(spec or {}), **prepared})
        op = am._node(req, 'jQsE54Iz') if isinstance(req, dict) else None
        mid = str((op or {}).get('qo3PECw6') or '')
        player = am.State.player
        if not mid or player is None:
            return spec
        data = player.data
        rm, tfa = data.get('exvius_rm'), data.get('exvius_tfa', {})
        if not isinstance(rm, dict) or not rm.get('run') or not isinstance(tfa, dict):
            return spec
        active = rm.get('active') or {}
        if not isinstance(active, dict) or (active and not active.get('mission')):
            return spec
        if tfa.get('active') and (not _rm_has_idle_cow_level(data, mid) or
                                  (active and active.get('mission') != mid)):
            return spec
        if active and any((data.get('exvius_' + name) or {}).get('active')
                          for name in am.TAGS if name not in ('rm', 'tfa')):
            return spec
        previous = getattr(entry, 'start_mid', None)
        entry.start_mid = mid
        try:
            out = base_start(spec, req)
        finally:
            entry.start_mid = previous
        if out is spec or active.get('mission') == mid:
            return out
        try:
            done = data['progress']['cleared_challenges'].get(mid) or ()
            prior_cleared.clear()
            prior_cleared[mid] = {str(i) for i in done}
        except Exception as e:  # noqa: BLE001
            print('JP rm: prior challenge snapshot skipped: %r' % (e,), flush=True)
        try:
            import jp_mission
            jp_mission.on_start(req)
        except Exception as e:  # noqa: BLE001
            print('JP rm: continue count not reset: %r' % (e,), flush=True)
        return out

    def rm_action_pipeline(pipeline, spec, *args, **kwargs):
        # Run the real, rollback-protected action once before observe_load,
        # reward hooks or save_state. Never enter the pipeline on refusal.
        plaintext = kwargs.get('plaintext', args[1] if len(args) > 1 else None)
        routed = kwargs.get('mid', args[2] if len(args) > 2 else None)
        req = ea._request(plaintext)
        op = ea._node(req, 'jQsE54Iz') or {}
        mid = str(op.get('qo3PECw6') or '')
        if not mid or (routed is not None and str(routed) != mid):
            return None
        rid = kwargs.get('reply_id', args[0] if args else None)
        retire = rid == 'e0R3iDm1'
        out = rm_retire(spec, req) if retire else rm_start(spec, req)
        if out is spec:
            return None
        if retire:
            # A retirement is never a battle load or a result. In particular,
            # map give-up uses '0', which must not become a new attempt.
            if len(args) > 2:
                args = (*args[:2], None, *args[3:])
            else:
                kwargs['mid'] = None
        previous = getattr(entry, 'prepared', None)
        extra = 'nE7pV2wr' if retire else 'jQsE54Iz'
        entry.prepared = {key: out[key] for key in (*am.TAGS['rm'], extra) if key in out}
        try:
            return pipeline(spec, *args, **kwargs)
        finally:
            entry.prepared = previous

    am._jp_rm_action_pipeline = rm_action_pipeline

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

    base_retire = am.HANDLERS['e0R3iDm1']

    def rm_retire(spec, req):
        prepared = getattr(entry, 'prepared', None)
        if prepared is not None:
            return am._refresh({**(spec or {}), **prepared})
        op = am._node(req, 'jQsE54Iz') if isinstance(req, dict) else None
        mid = str((op or {}).get('qo3PECw6', ''))
        player = am.State.player
        if not mid or player is None:
            return spec
        rm = player.data.get('exvius_rm')
        if not isinstance(rm, dict):
            return spec
        active = rm.get('active') or {}
        if not isinstance(active, dict):
            return spec
        running = active.get('mission')
        previous = getattr(entry, 'map_retire', False)
        entry.map_retire = mid == '0'
        try:
            out = base_retire(spec, req)
        finally:
            entry.map_retire = previous
        if out is spec or not running:
            return out
        # Close only the bare attempt belonging to the battle just retired.
        # Preserve unrelated, paid and partially settled receipts verbatim.
        repeat = player.data.get('exvius_repeat')
        attempt = repeat.get('attempt') if isinstance(repeat, dict) else None
        if (isinstance(attempt, dict) and set(attempt) == {'mid', 'status', 'sequence'}
                and attempt['mid'] == running and attempt['status'] == 'pending'
                and type(attempt['sequence']) is int and attempt['sequence'] > 0):
            attempt['status'] = 'retired'
        return out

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
    tag = '0xkoNP8U'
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
        out['Q4kJKh8b'] = [{'uv60hgDW': area,
                            'VjJQ51uG': JP_RM_WINDOW[0],
                            'm8ivD4NX': JP_RM_WINDOW[1]}]
        return out

    return serve_event_gate


_JP_PARADE_AREAS = None


def _jp_parade_area_set():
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
                            'XY5ZfS0w': JP_GATE_WINDOW_END, '0dh7yRIN': JP_GATE_WINDOW_END,
                            'RdV4nK8w': '2' if 2000 <= int(area) <= 2008 else '0',
                            'td06MKEX': parade_schedule_for_area(area)}
                           for area in sorted(present, key=lambda a: (0 if a == '2512' else 1 if a == '2008' else 2, int(a)))]
        return out

    return serve_event_gate


JP_PARADE_DECKS = 16


def _jp_pad_parade_decks(inner):
    import copy

    def special_party(self, kind):
        # P0-3: upstream special_party() deepcopies ALL main decks 0-4 when '8'
        # is first created (player_state.py:4764-4774). Detect that first-create
        # BEFORE calling inner, so the fresh copy can be de-duplicated below.
        existed = str(kind) == '8' and '8' in (
            (getattr(self, 'data', {}) or {}).get('party', {}).get('special') or {})
        party = inner(self, kind)
        if str(kind) == '8' and isinstance(party, dict):
            if not existed:
                # Brand-new special party: keep only deck id 0 (or the active
                # deck) populated; clear members of every other deck (1..15)
                # so a new save never inherits clones of the main party.
                active_id = str(party.get('active_deck', 0))
                _main_by_id = {str(_d.get('id')): _d for _d in
                               (self.data.get('party') or {}).get('decks') or []
                               if isinstance(_d, dict)}
                for _d in party.get('decks') or []:
                    if not isinstance(_d, dict):
                        continue
                    if str(_d.get('id')) in ('0', active_id):
                        # Inner wrappers may have emptied every deck on
                        # first create; restore the kept deck from main.
                        _src = _main_by_id.get(str(_d.get('id')))
                        if _src is not None:
                            _d['members'] = copy.deepcopy(_src.get('members') or [])
                    else:
                        _d['members'] = []
            decks = party.setdefault('decks', [])
            have = {str(d.get('id')) for d in decks if isinstance(d, dict)}
            main = {str(d.get('id')): d for d in (self.data.get('party') or {}).get('decks') or []}
            base = (decks[0] if decks else None) or next(iter(main.values()), None) or {'members': []}
            added = 0
            for i in range(JP_PARADE_DECKS):
                if str(i) in have:
                    continue
                # Keep only the initial active deck populated. Padding every
                # missing preset with a deepcopy of the main party duplicated
                # units already shown in the CoW deck 16 and in other decks.
                members = (copy.deepcopy(base.get('members') or [])
                           if not have and i == 0 else [])
                decks.append({'id': i, 'name': 'Party %d' % (i + 1),
                              'members': members})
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
            row['Mmex5dU8'] = str(JP_RAID_REST_SECONDS)
        ranking = _jp_raid_ranking_row(event.get('event_id'), event.get('menu_background'))
        if ranking is not None:
            out['rgGd0q21'] = [ranking]
        return out
    return personal_menu_groups


_JP_RAID_MISSIONS_BY_DID = None
_JP_EXTRA_RAIDS = None


def _jp_raid_missions_by_dungeon():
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
            if not milestones:
                # P2-10: JP-only raid with no GL counterpart -> safe default
                # personal milestones. Only rewards passing the JP master
                # check (_jp_raid_has_reward, i.e. JP-valid ids that also
                # survive _jp_raid_event pruning) are used, and each
                # milestone id lives in an event-scoped namespace so ids
                # can never collide across raid events.
                _coin = {'kind': 20, 'id': raid_coin_id_for_event(area), 'count': 10}
                if _jp_raid_has_reward(_coin):
                    _pts = sorted({int(v) for v in _jp_raid_mission_points(mids).values()})
                    milestones = [{
                        'id': 'jp-extra-%s-%d' % (area, _p),
                        'milestone_id': 'jp-extra-%s-%d' % (area, _p),
                        'points': _p,
                        'label': 'Raid %s: %d points' % (area, _p),
                        'rewards': [dict(_coin)],
                    } for _p in _pts]
            ev = {
                'event_id': area,
                'dungeon_id': did,
                'dungeon_ids': [did],
                'name': JP_RAID_NAMES.get(area) or ('Raid ' + area),
                'menu_background': _jp_raid_backgrounds().get(area) or 'raid_king_mog.png',
                'reward_banner_id': '0',
                'mission_points': _jp_raid_mission_points(mids),
                'raid_coin': {'kind': 20, 'id': raid_coin_id_for_event(area)},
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


_JP_AREA_ROWS = None
_JP_EVENT_AREAS_ACTIVE = None


def _jp_area_master():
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
    global _JP_GENERIC_PARADE_AREAS
    if _JP_GENERIC_PARADE_AREAS is None:
        areas = _jp_area_master()
        _JP_GENERIC_PARADE_AREAS = frozenset(
            a for a in _jp_parade_area_set()
            if str((areas.get(a) or {}).get('G4L0YIB2') or '').strip() in JP_GENERIC_PARADE_NAMES
        )
    return _JP_GENERIC_PARADE_AREAS


def _jp_open_event_areas():
    import player_state as ps
    import jp_seal_room
    areas = _jp_area_master()
    dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
    missions = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
    with_mission = {str(row.get('U9iHsau3') or '') for mid, row in missions.items()
                    if mid and str(row.get('U9iHsau3') or '')}
    servable = {str(row.get('uv60hgDW') or '') for did, row in dungeons.items()
                if str(did) in with_mission and str(did) not in _JP_HIDDEN_DUNGEON_IDS
                and str(row.get('uv60hgDW') or '')}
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
    area_row = area_row or {}
    area = str(area_row.get('uv60hgDW') or '')
    try:
        import jp_event_archive as archive
        tab = archive.tab_for(area)
    except Exception:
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


JP_GATE_SUB_TABS = {'1': 5, '2': 5, '3': 5, '4': 5, '5': 5}


def _jp_gate_wire_tab(tab, sub=0):
    tab = str(tab or '1')
    base = JP_GATE_WIRE_TAB.get(tab, '11')
    try:
        sub = max(0, min(4, int(sub or 0)))
    except (TypeError, ValueError):
        sub = 0
    return str(int(base) + sub)


def _jp_gate_sub(area_row):
    try:
        import jp_event_archive as archive
        return archive.sub_for(str((area_row or {}).get('uv60hgDW') or ''))
    except Exception:
        return 0


_JP_EVENT_ART_MAP = None
_JP_EVENT_AREA_MAP = None
_JP_EVENT_ART_NOTE = [False]


def _jp_event_document():
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parent / 'jp_event_art.json'
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _jp_event_art_map():
    global _JP_EVENT_ART_MAP, _JP_EVENT_AREA_MAP
    if _JP_EVENT_ART_MAP is not None:
        return _JP_EVENT_ART_MAP
    document = _jp_event_document()
    stamp = document.get('stamp') or '-'
    print('JP compat: event art stamp=%s' % stamp, flush=True)
    _JP_EVENT_AREA_MAP = {str(k): str(v) for k, v in (document.get('by_area') or {}).items()}
    _JP_EVENT_ART_MAP = {str(k): str(v) for k, v in (document.get('by_global') or {}).items()}
    if not _JP_EVENT_ART_MAP and not _JP_EVENT_AREA_MAP and not _JP_EVENT_ART_NOTE[0]:
        _JP_EVENT_ART_NOTE[0] = True
        print('JP compat: jp_event_art.json not found; gate tile art -> %s' % JP_EVENT_ART, flush=True)
    return _JP_EVENT_ART_MAP


def _jp_event_area_map():
    _jp_event_art_map()
    return _JP_EVENT_AREA_MAP or {}


JP_TOWER_GATE_AREAS = frozenset(('1000', '1001', '1002', '1003', '1004', '1005', '1006', '1007'))


def _jp_gate_gl_only(name):
    name = str(name or '')
    if name.startswith('Banner-'):
        return True
    return name.startswith('event_') and name.endswith('.png') and name[6:-4].isdigit()


def _jp_gate_fix_art(row, full=True):
    art_map = _jp_event_art_map()
    area_map = _jp_event_area_map()
    area = str(row.get('uv60hgDW') or '')
    row, changed = row, False
    for key in ('4yT7FUqj', 'A5efbo71'):
        name = str(row.get(key) or '')
        mapped = area_map.get(area) if full else None
        if mapped:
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
    if area in JP_TOWER_GATE_AREAS:
        import jp_survival
        banner_id, _art = jp_survival.tower_banner(area)
        if str(row.get('C8Qf5bs6') or '0') != '0':
            row = dict(row)
            row['C8Qf5bs6'] = '0'
            changed = True
        if banner_id and str(row.get('fSxqkF10') or '0') != banner_id:
            row = dict(row)
            row['fSxqkF10'] = banner_id
            changed = True
    return row, changed


def _jp_gate_served_areas(default):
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
    tag, tab_tag, area_tag = '0xkoNP8U', 'qnUhs32P', 'uv60hgDW'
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
            if str(row.get('U9iHsau3') or '') == '90009' or str(row.get('U9iHsau3') or '') in _JP_HIDDEN_DUNGEON_IDS:
                changed = True
                continue
            if str(row.get('qo3PECw6') or '') in drop_to_keep:
                changed = True
                continue
            if area in rm_areas and area in served:
                if area in seen_rm_areas:
                    changed = True
                    continue
                seen_rm_areas.add(area)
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
            if area in served and str(row.get('oY0vAuE9') or '0') == '0':
                row = dict(row)
                row['oY0vAuE9'] = '99'
                changed = True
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

    os.environ['EXVIUS_EVENT_ARCHIVE'] = '0'

    for mod in (cfg, fp):
        mod.EVENT_GATE_AREAS = areas
        mod.EVENT_GATE_TAB = JP_EVENT_TAB
        mod.EVENT_GATE_KIND = JP_EVENT_KIND
        mod.EVENT_GATE_ART = JP_EVENT_ART
        mod.EVENT_GATE_WINDOW_END = JP_GATE_WINDOW_END
        mod.EVENT_GATE_CARRIERS = ('lEHBdOEf', '6H1R9WID', '4kA1Ne05', 'Daud71Hn', '0D9mpGUR')
    fp.load_policy = _jp_event_policy
    fp.event_gate_art = _jp_event_gate_art

    cfg.EVENT_CURRENCY = JP_EVENT_CURRENCY
    fb.EVENT_CURRENCY = JP_EVENT_CURRENCY

    import ffbe_pipeline as pl
    fp.serve_event_gate = _jp_gate_tab_rows(fp.serve_event_gate, areas)
    pl.serve_event_gate = fp.serve_event_gate

    fp.serve_event_gate = _jp_gate_raid_ranking(fp.serve_event_gate)
    pl.serve_event_gate = fp.serve_event_gate

    fp.serve_event_gate = _jp_gate_rm_event(fp.serve_event_gate)
    pl.serve_event_gate = fp.serve_event_gate

    fp.serve_event_gate = _jp_gate_parade_events(fp.serve_event_gate)
    pl.serve_event_gate = fp.serve_event_gate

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
                if dungeon in _JP_HIDDEN_DUNGEON_IDS:
                    continue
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

    import player_state as _ps
    if not getattr(_ps.PlayerState.special_party, '_jp_padded', False):
        _ps.PlayerState.special_party = _jp_pad_parade_decks(_ps.PlayerState.special_party)
        _ps.PlayerState.special_party._jp_padded = True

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

    if JP_EVENT_MISSION_LIMIT:
        install_mission_cap(JP_EVENT_MISSION_LIMIT)

    install_home_prewarm(server)
    fp._jp_events_installed = True
    shown = ','.join(areas[:8]) + (',...(%d total)' % len(areas) if len(areas) > 8 else '')
    print('JP compat: event gate areas %s (mode %s), tab %s, currency %r, raid %s, art %s, archive off'
          % (shown, JP_EVENT_AREAS_MODE, JP_EVENT_TAB, JP_EVENT_CURRENCY, JP_EVENT_RAID,
             'raid_king_mog' if JP_EVENT_RAID else JP_EVENT_ART), flush=True)


def install_home_prewarm(server):
    if server is None or getattr(server, '_jp_home_prewarm_installed', False):
        return
    if not hasattr(server, 'reply_pipeline'):
        return
    import threading
    import time as _t

    _lock = threading.Lock()
    _started = False
    _ready = set()
    _LOGIN_PROF_IDS = frozenset({'75fYdNxq', 'X07iYtp5', '2eK5Vkr8', '4rjw5pnv', 'AJhnI37s', 'Daud71Hn', 'vw9RP3i4'})
    _profiled_ids = set()
    _inner = server.reply_pipeline

    # 268 ships PIPELINE of mutable Step(key, call, ...), not STAGES.
    def _timed(fn, name):
        def run(ctx, *args, **kwargs):
            rid = getattr(ctx, 'reply_id', None)
            if rid not in _LOGIN_PROF_IDS or rid in _profiled_ids:
                return fn(ctx, *args, **kwargs)
            start = _t.monotonic()
            result = fn(ctx, *args, **kwargs)
            elapsed = (_t.monotonic() - start) * 1000
            if elapsed >= 30:
                print('LOGIN_STEP %s %s %.1fms' % (rid, name, elapsed), flush=True)
            return result
        return run

    try:
        import ffbe_pipeline as _pl
        if not getattr(_pl, '_jp_init1_prof', False):
            for step in _pl.PIPELINE:
                step.call = _timed(step.call, step.key)
            _pl._jp_init1_prof = True
    except (ImportError, AttributeError, TypeError):
        pass

    def _run():
        t0 = _t.monotonic()

        def _step(fn):
            # Only immutable master inputs here. Player grants and save
            # mutations stay on the normal, STATE_LOCK-protected request.
            try:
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
        # Seal rows and login rewards have their own mutable caches.
        # Their normal first carrier fills them once, without racing this worker.
        print('JP compat: home prewarm done in %.0fms' % ((_t.monotonic() - t0) * 1000.0), flush=True)
        _index_when_ready('masters')

    def _index_when_ready(phase):
        with _lock:
            if phase in _ready:
                return
            _ready.add(phase)
            if len(_ready) != 2:
                return
        try:
            import player_state as _ps_bg
            import jp_fast_index as _jfi
            _mst_dir_bg = getattr(_ps_bg, 'MST_DIR', None)
            if _mst_dir_bg:
                _jfi.start_after_prewarm(_mst_dir_bg)
        except Exception as exc:  # noqa: BLE001
            print('JP compat: bg sqlite index skipped (%r)' % (exc,), flush=True)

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
        if reply_id == 'Daud71Hn':
            _index_when_ready('home')
        if reply_id in ('75fYdNxq', 'AJhnI37s', 'Daud71Hn') and not _started:
            with _lock:
                if not _started:
                    _started = True
                    threading.Thread(target=_run, name='jp-home-prewarm', daemon=True).start()
        return out

    server.reply_pipeline = _reply
    server._jp_home_prewarm_installed = True


def install_mission_cap(limit):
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
    pl.serve_event_gate = serve_event_gate
    print('JP compat: event gate mission cap %d per area (difficulties beyond it stay locked)' % limit,
          flush=True)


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
    return max(0, min(int(val or 0), GIL_POSSESSION_LIMIT))


def _install_gil_cap_patch():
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


_CHRONICLE_MASTER_CACHE = {}


def _chronicle_master_data():
    import json
    import os
    from player_state import MST_DIR, _load_ndjson

    mst_dir = str(MST_DIR or '')
    cached = _CHRONICLE_MASTER_CACHE.get(mst_dir)
    if cached is not None:
        return cached
    dungeons = _load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
    missions = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
    items = _load_ndjson('F_ITEM_MST.ndjson', 'tL6G9egd')
    open_missions_by_did = {}
    for mid, mrow in missions.items():
        if not isinstance(mrow, dict) or not str(mid).isdigit():
            continue
        if str(mrow.get('1C7GDEv4') or '') != '':
            continue
        did = str(mrow.get('U9iHsau3') or '')
        if did:
            open_missions_by_did.setdefault(did, []).append(str(mid))
    challenges_by_mid = {}
    chal_path = os.path.join(mst_dir, 'F_CHALLENGE_MST.ndjson')
    if os.path.isfile(chal_path):
        from jp_fast_index import rows
        for crow in rows(chal_path):
            cmid = str(crow.get('qo3PECw6') or '')
            if not cmid:
                continue
            challenges_by_mid.setdefault(cmid, []).append({
                'id': str(crow.get('V36ygRYs') or ''),
                'condition': str(crow.get('Pzn5h0Ga') or ''),
                'rewards': str(crow.get('dX6cor8j') or ''),
            })
    demand_by_iid = {}
    recipe_path = os.path.join(mst_dir, 'F_RECIPE_MST.ndjson')
    if os.path.isfile(recipe_path):
        with open(recipe_path, encoding='utf-8') as fh:
            for line in fh:
                if '23503' not in line:
                    continue
                rrow = json.loads(line)
                for entry in str(rrow.get('HS7V6Ww1') or '').split(','):
                    parts = entry.strip().split(':')
                    if len(parts) >= 3 and parts[0] == '20' and parts[1].isdigit() and parts[2].isdigit():
                        demand_by_iid[parts[1]] = demand_by_iid.get(parts[1], 0) + int(parts[2])
    medal_table = {}
    mission_ids = set()
    for did, drow in dungeons.items():
        if not isinstance(drow, dict):
            continue
        ki = str(drow.get('4TMf2Kjy') or '').strip()
        if not ki:
            continue
        medal_iids = []
        for entry in ki.split(','):
            parts = entry.strip().split(':')
            if len(parts) >= 2 and parts[0] == '20' and parts[1].startswith('23503'):
                irow = items.get(parts[1])
                if isinstance(irow, dict) and str(irow.get('9J6uRe8f') or '') == '99999':
                    medal_iids.append(parts[1])
        if not medal_iids:
            continue
        mids = open_missions_by_did.get(str(did), ())
        if not mids:
            continue
        mission_ids.update(mids)
        for medal_iid in medal_iids:
            supply = 0
            for cmid in mids:
                for crow in challenges_by_mid.get(cmid, ()):
                    for entry in str(crow.get('rewards') or '').split(','):
                        parts = entry.strip().split(':')
                        if len(parts) >= 3 and parts[0] == '20' and parts[1] == medal_iid and parts[2].isdigit():
                            supply += int(parts[2])
            shortfall = demand_by_iid.get(medal_iid, 0) - supply
            if shortfall <= 0:
                continue
            top_count = min(100, (shortfall + 9) // 10)
            for cmid in mids:
                level = int(cmid[-2:])
                if level <= 0:
                    continue
                count = min(100, (top_count * level + 9) // 10)
                if count > 0:
                    medal_table[str(cmid)] = '20:%s:%d:100' % (medal_iid, count)
    data = {
        'medal_table': medal_table,
        'mission_ids': frozenset(mission_ids),
        'challenges_by_mid': challenges_by_mid,
    }
    _CHRONICLE_MASTER_CACHE[mst_dir] = data
    return data


def _chronicle_medal_drop_table():
    return _chronicle_master_data()['medal_table']


def _chronicle_mission_ids():
    return _chronicle_master_data()['mission_ids']


def _ensure_pending_attempt(player, mid, spec=None):
    if player is None or getattr(player, 'mode', '') == 'frozen' or not mid:
        return False
    if spec is not None:
        from ffbe_config import RESULT_TAG
        if not isinstance(spec, dict) or RESULT_TAG not in spec:
            return False
    state = player.data.get('exvius_repeat') or {}
    attempt = state.get('attempt') or {}
    if attempt.get('mid') == str(mid) and attempt.get('status') in ('pending', 'completed'):
        return False
    import exvius_repeat as er
    return bool(er.begin_attempt(player, mid))


def _backfill_chronicle_challenge_items(player, mid=None):
    granted_rows = []
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return granted_rows
    # Avoid building the challenge/reward tables for a save with no
    # chronicle clears. A chronicle dungeon always consumes a 23503* medal.
    if not mid:
        import player_state as ps
        cleared = player.cleared_challenges or {}
        if not cleared:
            return granted_rows
        if str(ps.MST_DIR or '') not in _CHRONICLE_MASTER_CACHE:
            missions = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
            dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
            for cmid, completed in cleared.items():
                did = str((missions.get(str(cmid)) or {}).get('U9iHsau3') or '')
                if completed and '23503' in str((dungeons.get(did) or {}).get('4TMf2Kjy') or ''):
                    break
            else:
                return granted_rows
    data = _chronicle_master_data()
    if mid:
        target_mids = [str(mid)] if str(mid) in data['mission_ids'] else []
    else:
        try:
            cleared_map = player.cleared_challenges or {}
        except Exception:
            cleared_map = {}
        target_mids = [m for m in sorted(data['mission_ids']) if cleared_map.get(m)]
    if not target_mids:
        return granted_rows
    import exvius_repeat as er
    ledger_root = player.data.setdefault('jp_chronicle_claims_v1', {})
    repeat_state = player.data.setdefault('exvius_repeat', {})
    claims_root = repeat_state.setdefault('non_lapis_claims', {})
    changed = False
    for cmid in target_mids:
        try:
            cleared = {str(c) for c in (player.cleared_challenges.get(cmid) or ())}
        except Exception:
            cleared = set()
        if not cleared:
            continue
        ledger = ledger_root.setdefault(cmid, [])
        claims_for_mid = claims_root.setdefault(cmid, {})
        paid_set = {str(x) for x in (((player.data.get('progress') or {}).get('paid_challenges') or {}).get(cmid) or ())}
        for crow in data['challenges_by_mid'].get(cmid, ()):
            cid = str(crow.get('id') or '')
            if cid not in cleared:
                continue
            claim = claims_for_mid.get(cid)
            if not isinstance(claim, dict):
                claim = {'legacy_completed_unknown_receipt': cid in paid_set, 'entries': []}
                claims_for_mid[cid] = claim
            entries = claim.setdefault('entries', [])
            occurrences = {}
            for entry in str(crow.get('rewards') or '').split(','):
                if not entry.strip():
                    continue
                try:
                    parsed = er.parse_rewards(entry)
                    row = parsed[0] if parsed else None
                except Exception:
                    row = None
                if not row:
                    continue
                kind = int(row['kind'])
                iid = int(row['id'])
                identity = '%d:%d' % (kind, iid)
                occurrence = occurrences.get(identity, 0)
                occurrences[identity] = occurrence + 1
                if kind == 50:
                    continue
                key = '%s:%d' % (identity, occurrence)
                if key in entries or key in ledger:
                    continue
                try:
                    if player._can_credit(row):
                        granted = player._grant_items([row])
                        if granted:
                            granted_rows.extend(granted)
                        else:
                            _mail_orphan_reward(player, row)
                    else:
                        _mail_orphan_reward(player, row)
                except Exception as exc:
                    print('JP compat: chronicle backfill withheld %s %s (%r)' % (cmid, key, exc), flush=True)
                    continue
                ledger.append(key)
                entries.append(key)
                changed = True
    if changed:
        player.dirty = True
    return granted_rows


def _note_chronicle_condition75_unjudgeable(player, mid, plaintext):
    if player is None or getattr(player, 'mode', '') == 'frozen' or not mid or not plaintext:
        return 0
    mid_str = str(mid)
    data = _chronicle_master_data()
    if mid_str not in data['mission_ids']:
        return 0
    conditions = [
        str(c.get('condition') or '')
        for c in data['challenges_by_mid'].get(mid_str, ())
        if str(c.get('condition') or '').startswith('75:')
    ]
    if not conditions:
        return 0
    try:
        import ffbe_battle as fb
        context = fb.mission_result_from(plaintext)
        check = fb.CONDITION_CHECKS.get('75')
    except Exception:
        return 0
    if check is None:
        return 0
    unjudgeable = 0
    for condition in conditions:
        param = condition.split(':', 1)[1] if ':' in condition else ''
        try:
            result = check(context, param)
        except Exception:
            result = None
        if result is None:
            unjudgeable += 1
    if unjudgeable:
        counts = player.data.setdefault('jp_chronicle_cond75_unjudgeable', {})
        counts[mid_str] = int(counts.get(mid_str, 0)) + unjudgeable
        player.dirty = True
        print('JP compat: chronicle mission %s condition 75 unjudgeable x%d' % (mid_str, unjudgeable), flush=True)
    return unjudgeable


_WELCOME_TRIAL_FRAG_DROP = '20:105009100:5:100,20:105009200:5:100,20:105009300:5:100,20:105009400:5:100,20:105009500:5:100,20:105009600:5:100,20:105009700:5:100,20:105009800:5:100'
_WELCOME_TRIAL_EX_MISSIONS = ('9120103', '9120203', '9120403', '9120503', '9120603')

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
    '32990101': '20:260000450:20:100,20:360005400:20:100',
    '15999902': '20:360005400:20:100',
    '21010101': '20:360005400:20:100',
    '21010102': '20:360005400:20:100',
    '21010103': '20:360005400:20:100',
    '21010104': '20:360005400:20:100',
    '21010202': '20:360005400:20:100',
    **{f'71601{i:02d}': '10:900010401:2:100,10:900010501:1:100' for i in range(1, 14)},
    '9120103': _WELCOME_TRIAL_FRAG_DROP,
    '9120203': _WELCOME_TRIAL_FRAG_DROP,
    '9120403': _WELCOME_TRIAL_FRAG_DROP,
    '9120503': _WELCOME_TRIAL_FRAG_DROP,
    '9120603': _WELCOME_TRIAL_FRAG_DROP,
}

_APPEND_ENHANCE_DROPS = {
    '2290102': '20:270000900:4:100,20:270001000:2:100',
    '2290202': '20:270001400:4:100,20:270001500:2:100',
    '2290302': '20:270000400:4:100,20:270000500:2:100',
    '2290402': '20:270002900:4:100,20:270003000:2:100',
    '2290502': '20:270004900:4:100,20:270005000:2:100',
    '2290602': '20:270003400:4:100,20:270003500:2:100',
    '2290702': '20:270003900:4:100,20:270004000:2:100',
    '2290802': '20:270004400:4:100,20:270004500:2:100',
    **{
        f'2280{elem}0{st}': f'20:{item}:3:100'
        for elem, item in (
            (1, '271000300'),
            (2, '271000600'),
            (3, '271000900'),
            (4, '271001200'),
            (5, '271001500'),
            (6, '271001800'),
        )
        for st in (2, 4, 6, 8)
    },
    '9120103': _WELCOME_TRIAL_FRAG_DROP,
    '9120203': _WELCOME_TRIAL_FRAG_DROP,
    '9120403': _WELCOME_TRIAL_FRAG_DROP,
    '9120503': _WELCOME_TRIAL_FRAG_DROP,
    '9120603': _WELCOME_TRIAL_FRAG_DROP,
}

_ALL_8_MAGICITE_IDS = (
    '107001100', '107001200', '107001300', '107001400',
    '107001500', '107002100', '107002200', '107002300',
)
_ALL_8_MEGACITE_IDS = (
    '107001600', '107001700', '107001800', '107001900',
    '107002000', '107002400', '107002500', '107002600',
)
_ENHANCE_DROP_TARGETS = {
    '2111101': (
        ('20', '107000100', 15),
        ('20', '107000200', 10),
        ('20', '106210200', 5),
    ),
    '2111102': (
        ('20', '107000200', 15),
        *(('20', iid, 5) for iid in _ALL_8_MAGICITE_IDS),
        ('20', '106210200', 10),
    ),
    '2111103': (
        *(('20', iid, 5) for iid in _ALL_8_MEGACITE_IDS),
        ('20', '106210200', 20),
    ),
    '2111104': (
        ('20', '107003000', 20),
        ('20', '107003100', 20),
        ('20', '107001900', 15),
        ('20', '107002000', 15),
        ('20', '106210600', 60),
        ('20', '106210700', 60),
        ('20', '106210200', 40),
    ),
    '2111105': (
        ('20', '107002900', 20),
        ('20', '107003300', 20),
        ('20', '107001800', 15),
        ('20', '107002500', 15),
        ('20', '106210500', 60),
        ('20', '106210900', 60),
        ('20', '106210200', 40),
    ),
    '2111106': (
        ('20', '107003200', 20),
        ('20', '107002800', 20),
        ('20', '107002400', 15),
        ('20', '107001700', 15),
        ('20', '106210800', 60),
        ('20', '106210400', 60),
        ('20', '106210200', 40),
    ),
    '2111107': (
        ('20', '107002700', 20),
        ('20', '107003400', 20),
        ('20', '107001600', 15),
        ('20', '107002600', 15),
        ('20', '106210300', 60),
        ('20', '106211000', 60),
        ('20', '106210200', 40),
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

    def _apply_part_drop_overrides(spec):
        if not isinstance(spec, dict):
            return spec
        parts = spec.get('bV34YIJQ')
        if not isinstance(parts, list) or not parts:
            return spec
        mon_ids = {
            str(p.get('xqartN26') or '').strip()
            for p in parts if isinstance(p, dict)
        }
        tokens = []
        for mon_id in sorted(mon_ids & set(_PART_DROP_OVERRIDES)):
            for tok in _PART_DROP_OVERRIDES[mon_id].split(','):
                tok = tok.strip()
                if tok and tok not in tokens:
                    tokens.append(tok)
        if not tokens:
            return spec
        rows = spec.get('y35YvQjZ')
        if not isinstance(rows, list) or not rows:
            return spec
        spec = dict(spec)
        new_rows = [dict(r) if isinstance(r, dict) else r for r in rows]
        target_idx = _last_wave_idx(new_rows)
        if not isinstance(new_rows[target_idx], dict):
            return spec
        cur = str(new_rows[target_idx].get('9BetM2Ds') or '').strip()
        have = {
            ':'.join(t.strip().split(':')[:2])
            for t in cur.split(',') if t.strip()
        }
        extra = [t for t in tokens if ':'.join(t.split(':')[:2]) not in have]
        if extra:
            new_rows[target_idx]['9BetM2Ds'] = (
                (cur + ',' if cur else '') + ','.join(extra))
            spec['y35YvQjZ'] = new_rows
        return spec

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
                chronicle_drop = ''
                try:
                    chronicle_drop = _chronicle_medal_drop_table().get(mid_str) or ''
                except Exception:
                    chronicle_drop = ''
                if chronicle_drop:
                    drop_parts = chronicle_drop.split(':')
                    current_rows = spec.get('y35YvQjZ') if isinstance(spec, dict) else None
                    if len(drop_parts) >= 2 and isinstance(current_rows, list) and current_rows:
                        drop_key = '%s:%s' % (drop_parts[0], drop_parts[1])
                        already_present = any(
                            ':'.join(tok.strip().split(':')[:2]) == drop_key
                            for r in current_rows if isinstance(r, dict)
                            for tok in str(r.get('9BetM2Ds') or '').split(',')
                            if tok.strip()
                        )
                        if not already_present:
                            spec = dict(spec)
                            chronicle_rows = [dict(r) if isinstance(r, dict) else r for r in current_rows]
                            target_idx = _last_wave_idx(chronicle_rows)
                            if 0 <= target_idx < len(chronicle_rows) and isinstance(chronicle_rows[target_idx], dict):
                                cur = str(chronicle_rows[target_idx].get('9BetM2Ds') or '').strip()
                                chronicle_rows[target_idx]['9BetM2Ds'] = (cur + ',' if cur else '') + chronicle_drop
                                spec['y35YvQjZ'] = chronicle_rows
        spec = _apply_part_drop_overrides(spec)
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


_MISSION_1X4_FALLBACK = {'9630703': '60:1000000507:1'}


def _mission_1x4_raw(mid):
    """First-clear reward string (`1x4bG2J8`) for a mission.

    P1-7: the JP master row for 9630703 does carry
    `1x4bG2J8='60:1000000507:1'` (verified in F_MISSION_MST.ndjson), so the
    master is authoritative. Only when the master lookup comes up empty do
    we fall back: first any `1x4bG2J8` recorded for the mission in
    event_encounters.json, then the authored 9630703 fallback above.
    """
    from player_state import _load_ndjson
    mid_str = str(mid or '')
    row = _load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6').get(mid_str) or {}
    raw = str(row.get('1x4bG2J8') or '').strip()
    if raw:
        return raw
    try:
        import json as _json, os as _os
        _path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                              'event_encounters.json')
        with open(_path, encoding='utf-8') as _fh:
            _data = _json.load(_fh)

        def _find(obj):
            if isinstance(obj, dict):
                if str(obj.get('qo3PECw6') or '') == mid_str and obj.get('1x4bG2J8'):
                    return str(obj['1x4bG2J8'])
                for _v in obj.values():
                    _hit = _find(_v)
                    if _hit:
                        return _hit
            elif isinstance(obj, list):
                for _v in obj:
                    _hit = _find(_v)
                    if _hit:
                        return _hit
            return ''

        raw = _find(_data)
    except Exception:  # noqa: BLE001 - fallback chain must never break a clear
        raw = ''
    return raw or _MISSION_1X4_FALLBACK.get(mid_str, '')


def _normalize_id_set(raw) -> set:
    if isinstance(raw, dict):
        return {str(k) for k, v in raw.items() if v and k is not None and str(k).strip()}
    if isinstance(raw, (list, set, tuple)):
        return {str(x) for x in raw if x is not None and str(x).strip()}
    return set()


def _normalize_claims_list(data: dict) -> list:
    raw = data.get('exvius_mission_1x4_claims')
    if isinstance(raw, list):
        norm = [str(x) for x in raw if x is not None and str(x).strip()]
    elif isinstance(raw, dict):
        norm = [str(k) for k, v in raw.items() if v and k is not None and str(k).strip()]
    elif isinstance(raw, (set, tuple)):
        norm = [str(x) for x in raw if x is not None and str(x).strip()]
    else:
        norm = []
    data['exvius_mission_1x4_claims'] = norm
    return norm


def _mail_contains_reward(mail, kind: int, iid: int, min_count: int = 1, player=None) -> bool:
    if not isinstance(mail, dict):
        return False
    raw_id = mail.get('mail_id')
    if raw_id is None or isinstance(raw_id, bool) or not str(raw_id).strip():
        return False
    try:
        if _safe_int(mail.get('receive_type', 0) or 0) == 2:
            return False
        target_k, target_i, target_c = _safe_int(kind), _safe_int(iid), max(1, _safe_int(min_count))
    except (TypeError, ValueError, OverflowError):
        return False
    items = mail.get('items')
    if not isinstance(items, (list, tuple)) or not items:
        return False
    matched = False
    for it in items:
        if not isinstance(it, dict):
            return False
        try:
            k = _safe_int(it.get('item_type', 0) or 0)
            i = _safe_int(it.get('item_id', 0) or 0)
            c = _safe_int(it.get('count', 0) or 0)
        except (TypeError, ValueError, OverflowError):
            return False
        if c <= 0:
            return False
        if k == target_k and i == target_i:
            if c >= target_c:
                matched = True
        elif player is not None:
            try:
                if not player._can_credit({'kind': k, 'id': i, 'count': c}):
                    return False
            except Exception:  # noqa: BLE001
                return False
    return matched


def _first_mail_by_id(player, mail_id):
    mid = str(mail_id)
    if not mid.strip():
        return None
    for mail in (getattr(player, 'mailbox', None) or ()):
        if not isinstance(mail, dict):
            continue
        raw_id = mail.get('mail_id')
        if str(raw_id) != mid:
            continue
        if raw_id is None or isinstance(raw_id, bool):
            return None
        return mail
    return None


def _has_unclaimed_mail_reward(player, kind: int, iid: int) -> bool:
    try:
        seen_ids = set()
        for mail in (getattr(player, 'mailbox', None) or ()):
            if not isinstance(mail, dict):
                continue
            raw_id = mail.get('mail_id')
            cmp_id = str(raw_id)
            if cmp_id in seen_ids:
                continue
            seen_ids.add(cmp_id)
            if raw_id is None or isinstance(raw_id, bool) or not cmp_id.strip():
                continue
            if _mail_contains_reward(mail, kind, iid, min_count=1, player=player):
                return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _is_mission_1x4_claimed(claims, mid_str: str, claim_key: str) -> bool:
    if claim_key in claims:
        return True
    if mid_str == '9630703':
        return any(c == '9630703' or c.startswith('9630703:') for c in claims)
    return False


def _safe_mail_orphan_reward(player, row: dict) -> bool:
    try:
        return bool(_mail_orphan_reward(player, row))
    except Exception as exc:  # noqa: BLE001
        print(f'JP compat: safe mail orphan reward failed ({exc!r})', flush=True)
        return False


def _backfill_empress_recipe(player):
    """P1-7 one-shot idempotent backfill of the Empress recipe books.

    Grants `60:1000000507:1` for 9630703 and `60:1000000344:1` for 9630603
    exactly once each when cleared, not yet owned, and no claim recorded.
    Returns True only when at least one book was granted on this call; re-runs
    grant 0.
    """
    if player is None or not isinstance(getattr(player, 'data', None), dict):
        return False
    data = player.data
    progress = data.get('progress')
    progress = progress if isinstance(progress, dict) else {}
    cleared = _normalize_id_set(progress.get('cleared_missions'))
    v_map = data.get('vengeful_clears')
    state = v_map.get('9630603') if isinstance(v_map, dict) else None
    if state is None and isinstance(v_map, dict):
        state = v_map.get(9630603)
    challenges = progress.get('cleared_challenges')
    tiers = challenges.get('9630603') if isinstance(challenges, dict) else None
    if tiers is None and isinstance(challenges, dict):
        tiers = challenges.get(9630603)
    # Inspect legacy records without creating a claims list for uncleared saves.
    prior = _normalize_id_set(data.get('exvius_mission_1x4_claims'))
    has_9630603 = (
        '9630603' in cleared
        or (isinstance(state, dict) and any(_normalize_id_set(state.get(k)) for k in ('units', 'claimed')))
        or bool(_normalize_id_set(tiers))
        or any(c == '9630603' or c.startswith('9630603:') for c in prior)
    )
    has_9630703 = '9630703' in cleared or any(c == '9630703' or c.startswith('9630703:') for c in prior)
    if not has_9630703 and not has_9630603:
        return False
    claims = _normalize_claims_list(data)
    claimed_text = set(claims)

    def _books():
        _craft = data.get('exvius_craft') if isinstance(data.get('exvius_craft'), dict) else {}
        books = _craft.get('books') if isinstance(_craft.get('books'), dict) else {}
        return books if isinstance(books, dict) else {}

    def _ensure_9630603_state():
        v_map = data.get('vengeful_clears')
        if not isinstance(v_map, dict):
            v_map = data['vengeful_clears'] = {}
        state = v_map.get('9630603')
        if not isinstance(state, dict):
            state = {'units': [], 'claimed': []}
            v_map['9630603'] = state
        units_set = _normalize_id_set(state.get('units'))
        state['units'] = sorted(units_set)
        tier_set = _normalize_id_set(state.get('claimed'))
        state['claimed'] = sorted(tier_set)
        return state, tier_set

    def _mark_9630603_tier_claimed():
        state, tier_set = _ensure_9630603_state()
        if '963060303' not in tier_set:
            tier_set.add('963060303')
            state['claimed'] = sorted(tier_set)
            return True
        return False

    granted_any = False

    # 9630703 -> 60:1000000507:1
    if has_9630703:
        try:
            books = _books()
            owned_507 = bool(books.get('1000000507') or books.get(1000000507))
            mailed_507 = _has_unclaimed_mail_reward(player, 60, 1000000507)
            if not owned_507 and not mailed_507:
                if not any(c == '9630703' or c.startswith('9630703:') for c in claims):
                    raw = _mission_1x4_raw('9630703')
                    row = None
                    if raw:
                        import exvius_repeat as _er
                        try:
                            parsed = _er.parse_rewards(raw.split(',')[0])
                        except Exception:  # noqa: BLE001
                            parsed = None
                        if parsed:
                            candidate = parsed[0]
                            try:
                                if (isinstance(candidate, dict) and int(candidate.get('kind', 0)) == 60
                                        and str(candidate.get('id')) == '1000000507'):
                                    row = candidate
                            except (TypeError, ValueError):
                                row = None
                    if row is not None:
                        if not player._can_credit(row):
                            if _safe_mail_orphan_reward(player, row):
                                claims.append('9630703:0')
                                claimed_text.add('9630703:0')
                                player.dirty = True
                        else:
                            granted = player._grant_items([row])
                            if granted:
                                claims.append('9630703:0')
                                claimed_text.add('9630703:0')
                                player.dirty = True
                                granted_any = True
            elif mailed_507 and not any(c == '9630703' or c.startswith('9630703:') for c in claims):
                claims.append('9630703:0')
                claimed_text.add('9630703:0')
                player.dirty = True
        except Exception as _exc:  # noqa: BLE001
            print(f'JP compat: backfill 9630703 recipe skipped ({_exc!r})', flush=True)

    # 9630603 -> 60:1000000344:1 (tier 963060303 of award_unit_series_challenges)
    if has_9630603:
        try:
            books = _books()
            claim_key = '9630603:recipe_1000000344'
            _, tier_set = _ensure_9630603_state()
            owned_344 = bool(books.get('1000000344') or books.get(1000000344))
            mailed_344 = _has_unclaimed_mail_reward(player, 60, 1000000344)
            already_claimed = claim_key in claimed_text or '963060303' in tier_set
            if not owned_344 and not mailed_344 and not already_claimed:
                row = {'kind': 60, 'id': 1000000344, 'count': 1}
                if not player._can_credit(row):
                    if _safe_mail_orphan_reward(player, row):
                        claims.append(claim_key)
                        claimed_text.add(claim_key)
                        _mark_9630603_tier_claimed()
                        player.dirty = True
                else:
                    granted = player._grant_items([row])
                    if granted:
                        claims.append(claim_key)
                        claimed_text.add(claim_key)
                        _mark_9630603_tier_claimed()
                        player.dirty = True
                        granted_any = True
            else:
                if claim_key not in claimed_text:
                    claims.append(claim_key)
                    claimed_text.add(claim_key)
                    player.dirty = True
                if _mark_9630603_tier_claimed():
                    player.dirty = True
        except Exception as _exc:  # noqa: BLE001
            print(f'JP compat: backfill 9630603 recipe skipped ({_exc!r})', flush=True)
    return granted_any


def _credit_mission_clear_1x4(player, mid, spec):
    import copy as _copy
    import exvius_repeat as er
    from ffbe_config import LAPIS_AWARD, RESULT_TAG
    from ffbe_state import State, _note
    from player_state import _load_ndjson

    mid_str = str(mid or '')
    if not mid_str:
        return spec
    raw = _mission_1x4_raw(mid_str)
    if not raw:
        return spec

    claims = _normalize_claims_list(player.data)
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
        if not is_repeatable and _is_mission_1x4_claimed(claims, mid_str, claim_key):
            continue
        if kind == 60:
            _craft = player.data.get('exvius_craft') if isinstance(player.data.get('exvius_craft'), dict) else {}
            _books = _craft.get('books') if isinstance(_craft.get('books'), dict) else {}
            if (_books.get(str(iid)) or _books.get(iid)) or _has_unclaimed_mail_reward(player, kind, iid):
                if not is_repeatable and claim_key not in claims:
                    claims.append(claim_key)
                    player.dirty = True
                continue
        if not player._can_credit(row):
            if _safe_mail_orphan_reward(player, row) and not is_repeatable and claim_key not in claims:
                claims.append(claim_key)
                player.dirty = True
            continue
        granted = player._grant_items([row])
        if granted:
            granted_rows.extend(granted)
            if not is_repeatable:
                claims.append(claim_key)

    if mid_str == '9630603':
        try:
            _craft = player.data.get('exvius_craft') if isinstance(player.data.get('exvius_craft'), dict) else {}
            _books = _craft.get('books') if isinstance(_craft.get('books'), dict) else {}
            _owned_book = bool(isinstance(_books, dict) and (_books.get('1000000344') or _books.get(1000000344)))
            _mailed_book = _has_unclaimed_mail_reward(player, 60, 1000000344)
            _claim_key = '9630603:recipe_1000000344'
            _v_map = player.data.get('vengeful_clears')
            if not isinstance(_v_map, dict):
                _v_map = player.data['vengeful_clears'] = {}
            _state = _v_map.get('9630603')
            if not isinstance(_state, dict):
                _state = {'units': [], 'claimed': []}
                _v_map['9630603'] = _state
            _state['units'] = sorted(_normalize_id_set(_state.get('units')))
            _tier_set = _normalize_id_set(_state.get('claimed'))
            _already_claimed = _claim_key in claims or '963060303' in _tier_set
            if not _owned_book and not _mailed_book and not _already_claimed:
                _row = {'kind': 60, 'id': 1000000344, 'count': 1}
                if not player._can_credit(_row):
                    if _safe_mail_orphan_reward(player, _row):
                        claims.append(_claim_key)
                        player.dirty = True
                else:
                    _granted = player._grant_items([_row])
                    if _granted:
                        granted_rows.extend(_granted)
                        claims.append(_claim_key)
            if _owned_book or _mailed_book or _already_claimed or _claim_key in claims:
                if _claim_key not in claims:
                    claims.append(_claim_key)
                    player.dirty = True
                if '963060303' not in _tier_set:
                    _tier_set.add('963060303')
                    player.dirty = True
                _state['claimed'] = sorted(_tier_set)
            else:
                _state['claimed'] = sorted(_tier_set)
        except Exception as _exc:  # noqa: BLE001 - recipe extra must never break a clear
            _note('mission 9630603 recipe book skipped: %s' % (_exc,))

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


def _mission_party_master_ids(player, mid):
    ids = []
    try:
        roster_by_id = {
            str(u.get('instance_id')): u
            for u in (player.data.get('roster') or [])
            if isinstance(u, dict) and u.get('instance_id') is not None
        }
        for iid in player.party_instance_ids(str(mid)) or ():
            u = roster_by_id.get(str(iid))
            if u and u.get('master_id'):
                ids.append(str(u['master_id']))
    except Exception:
        return []
    return ids


def install_challenge_item_sync(server):
    import exvius_repeat as er
    import ffbe_pipeline as pl
    from ffbe_config import RESULT_TAG
    from ffbe_state import State

    if getattr(er.repeat_challenge_rewards, '_jp_item_sync_wrapped', False):
        return
    orig_repeat = er.repeat_challenge_rewards

    def repeat_challenge_rewards(spec, mid, plaintext):
        player = State.player
        _ensure_pending_attempt(player, mid, spec)
        _note_chronicle_condition75_unjudgeable(player, mid, plaintext)
        before_items = player.item_rows() if player is not None else None
        attempt_before = (
            dict((player.data.get('exvius_repeat') or {}).get('attempt') or {})
            if player is not None else {}
        )
        out = orig_repeat(spec, mid, plaintext)
        if player is not None and isinstance(out, dict):
            try:
                if mid:
                    _backfill_chronicle_challenge_items(player, str(mid))
            except Exception as exc:
                print('JP compat: chronicle backfill skipped (%r)' % (exc,), flush=True)
            attempt_after = (player.data.get('exvius_repeat') or {}).get('attempt') or {}
            completed_clear = (
                getattr(player, 'mode', '') != 'frozen'
                and RESULT_TAG in out
                and mid
                and attempt_before.get('mid') == str(mid)
                and attempt_before.get('status') == 'pending'
                and attempt_after.get('mid') == str(mid)
                and attempt_after.get('status') == 'completed'
                and attempt_after.get('cleared') is True
            )
            if completed_clear and not attempt_after.get('mission_1x4_paid'):
                attempt_after['mission_1x4_paid'] = True
                out = _credit_mission_clear_1x4(player, mid, out)
            if (completed_clear
                    and _usc_tiers_for_mission(str(mid))
                    and not attempt_after.get('v021_usc_paid')):
                party_ids = _mission_party_master_ids(player, mid)
                out = process_v021_mission_clear(
                    player, str(mid), out, party_unit_ids=party_ids or None)
                attempt_after['v021_usc_paid'] = True
                attempt_after['v021_gl_paid'] = True
            if '0dNXQa3R' not in out:
                after_items = player.item_rows()
                if after_items != before_items:
                    out = dict(out)
                    out['0dNXQa3R'] = after_items
        return out

    repeat_challenge_rewards._jp_item_sync_wrapped = True
    er.repeat_challenge_rewards = repeat_challenge_rewards
    pl.repeat_challenge_rewards = repeat_challenge_rewards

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
_EXCHANGE_CURRENCY_MAX_CAP = 99_999 * _EXCHANGE_CURRENCY_MAX_SLOTS
_BAG_TOTAL_SLOT_SAFE_BUDGET = 6000
_DEFAULT_BAG_SLOT_STEP = 9999
_FRAGMENT_SELECT_TICKET_ID = '106213510'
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
        '1209001426', '1209001428', '1209002019', '1209001380', '1209001163',
        '1209001433', '1209001434', '1209001435', '1209001436',
    }
    ids.update(str(x) for x in LEGACY_RAID_COIN_IDS)
    ids.update(str(x) for x in GL_PORTED_RAID_COIN_IDS)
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
    iid_str = str(item_id).strip()
    if not (iid_str.isascii() and iid_str.isdigit()):
        return False
    return iid_str in _exchange_currency_master_ids(ps)


def _item_stack_cap_and_price(ps, item_id) -> tuple[int | None, int]:
    meta, _ = _mst_item_meta_and_legacy_raids(ps)
    return meta.get(str(item_id).strip(), (None, 0))


def _exchange_currency_max_cap(ps, item_id) -> int:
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
    if not isinstance(items, list):
        return 0
    _dedupe_type20_items(items)
    fixed_slots = 0
    multi: list[tuple[dict, str, int, int, int]] = []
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
    global _GL_USC_MST_CACHE
    mid_s = str(mid_str)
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
                continue
        elif kind == 22 and str(iid) in force_known_materias:
            player.grant_item(22, iid, count)
            granted.append({'kind': 22, 'id': iid, 'count': count})
            continue
        _safe_mail_orphan_reward(player, {'kind': kind, 'id': iid, 'count': count})
    return granted


#: How long a parked reward blocks an identical one. The dedupe key used to be permanent, which silently
#: refused every genuinely repeated reward that shares a (kind, id, count) payload -- a daily mission or a
#: milestone sync pays the same row again for real. A week covers the retry window the key exists for.
ORPHAN_REWARD_TTL_SECONDS = 7 * 24 * 3600


def _safe_int(v):
    import math

    if isinstance(v, bool):
        raise ValueError('bool field')
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        if not math.isfinite(v) or not v.is_integer():
            raise ValueError('non-integer float')
        return int(v)
    if isinstance(v, str) and v.isascii() and v.isdigit() and len(v) <= 18:
        return int(v)
    raise ValueError('invalid field type')


def _orphan_reward_row(key: str):
    """`kind:id:count` -> the reward row `_can_credit` takes, or None for an unparseable key."""
    if not isinstance(key, str):
        return None
    parts = [p.strip() for p in key.split(':')]
    if len(parts) != 3 or not all(bool(p) and p.isascii() and p.isdigit() and len(p) <= 18 for p in parts):
        return None
    try:
        kind, iid, count = (int(p) for p in parts)
    except (TypeError, ValueError, OverflowError):
        return None
    return {'kind': kind, 'id': iid, 'count': count}


def _prune_orphan_rewards_sent(player, sent: dict, now: float) -> None:
    """Drop parked-reward keys that have expired, or that the masters can credit again.

    A key only exists to stop a retry of the SAME award while the row cannot be credited. Once the data pack
    is fixed (`_can_credit` accepts the row) the block has no reason to exist and the reward goes through
    the normal path again; a week later the block expires on its own either way.
    """
    import math

    for key, entry in list(sent.items()):
        key_row = _orphan_reward_row(key)
        if key_row is None:
            sent.pop(key, None)
            player.dirty = True
            continue
        if isinstance(entry, dict):
            try:
                ekind = _safe_int(entry['kind'])
                eid = _safe_int(entry['id'])
                ecount = _safe_int(entry['count'])
                if ecount <= 0:
                    raise ValueError('invalid orphan reward row')
            except (KeyError, TypeError, ValueError, OverflowError):
                sent.pop(key, None)
                player.dirty = True
                continue
            if (ekind, eid, ecount) != (key_row['kind'], key_row['id'], key_row['count']):
                sent.pop(key, None)
                player.dirty = True
                continue
            if 'mail_id' in entry:
                mid_val = entry['mail_id']
                valid_mid = (
                    (isinstance(mid_val, str) and bool(mid_val.strip()))
                    or (isinstance(mid_val, int) and not isinstance(mid_val, bool) and mid_val > 0)
                )
                if not valid_mid:
                    sent.pop(key, None)
                    player.dirty = True
                    continue
            rk, ri, rc = ekind, eid, ecount
            at = entry.get('at')
        elif isinstance(entry, int) and not isinstance(entry, bool) and entry > 0:
            try:
                rk = _safe_int(key_row['kind'])
                ri = _safe_int(key_row['id'])
                rc = _safe_int(key_row['count'])
                if rc <= 0:
                    raise ValueError('invalid orphan reward row')
            except (KeyError, TypeError, ValueError, OverflowError):
                sent.pop(key, None)
                player.dirty = True
                continue
            sent[key] = {'at': now, 'kind': rk, 'id': ri, 'count': rc}
            player.dirty = True
            at = now
        else:
            sent.pop(key, None)
            player.dirty = True
            continue
        try:
            if isinstance(at, bool):
                raise ValueError('bool timestamp')
            at_f = float(at)
            if not math.isfinite(at_f) or at_f <= 0:
                raise ValueError('non-finite or non-positive timestamp')
        except (TypeError, ValueError, OverflowError):
            sent.pop(key, None)
            player.dirty = True
            continue
        try:
            creditable = bool(player._can_credit({'kind': rk, 'id': ri, 'count': rc}))
        except Exception:  # noqa: BLE001 - a missing helper means "cannot tell": fall back to the clock
            creditable = False
        try:
            expired = float(now) - at_f >= ORPHAN_REWARD_TTL_SECONDS
        except (TypeError, ValueError, OverflowError):
            expired = True
        if creditable or expired:
            sent.pop(key, None)
            player.dirty = True


def _mail_orphan_reward(player, row: dict) -> None:
    """Park a reward the masters cannot credit yet in the mailbox instead of dropping it.

    `deliver_mail` does not validate attachments; `receive_mail` refuses the claim (all-or-nothing, no loss)
    until the row is creditable, so the reward survives a missing data-pack row and is collectable after the
    pack is fixed.

    Deduplication is keyed on (kind, id, count) AND a history that outlives the mail: this check used to
    look only at a mail still sitting in the inbox, so once the player claimed it (`receive_type == 2`)
    and the award fired again (a retried mission end, a milestone sync) the same reward was mailed a
    second time. The history key survives the claim and a mailbox purge, but it now expires after
    `ORPHAN_REWARD_TTL_SECONDS` and is dropped as soon as the masters can credit that row again: a
    permanent key blocked legitimate repeat awards forever. Within the window a second identical award is
    a retry far more often than a genuinely separate reward, and a missing copy costs less than a duplicate.
    """
    try:
        kind, iid, count = _safe_int(row['kind']), _safe_int(row['id']), _safe_int(row['count'])
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    key = f'{kind}:{iid}:{count}'
    sent = player.data.get('jp_orphan_rewards_sent')
    if not isinstance(sent, dict):
        sent = player.data['jp_orphan_rewards_sent'] = {}
    now = time.time()
    _prune_orphan_rewards_sent(player, sent, now)
    is_empress_recipe = (kind == 60 and iid in (1000000344, 1000000507))
    if key in sent and not is_empress_recipe:
        print(f'JP compat: reward {key} was already parked within the last week -- not mailing it again', flush=True)
        return

    parked = player.data.get('jp_orphan_rewards')
    if not isinstance(parked, list):
        parked = player.data['jp_orphan_rewards'] = []
    for entry in parked:
        if not isinstance(entry, dict):
            continue
        try:
            if (_safe_int(entry.get('kind', -1)) == kind
                    and _safe_int(entry.get('id', -1)) == iid
                    and _safe_int(entry.get('count', 0)) == count):
                still_held = _first_mail_by_id(player, entry.get('mail_id'))
                if still_held is not None and _mail_contains_reward(still_held, kind, iid, min_count=count, player=player):
                    return True
        except (TypeError, ValueError, OverflowError):
            continue
    if is_empress_recipe and _has_unclaimed_mail_reward(player, kind, iid):
        return True
    try:
        mail = player.deliver_mail(
            '미지급 보상',
            [(kind, iid, count)],
            message='데이터 팩에 아직 없는 보상입니다. 데이터가 복구되면 수령할 수 있습니다.',
        )
    except Exception as exc:  # noqa: BLE001 - never let the mailbox break the award path
        print(f'JP compat: could not mail uncredited reward {kind}:{iid}x{count} ({exc!r})', flush=True)
        return False
    if not mail:
        print(f'JP compat: uncredited reward {kind}:{iid}x{count} was NOT parked (mailbox refused)', flush=True)
        return False
    sent[key] = {'at': now, 'kind': kind, 'id': iid, 'count': count}
    parked.append({'kind': kind, 'id': iid, 'count': count, 'mail_id': str(mail.get('mail_id'))})
    player.dirty = True
    print(f'JP compat: reward {kind}:{iid}x{count} cannot be credited now -- parked in mail '
          f'{mail.get("mail_id")}', flush=True)
    return True


def _coalesce_item_rewards(rows: list) -> list:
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
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return []
    doc = _load_gl_cow_rewards()
    m_map = doc.get('mission_to_cow') or {}
    mid_s = str(mid)
    info = m_map.get(mid_s)
    if not isinstance(info, dict):
        return []

    served_aid = str(info['served_area_id'])
    try:
        from player_state import mission_row
        mrow = mission_row(mid_s)
        if isinstance(mrow, dict):
            m_area = str(mrow.get('uv60hgDW') or '')
            if m_area and (m_area == '7100' or m_area != served_aid):
                return []
    except Exception:  # noqa: BLE001
        pass
    obnixus_id = str(info.get('obnixus_id') or '')
    season = (doc.get('seasons') or {}).get(served_aid) or {}
    levels = season.get('levels') or {}
    season_no = None
    try:
        if season.get('cow_season') is not None:
            season_no = int(season['cow_season'])
    except (TypeError, ValueError):
        season_no = None

    def _level_1_99(val):
        if isinstance(val, bool) or val is None or val == '':
            return None
        try:
            n = int(val)
        except (TypeError, ValueError, OverflowError):
            return None
        return n if 1 <= n <= 99 else None

    # Unified mission tier range: only a boss_level/cow_levels value inside this
    # mission's tier window (1-19 / 20-39 / 40-59 / 60-79 / 80-99) is trusted.
    # Out-of-range stale values fall back to the tier start level (1/20/40/60/80).
    try:
        mission_tier = max(1, min(5, int(info['tier'])))
    except (KeyError, TypeError, ValueError):
        mission_tier = 1
    lo, hi = {1: (1, 19), 2: (20, 39), 3: (40, 59), 4: (60, 79), 5: (80, 99)}[mission_tier]

    cleared_level = None
    data = getattr(player, 'data', None)
    if not isinstance(data, dict):
        data = {}
    active = ((data.get('exvius_tfa') or {}).get('active') or {}) if isinstance(data, dict) else {}
    if isinstance(active, dict):
        armed_lv = _level_1_99(active.get('boss_level'))
        armed_mid = active.get('mission_id')
        armed_season = active.get('season', active.get('cow_season'))
        has_mission = armed_mid not in (None, '')
        has_season = armed_season is not None
        matched = False
        mismatched = False
        if has_mission:
            if str(armed_mid) == mid_s:
                matched = True
            else:
                mismatched = True
        if has_season:
            try:
                if season_no is not None and int(armed_season) == season_no:
                    matched = True
                else:
                    mismatched = True
            except (TypeError, ValueError):
                mismatched = True
        if armed_lv is not None and lo <= armed_lv <= hi and matched and not mismatched:
            cleared_level = armed_lv
    if cleared_level is None and season_no is not None and isinstance(data, dict):
        cow_levels = data.get('cow_levels')
        if isinstance(cow_levels, dict):
            sel_lv = _level_1_99(cow_levels.get(str(season_no)))
            if sel_lv is not None and lo <= sel_lv <= hi:
                cleared_level = sel_lv
    if cleared_level is None:
        cleared_level = lo
    try:
        from jp_cow_ui import tier_for_level
        cleared_tier = int(tier_for_level(cleared_level))
    except Exception:  # noqa: BLE001
        lv = max(1, min(99, cleared_level))
        if lv <= 19:
            cleared_tier = 1
        elif lv <= 39:
            cleared_tier = 2
        elif lv <= 59:
            cleared_tier = 3
        elif lv <= 79:
            cleared_tier = 4
        else:
            cleared_tier = 5
    cleared_tier = max(1, min(5, cleared_tier))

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

    if cleared_level > prev_level:
        for lv in range(prev_level + 1, cleared_level + 1):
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
        s_state['rewarded_level'] = cleared_level

    if cleared_tier not in first_tiers:
        if cleared_tier == 4 and t4_fractal_bonus > 0:
            to_grant.append({'kind': 20, 'id': int(fractal_id), 'count': t4_fractal_bonus})
        if cleared_tier == 5:
            if t5_volt_bonus > 0:
                to_grant.append({'kind': 20, 'id': int(volt_id), 'count': t5_volt_bonus})
            if t5_celestite_bonus > 0:
                to_grant.append({'kind': 20, 'id': int(celestite_id), 'count': t5_celestite_bonus})
        first_tiers.append(cleared_tier)
        s_state['first_clear_tiers'] = sorted(set(first_tiers))

    rep_xeno = (rule_b.get('cow_tier_1_to_5_xenostone') or [100, 200, 400, 700, 1000])[cleared_tier - 1]
    rep_ob = (rule_b.get('cow_tier_1_to_5_season_obnixus') or [200, 400, 800, 1400, 2000])[cleared_tier - 1]
    rep_volt = int(rule_b.get('cow_tier_5_bonus_volt_obnixus') or 500)
    rep_ex = (rule_b.get('cow_tier_1_to_5_ex_coins') or [300, 500, 750, 1000, 1500])[cleared_tier - 1]
    rep_daily = int(rule_b.get('cow_or_vengeful_clear_daily_coins') or 5)

    if rep_xeno > 0:
        to_grant.append({'kind': 20, 'id': int(xeno_id), 'count': int(rep_xeno)})
    if rep_ob > 0 and obnixus_id.isdigit():
        to_grant.append({'kind': 20, 'id': int(obnixus_id), 'count': int(rep_ob)})
    if cleared_tier == 5 and rep_volt > 0:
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
        if uid is None:
            continue
        uid_s = str(uid).strip()
        if not uid_s:
            continue
        # Count the unit's own master_id (never collapse to the series root
        # woghJa61), so bringing different units from one series increases the
        # total. Legacy vengeful_clears entries stored a woghJa61 root ID, which
        # is itself a valid base-unit master_id and remains compatible.
        unit_ids.append(uid_s)

    v_map = player.data.get('vengeful_clears')
    if not isinstance(v_map, dict):
        v_map = player.data['vengeful_clears'] = {}
    state = v_map.get(mid_s)
    if not isinstance(state, dict):
        state = {'units': [], 'claimed': []}
        v_map[mid_s] = state
    seen_units = _normalize_id_set(state.get('units'))
    seen_units.update(unit_ids)
    state['units'] = sorted(seen_units)
    claimed = _normalize_id_set(state.get('claimed'))

    unique_count = len(seen_units)
    to_grant = []
    newly_claimed = []
    eligible_tids = []
    claims_1x4 = _normalize_claims_list(player.data)
    if mid_s == '9630603' and '963060303' in claimed and '9630603:recipe_1000000344' not in claims_1x4:
        claims_1x4.append('9630603:recipe_1000000344')
        player.dirty = True
    pending_recipe_344 = None
    for tier in tiers:
        tid = str(tier.get('id') or '')
        thresh = int(tier.get('threshold') or 0)
        if not tid or unique_count < thresh:
            continue
        eligible_tids.append(tid)
        if tid in claimed:
            if mid_s == '9630603' and tid == '963060303' and '9630603:recipe_1000000344' not in claims_1x4:
                claims_1x4.append('9630603:recipe_1000000344')
                player.dirty = True
            continue
        parsed = _parse_sp_reward_string(str(tier.get('reward') or ''))
        if parsed and mid_s == '9630603' and tid == '963060303':
            _craft = player.data.get('exvius_craft') if isinstance(player.data.get('exvius_craft'), dict) else {}
            _books = _craft.get('books') if isinstance(_craft.get('books'), dict) else {}
            _already_344 = (
                bool(_books.get('1000000344') or _books.get(1000000344))
                or ('9630603:recipe_1000000344' in claims_1x4)
                or _has_unclaimed_mail_reward(player, 60, 1000000344)
            )
            recipe_rows = [r for r in parsed if int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344']
            parsed = [r for r in parsed if not (int(r.get('kind', 0)) == 60 and str(r.get('id')) == '1000000344')]
            if not _already_344 and recipe_rows:
                pending_recipe_344 = recipe_rows[0]
            else:
                if '9630603:recipe_1000000344' not in claims_1x4:
                    claims_1x4.append('9630603:recipe_1000000344')
                newly_claimed.append(tid)
            if parsed:
                to_grant.extend(parsed)
            continue
        if parsed:
            to_grant.extend(parsed)
        newly_claimed.append(tid)

    if mid_s.startswith('963'):
        cow_doc = _load_gl_cow_rewards()
        daily_id = int(((cow_doc.get('currencies') or {}).get('daily_coin')) or '1209001163')
        daily_amt = int(((cow_doc.get('offline_balance_rule') or {}).get('rule_b_repeatable_clear_drops') or {}).get('cow_or_vengeful_clear_daily_coins') or 5)
        if daily_amt > 0:
            to_grant.append({'kind': 20, 'id': daily_id, 'count': daily_amt})

    granted = _grant_v021_reward_list(player, _coalesce_item_rewards(to_grant))
    if pending_recipe_344 is not None:
        _r344_ok = False
        if player._can_credit(pending_recipe_344):
            _res344 = player._grant_items([pending_recipe_344])
            if _res344:
                granted.extend(_res344)
                _r344_ok = True
        else:
            _r344_ok = _safe_mail_orphan_reward(player, pending_recipe_344)
        if _r344_ok:
            if '9630603:recipe_1000000344' not in claims_1x4:
                claims_1x4.append('9630603:recipe_1000000344')
            newly_claimed.append('963060303')
    if newly_claimed or eligible_tids:
        if newly_claimed:
            claimed.update(newly_claimed)
            state['claimed'] = sorted(claimed)
        try:
            progress = player.data.get('progress')
            if not isinstance(progress, dict):
                progress = {}
                player.data['progress'] = progress
            cleared_map = progress.get('cleared_challenges')
            if not isinstance(cleared_map, dict):
                cleared_map = {}
                progress['cleared_challenges'] = cleared_map
            norm_new = {str(x) for x in (*newly_claimed, *eligible_tids) if x is not None and str(x).strip()}
            cur = cleared_map.get(mid_s)
            if isinstance(cur, (list, set, tuple)):
                cur_set = {str(x) for x in cur if x is not None and str(x).strip()}
            else:
                cur_set = set()
            cur_set.update(norm_new)
            cleared_map[mid_s] = cur_set
        except Exception as exc:  # noqa: BLE001
            print('JP compat: cleared_challenges update failed for %s (%r)' % (mid_s, exc), flush=True)
    if granted or unit_ids or newly_claimed or eligible_tids:
        player.dirty = True
    return granted


def _resolve_served_area_for_mission(mid_str: str) -> str:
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
    try:
        import ffbe_battle as fb
        import exvius_challenges as ec
        # JP 11.0.0 libgame.so MissionChallengeLog::addKoLog (0x144b028) reads the action enum
        # table at 0x2578108 = [2,1,3,4,5]: special=1, magic=2, beasts=3, items=4, lb=5.
        # Upstream exvius_challenges has items=3 / beasts=4 swapped; override ec._finish.
        if not getattr(ec._finish, '_jp_action_type_fixed', False):
            _JP_FINISH_ACTION_TYPES = {
                'special': '1',
                'magic': '2',
                'beasts': '3',
                'items': '4',
                'lb': '5',
            }

            def _finish_jp_jp1100(ctx, param, kind):
                fields = str(param).split(':')
                if len(fields) not in (3, 4) or not all(p.isdigit() for p in fields):
                    return None
                rows = ec._kill_rows(ctx)
                if rows is None or not ctx.get('group_present'):
                    return None
                action_type = _JP_FINISH_ACTION_TYPES[kind]
                for group, monster, parts, row_type, action in rows:
                    if (group, monster, parts) != tuple(fields[:3]):
                        continue
                    if row_type != action_type:
                        continue
                    if len(fields) == 4:
                        if action == fields[3]:
                            return True
                        continue
                    return True
                return False

            _finish_jp_jp1100._jp_action_type_fixed = True
            _finish_jp_jp1100._jp_finish_jp1100 = True
            ec._finish = _finish_jp_jp1100
        if not getattr(fb.CONDITION_CHECKS.get('21'), '_jp_gl_eval_wrapped', False):
            ec.install(fb.CONDITION_CHECKS)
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
        if not getattr(fb, '_jp_turn_limit_installed', False):
            fb._jp_turn_limit_installed = True

            def _served_groups(mid):
                try:
                    import jp_battle_source as _jbs
                    recorded = _jbs.served_groups_by_mission.get(str(mid))
                    if recorded is not None:
                        return recorded
                    import battle_content as _bc
                    return _jbs.turn_limit_groups(_bc.assemble(mid))
                except Exception:
                    return []

            def _turn_limit_param(ctx, param):
                # Keep the upstream evaluator for limits, malformed logs and
                # compound conditions. Only resolve one proven group mismatch.
                fields = str(param).split(':')
                if len(fields) != 2 or not all(x.isdecimal() for x in fields) or not ctx.get('group_present'):
                    return param
                mid = str(ctx.get('mission_id') or '')
                reported = ctx.get('battle_turns')
                waves = ctx.get('wave_turns')
                if (not mid or not isinstance(reported, dict) or len(reported) != 1 or fields[0] in reported
                        or not isinstance(waves, dict) or len(waves) != 1):
                    return param
                gid, turns = next(iter(reported.items()))
                if (type(turns) is not int or turns < 0 or ctx.get('turns') != turns
                        or next(iter(waves.values())) != turns):
                    return param
                groups = _served_groups(mid)
                return gid + ':' + fields[1] if groups == [gid] else param

            for _turn_code in ('76', '77'):
                _orig_turn = fb.CONDITION_CHECKS.get(_turn_code)
                if not callable(_orig_turn) or getattr(_orig_turn, '_jp_turn_limit_wrapped', False):
                    continue

                def _make_turn_check(_orig):
                    def _check_turn_limit(ctx, param):
                        for clause in str(param).split(',')[1:]:
                            other, sep, _ = clause.partition(':')
                            if not sep or other not in fb.CONDITION_CHECKS:
                                return None
                        return _orig(ctx, _turn_limit_param(ctx, param))

                    _check_turn_limit._jp_turn_limit_wrapped = True
                    return _check_turn_limit

                fb.CONDITION_CHECKS[_turn_code] = _make_turn_check(_orig_turn)

        for _finish_code in ('4', '15', '18', '23', '32', '63', '65', '67'):
            _finish_check = fb.CONDITION_CHECKS.get(_finish_code)
            if callable(_finish_check):
                _finish_check._jp_finish_jp1100 = True
    except Exception as exc:  # noqa: BLE001
        print('JP compat: GL challenge evaluator hook skipped (%r)' % (exc,), flush=True)


_PREREQ_SW_GRAPH_CACHE = None


def _load_prereq_switch_graph():
    """Load (areas, dungeons, missions, grant_by_area_switch) cached by player_state.MST_DIR."""
    global _PREREQ_SW_GRAPH_CACHE
    import player_state as ps
    mst_dir = getattr(ps, 'MST_DIR', '')
    if _PREREQ_SW_GRAPH_CACHE is None or _PREREQ_SW_GRAPH_CACHE[0] != mst_dir:
        areas = ps._load_ndjson('F_AREA_MST.ndjson', 'uv60hgDW')
        dungeons = ps._load_ndjson('F_DUNGEON_MST.ndjson', 'U9iHsau3')
        missions = ps._load_ndjson('F_MISSION_MST.ndjson', 'qo3PECw6')
        grant_by_area_sw = {}
        for mid, mrow in missions.items():
            if not isinstance(mrow, dict):
                continue
            aid = str(mrow.get('uv60hgDW') or '')
            raw_sw = str(mrow.get('dIPkNn61') or '')
            if not aid or not raw_sw:
                continue
            for tok in raw_sw.split(','):
                sid = tok.strip()
                if sid and sid != '0':
                    grant_by_area_sw.setdefault((aid, sid), []).append(str(mid))
        _PREREQ_SW_GRAPH_CACHE = (mst_dir, areas, dungeons, missions, grant_by_area_sw)
    return _PREREQ_SW_GRAPH_CACHE[1:]


# Strict served area IDs for the 8 v0.2.2 restored GL story events
# (970->9802, 1007->9809, 1033, 1048, 1066, 1095, 1104->9810, 9929).
V022_RESTORED_GL_STORY_AREAS = frozenset({
    '9802', '9809', '1033', '1048', '1066', '1095', '9810', '9929',
})


def migrate_v021_prerequisite_switches(player) -> int:
    """Grant prerequisite type-101 unlock switches for already-cleared downstream missions/dungeons.

    In v0.2.1, missing GL story missions had their downstream prerequisite switches severed, so saves
    could clear downstream battle missions/dungeons directly. In v0.2.2, restoring those story
    missions re-attaches their prerequisite switches. Strictly scoped to the 8 restored GL story
    areas (V022_RESTORED_GL_STORY_AREAS) so JP World/event switches are never touched; walking
    prerequisites transitively backward within the same area guarantees zero re-locking while
    keeping newly restored story missions absent from `cleared_missions`.
    """
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return 0
    import player_state as ps
    cleared = (player.data.get('progress') or {}).get('cleared_missions') or ()
    if not cleared:
        return 0
    areas, dungeons, missions, grant_by_area_sw = _load_prereq_switch_graph()
    locked_set = set(STORY_LOCKED)
    existing = player.switches.get('101') or set()
    added = 0

    for raw_mid in cleared:
        start_mid = str(raw_mid)
        start_row = missions.get(start_mid)
        if not isinstance(start_row, dict):
            continue
        aid = str(start_row.get('uv60hgDW') or '')
        if aid not in V022_RESTORED_GL_STORY_AREAS:
            continue
        queue = [start_mid]
        visited_mids = {start_mid}
        seen_sids = set()
        while queue:
            cur_mid = queue.pop(0)
            mrow = missions.get(cur_mid)
            if not isinstance(mrow, dict):
                continue
            drow = dungeons.get(str(mrow.get('U9iHsau3') or '')) or {}
            arow = areas.get(aid) or {}
            req_tokens = []
            for container in (mrow, drow, arow):
                raw_req = str(container.get('juA0Z4m7') or '')
                if raw_req:
                    for tok in raw_req.split(','):
                        sid = tok.strip()
                        if sid and sid != '0' and sid not in locked_set and sid not in seen_sids:
                            seen_sids.add(sid)
                            req_tokens.append(sid)
            for sid in req_tokens:
                pos = ps.switch_position(sid)
                if pos and str(pos[0]) == '101' and int(pos[1]) not in existing:
                    player.grant_switch('101', int(pos[1]))
                    existing = player.switches.get('101') or set()
                    added += 1
                for prev_mid in grant_by_area_sw.get((aid, sid), ()):
                    if prev_mid not in visited_mids:
                        visited_mids.add(prev_mid)
                        queue.append(prev_mid)
    if added:
        player.dirty = True
    return added


def backfill_cleared_mission_switches(player) -> int:
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return 0
    import player_state as ps
    progress = player.data.get('progress')
    if not isinstance(progress, dict):
        return 0
    if not isinstance(progress.get('switches'), dict):
        progress['switches'] = {}
    cleared = progress.get('cleared_missions') or ()
    if not cleared:
        return 0
    if isinstance(cleared, (set, frozenset)):
        cleared_seq = sorted(str(x) for x in cleared)
    else:
        cleared_seq = list(cleared)
    if not cleared_seq:
        return 0
    mst_dir = getattr(ps, 'MST_DIR', '')
    added = 0
    # Mission-open (type 101) backfill runs first so story-sub boundary
    # rules that require a mission-open switch can fire in the same pass.
    # Signature cache: re-evaluates only when cleared_missions shape or
    # the type-101 switch count changes.
    try:
        switches = getattr(player, 'switches', None)
        existing = (switches.get('101') or set()) if isinstance(switches, dict) else set()
    except Exception:
        existing = set()
    sig = (len(cleared_seq), str(cleared_seq[-1]), len(existing), mst_dir)
    if getattr(player, '_v021_clear_sw_sig', None) != sig:
        for mid in cleared_seq:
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
                    added += 1
                    try:
                        switches = getattr(player, 'switches', None)
                        existing = (switches.get('101') or set()) if isinstance(switches, dict) else set()
                    except Exception:
                        existing = set()
        player._v021_clear_sw_sig = (len(cleared_seq), str(cleared_seq[-1]), len(existing), mst_dir)
    # Story-segment boundary grants run on login/load and on every
    # serve_switches response even when cleared_missions is unchanged.
    try:
        switches = getattr(player, 'switches', None)
        sw100 = frozenset(switches.get('100') or ()) if isinstance(switches, dict) else frozenset()
        sw101 = frozenset(switches.get('101') or ()) if isinstance(switches, dict) else frozenset()
        cleared_fs = frozenset(str(x).strip() for x in cleared)
        bsig = (cleared_fs, sw100, sw101, mst_dir)
        if getattr(player, '_jp_story_sub_boundary_sig', None) != bsig:
            added += len(_sync_story_sub_boundary_switches(player))
            switches_after = getattr(player, 'switches', None)
            sw100_after = (frozenset(switches_after.get('100') or ())
                           if isinstance(switches_after, dict) else frozenset())
            sw101_after = (frozenset(switches_after.get('101') or ())
                           if isinstance(switches_after, dict) else frozenset())
            player._jp_story_sub_boundary_sig = (cleared_fs, sw100_after, sw101_after, mst_dir)
    except Exception as exc:
        print('JP compat: story sub boundary switch sync skipped (%r)' % (exc,), flush=True)
    try:
        switches_p = getattr(player, 'switches', None)
        sw101_p = (switches_p.get('101') or set()) if isinstance(switches_p, dict) else set()
    except Exception:
        sw101_p = set()
    cleared_key = frozenset(str(x).strip() for x in cleared_seq)
    mode = getattr(player, 'mode', '')
    psig = (cleared_key, frozenset(sw101_p), mode, mst_dir)
    if mode != 'frozen' and getattr(player, '_v021_prereq_sw_sig', None) != psig:
        added += migrate_v021_prerequisite_switches(player)
        try:
            switches_done = getattr(player, 'switches', None)
            sw101_done = (switches_done.get('101') or set()) if isinstance(switches_done, dict) else set()
        except Exception:
            sw101_done = set()
        player._v021_prereq_sw_sig = (cleared_key, frozenset(sw101_done),
                                      getattr(player, 'mode', ''), mst_dir)
    if added:
        player.dirty = True
    return added


def install_v021_gl_events(server):
    import exvius_repeat as er
    import ffbe_player as fp
    import ffbe_pipeline as pl
    from ffbe_config import RESULT_TAG
    from ffbe_state import State

    install_gl_challenge_evaluator()

    for _mod in (fp, pl):
        _orig_sw = getattr(_mod, 'serve_switches', None)
        if callable(_orig_sw) and not getattr(_orig_sw, '_jp_v021_clear_sw_wrapped', False):
            def _make_sw_wrapper(_fn):
                def _serve_switches_v021(spec, reply_id=None):
                    p = fp.State.player
                    if p is not None and backfill_cleared_mission_switches(p) > 0:
                        fp.State.state_dirty = True
                    if p is not None:
                        try:
                            _backfill_chronicle_challenge_items(p)
                        except Exception as exc:
                            print('JP compat: chronicle backfill skipped (%r)' % (exc,), flush=True)
                    return _fn(spec, reply_id)
                _serve_switches_v021._jp_v021_clear_sw_wrapped = True
                return _serve_switches_v021
            _mod.serve_switches = _make_sw_wrapper(_orig_sw)
    # Both pipeline and direct switch replies run the wrapper before
    # projecting the player. No second pass during overlay installation.
    if getattr(er.repeat_challenge_rewards, '_jp_v021_gl_wrapped', False):
        return
    orig_repeat = er.repeat_challenge_rewards

    def repeat_challenge_rewards_v021(spec, mid, plaintext):
        player = State.player
        _ensure_pending_attempt(player, mid, spec)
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
                out = process_v021_mission_clear(player, str(mid), out)
                attempt_after['v021_gl_paid'] = True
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


_VC_METAL_CARD_ID = '900020101'
_VC_COMPACT_GIL_PER_CARD = 10000


def _vc_protected_uids(player, cards):
    """Instance ids that must never be consumed as VC material (P2-11)."""
    protected = set()
    data = getattr(player, 'data', {}) or {}

    def _add(value):
        if value is None or isinstance(value, bool):
            return
        text = str(value).strip()
        if not text:
            return
        for _tok in text.replace('@', ',').split(','):
            _tok = _tok.strip()
            if not _tok or _tok == '0':
                continue
            protected.add(_tok)
            _last = _tok.split('-')[-1].strip()
            if _last and _last != '0':
                protected.add(_last)

    def _collect(obj):
        if isinstance(obj, dict):
            for _v in obj.values():
                _collect(_v)
        elif isinstance(obj, (list, tuple)):
            for _v in obj:
                _collect(_v)
        elif isinstance(obj, (str, int, float)):
            _add(obj)

    for _u in data.get('roster') or ():
        if isinstance(_u, dict):
            _add(_u.get('vision_card'))
            _add(_u.get('shift_vision_card'))
    _party = data.get('party') or {}
    _parties = [_party] + list((_party.get('special') or {}).values())
    for _p in _parties:
        if isinstance(_p, dict):
            _collect(_p.get('deck_equips'))
    for _key in ('favourite_equips', 'favorite_equips', 'favourite_equip',
                 'favorite_equip', 'equip_presets', 'presets'):
        if _key in data:
            _collect(data.get(_key))
    if isinstance(data.get('profile'), dict):
        _add(data.get('profile').get('decorate_home_vc_id'))
        _collect(data.get('profile').get('decorate_home_vc_id'))
    for _c in cards:
        if _c.get('favourite'):
            _add(_c.get('user_vc_id'))
        if (_vc_safe_int(_c.get('level'), 1) or 1) > 1 or (_vc_safe_int(_c.get('exp'), 0) or 0) > 0 \
                or (_vc_safe_int(_c.get('total_exp'), 0) or 0) > 0:
            _add(_c.get('user_vc_id'))
        if str(_c.get('vc_id') or '') == _VC_METAL_CARD_ID:
            _add(_c.get('user_vc_id'))
    return protected


def _auto_compact_vision_cards(player):
    """P2-11: auto-synthesise duplicate VCs into their base, then 10:1 compact.

    Stage 1 feeds unprotected Lv1 duplicates into a same-vc_id base that is
    below its level cap (stopping the moment the cap is hit). Stage 2 turns
    each remaining group of 10 unprotected Lv1 duplicates into one metal
    cactus card (900020101) plus 10,000 gil per consumed card; remainders
    of 1-9 are always kept. One copy per vc_id is always preserved. Any
    invariant violation (duplicate/missing user_vc_id, missing vc_id) or
    exception aborts with a full rollback of cards and gil.
    """
    _zero = {'synthesized': 0, 'gained_exp': 0, 'compressed': 0,
             'metal_cards': 0, 'gil': 0, 'consumed': 0}
    if player is None or not isinstance(getattr(player, 'data', None), dict):
        return dict(_zero)
    import copy as _copy
    _cards_was_none = player.data.get('vision_cards') is None
    cards_before = _copy.deepcopy(player.data.get('vision_cards') or [])
    currencies_before = _copy.deepcopy(getattr(player, 'currencies', {}) or {})
    dirty_before = getattr(player, 'dirty', False)
    had_qp = 'quest_progress' in player.data
    qp_before = _copy.deepcopy(player.data.get('quest_progress'))
    try:
        cards = player.data.setdefault('vision_cards', [])
        seen = set()
        for _c in cards:
            _uid = str(_c.get('user_vc_id') or '').strip() if isinstance(_c, dict) else ''
            _vid = str(_c.get('vc_id') or '').strip() if isinstance(_c, dict) else ''
            if not _uid or not _vid or _uid in seen:
                return dict(_zero)
            seen.add(_uid)
        if not cards:
            return dict(_zero)
        protected = _vc_protected_uids(player, cards)
        by_vc = {}
        for _c in cards:
            by_vc.setdefault(str(_c['vc_id']).strip(), []).append(_c)
        keepers = {}
        for _vid, _group in by_vc.items():
            _keeper = next((c for c in _group
                            if str(c.get('user_vc_id') or '').strip() in protected), _group[0])
            keepers[_vid] = _keeper

        def _is_dup_material(_c):
            return (str(_c.get('user_vc_id') or '').strip() not in protected
                    and str(_c.get('user_vc_id') or '').strip() not in consumed_set
                    and _c is not keepers.get(str(_c.get('vc_id')).strip())
                    and str(_c.get('vc_id') or '').strip() != _VC_METAL_CARD_ID
                    and (_vc_safe_int(_c.get('level'), 1) or 1) == 1
                    and not (_vc_safe_int(_c.get('exp'), 0) or 0)
                    and not (_vc_safe_int(_c.get('total_exp'), 0) or 0))

        consumed_set: set = set()
        consumed_uids = consumed_set
        synthesized = gained = 0
        # Stage 1: repeated synthesis into a below-cap same-vc_id base.
        try:
            import exvius_actions_shops as _sh
            _master = _sh._table('F_VISION_CARD_MST', '5giCMUd2')
            _rate = _sh._int(_sh._define('DIFF_VISION_CARD_SERIES_MIX_EXP_RATE'))
        except Exception:  # noqa: BLE001 - stage 2 still applies without masters
            _sh = _master = None
            _rate = 0
        if _sh is not None:
            for _vid, _base in keepers.items():
                _bmaster = _master.get(str(_vid))
                if _bmaster is None:
                    continue
                try:
                    _cap, _level, _exp, _total, _pattern = _sh._card_progress(_base, _bmaster)
                except Exception:  # noqa: BLE001
                    continue
                if _level >= _cap:
                    continue
                for _mat in list(by_vc.get(_vid) or ()):
                    if _level >= _cap:
                        break
                    if not _is_dup_material(_mat):
                        continue
                    _mmaster = _master.get(str(_mat['vc_id']))
                    if _mmaster is None:
                        continue
                    try:
                        _, _mlevel, _, _mtotal, _ = _sh._card_progress(_mat, _mmaster)
                    except Exception:  # noqa: BLE001
                        continue
                    _rarity = _sh._int(_mmaster['9fW0TePj'])
                    _value = _mtotal + _sh._int(_mmaster['N85uJT1d']) + (
                        _sh.CARD_RARITY_EXP[_rarity]
                        if _rarity < len(_sh.CARD_RARITY_EXP) else 0)
                    if _mmaster['efb6J8AZ'] != _bmaster['efb6J8AZ'] and _mmaster['2odVXyT8'] != '1':
                        _value = _value * _rate // 1000
                    _exp += _value
                    gained += _value
                    while _level < _cap and _exp >= _pattern[_level + 1]:
                        _level += 1
                        _exp -= _pattern[_level]
                    if _level >= _cap:
                        _exp = 0
                    _base.update(level=_level, exp=_exp,
                                 total_exp=sum(_pattern[_l] for _l in range(2, _level + 1)) + _exp)
                    consumed_set.add(str(_mat.get('user_vc_id') or '').strip())
                    synthesized += 1
        # Stage 2: 10:1 compression of the remaining duplicates.
        compressed = metal = gil_gain = 0
        occupied = {str(c.get('user_vc_id') or '').strip() for c in cards}
        import time as _time_stage2
        _nums = [int(k) for k in occupied if str(k).isdigit()]
        next_num = max(_nums + [int(_time_stage2.time() * 1000)]) + 1
        _new_metal_cards = []
        for _vid, _group in list(by_vc.items()):
            _dups = [c for c in _group if _is_dup_material(c)]
            _take = (len(_dups) // 10) * 10
            _used = _dups[:_take]
            if not _used:
                continue
            for _mat in _used:
                consumed_set.add(str(_mat.get('user_vc_id') or '').strip())
            compressed += len(_used)
            gil_gain += len(_used) * _VC_COMPACT_GIL_PER_CARD
            for _ in range(len(_used) // 10):
                while str(next_num) in occupied:
                    next_num += 1
                _key = str(next_num)
                next_num += 1
                occupied.add(_key)
                _new_metal_cards.append({'user_vc_id': _key, 'vc_id': _VC_METAL_CARD_ID,
                                         'level': 1, 'exp': 0, 'total_exp': 0})
                metal += 1
        cards[:] = [c for c in cards if str(c.get('user_vc_id') or '').strip() not in consumed_set]
        cards.extend(_new_metal_cards)
        if gil_gain:
            if hasattr(player, 'add_currency'):
                player.add_currency('gil', gil_gain)
            else:
                _cur = getattr(player, 'currencies', None)
                if not isinstance(_cur, dict):
                    _cur = {}
                    try:
                        player.currencies = _cur
                    except Exception:  # noqa: BLE001
                        pass
                _cur['gil'] = int(_cur.get('gil', 0) or 0) + gil_gain
        if consumed_set or metal:
            player.dirty = True
        return {'synthesized': synthesized, 'gained_exp': gained,
                'compressed': compressed, 'metal_cards': metal,
                'gil': gil_gain, 'consumed': len(consumed_set)}
    except Exception:  # noqa: BLE001 - atomic rollback: never break the unit exchange
        try:
            player.data['vision_cards'] = None if _cards_was_none else cards_before
        except Exception:  # noqa: BLE001
            pass
        try:
            _cur = getattr(player, 'currencies', None)
            if isinstance(_cur, dict):
                _cur.clear()
                _cur.update(currencies_before)
            else:
                player.currencies = _copy.deepcopy(currencies_before)
        except Exception:  # noqa: BLE001
            pass
        try:
            if had_qp:
                player.data['quest_progress'] = qp_before
            else:
                player.data.pop('quest_progress', None)
        except Exception:  # noqa: BLE001
            pass
        try:
            player.dirty = dirty_before
        except Exception:  # noqa: BLE001
            pass
        return dict(_zero)


def _log_vc_compact(reply_id, res):
    if not isinstance(res, dict):
        return
    if not (res.get('synthesized') or res.get('compressed')
            or res.get('metal_cards') or res.get('gil')):
        return
    try:
        print('EXVKR_VC_COMPACT reply_id=%s fused=%s compacted=%s metals=%s gil=%s' % (
            reply_id,
            res.get('synthesized', 0),
            res.get('compressed', 0),
            res.get('metal_cards', 0),
            res.get('gil', 0),
        ), flush=True)
    except Exception:  # noqa: BLE001 - log output must never break a reply
        pass


def install_vision_card_live_sync(server=None):
    import sys
    import capture_server as cs
    import exvius_actions_shops as sh
    import ffbe_pipeline as pl
    import ffbe_player as fp
    import player_state as ps

    def _safe_full_vc_rows(player):
        if player is None:
            return None
        try:
            rows = player.vision_card_rows()
        except Exception:  # noqa: BLE001
            return None
        return rows if isinstance(rows, list) else None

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

    if not getattr(fp.serve_unit_exchange, '_jp_vc_auto_compact_wrapped', False):
        _orig_unit_exchange = fp.serve_unit_exchange

        def _unit_exchange_auto_compact(spec, reply_id, plaintext=None):
            _player = fp.State.player
            _before_ids = None
            if _player is not None and isinstance(getattr(_player, 'data', None), dict):
                _before_ids = {str(u.get('instance_id')) for u in _player.data.get('roster') or []
                               if isinstance(u, dict)}
            out = _orig_unit_exchange(spec, reply_id, plaintext)
            try:
                if (_before_ids is not None and isinstance(out, dict)
                        and reply_id == '3ekgi8bh'):
                    _after_ids = {str(u.get('instance_id')) for u in _player.data.get('roster') or []
                                  if isinstance(u, dict)}
                    if _before_ids - _after_ids:
                        _res = _auto_compact_vision_cards(_player)
                        if _res.get('consumed') or _res.get('metal_cards'):
                            _player.dirty = True
                            out = dict(out)
                            _rows = _safe_full_vc_rows(_player)
                            if _rows is None:
                                out.pop('2Xi0wuGA', None)
                            else:
                                out['2Xi0wuGA'] = _rows
                        _log_vc_compact(reply_id, _res)
            except Exception:  # noqa: BLE001 - VC compaction never breaks the exchange
                pass
            return out

        _unit_exchange_auto_compact._jp_vc_auto_compact_wrapped = True
        fp.serve_unit_exchange = _unit_exchange_auto_compact
        try:
            import ffbe_pipeline as _pl_xe
            _pl_xe.serve_unit_exchange = _unit_exchange_auto_compact
        except Exception:  # noqa: BLE001
            pass

    if not getattr(cs.reply_pipeline, '_jp_vc_live_sync_wrapped', False):
        inner_pipeline = cs.reply_pipeline

        def _sync_vision_cards_live(spec, *args, **kwargs):
            before_player = fp.State.player
            before_vcs = _vc_snapshot(before_player)
            out = inner_pipeline(spec, *args, **kwargs)
            after_player = fp.State.player
            if not isinstance(out, dict):
                return out
            if out.get('oh5yce1m'):
                # VisionCardMixReply must never carry 2Xi0wuGA (mode-0 full
                # replace would wipe the player's remaining cards).
                if '2Xi0wuGA' in out:
                    out = dict(out)
                    out.pop('2Xi0wuGA', None)
            elif '2Xi0wuGA' in out:
                # Any 2Xi0wuGA in a non-mix reply is a C1Ev mode-0 full
                # replace, so a stale/partial list from spec/responses.json
                # must be normalized even when state is unchanged. If the
                # owned list cannot be verified (missing player, exception,
                # or non-list return), fail closed and drop the partial tag.
                full_rows = _safe_full_vc_rows(after_player)
                if full_rows is None:
                    out = dict(out)
                    out.pop('2Xi0wuGA', None)
                elif out.get('2Xi0wuGA') != full_rows:
                    out = dict(out)
                    out['2Xi0wuGA'] = full_rows
            if (after_player is None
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
            # P2-11 live-sync blind spot: a stale 2Xi0wuGA (or an empty
            # oh5yce1m=[]) must not shadow a real VC change. Only a
            # non-empty oh5yce1m (VisionCardMixRequest animation) keeps
            # the existing preserve-materials behaviour.
            _is_mix_reply = bool(out.get('oh5yce1m'))
            need_replace_tag = bool(changed or removed) and not _is_mix_reply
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
            full_rows = None
            if need_replace_tag or need_vc_tag:
                full_rows = _safe_full_vc_rows(after_player)
            if need_replace_tag:
                if full_rows is None:
                    out.pop('2Xi0wuGA', None)
                else:
                    out['2Xi0wuGA'] = full_rows
            elif need_vc_tag:
                if full_rows is None:
                    out.pop('2Xi0wuGA', None)
                else:
                    out['4hPYneL3'] = full_rows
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


_WORLD_DEFAULT_CHARACTER_ID = {
    '3': '12',
    '4': '33',
    '5': '50',
    '6': '50',
    '7': '50',
}

_TOWN_CHARACTER_ID_OVERRIDES = {
    '12104': '18',
    '13101': '18',
    '13104': '18',
    '14201': '18',
    '14203': '18',
    '14204': '18',
}

_MISSION_CHARACTER_ID_OVERRIDES = {
    '11211706': '18',
    '11311506': '18',
    '11420806': '18',
    '7490101': '12',
    '7490102': '12',
    '63440101': '12',
    '7540101': '12',
    '7540102': '12',
    '7590101': '12',
    '7590102': '12',
    '7640101': '12',
    '7640102': '12',
    '7690101': '12',
    '7690102': '12',
    '7790101': '12',
    '7790102': '12',
    '30870101': '33',
    '30870102': '33',
}

_FIELD_CHAR_TOWN_IN = '8EYGrg76'
_FIELD_CHAR_TOWN_OUT = 'sJcMPy04'
_FIELD_CHAR_MISSION_START = '29JRaDbd'
_FIELD_CHAR_WAVE_START = 'BSq28mwY'
_FIELD_CHAR_MISSION_CONT = 'LuCN4tU5'
_FIELD_CHAR_RESOURCE_LOAD = 'jnw49dUq'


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


_FALLBACK_REFUSAL_MESSAGES = {
    'Q7jV6pno': '저장된 파티를 불러올 수 없습니다.',
    'CE98eghN': '파티를 저장할 수 없습니다.',
    'w6Z9a6tD': '구매할 수 없는 상품입니다.',
}


def install_nonempty_reply_guard(server=None):
    import capture_server as cs
    import exvius_actions as ea
    import ffbe_pipeline as pl
    import ffbe_player as fp
    import ffbe_state as fs

    if hasattr(fp, 'serve_lapis_shop') and not getattr(fp.serve_lapis_shop, '_jp_safe_lapis_wrapped', False):
        _orig_lapis_shop = fp.serve_lapis_shop

        def _safe_lapis_shop(spec, reply_id, plaintext):
            if str(reply_id or '') == 'X07iYtp5' and isinstance(spec, dict) and '3VS1Bhmf' in spec:
                rows = spec['3VS1Bhmf']
                spec = {**spec, '3VS1Bhmf': [r for r in rows if isinstance(r, dict)]
                        if isinstance(rows, (list, tuple)) else []}
            try:
                out = _orig_lapis_shop(spec, reply_id, plaintext)
            except ValueError as exc:
                out = None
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
            if str(reply_id or '') == 'X07iYtp5' and isinstance(out, dict):
                import exvius_actions_shops as _sh
                km_fn = getattr(_sh, 'king_mog_store_schedules', None)
                dm_fn = getattr(_sh, '_dm_placeholder_schedules', None)
                extra = []
                if callable(dm_fn):
                    extra.extend(dm_fn() or [])
                if callable(km_fn):
                    extra.extend(km_fn() or [])
                if extra:
                    existing = {
                        str(r.get('Z20mNDvL')): dict(r)
                        for r in (out.get('3VS1Bhmf') or [])
                        if isinstance(r, dict)
                    }
                    for row in extra:
                        if isinstance(row, dict) and row.get('Z20mNDvL') is not None:
                            existing[str(row['Z20mNDvL'])] = dict(row)
                    out['3VS1Bhmf'] = list(existing.values())
            return out

        _safe_lapis_shop._jp_safe_lapis_wrapped = True
        fp.serve_lapis_shop = _safe_lapis_shop
        if hasattr(pl, 'serve_lapis_shop'):
            pl.serve_lapis_shop = _safe_lapis_shop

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

    if getattr(cs.reply_pipeline, '_jp_nonempty_guard_wrapped', False):
        return
    inner_pipeline = cs.reply_pipeline

    def _nonempty_reply_pipeline(spec, *args, **kwargs):
        reply_id = kwargs.get('reply_id')
        if reply_id is None and len(args) >= 1:
            reply_id = args[0]
        rid = str(reply_id or '').strip()
        if rid in ('7FyJS3Zn', 'e0R3iDm1') and fs.State.player is not None:
            import exvius_actions_modes as am
            out = am._jp_rm_action_pipeline(inner_pipeline, spec, *args, **kwargs)
        else:
            out = inner_pipeline(spec, *args, **kwargs)
        if out is not None:
            return out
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
