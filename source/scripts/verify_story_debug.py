"""무토큰(story debug 플래그) 기반 스토리 실기 자동 검증 러너.

LLM/비전 모델을 쓰지 않고, 앱이 logcat 에 찍는 STORY_DEBUG_* 마커만으로
미션별 PASS/FAIL/TIMEOUT/CRASH 를 판정하고 스크린샷/리포트를 남긴다.

Usage:
    python -I -X utf8 scripts/verify_story_debug.py \
        --serial emulator-5556 \
        --missions 7700701,8010501,7650101,7650808 \
        --timeout 90 \
        --out build/out/storylab_verify/run1

안전 규칙:
    - 모든 adb 호출에 ``-s <serial>`` 을 명시한다.
    - 외부 Wi-Fi IP(``192.168.x.x:5555`` 등) 및 mDNS 시리얼은 거부하고 ``emulator-<숫자>`` 및 로컬 루프백 ``127.0.0.1:<1024-65535>`` 만 허용한다.
    - LDPlayer/dnplayer/ldconsole/VBoxManage 는 호출하지 않는다.
"""
from __future__ import annotations

import argparse
import html
import json
import queue
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

PACKAGE = "com.exvius.offline.jpkr"
ACTIVITY = f"{PACKAGE}/com.exvius.local.DataDownloadActivity"
REMOTE_DIR = f"/data/data/{PACKAGE}/files/exvius"
SAVE_PATH = f"{REMOTE_DIR}/state/campaign.json"
TMP_DIR = "/data/local/tmp/exvius_story_verify"
QUEUE_NAME = "debug_story_queue.txt"
MODE_NAME = "debug_story_mode.json"

DEFAULT_SERIAL = "emulator-5556"
DEFAULT_TIMEOUT = 90.0
EMPTY_RES_GRACE_SEC = 20.0
DEFAULT_TAP_X = 360
DEFAULT_TAP_Y = 800
TITLE_TAP_DELAY = 2.5
TITLE_TAP_RETRY_INTERVAL = 5.0
TITLE_TAP_MAX_ATTEMPTS = 3
LAUNCH_CAPTURE_DELAY = 3.5
CPK_CAPTURE_DELAY = 2.0
MAX_CPK_CAPTURES = 6
FATAL_LOG_EXCERPT = 160

FATAL_PATTERNS: tuple[str | re.Pattern[str], ...] = (
    "FATAL EXCEPTION:",
    "Traceback (most recent call last):",
    re.compile(r"\bFatal signal \d+ \((SIGSEGV|SIGABRT|SIGBUS|SIGILL|SIGFPE)\)"),
    re.compile(r"\bF/DEBUG\b.*\bsignal \d+ \((SIGSEGV|SIGABRT|SIGBUS|SIGILL|SIGFPE)\)"),
    "E2010021201",
    "File not found in CPK",
    "CRC Error in",
    "LOCAL BATTLE UNAVAILABLE",
    "통신 오류",
    "通信エラー",
)

_RE_TITLE_READY = re.compile(r"STORY_DEBUG_TITLE_READY\b")
_RE_LAUNCH = re.compile(r"STORY_DEBUG_LAUNCH\s+mid=(\d+)")
_RE_CPK = re.compile(r"STORY_DEBUG_CPK\s+mid=(\d+)\s+file=(\S+)")
_RE_BUNDLE = re.compile(r"STORY_DEBUG_BUNDLE\s+mid=(\d+)\s+phases=(\d+)\s+res=(\d+)")
_RE_END = re.compile(r"STORY_DEBUG_END\s+mid=(\d+)")
_RE_BAD_MID = re.compile(r"STORY_DEBUG_BAD_MID\s+mid=(\d+)")
_RE_QUEUE_DONE = re.compile(r"STORY_DEBUG_QUEUE_DONE\b")
_RE_LOGIN_START = re.compile(r"GetUserInfoRequest|MST_ASYNC_START")

STATUS_PASS = "PASS"
STATUS_FAIL = "FAIL"
STATUS_TIMEOUT = "TIMEOUT"
STATUS_CRASH = "CRASH"
STATUS_RUNNING = "RUNNING"


# --------------------------------------------------------------------------
# 순수 함수: 파싱 / 큐 / 검증 (테스트 대상)
# --------------------------------------------------------------------------
def parse_log_line(line: str) -> dict[str, Any] | None:
    """logcat 한 줄을 STORY_DEBUG 이벤트 dict 로 변환한다. 해당 없으면 None.

    치명 오류 패턴이 먼저 검사된다. 반환 dict 의 ``type`` 값:
    title_ready | login_start | launch | cpk | bundle | end | bad_mid | queue_done | fatal
    """
    text = line.rstrip("\r\n")
    if not text:
        return None

    for pattern in FATAL_PATTERNS:
        if isinstance(pattern, re.Pattern):
            m = pattern.search(text)
            if m:
                label = m.group(1) if m.lastindex else m.group(0)
                return {"type": "fatal", "pattern": label, "line": text}
        elif pattern in text:
            return {"type": "fatal", "pattern": pattern, "line": text}

    if _RE_QUEUE_DONE.search(text):
        return {"type": "queue_done"}
    if _RE_TITLE_READY.search(text):
        return {"type": "title_ready"}
    m = _RE_BAD_MID.search(text)
    if m:
        return {"type": "bad_mid", "mid": m.group(1)}
    m = _RE_END.search(text)
    if m:
        return {"type": "end", "mid": m.group(1)}
    m = _RE_BUNDLE.search(text)
    if m:
        return {
            "type": "bundle",
            "mid": m.group(1),
            "phases": int(m.group(2)),
            "res": int(m.group(3)),
        }
    m = _RE_CPK.search(text)
    if m:
        return {"type": "cpk", "mid": m.group(1), "file": m.group(2)}
    m = _RE_LAUNCH.search(text)
    if m:
        return {"type": "launch", "mid": m.group(1)}
    if _RE_LOGIN_START.search(text):
        return {"type": "login_start"}
    return None


def validate_serial(serial: str) -> str:
    """시리얼을 검증해 반환한다.

    허용 목록은 ``emulator-<숫자>`` 및 로컬 루프백 ``127.0.0.1:<1024-65535>`` 뿐이다.
    외부 IP:port(Wi-Fi 실기기)와 mDNS 무선 디버깅 시리얼(``adb-XXXX._adb-tls-connect._tcp``)은 원천 차단한다.
    """
    value = (serial or "").strip()
    if not value:
        raise ValueError("serial 이 비어 있습니다.")
    if any(ch.isspace() for ch in value):
        raise ValueError(f"serial 에 공백이 있습니다: {value!r}")
    if value.startswith("-"):
        raise ValueError(f"serial 이 옵션처럼 보입니다: {value!r}")
    if not value.isascii():
        raise ValueError(f"serial 은 ASCII 문자만 허용합니다: {value!r}")
    if re.fullmatch(r"emulator-[1-9][0-9]*", value, re.ASCII):
        return value
    m = re.fullmatch(r"127\.0\.0\.1:([1-9][0-9]{3,4})", value, re.ASCII)
    if m:
        port = int(m.group(1))
        if 1024 <= port <= 65535:
            return value
        raise ValueError(
            f"로컬 루프백 포트가 허용 범위(1024-65535)를 벗어났습니다: {value!r}"
        )
    if ":" in value:
        raise ValueError(
            f"Wi-Fi 실기기 시리얼은 허용하지 않습니다: {value!r} "
            "(emulator-<숫자> 또는 127.0.0.1:<1024-65535>만 허용)"
        )
    raise ValueError(
        f"허용된 시리얼 형식(emulator-<숫자> 또는 127.0.0.1:<1024-65535>)이 아닙니다: {value!r}"
    )


def parse_missions(text: str) -> list[str]:
    """쉼표/줄바꿈 혼용 텍스트에서 mission id 목록을 뽑는다."""
    out: list[str] = []
    for token in re.split(r"[,\r\n]+", text or ""):
        token = token.strip()
        if not token or token.startswith("#"):
            continue
        if not token.isdigit():
            raise ValueError(f"mission id 는 숫자여야 합니다: {token!r}")
        if token not in out:
            out.append(token)
    return out


def read_missions_file(path: Path) -> list[str]:
    return parse_missions(path.read_text(encoding="utf-8"))


def read_failed_missions_from_report(path: Path) -> list[str]:
    """이전 report.json 의 results 배열에서 status != PASS 인 mid 만 순서대로 중복 제거해 로드."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("report.json 에 results 배열이 없습니다.")
    out: list[str] = []
    for row in data["results"]:
        if not isinstance(row, dict):
            raise ValueError("results 항목은 JSON 객체여야 합니다.")
        if row.get("status") == STATUS_PASS:
            continue
        mid = str(row.get("mid") or "").strip()
        if not mid:
            continue
        if not mid.isdigit():
            raise ValueError(f"mission id 는 숫자여야 합니다: {mid!r}")
        if mid not in out:
            out.append(mid)
    return out


def build_queue_text(missions: Sequence[str], fast_forward: bool = False) -> str:
    """debug_story_queue.txt 본문. fast_forward 면 첫 줄에 ``fast=1``."""
    lines: list[str] = []
    if fast_forward:
        lines.append("fast=1")
    for mid in missions:
        mid = str(mid).strip()
        if not mid:
            continue
        if not mid.isdigit():
            raise ValueError(f"mission id 는 숫자여야 합니다: {mid!r}")
        lines.append(mid)
    return "\n".join(lines) + ("\n" if lines else "")


def build_mode_json(
    missions: Sequence[str] | None = None,
    strip_combat: bool = True,
    dry_run: bool = True,
) -> str:
    """debug_story_mode.json 본문.

    ``build/storylab/jp_story_debug.py`` 의 ``load_config`` 는 ``enabled`` 가
    ``True`` 일 때만 플래그를 인정하므로 ``enabled`` 를 항상 포함한다.
    ``missions`` 가 주어지면 해당 목록으로 대상 미션을 제한한다(빈 목록 = 전체).
    """
    payload: dict[str, Any] = {
        "enabled": True,
        "strip_combat": bool(strip_combat),
        "dry_run": bool(dry_run),
    }
    if missions is not None:
        payload["missions"] = [str(m) for m in missions]
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def sanitize_component(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_") or "x"


def result_counts(results: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = {STATUS_PASS: 0, STATUS_FAIL: 0, STATUS_TIMEOUT: 0, STATUS_CRASH: 0}
    for row in results:
        status = row.get("status")
        if status in counts:
            counts[status] += 1
    return counts


def build_report_json(
    results: Sequence[dict[str, Any]],
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    meta = dict(meta or {})
    report: dict[str, Any] = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "serial": meta.get("serial", ""),
        "package": PACKAGE,
        "missions": [row.get("mid") for row in results],
        "total": len(results),
        "counts": result_counts(results),
        "results": list(results),
    }
    for key in (
        "started_at",
        "finished_at",
        "dry_run",
        "strip_combat",
        "fast_forward",
        "allow_zero_phases",
        "cleanup_failed",
        "save_sha256_before",
        "save_sha256_after",
        "save_unchanged",
    ):
        if key in meta:
            report[key] = meta[key]
    if (
        "save_unchanged" not in report
        and ("save_sha256_before" in report or "save_sha256_after" in report)
    ):
        before = report.get("save_sha256_before")
        after = report.get("save_sha256_after")
        report["save_unchanged"] = None if (before is None or after is None) else (before == after)
    return report


def _report_html(report: dict[str, Any]) -> str:
    esc = html.escape
    counts = report["counts"]
    rows: list[str] = []
    thumbs: list[str] = []
    for row in report["results"]:
        mid = esc(str(row.get("mid", "")))
        status = esc(str(row.get("status", "")))
        reason = esc(str(row.get("reason", "") or ""))
        bundle = row.get("bundle") or {}
        bundle_text = ""
        if bundle:
            bundle_text = esc(f"p={bundle.get('phases')} r={bundle.get('res')}")
        shots = row.get("screenshots") or []
        shot_links = "<br>".join(
            f'<a href="{esc(name)}">{esc(name)}</a>' for name in shots
        )
        rows.append(
            "<tr>"
            f'<td class="mid">{mid}</td>'
            f'<td class="status {status.lower()}">{status}</td>'
            f"<td>{reason}</td>"
            f"<td>{bundle_text}</td>"
            f"<td>{shot_links}</td>"
            "</tr>"
        )
        for name in shots:
            thumbs.append(
                '<figure class="thumb">'
                f'<a href="{esc(name)}"><img src="{esc(name)}" alt="{mid} {esc(name)}"></a>'
                f"<figcaption>{mid} · {esc(name)}</figcaption>"
                "</figure>"
            )
    if not rows:
        rows.append('<tr><td colspan="5">결과 없음</td></tr>')

    save_unchanged = report.get("save_unchanged")
    save_before = report.get("save_sha256_before")
    save_after = report.get("save_sha256_after")
    if save_unchanged is True:
        save_cls = "unchanged"
        save_text = f"campaign.json 세이브 불변: UNCHANGED ({str(save_before)[:12]})"
    elif save_unchanged is False:
        save_cls = "changed"
        save_text = (
            f"campaign.json 세이브 변경됨: CHANGED "
            f"({str(save_before)[:12]} -> {str(save_after)[:12]})"
        )
    else:
        save_cls = "unknown"
        save_text = "campaign.json 세이브 불변 여부: N/A (해시 미지원)"

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Story Debug Verify Report</title>
<style>
:root {{ color-scheme: light; }}
body {{ font-family: -apple-system, "Segoe UI", "Malgun Gothic", sans-serif; margin: 24px; color: #1b1f24; background: #f6f7f9; }}
h1 {{ font-size: 22px; margin: 0 0 4px; }}
.meta {{ color: #57606a; font-size: 13px; margin-bottom: 12px; }}
.save-banner {{ border-radius: 8px; padding: 8px 14px; font-size: 13px; font-weight: 600; margin-bottom: 14px; border: 1px solid #d8dee4; background: #fff; }}
.save-banner.unchanged {{ border-color: #1a7f37; background: #dafbe1; color: #116329; }}
.save-banner.changed {{ border-color: #cf222e; background: #ffebe9; color: #82071e; }}
.save-banner.unknown {{ border-color: #d0d7de; background: #f0f3f6; color: #57606a; }}
.summary {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 18px; }}
.card {{ background: #fff; border: 1px solid #d8dee4; border-radius: 8px; padding: 10px 16px; min-width: 92px; }}
.card b {{ display: block; font-size: 22px; }}
.card span {{ font-size: 12px; color: #57606a; }}
table {{ border-collapse: collapse; width: 100%; background: #fff; border: 1px solid #d8dee4; }}
th, td {{ border-bottom: 1px solid #eaeef2; padding: 8px 10px; text-align: left; font-size: 13px; vertical-align: top; }}
th {{ background: #f0f3f6; }}
td.mid {{ font-family: Consolas, monospace; }}
td.status {{ font-weight: 700; }}
td.pass {{ color: #1a7f37; }}
td.fail, td.timeout, td.crash {{ color: #cf222e; }}
h2 {{ font-size: 17px; margin: 26px 0 10px; }}
.gallery {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 12px; }}
.thumb {{ margin: 0; background: #fff; border: 1px solid #d8dee4; border-radius: 8px; padding: 6px; }}
.thumb img {{ width: 100%; height: auto; display: block; border-radius: 4px; }}
.thumb figcaption {{ font-size: 11px; color: #57606a; margin-top: 6px; word-break: break-all; }}
</style>
</head>
<body>
<h1>Story Debug Verify Report</h1>
<div class="meta">serial: {esc(str(report.get('serial', '')))} · package: {esc(report.get('package', ''))} · generated: {esc(str(report.get('generated_at', '')))}</div>
<div class="save-banner {save_cls}">{esc(save_text)}</div>
<div class="summary">
<div class="card"><b>{counts[STATUS_PASS]}</b><span>PASS</span></div>
<div class="card"><b>{counts[STATUS_FAIL]}</b><span>FAIL</span></div>
<div class="card"><b>{counts[STATUS_TIMEOUT]}</b><span>TIMEOUT</span></div>
<div class="card"><b>{counts[STATUS_CRASH]}</b><span>CRASH</span></div>
<div class="card"><b>{report['total']}</b><span>TOTAL</span></div>
</div>
<table>
<thead><tr><th>Mission</th><th>Status</th><th>Reason</th><th>Bundle</th><th>Screenshots</th></tr></thead>
<tbody>
{''.join(rows)}
</tbody>
</table>
<h2>Screenshots</h2>
<div class="gallery">
{''.join(thumbs) if thumbs else '<p>캡처 없음</p>'}
</div>
</body>
</html>
"""


def write_reports(
    out_dir: Path,
    results: Sequence[dict[str, Any]],
    meta: dict[str, Any] | None = None,
) -> tuple[Path, Path]:
    """report.json / report.html 을 쓰고 경로를 반환한다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    report = build_report_json(results, meta)
    json_path = out_dir / "report.json"
    html_path = out_dir / "report.html"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    html_path.write_text(_report_html(report), encoding="utf-8")
    return json_path, html_path


# --------------------------------------------------------------------------
# adb 래퍼: 모든 호출에 -s <serial> 강제
# --------------------------------------------------------------------------
class Adb:
    def __init__(self, serial: str, executable: str = "adb") -> None:
        self.serial = validate_serial(serial)
        self.executable = executable

    @property
    def base(self) -> list[str]:
        return [self.executable, "-s", self.serial]

    def run(
        self,
        args: Sequence[str],
        timeout: float = 60.0,
        capture: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        cmd = self.base + list(args)
        return subprocess.run(
            cmd,
            capture_output=capture,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )

    def run_bytes(self, args: Sequence[str], timeout: float = 60.0) -> bytes:
        proc = subprocess.run(
            self.base + list(args), capture_output=True, timeout=timeout, check=False
        )
        return proc.stdout or b""

    def shell(self, command: str, timeout: float = 60.0) -> subprocess.CompletedProcess[str]:
        return self.run(["shell", command], timeout=timeout)


def remote_path(name: str) -> str:
    return f"{REMOTE_DIR}/{name}"


_RE_SHA256_LINE = re.compile(r"^\s*([0-9a-fA-F]{64})(?:\s|$)")


def _extract_sha256(stdout: str) -> str | None:
    for line in (stdout or "").splitlines():
        m = _RE_SHA256_LINE.match(line)
        if m:
            return m.group(1).lower()
    return None


def read_remote_sha256(adb: Adb, remote_file: str = SAVE_PATH) -> str | None:
    """기기 파일의 SHA-256 해시를 읽는다. 일반 sha256sum 우선, 실패 시 su 0 폴백."""
    for cmd in (f"sha256sum {remote_file}", f"su 0 sha256sum {remote_file}"):
        try:
            proc = adb.shell(cmd, timeout=30)
        except Exception:  # noqa: BLE001
            continue
        if proc.returncode == 0:
            digest = _extract_sha256(proc.stdout or "")
            if digest:
                return digest
    return None


def push_flag_file(adb: Adb, local_path: Path, name: str) -> list[str]:
    """플래그 파일을 앱 files 디렉터리로 푸시한다. 실패하면 su 0 cp 폴백."""
    log: list[str] = []
    adb.shell(f"mkdir -p {REMOTE_DIR}")
    direct = adb.run(["push", str(local_path), remote_path(name)], timeout=120)
    log.append(f"push direct rc={direct.returncode}")
    if direct.returncode == 0:
        chmod = adb.shell(f"chmod 644 {remote_path(name)}")
        log.append(f"chmod rc={chmod.returncode}")
        if chmod.returncode != 0:
            su_chmod = adb.shell(f"su 0 chmod 644 {remote_path(name)}")
            log.append(f"su chmod rc={su_chmod.returncode}")
            if su_chmod.returncode != 0:
                raise RuntimeError(
                    f"chmod 644 실패: {name}: {(su_chmod.stderr or su_chmod.stdout).strip()}"
                )
        return log

    tmp = f"{TMP_DIR}/{name}"
    adb.shell(f"mkdir -p {TMP_DIR}")
    pushed = adb.run(["push", str(local_path), tmp], timeout=120)
    log.append(f"push tmp rc={pushed.returncode}")
    if pushed.returncode != 0:
        raise RuntimeError(f"adb push 실패: {name}: {pushed.stderr.strip()}")
    copied = adb.shell(f"su 0 mkdir -p {REMOTE_DIR} && su 0 cp {tmp} {remote_path(name)}")
    log.append(f"su cp rc={copied.returncode}")
    if copied.returncode != 0:
        raise RuntimeError(
            f"su 0 cp 실패: {name}: {(copied.stderr or copied.stdout).strip()}"
        )
    chmod = adb.shell(f"su 0 chmod 644 {remote_path(name)}")
    log.append(f"su chmod rc={chmod.returncode}")
    if chmod.returncode != 0:
        raise RuntimeError(
            f"su 0 chmod 644 실패: {name}: {(chmod.stderr or chmod.stdout).strip()}"
        )
    return log


def cleanup_flag_files(
    adb: Adb,
    names: Sequence[str] = (QUEUE_NAME, MODE_NAME),
) -> list[str]:
    """기기에서 플래그 파일을 제거하고 실제 삭제 여부를 검증한다.

    반환값: 삭제되지 않고 남아 있거나 검증에 실패한 원격 경로 목록.
    """
    remaining: list[str] = []
    for name in names:
        target = remote_path(name)
        rm_ok = False
        try:
            proc = adb.shell(f"rm -f {target}", timeout=30)
            rm_ok = proc.returncode == 0
        except Exception:  # noqa: BLE001
            rm_ok = False

        if rm_ok:
            try:
                chk = adb.shell(f"[ ! -e {target} ]", timeout=30)
                if chk.returncode == 0:
                    continue
            except Exception:  # noqa: BLE001
                pass

        su_rm_ok = False
        try:
            su_rm = adb.shell(f"su 0 rm -f {target}", timeout=30)
            su_rm_ok = su_rm.returncode == 0
        except Exception:  # noqa: BLE001
            su_rm_ok = False

        verified = False
        if su_rm_ok:
            try:
                su_chk = adb.shell(f"su 0 test ! -e {target}", timeout=30)
                verified = su_chk.returncode == 0
            except Exception:  # noqa: BLE001
                verified = False
        if not verified:
            remaining.append(target)
    return remaining


def _am_start_ok(proc: subprocess.CompletedProcess[str]) -> bool:
    if proc.returncode != 0:
        return False
    combined = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    return not any(tok in combined for tok in ("Error", "Exception", "does not exist"))


_RE_WM_OVERRIDE = re.compile(r"Override size:\s*(\d+)\s*x\s*(\d+)", re.IGNORECASE)
_RE_WM_PHYSICAL = re.compile(r"Physical size:\s*(\d+)\s*x\s*(\d+)", re.IGNORECASE)


def resolve_tap_coords(
    adb: Adb, tap_x: int | None, tap_y: int | None
) -> tuple[int, int]:
    """타이틀 화면 탭 좌표를 결정한다.

    둘 다 명시되면 그대로 반환하고, 하나라도 None 이면 ``adb shell wm size`` 에서
    Override size 우선, 없으면 Physical size 를 읽어 ``(w // 2, int(h * 0.65))`` 로
    계산한다. 실패/파싱 불가 시 ``(DEFAULT_TAP_X, DEFAULT_TAP_Y)`` 로 폴백한다.
    """
    if tap_x is not None and tap_y is not None:
        return int(tap_x), int(tap_y)

    base_x, base_y = DEFAULT_TAP_X, DEFAULT_TAP_Y
    try:
        proc = adb.shell("wm size", timeout=30)
    except Exception:  # noqa: BLE001
        proc = None

    if proc is not None and proc.returncode == 0:
        out = proc.stdout or ""
        m = _RE_WM_OVERRIDE.search(out) or _RE_WM_PHYSICAL.search(out)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
            if w > 0 and h > 0:
                base_x, base_y = w // 2, int(h * 0.65)

    return (
        int(tap_x) if tap_x is not None else base_x,
        int(tap_y) if tap_y is not None else base_y,
    )


def start_app(adb: Adb) -> None:
    started = adb.shell(f"am start -n {ACTIVITY}", timeout=60)
    if _am_start_ok(started):
        return

    fallback = adb.shell(
        f"am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p {PACKAGE}",
        timeout=60,
    )
    if _am_start_ok(fallback):
        return

    msg1 = f"{started.stdout or ''}\n{started.stderr or ''}".strip()
    msg2 = f"{fallback.stdout or ''}\n{fallback.stderr or ''}".strip()
    raise RuntimeError(
        f"앱 실행 실패 ({ACTIVITY}): "
        f"1차 rc={started.returncode} ({msg1}); "
        f"2차 폴백 rc={fallback.returncode} ({msg2})"
    )


class LogcatReader(threading.Thread):
    """adb logcat -v time 을 읽어 큐로 전달하는 백그라운드 스레드."""

    def __init__(self, adb: Adb, out_queue: "queue.Queue[str | None]") -> None:
        super().__init__(daemon=True, name="logcat-reader")
        self.adb = adb
        self.out_queue = out_queue
        self.proc: subprocess.Popen[str] | None = None
        self.error: str | None = None

    def run(self) -> None:  # pragma: no cover - subprocess 의존
        try:
            self.proc = subprocess.Popen(
                self.adb.base + ["logcat", "-v", "time"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                self.out_queue.put(line.rstrip("\r\n"))
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc)
        finally:
            self.out_queue.put(None)

    def stop(self) -> None:  # pragma: no cover - subprocess 의존
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


# --------------------------------------------------------------------------
# 실행 상태 머신
# --------------------------------------------------------------------------
@dataclass
class MissionResult:
    mid: str
    status: str
    reason: str = ""
    screenshots: list[str] = field(default_factory=list)
    bundle: dict[str, int] = field(default_factory=dict)
    cpk_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mid": self.mid,
            "status": self.status,
            "reason": self.reason,
            "screenshots": list(self.screenshots),
            "bundle": dict(self.bundle),
            "cpk_files": list(self.cpk_files),
        }


class SessionRunner:
    def __init__(
        self,
        adb: Adb,
        out_dir: Path,
        timeout: float,
        tap_x: int,
        tap_y: int,
        log_lines: list[str],
        dry_run: bool = True,
        strip_combat: bool = True,
        fast_forward: bool = False,
        allow_zero_phases: bool = False,
        empty_res_grace: float | None = None,
    ) -> None:
        self.adb = adb
        self.out_dir = out_dir
        self.timeout = timeout
        self.tap_x = tap_x
        self.tap_y = tap_y
        self.log_lines = log_lines
        self.dry_run = dry_run
        self.strip_combat = strip_combat
        self.fast_forward = fast_forward
        self.allow_zero_phases = allow_zero_phases
        self.empty_res_grace = empty_res_grace
        self.cleanup_failed = False
        self.save_sha256_before: str | None = None
        self.save_sha256_after: str | None = None
        self._save_before_checked = False

    @property
    def save_unchanged(self) -> bool | None:
        if self.save_sha256_before is None or self.save_sha256_after is None:
            return None
        return self.save_sha256_before == self.save_sha256_after

    def capture_save_before(self) -> str | None:
        self.save_sha256_before = read_remote_sha256(self.adb)
        self._save_before_checked = True
        return self.save_sha256_before

    def capture_save_after(self) -> str | None:
        self.save_sha256_after = read_remote_sha256(self.adb)
        return self.save_sha256_after

    def cleanup(self) -> bool:
        """기기 플래그 파일을 정리하고 잔존 시 에러 로그 및 cleanup_failed 를 기록한다."""
        failed = cleanup_flag_files(self.adb)
        if failed:
            self.cleanup_failed = True
            msg = f"ERROR: 기기 플래그 파일 삭제 실패(잔존): {', '.join(failed)}"
            self.log_lines.append(msg)
            print(msg, file=sys.stderr, flush=True)
            return False
        self.cleanup_failed = False
        return True

    def capture(self, name: str) -> str | None:
        try:
            data = self.adb.run_bytes(["exec-out", "screencap", "-p"], timeout=60)
        except Exception:  # noqa: BLE001
            return None
        if not data.startswith(b"\x89PNG"):
            return None
        path = self.out_dir / name
        path.write_bytes(data)
        return name

    def tap_title(self) -> None:
        try:
            self.adb.shell(f"input tap {self.tap_x} {self.tap_y}", timeout=30)
        except Exception:  # noqa: BLE001
            pass

    def run_missions(
        self,
        missions: Sequence[str],
        results: dict[str, MissionResult],
    ) -> tuple[list[str], str]:
        """한 세션을 실행한다.

        반환: (아직 끝나지 않은 미션 목록, 종료 사유: done|timeout|crash|stream_end)
        """
        if not missions:
            return [], "done"

        if not self._save_before_checked:
            self.capture_save_before()

        local_queue = self.out_dir / "queue_sent.txt"
        local_mode = self.out_dir / "mode_sent.json"
        local_queue.write_text(
            build_queue_text(missions, fast_forward=self.fast_forward),
            encoding="utf-8",
        )
        local_mode.write_text(
            build_mode_json(
                missions=list(missions),
                dry_run=self.dry_run,
                strip_combat=self.strip_combat,
            ),
            encoding="utf-8",
        )
        push_flag_file(self.adb, local_mode, MODE_NAME)
        push_flag_file(self.adb, local_queue, QUEUE_NAME)

        self.adb.shell(f"am force-stop {PACKAGE}", timeout=30)
        self.adb.run(["logcat", "-c"], timeout=30)
        start_app(self.adb)

        q: "queue.Queue[str | None]" = queue.Queue()
        reader = LogcatReader(self.adb, q)
        reader.start()

        per_mission_shots: dict[str, int] = {mid: 0 for mid in missions}
        fatal_mids: set[str] = set()
        empty_res_since: dict[str, float] = {}
        grace_sec = (
            EMPTY_RES_GRACE_SEC
            if self.empty_res_grace is None
            else float(self.empty_res_grace)
        )
        current: str | None = None
        mission_started = 0.0
        launch_count = 0
        login_started = False
        title_tap_attempts = 0
        last_progress = time.monotonic()
        pending: list[tuple[float, str, str]] = []  # (due, action, mid)
        queue_done = False
        stop_reason = "stream_end"

        try:
            while True:
                now = time.monotonic()
                wait_timeout = 0.2
                if pending:
                    next_due = min(p[0] for p in pending)
                    wait_timeout = max(0.0, min(wait_timeout, next_due - now))
                if current and current in empty_res_since and grace_sec >= 0:
                    grace_due = empty_res_since[current] + grace_sec
                    wait_timeout = max(0.0, min(wait_timeout, grace_due - now))
                try:
                    line = q.get(timeout=wait_timeout)
                except queue.Empty:
                    line = ""
                if line is None:
                    stop_reason = "stream_end"
                    break

                if line:
                    while True:
                        self.log_lines.append(line)
                        event = parse_log_line(line)
                        if event:
                            break
                        try:
                            next_line = q.get_nowait()
                        except queue.Empty:
                            line = ""
                            break
                        if next_line is None:
                            line = None
                            break
                        line = next_line
                    if line is None:
                        stop_reason = "stream_end"
                        break
                    if event:
                        etype = event["type"]
                        if etype == "title_ready":
                            last_progress = now
                            if not login_started:
                                title_tap_attempts = 0
                                pending = [p for p in pending if p[1] != "tap"]
                                pending.append(
                                    (now + TITLE_TAP_DELAY, "tap", "")
                                )
                        elif etype == "login_start":
                            last_progress = now
                            login_started = True
                            pending = [p for p in pending if p[1] != "tap"]
                        elif etype == "launch":
                            mid = event["mid"]
                            last_progress = now
                            login_started = True
                            pending = [p for p in pending if p[1] != "tap"]
                            launch_count += 1
                            current = mid
                            mission_started = now
                            fatal_mids.discard(mid)
                            empty_res_since.pop(mid, None)
                            if mid not in results:
                                results[mid] = MissionResult(mid, STATUS_RUNNING, "미종료")
                            pending.append(
                                (now + LAUNCH_CAPTURE_DELAY, "shot_launch", mid)
                            )
                        elif etype == "cpk":
                            mid = event["mid"]
                            last_progress = now
                            empty_res_since.pop(mid, None)
                            if mid not in results:
                                results[mid] = MissionResult(mid, STATUS_RUNNING, "미종료")
                            results[mid].cpk_files.append(event["file"])
                            if per_mission_shots.get(mid, 0) < MAX_CPK_CAPTURES:
                                per_mission_shots[mid] = per_mission_shots.get(mid, 0) + 1
                                pending.append((now + CPK_CAPTURE_DELAY, "shot_cpk", mid))
                        elif etype == "bundle":
                            mid = event["mid"]
                            last_progress = now
                            if mid not in results:
                                results[mid] = MissionResult(mid, STATUS_RUNNING, "미종료")
                            results[mid].bundle = {
                                "phases": event["phases"],
                                "res": event["res"],
                            }
                            if event["res"] == 0:
                                empty_res_since[mid] = now
                            else:
                                empty_res_since.pop(mid, None)
                        elif etype == "end":
                            mid = event["mid"]
                            last_progress = now
                            empty_res_since.pop(mid, None)
                            row = results.get(mid)
                            if row is None:
                                row = MissionResult(mid, STATUS_PASS)
                                results[mid] = row
                            else:
                                row.status = STATUS_PASS
                                row.reason = ""
                            if mid in fatal_mids:
                                row.status = STATUS_CRASH
                                row.reason = "CRASH (fatal log)"
                            elif not row.bundle:
                                row.status = STATUS_FAIL
                                row.reason = "NO_BUNDLE"
                            elif row.bundle.get("res", 0) <= 0:
                                row.status = STATUS_FAIL
                                row.reason = "EMPTY_RES"
                            elif row.bundle.get("phases", 0) <= 0 and not self.allow_zero_phases:
                                row.status = STATUS_FAIL
                                row.reason = "EMPTY_PHASES"
                            if current == mid:
                                current = None
                                mission_started = 0.0
                            pending = [
                                p
                                for p in pending
                                if not (p[2] == mid and p[1] in ("shot_launch", "shot_cpk"))
                            ]
                        elif etype == "bad_mid":
                            mid = event["mid"]
                            empty_res_since.pop(mid, None)
                            row = results.setdefault(mid, MissionResult(mid, STATUS_FAIL))
                            row.status = STATUS_FAIL
                            row.reason = "BAD_MID"
                        elif etype == "fatal":
                            # 런치 마커 전 크래시(current is None)일 때도 남은 첫 미션을
                            # CRASH 로 확정해야 다음 세션에서 재기동 복구가 가능하다.
                            target = current
                            if target is None:
                                target = next(
                                    (
                                        m
                                        for m in missions
                                        if results.get(m) is None
                                        or results[m].status
                                        not in (STATUS_PASS, STATUS_FAIL)
                                    ),
                                    None,
                                )
                            if target:
                                empty_res_since.pop(target, None)
                                fatal_mids.add(target)
                                row = results.setdefault(
                                    target, MissionResult(target, STATUS_CRASH)
                                )
                                row.status = STATUS_CRASH
                                row.reason = f"CRASH ({event['pattern']})"
                                self._save_excerpt(target, event["pattern"])
                                shot = self.capture(f"mid_{target}_crash.png")
                                if shot:
                                    row.screenshots.append(shot)
                                stop_reason = "crash"
                                break
                        elif etype == "queue_done":
                            queue_done = True
                            stop_reason = "done"
                            break

                now = time.monotonic()
                due = [p for p in pending if p[0] <= now]
                if due:
                    pending = [p for p in pending if p[0] > now]
                    for _due, action, mid in due:
                        if action == "tap":
                            if not login_started and title_tap_attempts < TITLE_TAP_MAX_ATTEMPTS:
                                self.tap_title()
                                title_tap_attempts += 1
                                if not login_started and title_tap_attempts < TITLE_TAP_MAX_ATTEMPTS:
                                    pending.append(
                                        (time.monotonic() + TITLE_TAP_RETRY_INTERVAL, "tap", "")
                                    )
                        elif action == "shot_launch":
                            if current == mid:
                                shot = self.capture(f"mid_{mid}_launch.png")
                                if shot:
                                    results.setdefault(
                                        mid, MissionResult(mid, STATUS_RUNNING, "미종료")
                                    ).screenshots.append(shot)
                        elif action == "shot_cpk":
                            if current == mid:
                                shot = self.capture(
                                    f"mid_{mid}_cpk{len(results[mid].screenshots) + 1}.png"
                                )
                                if shot:
                                    results[mid].screenshots.append(shot)

                if (
                    current
                    and current in empty_res_since
                    and grace_sec >= 0
                    and now - empty_res_since[current] >= grace_sec
                ):
                    row = results.setdefault(current, MissionResult(current, STATUS_FAIL))
                    row.status = STATUS_FAIL
                    row.reason = "EMPTY_RES"
                    self._save_excerpt(current, "EMPTY_RES")
                    shot = self.capture(f"mid_{current}_empty_res.png")
                    if shot:
                        row.screenshots.append(shot)
                    pending = [
                        p
                        for p in pending
                        if not (p[2] == current and p[1] in ("shot_launch", "shot_cpk"))
                    ]
                    stop_reason = "empty_res"
                    break

                if current and mission_started and now - mission_started > self.timeout:
                    row = results.setdefault(current, MissionResult(current, STATUS_TIMEOUT))
                    row.status = STATUS_TIMEOUT
                    row.reason = f"TIMEOUT (>{self.timeout:.0f}s)"
                    self._save_excerpt(current, "TIMEOUT")
                    shot = self.capture(f"mid_{current}_timeout.png")
                    if shot:
                        row.screenshots.append(shot)
                    stop_reason = "timeout"
                    break

                # 세션 워치독: 마지막 진행 이벤트(TITLE_READY/LAUNCH/CPK/BUNDLE/END)
                # 이후 ``timeout`` 초 동안 아무 진행이 없으면 종료한다. 아직
                # LAUNCH 를 한 번도 못 본 구간(부팅 대기)은 max(timeout, 60) 초.
                budget = self.timeout if launch_count else max(self.timeout, 60.0)
                if now - last_progress > budget:
                    if current:
                        row = results.setdefault(current, MissionResult(current, STATUS_TIMEOUT))
                        row.status = STATUS_TIMEOUT
                        row.reason = "TIMEOUT (session)"
                    stop_reason = "timeout"
                    break
        finally:
            reader.stop()

        if launch_count == 0:
            try:
                self.capture("no_launch_screen.png")
            except Exception:  # noqa: BLE001
                pass
            # LAUNCH 를 한 번도 받지 못한 세션은 큐가 소비되지 않았다는 뜻이므로
            # 남은 미션을 재시도하지 않고 즉시 중단한다(무한 재시도 차단).
            # 단, LAUNCH 전 fatal 로 이미 CRASH/FAIL(실제 사유 포함) 확정된 미션은 보존한다.
            for mid in missions:
                row = results.get(mid)
                if row is None:
                    results[mid] = MissionResult(mid, STATUS_FAIL, reason="NO_LAUNCH")
                    continue
                if row.status in (STATUS_PASS, STATUS_CRASH, STATUS_TIMEOUT):
                    continue
                if row.status == STATUS_FAIL and row.reason:
                    continue
                row.status = STATUS_FAIL
                row.reason = "NO_LAUNCH"
            return [], "no_launch"

        if queue_done:
            return [], "done"

        # 아직 END/BAD_MID 로 확정되지 않은 미션은 실패 처리하고 큐에서 제외한다.
        unresolved: list[str] = []
        started_index = -1
        for idx, mid in enumerate(missions):
            row = results.get(mid)
            if row is None:
                unresolved.append(mid)
                continue
            if row.status in (STATUS_PASS, STATUS_FAIL):
                continue
            if row.status in (STATUS_TIMEOUT, STATUS_CRASH):
                started_index = idx
                continue
            # RUNNING 등 미확정 상태도 미종료로 보고 다음 세션에서 재시도/실패 확정한다.
            unresolved.append(mid)

        if stop_reason in ("timeout", "crash", "empty_res"):
            current_index = missions.index(current) if current in missions else -1
            skip = max(started_index, current_index)
            return list(missions[skip + 1 :]), stop_reason
        return unresolved, stop_reason

    def _save_excerpt(self, mid: str, reason: str) -> None:
        excerpt = "\n".join(self.log_lines[-FATAL_LOG_EXCERPT:])
        path = self.out_dir / f"mid_{mid}_fail_log.txt"
        path.write_text(f"reason: {reason}\n\n{excerpt}\n", encoding="utf-8")


def run(args: argparse.Namespace) -> int:
    serial = validate_serial(args.serial)
    missions = list(args.missions or [])
    if not missions:
        print("재실행할 실패/미통과 미션이 없습니다 (모두 PASS).")
        return 0
    out_dir = Path(args.out) if args.out else (
        Path("build") / "out" / "storylab_verify" / datetime.now().strftime("%Y%m%d_%H%M%S")
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    adb = Adb(serial)
    tap_x, tap_y = resolve_tap_coords(adb, args.tap_x, args.tap_y)
    log_lines: list[str] = []
    results: dict[str, MissionResult] = {}
    started_at = datetime.now().isoformat(timespec="seconds")

    runner = SessionRunner(
        adb=adb,
        out_dir=out_dir,
        timeout=float(args.timeout),
        tap_x=tap_x,
        tap_y=tap_y,
        log_lines=log_lines,
        dry_run=not args.no_dry_run,
        strip_combat=not args.no_strip_combat,
        fast_forward=bool(args.fast_forward),
        allow_zero_phases=bool(args.allow_zero_phases),
    )

    remaining = list(missions)
    attempts = 0
    max_attempts = len(missions) + 2
    try:
        while remaining and attempts < max_attempts:
            attempts += 1
            remaining, _reason = runner.run_missions(remaining, results)
    finally:
        try:
            adb.shell(f"am force-stop {PACKAGE}", timeout=30)
        except Exception:  # noqa: BLE001
            pass
        runner.capture_save_after()
        if not args.keep_flags:
            runner.cleanup()

    rows: list[dict[str, Any]] = []
    for mid in missions:
        row = results.get(mid)
        if row is None:
            row = MissionResult(mid, STATUS_FAIL, "NOT_RUN")
        elif row.status == STATUS_RUNNING:
            # 끝까지 확정 마커를 못 본 미션은 미실행 실패로 정규화한다.
            row.status = STATUS_FAIL
            row.reason = "FAIL (NOT_RUN)"
        rows.append(row.to_dict())

    save_unchanged = runner.save_unchanged
    if runner.dry_run:
        if save_unchanged is False:
            print(
                f"WARNING: dry_run=True 이지만 campaign.json 해시가 변경되었습니다 "
                f"({runner.save_sha256_before} -> {runner.save_sha256_after})",
                file=sys.stderr,
                flush=True,
            )
        elif save_unchanged is None:
            print(
                f"WARNING: dry_run=True 이지만 campaign.json 해시 확인 불가 "
                f"({runner.save_sha256_before} -> {runner.save_sha256_after})",
                file=sys.stderr,
                flush=True,
            )

    (out_dir / "logcat.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    finished_at = datetime.now().isoformat(timespec="seconds")
    json_path, html_path = write_reports(
        out_dir,
        rows,
        meta={
            "serial": serial,
            "started_at": started_at,
            "finished_at": finished_at,
            "dry_run": runner.dry_run,
            "strip_combat": runner.strip_combat,
            "fast_forward": bool(args.fast_forward),
            "allow_zero_phases": runner.allow_zero_phases,
            "cleanup_failed": runner.cleanup_failed,
            "save_sha256_before": runner.save_sha256_before,
            "save_sha256_after": runner.save_sha256_after,
            "save_unchanged": save_unchanged,
        },
    )

    counts = result_counts(rows)
    print(
        "PASS={PASS} FAIL={FAIL} TIMEOUT={TIMEOUT} CRASH={CRASH} TOTAL={total}".format(
            total=len(rows), **counts
        )
    )
    print(f"report: {html_path}")
    print(f"json:   {json_path}")
    strict_dry_run_failed = (
        bool(getattr(args, "strict_dry_run", False))
        and runner.dry_run
        and save_unchanged is not True
    )
    ok = (
        counts[STATUS_PASS] == len(rows)
        and bool(rows)
        and not runner.cleanup_failed
        and not strict_dry_run_failed
    )
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="무토큰 STORY_DEBUG logcat 기반 스토리 실기 자동 검증"
    )
    parser.add_argument("--serial", default=DEFAULT_SERIAL, help="adb 시리얼 (기본 emulator-5556)")
    parser.add_argument("--missions", default=None, help="쉼표 구분 mission id 목록")
    parser.add_argument("--missions-file", default=None, help="줄바꿈 텍스트 파일")
    parser.add_argument("--retry-failed", default=None, help="이전 report.json 에서 PASS 가 아닌 미션만 재실행")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="미션 1개당 타임아웃 초")
    parser.add_argument("--fast-forward", action="store_true", help="큐 첫 줄에 fast=1 추가")
    parser.add_argument("--no-dry-run", action="store_true", help="dry_run 비활성")
    parser.add_argument("--strict-dry-run", action="store_true", help="dry_run 중 세이브 해시 변경 또는 확인 불가 시 실패(exit 1)")
    parser.add_argument("--no-strip-combat", action="store_true", help="전투 제거 비활성")
    parser.add_argument("--allow-zero-phases", action="store_true", help="phases=0 인 번들도 PASS 허용")
    parser.add_argument("--keep-flags", action="store_true", help="종료 시 기기 플래그 파일 유지")
    parser.add_argument("--out", default=None, help="결과 폴더")
    parser.add_argument("--tap-x", type=int, default=None, help="타이틀 통과 탭 x (미지정 시 해상도 자동)")
    parser.add_argument("--tap-y", type=int, default=None, help="타이틀 통과 탭 y (미지정 시 해상도 자동)")
    return parser


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.missions and not args.missions_file and not args.retry_failed:
        parser.error("--missions, --missions-file 또는 --retry-failed 중 하나가 필요합니다.")
    if args.missions and args.missions_file:
        parser.error("--missions 와 --missions-file 은 함께 쓸 수 없습니다.")
    combined: list[str] = []
    if args.missions_file:
        path = Path(args.missions_file)
        if not path.is_file():
            parser.error(f"미션 파일이 없습니다: {path}")
        combined.extend(read_missions_file(path))
    elif args.missions:
        combined.extend(parse_missions(args.missions))
    if args.retry_failed:
        retry_path = Path(args.retry_failed)
        if not retry_path.is_file():
            parser.error(f"리포트 파일이 없습니다: {retry_path}")
        try:
            failed_mids = read_failed_missions_from_report(retry_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            parser.error(f"리포트 파일 파싱 실패 ({retry_path}): {exc}")
        for mid in failed_mids:
            if mid not in combined:
                combined.append(mid)
    args.missions = combined
    if not args.missions and not args.retry_failed:
        parser.error("미션 목록이 비어 있습니다.")
    try:
        validate_serial(args.serial)
    except ValueError as exc:
        parser.error(str(exc))
    if args.timeout <= 0:
        parser.error("--timeout 은 0보다 커야 합니다.")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
