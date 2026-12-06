"""JP 11.0.0 Arena compatibility overlay (matchmaking, ranking ladder, rewards, medal board)."""
from __future__ import annotations


def install():
    """Populate Arena trade-board group dates/name and accept 5-field unit rewards on JP."""
    try:
        import exvius_arena as ar

        if not getattr(ar._model, '_jp_arena_wrapped', False):
            orig_model = ar._model

            def _model():
                model = orig_model()
                if str(model.get('season_id') or '') in ('', '0', '497'):
                    model['season_id'] = '496'
                for g in model.get('groups') or ():
                    if not isinstance(g, dict):
                        continue
                    if not str(g.get('VjJQ51uG') or '').strip():
                        g['VjJQ51uG'] = '2020-01-01 00:00:00'
                    if not str(g.get('m8ivD4NX') or '').strip():
                        g['m8ivD4NX'] = '2037-12-31 23:59:59'
                    if not str(g.get('G4L0YIB2') or '').strip():
                        g['G4L0YIB2'] = '아레나 메달 교환'
                for key in ('active', 'matched'):
                    battle = model.get(key)
                    if isinstance(battle, dict) and ',' in str(battle.get('rival') or ''):
                        model[key] = None
                user = model.get('user')
                if isinstance(user, dict):
                    import jp_arena_opponents as _jao_rank
                    try:
                        pts = int(user.get('UbQ26oH4') or 0)
                        rank_val = _jao_rank.compute_player_rank(pts, str(model.get('season_id') or '496'))
                    except Exception:  # noqa: BLE001
                        rank_val = 0
                    rank_str = str(rank_val)
                    user['52ibRBqw'] = rank_str
                    user['qH5h4GX2'] = rank_str
                    if not model.get('boards') and not model.get('initial_medals_granted'):
                        if int(user.get('mRY52Tib') or 0) < 150:
                            user['mRY52Tib'] = '150'
                        model['initial_medals_granted'] = True
                return model

            _model._jp_arena_wrapped = True
            ar._model = _model

        if not getattr(ar.reward_entries, '_jp_arena_wrapped', False):
            import secrets as _ar_sec

            _ARENA_GROWTH_UNITS = (
                '10:900000301:1:100:1',             # 킹 터프 포트 (HP)
                '10:900001301:1:100:1',             # 킹 매지 포트 (MP)
                '10:900002301:1:100:1',             # 킹 파워 포트 (공격)
                '10:900003301:1:100:1',             # 킹 데프 포트 (방어)
                '10:900004301:1:100:1',             # 킹 인텔리 포트 (마력)
                '10:900005301:1:100:1',             # 킹 스필 포트 (정신)
                '10:905000104:1:100:1',             # 킹 버스트 포트 (LB)
                '10:902000405:1:100:1',             # 자보텐 엠페러
                '10:904000105:1:100:1:0:100000001', # 트러스트 모그리 ALL 10%
                '10:904000105:1:100:1:0:100000005', # 트러스트 모그리 ALL 50%
            )

            def _draw_growth_unit():
                from exvius_rewards import parse as _parse_rw
                desc = _ARENA_GROWTH_UNITS[_ar_sec.randbelow(len(_ARENA_GROWTH_UNITS))]
                return _parse_rw(desc)[0]

            ar._draw_growth_unit = _draw_growth_unit

            def reward_entries(text):
                """Original item triples, 5-field JP unit descriptors, and 23:60 -> instant growth units."""
                rewards = []
                for packed in str(text or '').split(','):
                    if not packed:
                        continue
                    fields = packed.split(':')
                    if len(fields) == 5 and fields[0] == '10' and all(f.isdigit() for f in fields):
                        fields = fields[:3]
                    if len(fields) != 3 or not all(f.isdigit() for f in fields) or int(fields[2]) < 1:
                        raise ValueError('Unsupported Arena reward descriptor')
                    kind, iid, count = map(int, fields)
                    if kind == 23 and iid == 60:
                        for _ in range(count):
                            rewards.append(_draw_growth_unit())
                    else:
                        rewards.append({'kind': kind, 'id': iid, 'count': count})
                return rewards

            reward_entries._jp_arena_wrapped = True
            ar.reward_entries = reward_entries

        import exvius_actions_arena as eaa

        if not getattr(eaa._board_reply, '_jp_arena_wrapped', False):
            orig_board_reply = eaa._board_reply

            def _board_reply(spec, arena, pieces):
                out = orig_board_reply(spec, arena, pieces)
                rows = out.setdefault('2pJ8F0SK', [])
                existing = {(str(r.get('CIE1rky2') or ''), str(r.get('6m4Rn5jd') or '')) for r in rows if isinstance(r, dict)}
                for g in arena.get('groups') or ():
                    if not isinstance(g, dict):
                        continue
                    gid = str(g.get('CIE1rky2') or '')
                    if not gid:
                        continue
                    for bid in str(g.get('35iR6h0V') or '').split(','):
                        bid = bid.strip()
                        if bid and (gid, bid) not in existing:
                            rows.append({'CIE1rky2': gid, '6m4Rn5jd': bid, '3qJw1vUG': '0'})
                            existing.add((gid, bid))
                return out

            _board_reply._jp_arena_wrapped = True
            eaa._board_reply = _board_reply

        if not getattr(eaa._arena_rows, '_jp_arena_wrapped', False):
            orig_arena_rows = eaa._arena_rows

            def _arena_rows(arena):
                if isinstance(arena, dict) and str(arena.get('season_id') or '') in ('', '0', '497'):
                    arena = dict(arena, season_id='496')
                out = orig_arena_rows(arena)
                if isinstance(out, dict) and out.get('h5zN9MvP'):
                    import jp_arena_opponents as _jao_msg
                    msg = _jao_msg.format_ranking_reward_message(str(arena.get('season_id') or '496'))
                    for row in out['h5zN9MvP']:
                        if isinstance(row, dict):
                            row['0dh7yRIN'] = msg
                            row['4yT7FUqj'] = 'rb_bn_weekly2.png'
                return out

            _arena_rows._jp_arena_wrapped = True
            eaa._arena_rows = _arena_rows

            orig_valid_season = eaa._valid_season

            def _valid_season(req, arena):
                if orig_valid_season(req, arena):
                    return True
                node = eaa._node(req, 'yT12twnc') or {}
                accepted = {str(arena.get('season_id') or '496'), '496', '497'}
                return all(str(node.get(k) or '') in accepted for k in ('S3rek7hC', 'o8RDmSI9'))

            eaa._valid_season = _valid_season

        if not getattr(ar, '_jp_arena_opp_wrapped', False):
            import copy as _copy
            import secrets as _secrets
            import time as _time
            from decimal import Decimal as _Decimal
            import exvius_actions as _ea
            import ffbe_state as _fs
            import jp_arena_opponents as _jao
            from player_state import limit_burst as _limit_burst, unit_stats as _unit_stats

            def _pick_ai_pattern():
                patterns = list(_ea._mst('F_RB_AI_PATTERN_MST.ndjson', 'UE3vKA5y').values())
                if not patterns:
                    return '1'
                total = sum(int(row['ixDq7yJ8']) for row in patterns)
                if total <= 0:
                    return str(patterns[0]['UE3vKA5y'])
                draw = _secrets.randbelow(total)
                for row in patterns:
                    draw -= int(row['ixDq7yJ8'])
                    if draw < 0:
                        return str(row['UE3vKA5y'])
                return str(patterns[0]['UE3vKA5y'])

            def _rival_party(opp):
                rows = []
                for idx, u in enumerate(opp['party']):
                    eq = (list(u.get('equipment') or ()) + ['0'] * 6)[:6]
                    ab = (list(u.get('abilities') or ()) + ['0'] * 4)[:4]
                    eq_str = '@'.join(f'{i + 1}-{v}' for i, v in enumerate(eq))
                    ab_str = '@'.join(f'{i + 1}-{v}' for i, v in enumerate(ab))
                    stats = _unit_stats(u['master_id'], u['level'])
                    fields = [
                        str(u['instance_id']),
                        str(u['master_id']),
                        str(u['master_id']),
                        str(u['level']),
                        *[f'{v}-0' for v in stats],
                        str(u['lb_level']),
                        eq_str,
                        ab_str,
                        '',
                        '',
                        '0' if idx == 0 else '1',
                        str(idx),
                        _pick_ai_pattern(),
                    ]
                    rows.append(':'.join(fields))
                return ';'.join(rows)

            def _versus(model, state):
                battle = model.get('active') or model.get('matched')
                if not battle:
                    return {'DW0rgk3C': [{'uC8E0opI': str(state), 'QX42tjRY': '1'}]}
                fixed = []
                unit_ids = []
                for raw_u in str(battle['rival']).split(';'):
                    rival = raw_u.split(':')
                    if len(rival) == 18 and rival[10] == '0' and _limit_burst(rival[1]):
                        rival[10] = '1'
                    if len(rival) > 1 and rival[1]:
                        unit_ids.append(rival[1])
                    fixed.append(':'.join(rival))
                summary = _copy.deepcopy(battle['summary'])
                if unit_ids and ',' not in str(summary.get('cw4ho9eY') or ''):
                    summary['cw4ho9eY'] = ','.join(unit_ids[:5])
                if not str(summary.get('P2w9myrI') or '').isdigit() or int(summary.get('P2w9myrI') or 0) <= 0:
                    pts = int((model.get('user') or {}).get('UbQ26oH4') or 0)
                    opp_pts = _jao._compute_opponent_points(pts, int(battle.get('rate') or 100))
                    summary['P2w9myrI'] = str(max(1, _jao.compute_player_rank(opp_pts, str(model.get('season_id') or '496'))))
                return {
                    'N7Bd3IuL': [summary],
                    'DW0rgk3C': [{'uC8E0opI': str(state), 'Jc4udh7x': ';'.join(fixed),
                                  'QX42tjRY': battle['initiative']}],
                }

            def _safe_arena_fallback(spec):
                if isinstance(spec, dict) and spec:
                    return spec
                if _fs.State.player is not None:
                    try:
                        return ar._reply({}, ar._model(), 0)
                    except Exception:  # noqa: BLE001
                        pass
                return {'DW0rgk3C': [{'uC8E0opI': '0', 'QX42tjRY': '1'}]}

            def _matching(spec, req):
                safe_spec = {} if spec is None else spec

                def run(model):
                    ar._season(req, model)
                    target = str((ar._node(req, 'N7Bd3IuL') or {}).get('fP8Nv0KZ', ''))
                    opp = (model.get('candidates') or {}).get(target)
                    if opp is None:
                        if not target or len(target) > 16 or not (target.isascii() and target.isdigit()):
                            raise ValueError('Unknown local Arena rival')
                        pts = int((model.get('user') or {}).get('UbQ26oH4') or 0)
                        fallback = _jao.pick_candidates(1, player_points=pts)
                        if not fallback:
                            raise ValueError('Unknown local Arena rival')
                        opp = fallback[0]
                        opp['opponent_id'] = target
                        model.setdefault('candidates', {})[target] = opp
                    if model['active']:
                        if model['active']['target'] == target:
                            return ar._reply(safe_spec, model, 2)
                        # Client is on the opponent selection list choosing a new rival: clear stale abandoned battle
                        # instead of refusing into an empty-cipher (-3997) error.
                        model['active'] = None
                    opp_rank_order = opp.get('rank_order') or _jao.compute_player_rank(
                        opp.get('points') or 250,
                        str(model.get('season_id') or '496'),
                    )
                    model['matched'] = {
                        'target': target,
                        'rate': int(opp.get('rate') or 100),
                        'rival': _rival_party(opp),
                        'summary': {
                            'cw4ho9eY': ','.join(str(u['master_id']) for u in opp['party'][:5]),
                            'P2w9myrI': str(max(1, int(opp_rank_order or 1))),
                            'fP8Nv0KZ': target,
                            'IgS2Mi9Y': opp['display_name'],
                            'Bc43fupe': opp.get('comment') or '아레나 대전 상대',
                        },
                        'initiative': ','.join('1' if _secrets.randbelow(100) < 80 else '2' for _ in range(10)),
                    }
                    ar._save(model)
                    return ar._reply(safe_spec, model, 1)
                out = ar._transaction(safe_spec, run)
                if not isinstance(out, dict) or not out:
                    return _safe_arena_fallback(spec)
                return out

            def _end(spec, req):
                def run(model):
                    player_obj = _fs.State.player
                    before_data = _copy.deepcopy(player_obj.data) if player_obj is not None else None
                    before_dirty = player_obj.dirty if player_obj is not None else False
                    try:
                        ar._season(req, model)
                        active = model['active']
                        if active is None:
                            out = ar._reply(spec, model, 3)
                            if model.get('last_result'):
                                out['g3JFd0y7'] = [_copy.deepcopy(model['last_result'])]
                            return out
                        node = ar._node(req, 'g3JFd0y7') or {}
                        retired = str(node.get('g9t7dBCH', '0')) == '1'
                        rival_rows = [u.split(':') for u in str(active['rival']).split(';') if u]
                        expected_enemies = {u[0]: u[1] for u in rival_rows}
                        if retired:
                            own_text = ','.join(master + ':' + iid + ':0:1' for iid, master in active['own'].items())
                            enemy_text = ','.join(
                                u[1] + ':' + u[0] + ':' + u[4].split('-')[0] + ':0' for u in rival_rows
                            )
                        else:
                            own_text, enemy_text = node.get('GA1D6XIC'), node.get('Pch7J9Ty')
                        own = ar._results(own_text, active['own'])
                        enemies = ar._results(enemy_text, expected_enemies)
                        live = sum(row[3] == '0' for row in own)
                        enemy_live = sum(row[3] == '0' for row in enemies)
                        turns = int(node.get('z8uj9TAU', '0'))
                        if turns < 0 or turns > 10:
                            raise ValueError('Arena turn count is outside the original ten-turn limit')
                        if not retired and live and enemy_live and turns < 10:
                            raise ValueError('Arena battle ended before either party was defeated')
                        win = not retired and live > 0 and (
                            enemy_live == 0 or live > enemy_live or
                            (live == enemy_live and int(node.get('3S8pMym0', '0')) > int(node.get('bB69ZWQY', '0')))
                        )
                        user = model['user']
                        streak = int(user['5svT7qLR']) + 1 if win else 0
                        rate = int(active.get('rate') or 100)
                        base = ar._round(_Decimal(100 if win else 10) * _Decimal(rate) / 100)
                        streak_gain = ar._round(_Decimal(base) * _Decimal(min(100, 10 + streak * 3)) / 100) if streak > 1 else 0
                        bonus = ar._round(_Decimal(base + streak_gain) * _Decimal(active['bonus']) / 100) if win else 0
                        reserved = int(active.get('orbs', 1))
                        consumed = reserved if win else 1
                        base_medals = ar._round(_Decimal(base + streak_gain) / _Decimal('12.5'))
                        medals = (max(24, base_medals * 3) if win else max(5, base_medals)) * consumed
                        base, streak_gain, bonus = (value * consumed for value in (base, streak_gain, bonus))
                        gain = base + streak_gain + bonus
                        player_obj.record_archive({
                            'ARENA_BATTLE_CNT': consumed,
                            'ARENA_WIN_CNT': consumed * int(win),
                            'ARENA_TOTAL_GET_RANKING_POINT': gain,
                            'ARENA_MAX_CONSECUTIVE_WIN': streak,
                        })
                        today = _time.strftime('%Y-%m-%d', _time.gmtime())
                        count = model['daily'].get(today, 0)
                        season = _ea._mst('F_RB_SS_MST.ndjson', '6Z9DxQFf')[model['season_id']]
                        daily = season.get('dJ1g6p8h', '').split(',')
                        daily_text = ','.join(daily[count:count + consumed])
                        rewards = ar.reward_entries(daily_text)
                        if any(not player_obj._can_credit(r) for r in rewards):
                            raise ValueError('Arena daily reward cannot be projected into inventory')
                        if player_obj._grant_items(rewards) != rewards:
                            raise ValueError('Arena daily reward was not granted completely')
                        if not win and reserved > 1:
                            row = player_obj.data['orbs']['clsm']
                            cap = player_obj.orb_view('clsm')[1]
                            row['point'] = min(cap, int(row['point']) + reserved - 1)
                        before, trade = int(user['UbQ26oH4']), int(user['mRY52Tib'])
                        prev_rank = _jao.compute_player_rank(before, model['season_id'])
                        new_rank = _jao.compute_player_rank(before + gain, model['season_id'])
                        before_rank_for_result = max(new_rank + 1, 121) if (prev_rank <= 0 and new_rank > 0) else prev_rank
                        result = {
                            'GA1D6XIC': own_text,
                            'Pch7J9Ty': enemy_text,
                            '2q7sZreS': '1' if win else '2',
                            '42GLsTok': f'{before},{base},{streak_gain},{bonus}',
                            'PDi5wos8': f'{trade},{medals}',
                            'k9pWH78Z': daily_text if rewards else '',
                            '7SPHKY1j': str(before_rank_for_result),
                        }
                        user.update(
                            UbQ26oH4=str(before + gain),
                            mRY52Tib=str(trade + medals),
                            egayI1s4=str(max(int(user['egayI1s4']), streak)),
                            **{
                                '5svT7qLR': str(streak),
                                'p6H4CNw8': str(int(user['p6H4CNw8']) + consumed),
                                'Ka0Pbz5N': str(int(user['Ka0Pbz5N']) + consumed * int(win)),
                                '52ibRBqw': str(new_rank),
                                'qH5h4GX2': str(new_rank),
                            },
                        )
                        model['last_week_played'] = ar.settle_weekly_reward(model)
                        _grant_rank_tier_rewards(model, new_rank)
                        model['daily'] = {today: count + consumed}
                        model['active'] = model['matched'] = None
                        model['last_result'] = result
                        new_cands = _jao.pick_candidates(player_points=before + gain)
                        if new_cands:
                            model['candidates'] = {o['opponent_id']: o for o in new_cands}
                        ar._save(model)
                        out = ar._reply(spec, model, 3)
                        out['g3JFd0y7'] = [result]
                        if new_cands:
                            out['Tr9m32i1'] = [{'TI6deE8P': ','.join(_jao.candidate_row_string(o) for o in new_cands)}]
                        out['YQN6zx3R'] = _jao.build_all_ranking_lists(model, player_obj, req=req)
                        return out
                    except Exception as exc:
                        if player_obj is not None and before_data is not None:
                            player_obj.data, player_obj.dirty = before_data, before_dirty
                        raise ValueError(f'Arena end failed cleanly: {exc}') from exc
                return ar._transaction(spec, run)

            orig_rb_entry = eaa.rb_entry

            def _rb_entry(spec, req):
                player = _fs.State.player
                if player is not None and player.mode != 'frozen':
                    tix = player.item_count(23, 60)
                    if tix > 0 and hasattr(ar, '_draw_growth_unit'):
                        grants = [ar._draw_growth_unit() for _ in range(tix)]
                        if grants and all(player._can_credit(g) for g in grants):
                            before_data, before_dirty = _copy.deepcopy(player.data), player.dirty
                            try:
                                if not (player.spend_item(23, 60, tix) and player._grant_items(grants) == grants):
                                    raise RuntimeError('arena ticket conversion failed')
                                player.dirty = True
                            except Exception:  # noqa: BLE001
                                player.data, player.dirty = before_data, before_dirty
                out = orig_rb_entry(spec, req)
                if isinstance(out, dict) and 'IqkX0gV1' in out and player is not None:
                    out['IqkX0gV1'] = player._equip_rows(player.special_party('2'))
                if 'Tr9m32i1' in out:
                    arena = ar._model()
                    pts = int((arena.get('user') or {}).get('UbQ26oH4') or 0)
                    cur_rank = _jao.compute_player_rank(pts, str(arena.get('season_id') or '496'))
                    candidates = _jao.pick_candidates(player_points=pts)
                    dirty_tier = False
                    if cur_rank > 0:
                        before_data = _copy.deepcopy(player.data) if player is not None else None
                        before_dirty = player.dirty if player is not None else False
                        try:
                            dirty_tier = _grant_rank_tier_rewards(arena, cur_rank)
                        except Exception:  # noqa: BLE001
                            if player is not None and before_data is not None:
                                player.data, player.dirty = before_data, before_dirty
                                arena = ar._model()
                            dirty_tier = False
                    if candidates:
                        arena['candidates'] = {o['opponent_id']: o for o in candidates}
                        out['Tr9m32i1'] = [{'TI6deE8P': ','.join(_jao.candidate_row_string(o) for o in candidates)}]
                    if (candidates or dirty_tier) and eaa._writable():
                        eaa._save_arena(arena)
                    out['YQN6zx3R'] = _jao.build_all_ranking_lists(arena, _fs.State.player, req=req)
                return out

            def _rb_matching(spec, req):
                return _matching({} if spec is None else spec, req)

            def _rb_end(spec, req):
                return _end(spec, req)

            orig_rb_start = eaa.rb_start
            orig_rb_restart = eaa.rb_restart

            def _rb_start(spec, req):
                return orig_rb_start(spec, req)

            def _rb_restart(spec, req):
                return orig_rb_restart(spec, req)

            def _season_compat(req, model):
                node = ar._node(req, 'yT12twnc') or {}
                accepted = {str(model.get('season_id') or '496'), '496', '497'}
                if any(str(node.get(k) or '') not in accepted for k in ('S3rek7hC', 'o8RDmSI9')):
                    raise ValueError('Arena season does not match the loaded offline season')

            ar._season = _season_compat
            ar._versus = _versus
            ar.matching = _matching
            ar.end = _end
            ar._jp_arena_opp_wrapped = True
            eaa.rb_entry = _rb_entry
            eaa.rb_matching = _rb_matching
            eaa.rb_start = _rb_start
            eaa.rb_end = _rb_end
            eaa.rb_restart = _rb_restart
            for rid, fn in (
                ('f8kXGWy0', _rb_entry),
                ('DgG4Cy0F', _rb_matching),
                ('eHY7X8Nn', _rb_start),
                ('os4k7C0b', _rb_end),
                ('6ZNY3zAm', _rb_restart),
            ):
                eaa.HANDLERS[rid] = fn
                _ea.HANDLERS[rid] = fn

            # Auto-include board center piece ('0:0') when client omits it on initial open.
            orig_rb_board_open = eaa.rb_board_open

            def _rb_board_open(spec, req):
                node = _ea._node(req, '7GUQtmb3')
                if isinstance(node, dict):
                    bid = str(node.get('6m4Rn5jd') or '')
                    mvc = str(node.get('mvc31xSV') or '').strip()
                    if bid and mvc:
                        pieces = _ea._mst('F_RB_TRADE_BOARD_PIECE_MST.ndjson', 'AyCR5h7s')
                        center = next(
                            (pid for pid, row in pieces.items()
                             if str(row.get('6m4Rn5jd')) == bid and row.get('1XRtI2d9') == '0:0'),
                            None,
                        )
                        parts = [x.strip() for x in mvc.split(',') if x.strip()]
                        if center and center not in parts:
                            req = _copy.deepcopy(req)
                            req_node = _ea._node(req, '7GUQtmb3')
                            if isinstance(req_node, dict):
                                req_node['mvc31xSV'] = ','.join([center] + parts)
                return orig_rb_board_open(spec, req)

            eaa.rb_board_open = _rb_board_open
            eaa.HANDLERS['hqzU9Qc5'] = _rb_board_open
            _ea.HANDLERS['hqzU9Qc5'] = _rb_board_open

            # Populate RbRankingScene top (dispType=1) and around-me (dispType=3) ranking tables.
            orig_rb_ranking = eaa.rb_ranking

            def _rb_ranking(spec, req):
                out = orig_rb_ranking(spec, req)
                if isinstance(out, dict) and 'YQN6zx3R' in out:
                    arena = ar._model()
                    out = dict(out)
                    out['YQN6zx3R'] = _jao.build_all_ranking_lists(arena, _fs.State.player, req=req)
                return out

            eaa.rb_ranking = _rb_ranking
            eaa.HANDLERS['kcW85SfU'] = _rb_ranking
            _ea.HANDLERS['kcW85SfU'] = _rb_ranking

            # Ensure season 497 has weekly ranking rewards in F_RB_SS_REWARD_MST (JP ships up to 496).
            try:
                ss_rew = _ea._mst('F_RB_SS_REWARD_MST.ndjson', None)
                rows_list = ss_rew.get('__rows__') if isinstance(ss_rew, dict) else None
                if isinstance(rows_list, list) and not any(r.get('6Z9DxQFf') == '497' for r in rows_list):
                    src_rows = [dict(r) for r in rows_list if r.get('6Z9DxQFf') == '495']
                    for r in src_rows:
                        r['6Z9DxQFf'] = '497'
                    rows_list.extend(src_rows)
            except Exception:  # noqa: BLE001
                pass

            # Localize Arena season/bonus rules to Korean and lift forbidden ability restrictions.
            try:
                ss_mst = _ea._mst('F_RB_SS_MST.ndjson', '6Z9DxQFf')
                if isinstance(ss_mst, dict):
                    for sid_k, srow in ss_mst.items():
                        if isinstance(srow, dict):
                            srow['G4L0YIB2'] = f'제{sid_k}회 주간 랭킹'
                            srow['S02HqQrc'] = '금지 어빌리티 없음'
                            srow['mAKED59J'] = ''
                            srow['FRxfBT86'] = '유닛 편성 보너스'
                            srow['U53WdBSz'] = '파티에 유닛을 편성하면 랭킹 포인트에 <color=255:255:0>+100% 보너스!</color>'
                            srow['u4ZTrb8w'] = '<size=21>이번 주 스페셜 규칙 & 보너스</size>'
                            srow['oyu0t4Cb'] = (
                                '<size=18>• 금지 어빌리티 없음 (모든 어빌리티 사용 가능)</size><br>'
                                '<size=18>• 파티에 유닛을 편성하면 랭킹 포인트 <color=255:255:0>+100% 보너스!</color></size><br>'
                                '<size=18>• 연승 시 획득 포인트 및 메달 최대 <color=255:255:0>+100% 증가!</color></size>'
                            )
                            srow['dJ1g6p8h'] = (
                                '50:1:150,20:106210200:25,50:1:150,20:106200100:15,50:1:200,'
                                '20:106211240:10,50:1:100,20:106210200:15,20:106200100:10,50:1:100'
                            )
                br_mst = _ea._mst('F_RB_BONUS_RULE_MST.ndjson', None)
                for brow in (br_mst.get('__rows__') if isinstance(br_mst, dict) else ()) or ():
                    if isinstance(brow, dict):
                        brow['G4L0YIB2'] = '모든 스테이터스 +30%'
                        brow['6uvHX2JG'] = '모든 스테이터스 +30%'
            except Exception:  # noqa: BLE001
                pass

            # Arena party selector (special_party('2') + igrz05CY) + +100% unit bonus + rank-based weekly rewards.
            def _arena_party():
                player = _fs.State.player
                p2 = player.special_party('2')
                decks = p2.get('decks') or []
                target_id = p2.get('active_deck')
                deck = next((d for d in decks if str(d.get('id')) == str(target_id)), None)
                if deck is None and decks:
                    deck = decks[0]
                if deck is None or not deck.get('members'):
                    party = player.data['party']
                    pdecks = party.get('decks') or []
                    fallback_id = party.get('arena_deck') if party.get('arena_deck') is not None else party['active_deck']
                    deck = next((d for d in pdecks if str(d.get('id')) == str(fallback_id)), None)
                    if deck is None:
                        deck = next((d for d in pdecks if str(d.get('id')) == str(party['active_deck'])), {'members': []})
                roster = {str(u['instance_id']): u for u in player.data['roster']}
                return [roster[str(m['instance_id'])] for m in deck.get('members') or ()
                        if str(m['instance_id']) in roster][:5]

            def _arena_unit_bonus(model, units):
                return 100 if units else 0

            def _parse_ss_reward_items(reward_row):
                from exvius_rewards import parse as _parse_rewards
                entries = [entry.split(':') for entry in str(reward_row.get('dX6cor8j') or '').split(',') if entry]
                for entry in entries:
                    if len(entry) > 3 and entry[3] == '0':
                        entry[3] = '100'
                return _parse_rewards(','.join(':'.join(entry) for entry in entries))

            def _pick_ss_reward_row(season_id, rank):
                rows = [
                    r for r in (_ea._mst('F_RB_SS_REWARD_MST.ndjson', None).get('__rows__') or ())
                    if str(r.get('6Z9DxQFf')) == str(season_id) and str(r.get('XM4Ca3PF') or '').isdigit()
                ]
                if not rows:
                    return None
                exact = [
                    r for r in rows
                    if int(r.get('ip94Nqb7') or 0) <= rank <= int(r['XM4Ca3PF'])
                ]
                if exact:
                    return min(exact, key=lambda r: int(r['XM4Ca3PF']))
                eligible = [r for r in rows if int(r['XM4Ca3PF']) >= rank]
                return min(eligible, key=lambda r: int(r['XM4Ca3PF'])) if eligible else max(rows, key=lambda r: int(r['XM4Ca3PF']))

            def _grant_rank_tier_rewards(model, new_rank):
                player = _fs.State.player
                if player is None or player.mode == 'frozen' or new_rank <= 0:
                    return False
                sid = str(model.get('season_id') or '496')
                reward = _pick_ss_reward_row(sid, new_rank)
                if reward is None:
                    return False
                lo = str(reward.get('ip94Nqb7') or new_rank)
                hi = str(reward.get('XM4Ca3PF') or new_rank)
                tier_key = f'{sid}:{lo}-{hi}'
                paid_tiers = model.setdefault('paid_rank_tiers', [])
                if tier_key in paid_tiers:
                    return False
                items = _parse_ss_reward_items(reward)
                if not items or not all(player._can_credit(item) for item in items):
                    return False
                player._grant_items(items)
                tier_label = f'{lo}위' if lo == hi else f'{lo}위~{hi}위'
                player.deliver_mail(
                    '아레나 랭킹 달성 보상',
                    [],
                    message=f'아레나 {tier_label} 진입 달성 보상이 인벤토리에 지급되었습니다! (현재 {new_rank}위)',
                )
                paid_tiers.append(tier_key)
                return True

            def _settle_weekly_reward(model):
                from datetime import datetime as _dt, timedelta as _td, timezone as _tz
                player = _fs.State.player
                if player.mode == 'frozen':
                    return None
                now = _dt.now(_tz.utc) - _td(hours=4)
                current = (now.date() - _td(days=(now.weekday() - 3) % 7)).isoformat()
                played = model.get('last_week_played')
                if played is None and model.get('daily'):
                    day = _dt.fromisoformat(max(model['daily'])).date()
                    played = (day - _td(days=(day.weekday() - 3) % 7)).isoformat()
                if not played or played >= current or model.get('last_week_paid', '') >= played:
                    return current
                pts = int((model.get('user') or {}).get('UbQ26oH4') or 0)
                my_rank = max(1, _jao.compute_player_rank(pts, str(model.get('season_id') or '496')))
                reward = _pick_ss_reward_row(str(model.get('season_id') or '496'), my_rank)
                if reward is None:
                    return current
                items = _parse_ss_reward_items(reward)
                if items and all(player._can_credit(item) for item in items):
                    player._grant_items(items)
                    player.deliver_mail(
                        '아레나 주간 랭킹 보상',
                        [],
                        message=f'아레나 주간 랭킹 {my_rank}위 달성 보상이 인벤토리에 지급되었습니다.',
                    )
                    model['last_week_paid'] = played
                return current

            ar._party = _arena_party
            ar._unit_bonus = _arena_unit_bonus
            ar.settle_weekly_reward = _settle_weekly_reward

            # Persist and project Arena party (partyType='2': UC91b2Vj/IqkX0gV1/Bin1S0Wc + igrz05CY)
            # separately from Normal party, and answer IsNeedValidateRequest (er5xMIj6).
            import ffbe_player as _fp
            import ffbe_pipeline as _fpl
            import player_state as _ps
            import json as _json

            if not getattr(_ps.PlayerState.special_party, '_jp_arena_party2_wrapped', False):
                _orig_special_party = _ps.PlayerState.special_party

                def _special_party_arena(self, kind):
                    if str(kind) == '2':
                        party_root = self.data.setdefault('party', {})
                        normal_decks = [d for d in (party_root.get('decks') or []) if isinstance(d, dict)]
                        target_cnt = min(10, max(5, len(normal_decks)))
                        special = party_root.get('special')
                        existing = special.get('2') if isinstance(special, dict) else None
                        if isinstance(existing, dict):
                            cur_decks = [d for d in (existing.get('decks') or []) if isinstance(d, dict)]
                            by_id = {}
                            for d in cur_decks:
                                try:
                                    by_id[int(d.get('id'))] = d
                                except (TypeError, ValueError):
                                    pass
                            changed = False
                            if len(by_id) < target_cnt or any(i not in by_id for i in range(target_cnt)):
                                normal_by_id = {}
                                for idx_n, nd in enumerate(normal_decks):
                                    try:
                                        normal_by_id[int(nd.get('id'))] = nd
                                    except (TypeError, ValueError):
                                        normal_by_id[idx_n] = nd
                                fixed = []
                                for i in range(target_cnt):
                                    if i in by_id:
                                        fixed.append(by_id[i])
                                    elif i in normal_by_id:
                                        nd_copy = _copy.deepcopy(normal_by_id[i])
                                        nd_copy['id'] = i
                                        if not nd_copy.get('name') or str(nd_copy.get('name')).startswith('Party '):
                                            nd_copy['name'] = f'Arena{i + 1}'
                                        fixed.append(nd_copy)
                                        changed = True
                                    else:
                                        fixed.append({'id': i, 'name': f'Arena{i + 1}', 'members': []})
                                        changed = True
                                existing['decks'] = fixed
                            valid_ids = set()
                            for d in existing.get('decks') or ():
                                if isinstance(d, dict):
                                    try:
                                        valid_ids.add(int(d.get('id')))
                                    except (TypeError, ValueError):
                                        pass
                            cur_ad = existing.get('active_deck')
                            try:
                                cur_ad_i = int(cur_ad)
                            except (TypeError, ValueError):
                                cur_ad_i = -1
                            if cur_ad_i not in valid_ids:
                                existing['active_deck'] = 0 if 0 in valid_ids else (min(valid_ids) if valid_ids else 0)
                                changed = True
                            if changed and self._mutate():
                                self.dirty = True
                            return existing
                        default_decks = []
                        for i in range(target_cnt):
                            if i < len(normal_decks):
                                d = _copy.deepcopy(normal_decks[i])
                                d['id'] = i
                                if not d.get('name') or str(d.get('name')).startswith('Party '):
                                    d['name'] = f'Arena{i + 1}'
                                default_decks.append(d)
                            else:
                                default_decks.append({'id': i, 'name': f'Arena{i + 1}', 'members': []})
                        deck_ids = {str(d.get('id')) for d in default_decks}
                        ad = party_root.get('arena_deck')
                        active = int(ad) if ad is not None and str(ad) in deck_ids else 0
                        default = {
                            'decks': default_decks,
                            'active_deck': active,
                            'beast_decks': _copy.deepcopy(self.data.get('beast_decks', {})),
                        }
                        if self._mutate():
                            party_root.setdefault('special', {})['2'] = default
                            self.dirty = True
                        return default
                    return _orig_special_party(self, kind)

                _special_party_arena._jp_arena_party2_wrapped = True
                _ps.PlayerState.special_party = _special_party_arena

            if not getattr(_ps.PlayerState.special_party_groups, '_jp_arena_party2_wrapped', False):
                _orig_special_party_groups = _ps.PlayerState.special_party_groups

                def _special_party_groups_arena(self, kind):
                    if str(kind) == '2':
                        party = self.special_party('2')
                        decks = party.get('beast_decks') or {}
                        beast_rows = []
                        for deck in party.get('decks') or []:
                            did = str(deck['id'])
                            slots = list(decks.get(did) or [0] * 5)
                            slots = [int(x or 0) for x in (slots + [0] * 5)[:5]]
                            beast_rows.append({'r21y0YzS': did, 'XZ4Kh7Ic': ','.join(f'{i}:{slots[i]}' for i in range(5))})
                        return {
                            'UC91b2Vj': self._deck_rows(party),
                            'IqkX0gV1': self._equip_rows(party),
                            'Bin1S0Wc': beast_rows,
                        }
                    return _orig_special_party_groups(self, kind)

                _special_party_groups_arena._jp_arena_party2_wrapped = True
                _ps.PlayerState.special_party_groups = _special_party_groups_arena

            if not getattr(_ps.PlayerState.apply_to_reply, '_jp_arena_party2_wrapped', False):
                _orig_apply_to_reply = _ps.PlayerState.apply_to_reply

                def _apply_to_reply_arena(self, spec, reply_id=None):
                    if isinstance(spec, dict) and str(reply_id) == 'Q7jV6pno':
                        if 'bCf65yoK' in spec:
                            return dict(spec)
                        loaded = self.data.get('exvius_party_register', {}).get('last_load', {})
                        if str(loaded.get('party_type', '1')) == '2':
                            grp = self.groups()
                            out = {tag: rows for tag, rows in spec.items() if tag not in grp}
                            out.update(self.special_party_groups('2'))
                            if '8PEB5o7G' in grp:
                                out['8PEB5o7G'] = grp['8PEB5o7G']
                            if 'MBPCGT84' in grp:
                                out['MBPCGT84'] = grp['MBPCGT84']
                            if 'uRZxw78i' in grp:
                                out['uRZxw78i'] = grp['uRZxw78i']
                            return out
                    return _orig_apply_to_reply(self, spec, reply_id=reply_id)

                _apply_to_reply_arena._jp_arena_party2_wrapped = True
                _ps.PlayerState.apply_to_reply = _apply_to_reply_arena

            if not getattr(_fp.apply_party_edit, '_jp_arena_deck_wrapped', False):
                _orig_apply_party = _fp.apply_party_edit

                def _apply_party_edit(plaintext):
                    if plaintext and _fs.State.player is not None:
                        try:
                            body = _json.JSONDecoder().raw_decode(plaintext)[0]
                        except Exception:  # noqa: BLE001
                            body = None
                        if isinstance(body, dict):
                            settings = body.get('CN92arJK')
                            setting = settings[0] if isinstance(settings, list) and settings and isinstance(settings[0], dict) else {}
                            if str(setting.get('xBi3L6yR') or '1') == '2':
                                player = _fs.State.player
                                if player.mode == 'frozen':
                                    return None
                                rows = body.get('5Eb0Rig6')
                                if not isinstance(rows, list):
                                    return None
                                state = player.data
                                p2 = player.special_party('2')
                                known = {str(u.get('instance_id')) for u in state.get('roster') or []}
                                decks = {str(d.get('id')): d for d in p2.get('decks') or []}
                                for row in rows:
                                    if not isinstance(row, dict):
                                        continue
                                    deck = decks.get(str(row.get('r21y0YzS')))
                                    if deck is None:
                                        continue
                                    members = []
                                    seen_ids = set()
                                    seen_orders = set()
                                    malformed = False
                                    for tri in str(row.get('2A6fYiEC') or '').split(','):
                                        if not tri:
                                            continue
                                        parts = [x.strip() for x in tri.split(':')]
                                        if len(parts) != 3 or not all(parts) or not (parts[0].isdigit() and parts[1].isdigit()):
                                            malformed = True
                                            break
                                        mtype, order_i, iid = int(parts[0]), int(parts[1]), parts[2]
                                        if mtype not in (0, 1) or not (0 <= order_i < 5) or order_i in seen_orders or iid in seen_ids or iid not in known:
                                            malformed = True
                                            break
                                        seen_orders.add(order_i)
                                        seen_ids.add(iid)
                                        members.append({'member_type': mtype, 'disp_order': order_i, 'instance_id': iid})
                                    if malformed or not members or len(members) > 5:
                                        continue
                                    if members != deck.get('members'):
                                        deck['members'] = members
                                        player.dirty = True
                                    new_name = row.get('G4L0YIB2')
                                    if isinstance(new_name, str) and new_name and new_name != deck.get('name'):
                                        deck['name'] = new_name
                                        player.dirty = True
                                candidate = str(setting.get('igrz05CY') or setting.get('r21y0YzS') or '')
                                if candidate in decks and candidate != str(p2.get('active_deck')):
                                    p2['active_deck'] = int(candidate)
                                    state['party']['arena_deck'] = int(candidate)
                                    player.dirty = True
                                beast_rows = body.get('49rQB3fP')
                                if isinstance(beast_rows, list):
                                    owned_beasts = {str(b.get('esper_id')) for b in state.get('beasts') or []}
                                    for brow in beast_rows:
                                        if not isinstance(brow, dict) or str(brow.get('r21y0YzS')) not in decks:
                                            continue
                                        parsed = {}
                                        bad = False
                                        for pair in str(brow.get('XZ4Kh7Ic') or '').split(','):
                                            bits = pair.split(':')
                                            if len(bits) != 2 or not bits[0].isdigit() or not bits[1].isdigit():
                                                bad = True
                                                break
                                            slot_i, esper = int(bits[0]), bits[1]
                                            if slot_i < 0 or slot_i >= 5 or slot_i in parsed or (esper != '0' and esper not in owned_beasts):
                                                bad = True
                                                break
                                            parsed[slot_i] = esper
                                        if not bad and set(parsed) == set(range(5)):
                                            p2.setdefault('beast_decks', {})[str(brow['r21y0YzS'])] = [int(parsed[n]) for n in range(5)]
                                            player.dirty = True
                                return None

                    _orig_apply_party(plaintext)
                    if plaintext and _fs.State.player is not None and _fs.State.player.mode != 'frozen':
                        try:
                            body = _json.JSONDecoder().raw_decode(plaintext)[0]
                        except Exception:  # noqa: BLE001
                            body = {}
                        settings = body.get('CN92arJK') if isinstance(body, dict) else None
                        if isinstance(settings, list) and settings and isinstance(settings[0], dict):
                            ad = str(settings[0].get('igrz05CY') or '')
                            p2 = _fs.State.player.special_party('2')
                            p2_decks = p2.get('decks') or []
                            if ad.isdigit() and any(str(d.get('id')) == ad for d in p2_decks):
                                if _fs.State.player.data['party'].get('arena_deck') != int(ad) or p2.get('active_deck') != int(ad):
                                    _fs.State.player.data['party']['arena_deck'] = int(ad)
                                    p2['active_deck'] = int(ad)
                                    _fs.State.player.dirty = True

                _apply_party_edit._jp_arena_deck_wrapped = True
                _fp.apply_party_edit = _apply_party_edit
                _fpl.apply_party_edit = _apply_party_edit

            if not getattr(_ps.PlayerState.groups, '_jp_arena_deck_wrapped', False):
                _orig_groups = _ps.PlayerState.groups

                def _groups(self):
                    out = _orig_groups(self)
                    if isinstance(out, dict):
                        out.update(self.special_party_groups('2'))
                        p2 = self.special_party('2')
                        ad = p2.get('active_deck')
                        if ad is not None and out.get('8PEB5o7G'):
                            if any(str(d.get('id')) == str(ad) for d in p2.get('decks') or ()):
                                out['8PEB5o7G'][0]['igrz05CY'] = str(ad)
                    return out

                _groups._jp_arena_deck_wrapped = True
                _ps.PlayerState.groups = _groups

            def _is_need_validate(spec, req):
                arena = ar._model()
                rows = eaa._arena_rows(arena) or {}
                out = dict(spec) if isinstance(spec, dict) else {}
                out.update(rows)
                if _fs.State.player is not None:
                    out.update(_fs.State.player.special_party_groups('2'))
                return out

            eaa.HANDLERS['er5xMIj6'] = _is_need_validate
            _ea.HANDLERS['er5xMIj6'] = _is_need_validate

            try:
                import capture_server as _cs
            except Exception:  # noqa: BLE001
                _cs = None
            _orig_pl = getattr(_cs, 'reply_pipeline', None) if _cs is not None else getattr(_fpl, 'reply_pipeline', None)
            if callable(_orig_pl) and not getattr(_orig_pl, '_jp_arena_dgg_wrapped', False):
                def _arena_reply_pipeline(spec, *args, **kwargs):
                    res = _orig_pl(spec, *args, **kwargs)
                    rid = kwargs.get('reply_id')
                    if rid is None and args:
                        rid = args[0]
                    if str(rid or '') == 'DgG4Cy0F' and (not isinstance(res, dict) or not res):
                        res = _safe_arena_fallback(res)
                    return res

                _arena_reply_pipeline._jp_arena_dgg_wrapped = True
                if _cs is not None and hasattr(_cs, 'reply_pipeline'):
                    _cs.reply_pipeline = _arena_reply_pipeline
                if hasattr(_fpl, 'reply_pipeline'):
                    _fpl.reply_pipeline = _arena_reply_pipeline

        print('JP compat: arena medal board + 5-unit opponents + ranking table enabled', flush=True)
    except Exception as exc:  # noqa: BLE001
        print('JP compat: arena fixes skipped (%r)' % (exc,), flush=True)
