import argparse
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DST = Path(r'D:\Release\ffbejpn-kor\source')

EXCLUDE_DIRS = {
    '.git', '__pycache__', 'out', 'ios_probe', 'upstream_ref',
    'inputs', 'legacy', 'node_modules', '.venv', 'venv',
}

EXCLUDE_EXTS = {
    '.pyc', '.pyo', '.apk', '.ipa', '.so', '.dylib', '.a', '.o', '.dll',
    '.exe', '.jar', '.jks', '.keystore', '.p12', '.mobileprovision',
    '.cpk', '.dat', '.zip', '.tar', '.gz', '.7z', '.png', '.jpg', '.jpeg',
    '.webp', '.acb', '.awb', '.ttf', '.otf', '.db', '.sqlite', '.env',
}

MAX_FILE_BYTES = 25 * 1024 * 1024

PRESERVE_REL = {'LICENSE', 'README.md'}
EXCLUDE_REL = {
    'translations/chapter1-ko/test_deepseek.py',
    'tools/sync_worker/.env',
}

SECRET_PATTERNS = (
    ('Google API key', re.compile(r'AIza[0-9A-Za-z_-]{35}')),
    ('GitHub classic token', re.compile(r'ghp_[A-Za-z0-9]{20,}')),
    ('GitHub fine-grained token', re.compile(r'github_pat_[A-Za-z0-9_]{20,}')),
    ('OpenAI/DeepSeek key', re.compile(r'sk-[A-Za-z0-9]{20,}')),
    ('Cloudflare API token', re.compile(r'cfut_[A-Za-z0-9_-]{20,}')),
    ('Private key block', re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----')),
    ('Keystore password', re.compile(r'(?:storepass|keypass)\s*[=:]\s*["\']?(?!\$\{|<|os\.environ)[A-Za-z0-9!@#$%^&*_-]{6,}', re.I)),
)

LAN_IP_RE = re.compile(r'\b192\.168\.\d{1,3}\.\d{1,3}\b')

SANITIZE_RULES = (
    # Windows user paths (JSON-escaped backslashes, raw backslashes and slashes)
    (re.compile(r'(?i)([A-Z]:\\\\Users\\\\)(?!USER(?:\\\\|$))[A-Za-z0-9._-]+(?=\\\\)'), r'\1USER'),
    (re.compile(r'(?i)([A-Z]:\\Users\\)(?!USER(?:\\|$))[A-Za-z0-9._-]+(?=\\)'), r'\1USER'),
    (re.compile(r'(?i)([A-Z]:/Users/)(?!USER(?:/|$))[A-Za-z0-9._-]+(?=/)'), r'\1USER'),
    # macOS user paths
    (re.compile(r'(/Users/)(?!USER(?:/|$))[A-Za-z0-9._-]+(?=/)'), r'\1USER'),
    # Apple provisioning profile UUID filename
    (re.compile(r'(Provisioning Profiles/)[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}(\.mobileprovision)'), r'\1<YOUR_PROFILE>\2'),
    # iOS build script signing/device constants
    (re.compile(r'(?m)^(\s*CERT_HASH\s*=\s*[\'"])[0-9A-Fa-f]{40}([\'"])'), r'\1<YOUR_CERT_SHA1>\2'),
    (re.compile(r'(?m)^(\s*TEAM_ID\s*=\s*[\'"])[A-Z0-9]{10}([\'"])'), r'\1<YOUR_TEAM_ID>\2'),
    (re.compile(r'(?m)^(\s*DEFAULT_UDID\s*=\s*[\'"])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{16}([\'"])'), r'\1<YOUR_DEVICE_UDID>\2'),
)


TEMP_DIR_PREFIXES = ('probe-', 'stage-', 'adhoc-')


def _is_excluded_path(rel_parts: tuple[str, ...]) -> bool:
    # Only directory segments are checked; a regular file name must never be
    # excluded just because it happens to look like a temp directory or dir.
    return any(p in EXCLUDE_DIRS or p.startswith(TEMP_DIR_PREFIXES) for p in rel_parts[:-1])


def _collect_sources() -> list[Path]:
    files: list[Path] = []

    def add_tree(sub: str, exts: set[str], recursive: bool = True):
        base = ROOT / sub
        if not base.exists():
            return
        it = base.rglob('*') if recursive else base.glob('*')
        for p in it:
            if not p.is_file():
                continue
            rel = p.relative_to(ROOT)
            if rel.as_posix() in EXCLUDE_REL:
                continue
            if _is_excluded_path(rel.parts):
                continue
            if p.suffix.lower() in EXCLUDE_EXTS:
                continue
            if p.suffix.lower() in exts:
                files.append(p)

    add_tree('build', {'.py', '.json', '.ps1'}, recursive=False)
    add_tree('build/engine_overlay', {'.py', '.json', '.yaml', '.txt', '.md'})
    add_tree('build/static_patch', {'.py', '.c', '.h', '.S', '.json', '.txt', '.md'})
    add_tree('build/ios', {'.py', '.m', '.mm', '.h', '.c', '.cpp', '.hpp', '.inc', '.S', '.json', '.txt', '.md'})
    add_tree('build/android_runtime', {'.java', '.kt', '.md', '.txt'})
    add_tree('build/java', {'.java', '.kt', '.md'})
    add_tree('build/frida', {'.js', '.md', '.txt'})
    add_tree('tools', {'.py', '.ps1', '.md', '.txt'})
    add_tree('scripts', {'.py', '.ps1', '.sh', '.md'})
    add_tree('server', {'.py', '.md'})
    add_tree('translations', {'.py', '.ps1'})
    for g in ('translations/chapter1-ko/Dict/gpt_dict.txt', 'translations/monster-skills-ko/canonical_terms.json'):
        gp = ROOT / g
        if gp.is_file():
            files.append(gp)

    return sorted(set(files), key=lambda p: str(p.relative_to(ROOT)))


def _sanitize_text(raw: bytes, rel_str: str) -> bytes:
    try:
        txt = raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw

    for label, pat in SECRET_PATTERNS:
        m = pat.search(txt)
        if m:
            raise RuntimeError(f'Secret detected ({label}) in {rel_str}: {m.group(0)[:12]}...')

    for pat, repl in SANITIZE_RULES:
        txt = pat.sub(repl, txt)
    txt = LAN_IP_RE.sub('<device-ip>', txt)
    return txt.encode('utf-8')


def sync(dst: Path, dry_run: bool = False) -> tuple[int, int, int]:
    if not dst.exists():
        raise FileNotFoundError(f'Destination does not exist: {dst}')

    sources = _collect_sources()
    wanted_rels: set[str] = set()
    staged: list[tuple[str, Path, bytes]] = []

    for src in sources:
        rel_str = src.relative_to(ROOT).as_posix()
        sz = src.stat().st_size
        if sz > MAX_FILE_BYTES:
            raise RuntimeError(f'File exceeds {MAX_FILE_BYTES // (1024*1024)} MB limit: {rel_str} ({sz} bytes)')
        raw = src.read_bytes()
        clean = _sanitize_text(raw, rel_str)
        wanted_rels.add(rel_str)
        staged.append((rel_str, dst / rel_str, clean))

    existing_rels: set[str] = set()
    for p in dst.rglob('*'):
        if p.is_file():
            r = p.relative_to(dst).as_posix()
            if r not in PRESERVE_REL:
                existing_rels.add(r)

    to_delete = sorted(existing_rels - wanted_rels)
    added = 0
    updated = 0

    for rel_str, out_path, data in staged:
        if not out_path.exists():
            added += 1
            if not dry_run:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(data)
        elif out_path.read_bytes() != data:
            updated += 1
            if not dry_run:
                out_path.write_bytes(data)

    for rel_str in to_delete:
        if not dry_run:
            target = dst / rel_str
            target.unlink(missing_ok=True)
            cur = target.parent
            while cur != dst and cur.exists():
                try:
                    cur.rmdir()
                except OSError:
                    break
                cur = cur.parent

    return added, updated, len(to_delete)


def main():
    ap = argparse.ArgumentParser(description='Sync public source files to release repo source/')
    ap.add_argument('--dry-run', action='store_true', help='Scan and report changes without writing')
    ap.add_argument('--dst', type=Path, default=DEFAULT_DST, help='Destination source/ directory')
    args = ap.parse_args()

    added, updated, deleted = sync(args.dst, dry_run=args.dry_run)
    mode = 'DRY-RUN' if args.dry_run else 'SYNCED'
    print(f'[{mode}] dst={args.dst} added={added} updated={updated} deleted={deleted}')


if __name__ == '__main__':
    main()
