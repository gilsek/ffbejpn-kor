"""Build the disposable 270 Wave 7 .app on macOS. No signing or device access."""
import argparse
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from build_probe import build as probe_build


def build(root, out, ipa=None):
    return probe_build(Path(root).resolve(), Path(out).resolve(), wave6=True, wave7=True, ipa=ipa)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='Mac build root with stage and py_ios (or EXVKR_PY_IOS)')
    parser.add_argument('out', type=Path, help='Existing scratch directory')
    parser.add_argument('--ipa', type=Path, default=os.environ.get('EXVKR_BASE_IPA') or None,
                        help='Original 270 IPA (default: EXVKR_BASE_IPA or root/dist/ExviusKR-v0.3.0.ipa)')
    args = parser.parse_args(argv)
    print(build(args.root, args.out, ipa=args.ipa))


if __name__ == '__main__':
    main()
