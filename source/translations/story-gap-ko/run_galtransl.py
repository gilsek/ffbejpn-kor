import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARED = Path.home() / '.claude' / 'skills' / 'galtransl' / 'scripts' / 'run_galtransl.py'

if __name__ == '__main__':
    args = sys.argv[1:]
    if '--project' not in args:
        args = ['--project', str(ROOT / 'build/out/story_gap_gt')] + args
    if not SHARED.exists():
        sys.exit('shared runner not found: ' + str(SHARED))
    sys.exit(subprocess.call([sys.executable, '-I', str(SHARED)] + args))
