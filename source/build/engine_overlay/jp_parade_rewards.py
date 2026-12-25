from html import escape

DV_DEFAULT_SCHEDULE = '65077'
ABYSS_AREA_MIN = 2000
ABYSS_AREA_MAX = 2008
ABYSS_SCHEDULE_BASE = 68001
DARK_MATTER_ITEM_ID = '235018200'
MAX_PARTS_PER_STAGE = 70_000

RANK_TIERS = (
    (100_000,   10000, 'tier_10000', '20:235018200:100'),
    (250_000,    5000, 'tier_5000',  '20:235018200:150'),
    (400_000,    3000, 'tier_3000',  '20:235018200:200'),
    (550_000,    1000, 'tier_1000',  '20:235018200:250'),
    (700_000,     500, 'tier_500',   '20:235018200:300'),
    (850_000,     100, 'tier_100',   '20:235018200:400'),
    (1_000_000,     1, 'tier_1',     '20:235018200:600,50:1:1000'),
)

_STAGE_BASE_CACHE: dict[tuple[str, str], int] = {}


def is_abyss_area(area) -> bool:
    try:
        n = int(str(area))
    except (TypeError, ValueError):
        return False
    return ABYSS_AREA_MIN <= n <= ABYSS_AREA_MAX


def parade_schedule_for_area(area) -> str:
    if is_abyss_area(area):
        return str(ABYSS_SCHEDULE_BASE + (int(str(area)) - ABYSS_AREA_MIN))
    return DV_DEFAULT_SCHEDULE


def virtual_rank_for_score(score: int) -> int:
    s = int(score or 0)
    if s <= 0:
        return 0
    if s >= RANK_TIERS[-1][0]:
        return 1
    lo_s, lo_r = 0, 30000
    for hi_s, hi_r, _, _ in RANK_TIERS:
        if s < hi_s:
            ratio = (s - lo_s) / (hi_s - lo_s)
            return max(hi_r + 1, int(round(lo_r - ratio * (lo_r - hi_r))))
        if s == hi_s:
            return hi_r
        lo_s, lo_r = hi_s, hi_r
    return 1


def _total_score(f: dict) -> int:
    return sum(
        int(r.get('7HSK9eBV') or 0)
        for r in (f.get('bests') or {}).values()
        if isinstance(r, dict)
    )


def _stage_base_for_area(eam, area_s: str, sched: str) -> int:
    key = (area_s, sched)
    cached = _STAGE_BASE_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        n = sum(1 for r in eam._missions('parade') if str(r.get('uv60hgDW')) == area_s)
    except Exception:
        n = 0
    n = max(1, n)
    sched_max = 0
    try:
        for row in (eam._mst('F_SEASON_EVENT_REWARD_MST.ndjson', None) or {}).get('__rows__', ()):
            if str(row.get('pvS5A4kE')) == sched:
                pt = int(row.get('1UB3Hqfc') or 0)
                if pt > sched_max:
                    sched_max = pt
    except Exception:
        pass
    max_pt = max(RANK_TIERS[-1][0], sched_max)
    need_base = max(50_000, (max_pt + n - 1) // n - MAX_PARTS_PER_STAGE)
    _STAGE_BASE_CACHE[key] = need_base
    return need_base


def _install_wrappers():
    import exvius_actions_modes as eam
    from exvius_rewards import parse as parse_rewards
    from ffbe_state import State

    if getattr(eam._parade, '_jp_parade_rewards_wrapped', False):
        return

    orig_parade = eam._parade
    orig_archive = eam._parade_archive
    orig_complete = eam._parade_complete

    def _parade(f, area, player=None):
        missions = orig_parade(f, area, player=player)
        area_s = str(area)
        sched = parade_schedule_for_area(area_s)
        f['schedule'] = sched
        f.setdefault('rank_tiers', [])

        groups = f.get('groups') or {}
        rdv = '2' if is_abyss_area(area_s) else '0'
        for row in groups.get('gXrD1h58') or ():
            row['td06MKEX'] = sched
            row['RdV4nK8w'] = rdv

        score = _total_score(f)
        vrank = virtual_rank_for_score(score)
        rank_s = str(vrank) if score > 0 else '0'
        for row in groups.get('yA8Nn9vK') or ():
            row['pvS5A4kE'] = sched
            row['52ibRBqw'] = rank_s
            row['7SPHKY1j'] = rank_s
        for row in groups.get('HMa5VTU8') or ():
            row['RdV4nK8w'] = sched
        return missions

    def _parade_archive(player, row, context):
        # Preserve the raw turns value that orig_archive displays/stores in
        # wF5Ac6ey (part 4 raw field); only its turn-score points are
        # post-corrected below to the official free-turn allowance.
        # orig_archive int-parses context['turns'] itself and raises on an
        # unparsable value; sanitize an invalid turns to orig's own default
        # (1) for that call only, then skip the turn-score recalculation
        # below so the original out is preserved as-is.
        _orig_context = context
        if isinstance(context, dict) and 'turns' in context:
            _raw = context.get('turns')
            _ok = False
            if _raw is not None:
                try:
                    _ok = int(_raw) >= 1
                except (TypeError, ValueError):
                    _ok = False
            if not _ok:
                _orig_context = dict(context)
                _orig_context['turns'] = 1
        out = orig_archive(player, row, _orig_context)
        area_s = str(row.get('uv60hgDW') or '')
        sched = parade_schedule_for_area(area_s)
        out['L9IAY8iW'] = sched
        out['pvS5A4kE'] = sched
        if isinstance(context, dict) and context:
            try:
                stage = int(row.get('Z0EN6jSh') or 0)
            except (TypeError, ValueError):
                stage = 0
            raw_turns = context.get('turns')
            turns = None
            if raw_turns is not None:
                try:
                    _parsed_turns = int(raw_turns)
                except (TypeError, ValueError):
                    _parsed_turns = None
                if _parsed_turns is not None and _parsed_turns >= 1:
                    turns = _parsed_turns
            if turns is not None:
                free_turns = max(3, 5 if stage >= 4 else 3)
                new_turn_points = max(0, 10000 - max(0, turns - free_turns) * 1000)
                parts = str(out.get('wF5Ac6ey') or '').split(',')
                if len(parts) >= 4:
                    fields = parts[3].split(':')
                    if len(fields) >= 4:
                        try:
                            old_turn_points = int(fields[2])
                        except ValueError:
                            old_turn_points = None
                        if old_turn_points is not None:
                            fields[1] = str(5 - min(5, new_turn_points * 5 // 10000))
                            fields[2] = str(new_turn_points)
                            # fields[3] (raw turns) intentionally untouched.
                            parts[3] = ':'.join(fields)
                            out['wF5Ac6ey'] = ','.join(parts)
                            try:
                                total_before = int(out.get('7HSK9eBV') or 0)
                            except (TypeError, ValueError):
                                total_before = 0
                            out['7HSK9eBV'] = str(
                                max(0, total_before + new_turn_points - old_turn_points))
            try:
                old_base = int(out.get('qf9S3TLg') or 0)
            except (TypeError, ValueError):
                old_base = 0
            try:
                old_total = int(out.get('7HSK9eBV') or 0)
            except (TypeError, ValueError):
                old_total = 0
            new_base = _stage_base_for_area(eam, area_s, sched)
            out['qf9S3TLg'] = str(new_base)
            out['7HSK9eBV'] = str(max(0, old_total - old_base) + new_base)
        return out

    def _parade_complete(f, mid, req):
        orig_complete(f, mid, req)
        score = _total_score(f)
        claimed = f.setdefault('rank_tiers', [])
        rank_awarded = []
        for min_score, _, tier_key, spec_str in RANK_TIERS:
            if score >= min_score and tier_key not in claimed:
                items = parse_rewards(spec_str)
                eam._grant(items)
                rank_awarded.extend(items)
                claimed.append(tier_key)
        if rank_awarded and State.player is not None:
            vrank = virtual_rank_for_score(score)
            area_s = str(f.get('area') or '')
            label = '다크 비전즈 어비스' if is_abyss_area(area_s) else '다크 비전즈'
            State.player.deliver_mail(
                f'{label} 랭킹 보상 (가상 {vrank:,d}위 달성)',
                [],
                message=f'누적 스코어 {score:,d}점을 달성하여 가상 {vrank:,d}위 랭킹 보상이 지급되었습니다.',
            )
        f['last_rank_rewards'] = rank_awarded

    def parade_rewards_page(player):
        from gacha_rates import reward_name
        if player is None:
            return None
        try:
            feature = player.data.get('exvius_parade') or {}
            area = feature.get('area')
            if not area:
                return None
            total = _total_score(feature)
            vrank = virtual_rank_for_score(total)
            claimed = set(feature.get('milestones') or ())
            claimed_tiers = set(feature.get('rank_tiers') or ())
            schedule = str(feature.get('schedule') or parade_schedule_for_area(area))

            def _rname(r):
                try:
                    return reward_name(r)
                except Exception:
                    return f"{r.get('kind')}:{r.get('id')}"

            pt_rows = []
            mst_rows = (eam._mst('F_SEASON_EVENT_REWARD_MST.ndjson', None) or {}).get('__rows__', ())
            for row in mst_rows:
                if not isinstance(row, dict) or str(row.get('pvS5A4kE')) != schedule:
                    continue
                labels = '<br>'.join(
                    escape(_rname(r)) + ' x ' + format(int(r.get('count') or 0), ',')
                    for r in parse_rewards(row.get('dX6cor8j') or '')
                )
                obtained = str(row.get('rYGk3Q7t') or '') in claimed
                pt = int(row.get('1UB3Hqfc') or 0)
                pt_rows.append((
                    pt,
                    '<tr' + (' class="obtained"' if obtained else '') + '><td>'
                    + format(pt, ',') + '</td><td>' + labels
                    + ('<small>수령 완료</small>' if obtained else '') + '</td></tr>',
                ))

            tier_rows = []
            for min_score, cutoff_rank, tier_key, spec_str in RANK_TIERS:
                labels = '<br>'.join(
                    escape(_rname(r)) + ' x ' + format(int(r.get('count') or 0), ',')
                    for r in parse_rewards(spec_str)
                )
                obtained = tier_key in claimed_tiers
                rank_label = '1위' if cutoff_rank == 1 else f'{cutoff_rank:,d}위 이내'
                tier_rows.append(
                    '<tr' + (' class="obtained"' if obtained else '') + '>'
                    f'<td>{rank_label}<small>{min_score:,d}점+</small></td><td>{labels}'
                    + ('<small>수령 완료</small>' if obtained else '') + '</td></tr>'
                )

            rank_str = f'{vrank:,d}위' if vrank > 0 else '미참여'
            title = '다크 비전즈 어비스 보상' if is_abyss_area(area) else '다크 비전즈 보상'
            return (
                '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{title}</title><style>'
                'body{margin:0;padding:14px;background:#081d43;color:white;font:15px sans-serif}'
                'h1{font-size:20px;color:#ffe398;margin:0 0 8px}h2{font-size:17px;color:#ffe398;margin:18px 0 8px}'
                'table{border-collapse:collapse;width:100%}td,th{padding:10px 8px;border:1px solid #4b6990;text-align:left}'
                'th{background:#194875;color:#ffe398}.obtained{background:#173f48}'
                'small{display:block;color:#a9e9cb;margin-top:4px}</style></head><body>'
                f'<h1>{title}</h1>'
                f'<p>개인 스코어: <strong>{total:,d}</strong> / 가상 순위: <strong>{rank_str}</strong></p>'
                '<p>목표 점수 및 가상 순위 티어 달성 시 보상이 즉시 인벤토리에 지급됩니다.</p>'
                '<h2>가상 순위 랭킹 보상</h2>'
                '<table><tr><th>순위 기준</th><th>보상</th></tr>' + ''.join(tier_rows) + '</table>'
                f'<h2>스코어 달성 보상 (스케줄 {escape(schedule)})</h2>'
                '<table><tr><th>점수</th><th>보상</th></tr>'
                + ''.join(html for _, html in sorted(pt_rows))
                + '</table></body></html>'
            )
        except Exception as exc:  # noqa: BLE001
            return f'<!doctype html><html><body><p>보상 정보를 불러올 수 없습니다: {escape(repr(exc))}</p></body></html>'

    _parade._jp_parade_rewards_wrapped = True
    eam._parade = _parade
    eam._parade_archive = _parade_archive
    eam._parade_complete = _parade_complete
    eam.parade_rewards_page = parade_rewards_page


_INSTALLED = False


def install(server=None):
    global _INSTALLED
    if _INSTALLED:
        return
    _install_wrappers()
    _INSTALLED = True
    print('JP parade rewards: schedules (65077 / 68001..68009) + virtual rank tiers installed', flush=True)
