#!/usr/bin/env python3
"""공유 버전 허브: 최신 라이브·공식 개발 기준 소스(SSOT)·활성 워크트리 현황."""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
DEFAULT_RELEASE_REPO = r"D:\Release\ffbejpn-kor"


def _run(cmd, cwd=None):
    try:
        r = subprocess.run(
            cmd, cwd=cwd, capture_output=True, encoding="utf-8",
            errors="replace", timeout=10,
        )
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def common_git_dir():
    out = _run(["git", "rev-parse", "--git-common-dir"])
    if out:
        p = Path(out)
        if not p.is_absolute():
            p = Path.cwd() / p
        return p.resolve()
    return (Path(__file__).resolve().parents[1] / ".git").resolve()


def hub_path():
    return common_git_dir() / "VERSION_HUB.json"


def load_hub():
    p = hub_path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_hub(data):
    p = hub_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".VERSION_HUB.", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def kst_now():
    return dt.datetime.now(KST).isoformat(timespec="seconds")


def parse_version_file(source_root):
    f = Path(source_root) / "build" / "jp_offline_build.py"
    if not f.is_file():
        return None
    try:
        text = f.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    name = code = None
    nums = r"(\d+)"
    strs = r"['\"]([^'\"]+)['\"]"
    for m in re.finditer(
        r"RELEASE_VERSION_CODE\s*,\s*RELEASE_VERSION_NAME\s*=\s*" + nums + r"\s*,\s*" + strs, text
    ):
        code, name = int(m.group(1)), m.group(2)
    for m in re.finditer(
        r"RELEASE_VERSION_NAME\s*,\s*RELEASE_VERSION_CODE\s*=\s*" + strs + r"\s*,\s*" + nums, text
    ):
        name, code = m.group(1), int(m.group(2))
    m = re.search(r"RELEASE_VERSION_CODE\s*=\s*(\d+)", text)
    if m:
        code = int(m.group(1))
    m = re.search(r"RELEASE_VERSION_NAME\s*=\s*['\"]([^'\"]+)['\"]", text)
    if m:
        name = m.group(1)
    if name is None and code is None:
        return None
    return {"version": name, "code": code}


def _json_file(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def collect_release(repo):
    repo = Path(repo)
    info = {"path": str(repo), "exists": repo.is_dir()}
    if not info["exists"]:
        return info
    info["commit"] = _run(["git", "-C", str(repo), "log", "-1", "--format=%h|%cs|%s"])
    latest = _json_file(repo / "data" / "latest.json") or {}
    info["latest"] = {k: latest.get(k) for k in ("version", "revision", "minAppVersionCode")}
    alt = _json_file(repo / "data" / "altstore-source.json")
    if not alt:
        alt = _json_file(repo / "altstore-source.json")
    if isinstance(alt, dict):
        try:
            info["altstore_version"] = alt["apps"][0]["versions"][0]["version"]
        except Exception:
            pass
    info["source_version"] = parse_version_file(repo / "source")
    return info


def collect_canonical(cfg):
    src = cfg.get("source_root")
    if not src:
        return None
    root = Path(src)
    res = {"path": str(root), "branch": cfg.get("dev_branch"), "note": cfg.get("note")}
    if not root.is_dir():
        res["exists"] = False
        return res
    res["exists"] = True
    res["version"] = parse_version_file(root)
    f = root / "build" / "jp_offline_build.py"
    try:
        res["mtime_kst"] = dt.datetime.fromtimestamp(f.stat().st_mtime, KST).isoformat(timespec="seconds")
    except OSError:
        pass
    return res


def collect_worktrees():
    out = _run(["git", "worktree", "list", "--porcelain"])
    if not out:
        return []
    items, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur:
                items.append(cur)
                cur = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur["path"] = val
        elif key == "HEAD":
            cur["head"] = val[:8]
        elif key == "branch":
            cur["branch"] = val.replace("refs/heads/", "")
        elif key == "detached":
            cur["branch"] = "(detached)"
    for it in items:
        p = Path(it["path"])
        it.setdefault("branch", "(detached)")
        it["commit"] = _run(["git", "-C", str(p), "log", "-1", "--format=%h %cs %s"])
        st = _run(["git", "-C", str(p), "status", "--porcelain"])
        ch = [x for x in (st or "").splitlines() if x.strip()]
        it["dirty_count"] = len(ch)
        it["version"] = parse_version_file(p)
    return items


def current_checkout():
    top = _run(["git", "rev-parse", "--show-toplevel"])
    if not top:
        return None
    branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"]) or "(unknown)"
    ver = parse_version_file(top)
    return {"path": top, "branch": branch, "version": ver}


def collect(cfg):
    data = {
        "hub_path": str(hub_path()),
        "updated_at": cfg.get("updated_at"),
        "canonical_dev_source": collect_canonical(cfg),
        "release": collect_release(cfg.get("release_repo") or DEFAULT_RELEASE_REPO),
        "worktrees": collect_worktrees(),
        "current": current_checkout(),
    }
    warn = None
    cur_code = ((data["current"] or {}).get("version") or {}).get("code")
    ready = {}
    rel_code = ((data["release"].get("source_version") or {}).get("code"))
    if isinstance(data["release"].get("latest"), dict) and data["release"]["latest"].get("version"):
        ready["라이브 release source"] = rel_code
    can = data["canonical_dev_source"]
    if can and can.get("exists"):
        ready["공식 개발 기준(SSOT)"] = (can.get("version") or {}).get("code")
    if cur_code is not None and data["current"]:
        for label, ref_code in ready.items():
            if ref_code is not None and cur_code < ref_code:
                warn = (
                    f"[경고] 현재 체크아웃({data['current']['path']}, {data['current']['branch']}, "
                    f"code {cur_code})은 최신 기준({label}, code {ref_code})보다 낮습니다. "
                    "공식 개발 기준 소스를 확인하세요."
                )
                break
    data["warning"] = warn
    return data


def _fmt_ver(v):
    if not v:
        return "없음"
    return f"{v.get('version')} ({v.get('code')})"


def render(data, cfg):
    L = []
    L.append(f"=== VERSION HUB (허브: {data['hub_path']}) ===")
    L.append(f"갱신시각: {data['updated_at'] or '(미등록)'}")
    if cfg.get("control_thread"):
        L.append(f"총괄 스레드: {cfg['control_thread']}")
    cur = data["current"]
    L.append("")
    L.append("[현재 체크아웃]")
    if cur:
        L.append(f"- {cur['path']} [{cur['branch']}] 버전: {_fmt_ver(cur['version'])}")
    else:
        L.append("- (git 체크아웃 아님)")
    L.append("")
    L.append("[라이브 배포]")
    rel = data["release"]
    if rel.get("exists"):
        L.append(f"- 경로: {rel['path']}")
        L.append(f"- 커밋: {rel.get('commit') or 'N/A'}")
        lat = rel.get("latest") or {}
        L.append(f"- latest.json: version={lat.get('version')} revision={lat.get('revision')} minAppVersionCode={lat.get('minAppVersionCode')}")
        if rel.get("altstore_version"):
            L.append(f"- altstore: {rel['altstore_version']}")
        L.append(f"- release source 빌드버전: {_fmt_ver(rel.get('source_version'))}")
    else:
        L.append(f"- 경로 없음: {rel['path']}")
    L.append("")
    L.append("[공식 개발 기준 소스 (SSOT)]")
    can = data["canonical_dev_source"]
    if not can:
        L.append("- 미지정 (version_hub.py pin --dev-source <경로> 로 등록)")
    else:
        L.append(f"- 경로: {can['path']}")
        if can.get("branch"):
            L.append(f"- 브랜치: {can['branch']}")
        if can.get("note"):
            L.append(f"- 메모: {can['note']}")
        if can.get("exists"):
            L.append(f"- 빌드버전: {_fmt_ver(can.get('version'))} / 수정: {can.get('mtime_kst', 'N/A')}")
        else:
            L.append("- [경고] 지정된 공식 개발 기준 소스 경로가 존재하지 않습니다!")
    L.append("")
    L.append("[활성 Git 워크트리]")
    for w in data["worktrees"]:
        state = "clean" if w["dirty_count"] == 0 else f"dirty({w['dirty_count']})"
        L.append(f"- {w['path']} [{w['branch']}] {state} 버전: {_fmt_ver(w.get('version'))}")
        if w.get("commit"):
            L.append(f"    {w['commit']}")
    if data.get("warning"):
        L.append("")
        L.append(data["warning"])
    return "\n".join(L)


def cmd_pin(args):
    cfg = load_hub()
    if args.release_repo:
        cfg["release_repo"] = args.release_repo
    elif "release_repo" not in cfg:
        cfg["release_repo"] = DEFAULT_RELEASE_REPO
    if args.dev_source is not None:
        cfg["source_root"] = args.dev_source
    if args.dev_branch is not None:
        cfg["dev_branch"] = args.dev_branch
    if args.note is not None:
        cfg["note"] = args.note
    if args.control_thread is not None:
        cfg["control_thread"] = args.control_thread
    cfg["updated_at"] = kst_now()
    save_hub(cfg)
    print(f"핀 등록 완료: {hub_path()}")


def cmd_self_check():
    # 1) 파싱 테스트
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "build").mkdir()
        (root / "build" / "jp_offline_build.py").write_text(
            "RELEASE_VERSION_CODE, RELEASE_VERSION_NAME = 268, '0.2.9.1-rc4'\n", encoding="utf-8")
        v = parse_version_file(root)
        assert v == {"version": "0.2.9.1-rc4", "code": 268}, v
        (root / "build" / "jp_offline_build.py").write_text(
            "RELEASE_VERSION_NAME = '0.3.0'\nRELEASE_VERSION_CODE = 300\n", encoding="utf-8")
        v = parse_version_file(root)
        assert v == {"version": "0.3.0", "code": 300}, v
        assert parse_version_file(root / "nope") is None

        # 2) pin -> load 원자적 라운드트립 (임시 git common dir 사용)
        import importlib
        global hub_path
        orig_hub_path = hub_path
        hub_path = lambda: root / ".git" / "VERSION_HUB.json"
        try:
            class A:
                release_repo = "X"
                dev_source = str(root)
                dev_branch = "feat/test"
                note = "메모"
                control_thread = "t3://abc"
            cmd_pin(A())
            d = load_hub()
            assert d["source_root"] == str(root) and d["dev_branch"] == "feat/test", d
            assert d["updated_at"].endswith("+09:00"), d["updated_at"]
            A.dev_branch = "feat/next"
            cmd_pin(A())
            d2 = load_hub()
            assert d2["source_root"] == str(root) and d2["dev_branch"] == "feat/next", d2
            assert not list((root / ".git").glob(".VERSION_HUB.*")), "임시 파일 잔존"
        finally:
            hub_path = orig_hub_path

    # 3) 실환경 수집 무오류
    cfg = load_hub()
    data = collect(cfg)
    assert data["hub_path"] and isinstance(data["worktrees"], list)
    print(f"SELF-CHECK OK (워크트리 {len(data['worktrees'])}개, 허브 {data['hub_path']})")


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="공유 버전 허브")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("pin", help="허브 기준 등록/갱신")
    p.add_argument("--release-repo")
    p.add_argument("--dev-source")
    p.add_argument("--dev-branch")
    p.add_argument("--note")
    p.add_argument("--control-thread")
    st = sub.add_parser("status", help="현황 출력")
    st.add_argument("--json", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--self-check", action="store_true")
    args = ap.parse_args(argv)

    if args.self_check:
        cmd_self_check()
        return 0
    if args.cmd == "pin":
        cmd_pin(args)
        return 0
    cfg = load_hub()
    data = collect(cfg)
    if getattr(args, "json", False):
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(render(data, cfg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
