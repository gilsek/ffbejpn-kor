import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
from common_inputs import archive_root, upstream_server  # noqa: E402

UPSTREAM = upstream_server()
SRC_DIR = archive_root('ffbejpdata-archive-org')
JP_STATIC = ROOT / 'build/out/jp_offline/engine/static'
OUT = ROOT / 'build/out/raid734'

TOKEN, KEY = 'RU2MH9o5', '8HXr5ZMb'
SUMALLY_ID = '400107'
TITLE = '1주년 고마워 쿠포 랭킹 보상'
BANDS = [(1, 1000), (1001, 10000), (10001, 30000), (30001, 50000), (50001, 100000), (100001, 9999999)]
MAX_ENTRIES = 9

os.environ.setdefault('MST_DIR', str(JP_STATIC / 'mst_decoded'))
os.environ.setdefault('TEXT_DIR', str(JP_STATIC / 'text_decoded'))
sys.path.insert(0, str(UPSTREAM))
sys.path.insert(0, str(ROOT / 'tools/upstream_ref'))
sys.path.insert(0, str(ROOT / 'build/engine_overlay'))

import jp_compat                                    # noqa: E402
from ffbe_crypto import cbc_decrypt, cbc_encrypt, key16   # noqa: E402
from decode_client_data import json_record          # noqa: E402


def entry_text(entry):
    kind, iid, count = entry['kind'], entry['id'], entry['count']
    if kind == 10:
        return '10:%d:%d:100:1' % (iid, count)
    return '%d:%d:%d:100' % (kind, iid, count)


def pruned_rewards():
    table = json.loads((UPSTREAM / 'raid_rewards.json').read_text(encoding='utf-8'))
    event = next(e for e in table['events'] if str(e.get('event_id')) == '734')
    pruned = jp_compat._jp_raid_event(event)
    out = []
    milestones = list(pruned.get('personal_milestones') or []) + list(pruned.get('shared_milestones') or [])
    for milestone in milestones:
        threshold = milestone.get('points', milestone.get('threshold'))
        if threshold is None:
            continue
        for reward in (milestone.get('rewards') or [milestone.get('reward')]):
            if not isinstance(reward, dict):
                continue
            kind, iid = int(reward.get('kind', 0) or 0), int(reward.get('id', 0) or 0)
            count = int(reward.get('count', 1) or 1)
            if not kind or not iid or count <= 0:
                raise SystemExit('734 milestone reward is not grantable: %r' % (reward,))
            if not jp_compat._jp_raid_has_reward(reward):
                raise SystemExit('734 milestone reward does not resolve in the JP masters: %r' % (reward,))
            out.append((int(threshold), {'kind': kind, 'id': iid, 'count': count}))
    out.sort(key=lambda pair: pair[0])
    return out


def build_rows(rewards):
    count = len(rewards)
    base, rem = divmod(count, len(BANDS))
    sizes = [base + 1] * rem + [base] * (len(BANDS) - rem)
    groups, start = [], 0
    for size in sizes:
        groups.append(rewards[start:start + size])
        start += size
    rows = []
    for order, ((low, high), group) in enumerate(zip(BANDS, reversed(groups)), 1):
        merged, seen = [], {}
        for threshold, reward in group:
            key = (reward['kind'], reward['id'])
            if key in seen:
                seen[key]['count'] += reward['count']
                continue
            item = dict(reward)
            item['threshold'] = threshold
            seen[key] = item
            merged.append(item)
        if len(merged) > MAX_ENTRIES:
            raise SystemExit('rank band %d-%d needs %d reward entries (shipped max %d)'
                             % (low, high, len(merged), MAX_ENTRIES))
        rows.append({'L84eYzxv': SUMALLY_ID, 'ip94Nqb7': str(low), 'XM4Ca3PF': str(high),
                     'dX6cor8j': ','.join(entry_text(item) for item in merged),
                     'fbcj5Aq9': TITLE, 'Wk1v6upb': '', 'vs48LZrt': '0',
                     'E93RGBky': '-', 'q8z1w5No': str(order)})
    return rows


def main():
    rows = build_rows(pruned_rewards())
    source = next(SRC_DIR.glob('Ver*_%s.dat' % TOKEN), None)
    if source is None:
        raise SystemExit('JP release master not found: %s/Ver*_%s.dat' % (SRC_DIR, TOKEN))
    k16 = key16(KEY)
    original = [line for line in source.read_text(encoding='ascii').splitlines() if line.strip()]
    first = cbc_decrypt(k16, original[0])
    pad = first[-1]
    double_pad = 1 <= pad <= 16 and first[-pad:] == bytes([pad]) * pad

    kept, dropped = [], 0
    for line in original:
        if str(json_record(cbc_decrypt(k16, line)).get('L84eYzxv')) == SUMALLY_ID:
            dropped += 1
            continue
        kept.append(line)
    added = [cbc_encrypt(k16, json.dumps(row, ensure_ascii=False, separators=(',', ':')).encode('utf-8'),
                         double_pad=double_pad) for row in rows]
    dest = OUT / 'mst_ko' / source.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text('\n'.join(kept + added) + '\n', encoding='ascii')

    produced = [line for line in dest.read_text(encoding='ascii').splitlines() if line.strip()]
    if produced[:len(kept)] != kept:
        raise SystemExit('artifact check failed: unchanged master lines were rewritten')
    decoded = [json_record(cbc_decrypt(k16, line)) for line in produced]
    got = [row for row in decoded if str(row.get('L84eYzxv')) == SUMALLY_ID]
    if len(produced) != len(original) - dropped + len(rows) or len(got) != len(rows):
        raise SystemExit('artifact check failed: %d lines / %d 400107 rows' % (len(produced), len(got)))
    if got != rows:
        raise SystemExit('artifact check failed: 400107 rows differ after re-encryption')

    OUT.joinpath('F_SUMALLY_REWARD_MST.400107.ndjson').write_text(
        '\n'.join(json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in rows) + '\n',
        encoding='utf-8')
    report = {
        'table': 'F_SUMALLY_REWARD_MST', 'sumally_id': SUMALLY_ID,
        'source': str(source), 'source_rows': len(original),
        'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'artifact': str(dest), 'artifact_rows': len(produced),
        'artifact_sha256': hashlib.sha256(dest.read_bytes()).hexdigest(),
        'replaced_rows': dropped, 'added_rows': len(rows), 'double_pad': double_pad,
        'bands': [{'rank_low': row['ip94Nqb7'], 'rank_high': row['XM4Ca3PF'],
                   'rewards': row['dX6cor8j']} for row in rows],
        'deploy': 'adb push %s /data/local/tmp/ffbe/mst_ko/ ; adb shell chmod 644 '
                  '/data/local/tmp/ffbe/mst_ko/%s' % (dest.name, dest.name),
    }
    OUT.joinpath('sumally_400107_report.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for row in rows:
        print('%s-%s: %s' % (row['ip94Nqb7'], row['XM4Ca3PF'], row['dX6cor8j']))
    print('wrote %s (%d rows kept, %d 400107 rows added)' % (dest, len(kept), len(rows)))


if __name__ == '__main__':
    main()
