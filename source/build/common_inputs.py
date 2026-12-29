"""Resolve local build inputs shared by Git worktrees."""
from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=None)
def _repo_roots(current: Path) -> tuple[Path, ...]:
    try:
        common = subprocess.run(
            ['git', '-C', str(current), 'rev-parse', '--git-common-dir'],
            capture_output=True, text=True, encoding='utf-8', errors='replace',
            check=True, timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return (current,)
    if not common:
        return (current,)
    main = (current / common).resolve().parent
    return (current,) if main == current else (current, main)


def repo_roots(root: Path | str | None = None) -> tuple[Path, ...]:
    current = (Path(root) if root is not None else ROOT).resolve()
    return _repo_roots(current)


def _clean_subpath(subpath: str | Path) -> str:
    return str(subpath).lstrip('/\\')


def resolve_input(rel: str | Path = '', env_var: str | None = None, *, root: Path | str | None = None) -> Path:
    if env_var:
        override = (os.environ.get(env_var) or '').strip()
        if override:
            return Path(override)
    clean = _clean_subpath(rel)
    roots = repo_roots(root)
    for base in roots:
        candidate = base / 'inputs' / clean
        if candidate.exists():
            return candidate
    return roots[0] / 'inputs' / clean


def upstream_source(subpath: str | Path = '', env_var: str | None = None, *, root: Path | str | None = None) -> Path:
    return resolve_input(Path('upstream/source') / _clean_subpath(subpath), env_var, root=root)


def upstream_server(env_var: str | None = 'EXVIUS_ENGINE_SERVER', *, root: Path | str | None = None) -> Path:
    """The override points directly to the server directory."""
    return upstream_source('server', env_var, root=root)


def modfix_imported(subpath: str | Path = '', env_var: str | None = None, *, root: Path | str | None = None) -> Path:
    return resolve_input(Path('modfix_imported') / _clean_subpath(subpath), env_var, root=root)


def archive_root(subpath: str | Path = '', env_var: str = 'EXVIUS_MODFIX_ARCHIVE') -> Path:
    override = (os.environ.get(env_var) or '').strip()
    return Path(override or r'D:\Archive\ffbe_offline_modfix') / _clean_subpath(subpath)
