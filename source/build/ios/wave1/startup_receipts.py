"""Verify the 267 response envelope using only lengths from the game's request logs."""
import datetime
import hashlib
import json
from pathlib import Path
import re
import tempfile

from analyze import parse
from compare_startup import ORDER


def lengths(record, slot, second):
    """Never return the payload, header values, account data or local file name."""
    header, reply = record['header'], record['reply']
    flags = reply['flags']

    def encoded_length(name):
        return len(json.dumps(header[name]).encode()) if header.get(name) else 0

    return {
        'slot': slot, 'second': second, 'request_bytes': record['body_len'],
        'reply_bytes': reply['len'], 'body_chars': reply['body_plain_len'],
        'ms_json_bytes': encoded_length('ytHoz4E2'),
        'request_id_bytes': encoded_length('z5hB3P01'),
        'version_bytes': encoded_length('9K0Pzcpd'),
        'echoed_ms': (flags['OMIT_HEADER'] is False and 'TEAYk6R1' in reply['envelope_keys']
                      and str(header.get('ytHoz4E2', '')).isascii()
                      and str(header.get('ytHoz4E2', '')).isdecimal()),
    }


def collect(device, trace):
    from run_startup import BUNDLE
    domain = ['--domain-type', 'appDataContainer', '--domain-identifier', BUNDLE]
    folder = 'Library/Application Support/Lapis/exvius/state/requests/'
    entries = device.ctl('info files', *domain, '--no-recurse', '--subdirectory', folder)['files']
    first = sorted(item['name'] for item in entries if re.fullmatch(r'\d{8}T\d{6}_0001\.json', item['name']))
    lines = trace.read_text(encoding='utf-8').splitlines()
    sessions = parse(lines)
    starts = [int(r.split('\t')[1].split('-')[0]) for r in lines if r.split('\t')[2] == '1']
    if len(sessions) != len(ORDER) or len(starts) != len(sessions):
        raise ValueError('requires a complete batch')
    response_us = [t + next(e.us for e in group if e.tag == 'response' and e.req == 1)
                   for t, group in zip(starts, sessions)]

    def seconds(name):
        timestamp = datetime.datetime.strptime(name[:15], '%Y%m%dT%H%M%S')
        return int(timestamp.replace(tzinfo=datetime.timezone.utc).timestamp())

    # Locate one contiguous series by relative request times. File names have
    # second precision, while the phone trace uses a monotonic microsecond clock.
    candidates = []
    for i in range(len(first) - len(ORDER) + 1):
        names = first[i:i + len(ORDER)]
        offsets = [seconds(name) * 1_000_000 - stamp for name, stamp in zip(names, response_us)]
        if max(offsets) - min(offsets) <= 1_100_000:
            candidates.append(names)
    if len(candidates) != 1:
        raise ValueError('could not identify one unique request sequence')
    result = []
    origin = seconds(candidates[0][0])
    for slot, name in enumerate(candidates[0], 1):
        with tempfile.TemporaryDirectory(prefix='w1-reply-') as work:
            dest = Path(work) / 'request.json'
            device.ctl('copy from', *domain, '--source', folder + name, '--destination', str(dest))
            result.append(lengths(json.loads(dest.read_text(encoding='utf-8')), slot, seconds(name) - origin))
    return {'trace_sha256': hashlib.sha256(('\n'.join(lines) + '\n').encode()).hexdigest(),
            'records': result}
