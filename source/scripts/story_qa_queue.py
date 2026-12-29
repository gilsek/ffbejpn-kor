"""Manage SubTester handoffs from the story restoration worktree (Windows)."""

import argparse
import hashlib
import json
import msvcrt
import os
import re
import subprocess
from pathlib import Path


ROOT = Path("build/out/v028/story-probe/verification-267-a")
PACKAGE = "com.exvius.offline.jpkr"
DEFAULT_SERIAL = "127.0.0.1:16448"
SLOTS = {
    "127.0.0.1:16448": ("subtester-queue.json", "subtester-16448.lock"),
    "127.0.0.1:16480": ("subtester-queue-16480.json", "subtester-16480.lock"),
    "127.0.0.1:16512": ("subtester-queue-16512.json", "subtester-16512.lock"),
}


def shell(serial, *args):
    return subprocess.check_output(
        ["adb", "-s", serial, "shell", *args], text=True, timeout=15
    ).strip()


def close_game(parser, serial, recorded_pid):
    # Never infer ownership from the currently installed build or a live PID.
    if not recorded_pid.isascii() or not recorded_pid.isdecimal() or int(recorded_pid) <= 0:
        parser.error("Expected the game PID recorded at capture start.")
    probe = f"pidof {PACKAGE} || [ $? -eq 1 ]"
    active = shell(serial, probe)
    if not active:
        return
    if active != recorded_pid:
        parser.error("Game PID changed. Leaving the current process untouched.")
    shell(serial, "am", "force-stop", PACKAGE)
    if shell(serial, probe):
        parser.error("Game still running. Do not hand off.")


def read_slot_state(serial):
    queue_name, _ = SLOTS[serial]
    path = ROOT / queue_name
    with path.with_suffix(".lock").open("a+b") as guard:
        guard.seek(0)
        msvcrt.locking(guard.fileno(), msvcrt.LK_LOCK, 1)
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "queue": [], "last_install": None,
        }
        queue = state["queue"]
        return {
            "serial": serial,
            "owner": queue[0] if queue else None,
            "waiting": queue[1:],
            "last_install": state["last_install"],
            "pending_review": state.get("pending_review", {}),
        }


def main():
    default_serial = os.environ.get("STORY_QA_SERIAL", DEFAULT_SERIAL).strip() or DEFAULT_SERIAL
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--serial", default=argparse.SUPPRESS,
                        help="Target SubTester ADB serial (16448/16480/16512).")
    parser = argparse.ArgumentParser(description=__doc__, parents=[common])
    commands = parser.add_subparsers(dest="command", required=True)
    status_cmd = commands.add_parser("status", parents=[common])
    status_cmd.add_argument("--all", action="store_true", help="Show all SubTester slots.")
    commands.add_parser("request", parents=[common]).add_argument("episode")
    commands.add_parser("check", parents=[common]).add_argument("episode")
    close = commands.add_parser("close", parents=[common])
    close.add_argument("episode")
    close.add_argument("recorded_pid")
    release = commands.add_parser("release", parents=[common])
    release.add_argument("episode")
    release.add_argument("label", type=str.strip)
    track = commands.add_parser("track", parents=[common], help="Restore a missing post-capture review.")
    track.add_argument("episode")
    track.add_argument("label", type=str.strip)
    finish = commands.add_parser("finish", parents=[common], help="Retire a review after confirmed archival.")
    finish.add_argument("episode")
    finish.add_argument("tree")
    args = parser.parse_args()
    serial = getattr(args, "serial", default_serial)
    if serial not in SLOTS:
        parser.error(f"Unsupported SubTester serial: {serial}")
    if not (ROOT / "episodes").is_dir():
        parser.error("Run from the story restoration worktree root.")
    if args.command == "status" and args.all:
        print(json.dumps({s: read_slot_state(s) for s in SLOTS}))
        return
    if args.command != "status":
        episode = args.episode
        if not (len(episode) == 3 and episode.isdecimal() and
                (ROOT / "episodes" / episode).is_dir()):
            parser.error("Unknown episode.")

    queue_name, capture_lock_name = SLOTS[serial]
    path = ROOT / queue_name
    # Serialize the coordinator's updates independently of the capture process.
    with path.with_suffix(".lock").open("a+b") as guard:
        guard.seek(0)
        msvcrt.locking(guard.fileno(), msvcrt.LK_LOCK, 1)
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "queue": [], "last_install": None,
        }
        queue = state["queue"]
        # Device ownership ends before review. Keep the two states independent.
        reviews = state.setdefault("pending_review", {})
        if args.command in ("check", "close", "release") and (not queue or queue[0] != episode):
            parser.error("Not the current SubTester owner. No device access.")
        if args.command == "request" and episode not in queue:
            if len(queue) >= 4:
                parser.error("All four slots are occupied.")
            queue.append(episode)
        if args.command in ("close", "release"):
            # Use the same first byte as qa_host_memory.claim_capture().
            with (ROOT / capture_lock_name).open("a+b") as capture:
                capture.seek(0)
                try:
                    msvcrt.locking(capture.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    parser.error("Capture still active. Keep the current owner.")
                if args.command == "close":
                    close_game(parser, serial, args.recorded_pid)
                else:
                    if not args.label:
                        parser.error("Missing installation label.")
                    queue.pop(0)
                    state["last_install"] = args.label
                    reviews[episode] = args.label
                    save(path, state)
        elif args.command == "request":
            reviews.pop(episode, None)
            save(path, state)
        elif args.command == "track":
            if episode in queue or not args.label or reviews.get(episode, args.label) != args.label:
                parser.error("Cannot replace an existing assignment or review.")
            reviews[episode] = args.label
            save(path, state)
        elif args.command == "finish":
            if episode not in reviews or not re.fullmatch("[0-9a-f]{40}", args.tree):
                parser.error("Expected a pending review and its archived Git tree.")
            folder = ROOT / "episodes" / episode / "acceptance"
            report = folder / f"archive-{args.tree}.json"
            proof = folder / "proof.json"
            if not report.is_file() or not proof.is_file():
                parser.error("Missing archive report or proof.")
            job = json.loads(report.read_text(encoding="utf-8"))
            binding, verdict, summary = (job.get(k, {}) for k in ("binding", "verdict", "summary"))
            if not (binding.get("area") == summary.get("area") == episode
                    and binding.get("tree") == verdict.get("tree") == args.tree
                    and binding.get("commit") and binding["commit"] == summary.get("commit")
                    and verdict.get("status") == "PASS" and summary.get("status") == "ARCHIVED"
                    and binding.get("proof") == hashlib.sha256(proof.read_bytes()).hexdigest()):
                parser.error("Unconfirmed archive. Keep review pending.")
            del reviews[episode]
            save(path, state)
        result = {"serial": serial, "owner": queue[0] if queue else None,
                  "waiting": queue[1:], "last_install": state["last_install"]}
        if args.command == "status":
            result["pending_review"] = reviews
        print(json.dumps(result))


def save(path, state):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state) + "\n", encoding="utf-8")
    temporary.replace(path)


if __name__ == "__main__":
    main()
