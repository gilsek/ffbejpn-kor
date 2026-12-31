"""One controlled foreground test on an explicitly selected, idle test iPhone."""
import argparse
import json
from pathlib import Path
import re
import secrets
import subprocess
import time
from urllib.parse import unquote, urlparse

from analyze import parse
from compare_startup import INTERVAL, ORDER, WARMUPS, compare_trace, inspect_run, launch_tag, verify_interval


BUNDLE = 'com.exvius.jpkorean.app'
OBSERVE = 28


class Device:
    def __init__(self, identifier):
        if not re.fullmatch(r'[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}', identifier):
            raise ValueError('use the exact CoreDevice identifier')
        self.identifier = identifier
        # AFC uses the hardware UDID. Pin it to the exact selected CoreDevice
        # before starting the clock, even if other iPhones are connected.
        inventory = subprocess.run(['xcrun', 'devicectl', 'list', 'devices', '--timeout', '9',
                                    '--json-output', '-'], capture_output=True, timeout=17)
        if inventory.returncode:
            raise RuntimeError('could not resolve the selected device')
        matches = [d.get('hardwareProperties', {}).get('udid')
                   for d in json.loads(inventory.stdout)['result']['devices']
                   if d.get('identifier', '').lower() == identifier.lower()]
        if len(matches) != 1 or not re.fullmatch(r'(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{16}|[0-9a-fA-F]{40})',
                                                 matches[0] or ''):
            raise RuntimeError('missing or ambiguous hardware identifier for AFC')
        self.afc_identifier = matches[0]

    def ctl(self, verb, *args):
        cmd = ['xcrun', 'devicectl', 'device', *verb.split(), '--device', self.identifier,
               *args, '--timeout', '16', '--json-output', '-']
        result = subprocess.run(cmd, capture_output=True, timeout=24)
        if result.returncode:
            raise RuntimeError(f'devicectl failed: {verb}')
        return json.loads(result.stdout)['result']

    def installation(self):
        apps = self.ctl('info apps', '--bundle-id', BUNDLE)['apps']
        if len(apps) != 1 or apps[0]['bundleIdentifier'] != BUNDLE or str(apps[0]['bundleVersion']) != '270':
            raise RuntimeError('expected one installed 270 probe')
        url = unquote(urlparse(apps[0]['url']).path).rstrip('/')
        if not url.endswith('/FF EXVIUS.app'):
            raise RuntimeError('unexpected app path')
        return url

    def pids(self):
        rows = self.ctl('info processes')['runningProcesses']
        if not rows:
            raise RuntimeError('could not verify running processes')
        return {int(r['processIdentifier']) for r in rows
                if '/FF EXVIUS.app/' in unquote(r.get('executable') or '')}

    def idle(self, installation):
        if (self.ctl('info lockState').get('passcodeRequired', True)
                or self.installation() != installation or self.pids()):
            raise RuntimeError('device locked, installation changed or game already running')
        # A sleeping iPhone can still report passcodeRequired=false and run Python
        # while the first Cocos frame waits for the display to become active.
        if self.ctl('info displays').get('backlightState') != 'activeOn':
            raise RuntimeError('inactive display')

    def launch(self, tag):
        env = json.dumps({'EXVKR_W1_TRIAL': tag})
        result = self.ctl('process launch', '--environment-variables', env, BUNDLE)
        return int(result['process']['processIdentifier'])

    def stop(self, pid, installation):
        if pid <= 0 or self.installation() != installation or self.pids() != {pid}:
            raise RuntimeError('unexpected game process, leaving it alone')
        self.ctl('process terminate', '--pid', str(pid))

    def snapshot(self):
        result = subprocess.run(
            ['afcclient', '-n', '-u', self.afc_identifier, '--documents', BUNDLE], capture_output=True,
            input=b'get -f "/Documents/ios_wave1.tsv" /dev/stdout\nquit\n', timeout=29)
        raw = result.stdout.decode('utf-8', errors='replace')
        rows = re.findall(r'W1\t[0-9]+-[0-9]+(?:\t[0-9]+){4}\t[a-z_0-9]{1,48}(?:\t-?[0-9]+){3}(?=\s|$)', raw)
        if result.returncode or not rows or raw.count('W1\t') != len(rows):
            raise RuntimeError('could not read complete probe trace')
        return rows


def run(device, output, batch, clock=time, *, envelope_sizes=None):
    """No installation, simulated input, cache reset or termination of an existing game."""
    installation = device.installation()
    device.idle(installation)
    prefix = device.snapshot()
    last_start = identity = measured = None
    if envelope_sizes is not None and (set(envelope_sizes) != {'A', 'B'} or
                                       any(type(n) is not int or n <= 0 for n in envelope_sizes.values())):
        raise ValueError('expected the two predeclared envelope sizes')
    with output.open('x', encoding='utf-8') as stream:
        start_at = clock.monotonic()
        for slot, arm in enumerate(ORDER, 1):
            if slot > 1:
                clock.sleep(max(0, start_at - clock.monotonic() - 4))
                device.idle(installation)
                if clock.monotonic() > start_at + 1:
                    raise RuntimeError('launch cadence overrun')
                clock.sleep(max(0, start_at - clock.monotonic()))
            pid = device.launch(launch_tag(batch, slot))
            print(f'{slot}/{len(ORDER)} {arm}', flush=True)
            clock.sleep(max(0, start_at + OBSERVE - clock.monotonic()))
            current = device.snapshot()
            if current[:len(prefix)] != prefix:
                raise RuntimeError('trace was replaced')
            fresh = current[len(prefix):]
            stream.writelines(row + '\n' for row in fresh)
            stream.flush()
            ids = {row.split('\t')[1] for row in fresh}
            if len(ids) != 1 or not fresh[0].split('\t')[1].endswith(f'-{pid}'):
                raise RuntimeError('missing trace or unexpected launch, leaving game open')
            start = int(fresh[0].split('\t')[1].split('-')[0])
            events, = parse(fresh)
            _, conditions = inspect_run(events, batch, slot)
            verify_interval(last_start, start)
            if identity is not None and conditions[:2] != identity:
                raise RuntimeError('installation or display changed')
            if envelope_sizes is not None:
                # Collection only. A separate replay must check the recorded
                # plaintext length and the echoed milliseconds field for every run.
                if conditions[-1] != envelope_sizes[arm]:
                    raise RuntimeError('unexpected response envelope size')
                conditions = conditions[:-1]
            if slot > WARMUPS:
                if measured is not None and measured != conditions:
                    raise RuntimeError('save fingerprint or first response size changed')
                measured = conditions
            identity, last_start = conditions[:2], start
            device.stop(pid, installation)
            prefix = current
            start_at += INTERVAL
    if envelope_sizes is not None:
        return None
    with output.open(encoding='utf-8') as trace:
        return compare_trace(trace)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', required=True, help='CoreDevice UUID of the reserved test iPhone')
    parser.add_argument('--envelope-sizes', type=int, nargs=2, metavar=('A', 'B'),
                        help='Predeclared sizes for this device. Requires verification of all 14 request logs.')
    parser.add_argument('output', type=Path, help='New private batch TSV')
    args = parser.parse_args()
    try:
        phone = Device(args.device)
        sizes = dict(zip('AB', args.envelope_sizes)) if args.envelope_sizes else None
        report = run(phone, args.output, secrets.randbelow(999999999) + 1, envelope_sizes=sizes)
        if sizes is not None:
            from startup_receipts import collect
            receipts = collect(phone, args.output)
            with args.output.with_suffix('.receipts.json').open('x', encoding='utf-8') as f:
                json.dump(receipts, f, indent=2)
            with args.output.open(encoding='utf-8') as f:
                report = compare_trace(f, receipts=receipts)
        print(json.dumps(report, indent=2))
    except (ValueError, RuntimeError, OSError, KeyError, subprocess.TimeoutExpired) as exc:
        reason = str(exc) if type(exc) in (ValueError, RuntimeError) else type(exc).__name__
        parser.exit(2, f'No comparison: {reason}\n')
