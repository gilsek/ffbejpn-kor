"""Run GalTransl on translations/gl-units-ko with the shared galtransl skill runner.

usage:
  python -I translations/gl-units-ko/run_galtransl.py [--translator ForGal-markdown]
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = Path.home() / ".claude" / "skills" / "galtransl" / "scripts" / "run_galtransl.py"

if __name__ == "__main__":
    args = sys.argv[1:]
    if "--project" not in args:
        args = ["--project", str(HERE)] + args
    if not SHARED.exists():
        sys.exit("shared runner not found: " + str(SHARED))
    sys.exit(subprocess.call([sys.executable, "-I", str(SHARED)] + args))
