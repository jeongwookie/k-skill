from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WATCH_ONCE = ROOT / "scripts" / "ktx_watch_once.py"
RUNTIME_DIR = ROOT / ".runtime" / "ktx-watch"
LATEST_PATH = RUNTIME_DIR / "latest.json"
EVENTS_PATH = RUNTIME_DIR / "events.jsonl"
RESERVED_PATH = RUNTIME_DIR / "reserved.json"
PID_PATH = RUNTIME_DIR / "poller.pid"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def append_event(payload: dict) -> None:
    with EVENTS_PATH.open("a", encoding="utf-8") as file:
        file.write(json.dumps(payload, ensure_ascii=False) + "\n")


def run_once() -> dict:
    result = subprocess.run(
        [sys.executable, str(WATCH_ONCE), "--jitter-min", "0", "--jitter-max", "0"],
        cwd=str(ROOT),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "watch_once_parse_failed",
            "stdout": result.stdout,
            "stderr": result.stderr,
            "exit_code": result.returncode,
        }
    payload.setdefault("exit_code", result.returncode)
    payload["checked_at"] = now_iso()
    return payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Continuously poll and reserve the configured KTX trip.")
    parser.add_argument("--interval-min", type=float, default=10.0, help="minimum seconds between attempts")
    parser.add_argument("--interval-max", type=float, default=20.0, help="maximum seconds between attempts")
    parser.add_argument("--max-attempts", type=int, default=0, help="0 means run until reserved or stopped")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    interval_min = max(1.0, args.interval_min)
    interval_max = max(interval_min, args.interval_max)

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    PID_PATH.write_text(str(os_getpid()), encoding="ascii")

    attempt = 0
    while True:
        attempt += 1
        payload = run_once()
        payload["attempt"] = attempt
        payload["interval_min_seconds"] = interval_min
        payload["interval_max_seconds"] = interval_max
        write_json(LATEST_PATH, payload)
        append_event(payload)

        status = payload.get("status")
        if status == "reserved":
            write_json(RESERVED_PATH, payload)
            return 0
        if status == "missing_credentials":
            return 3
        if args.max_attempts and attempt >= args.max_attempts:
            return 0

        time.sleep(random.uniform(interval_min, interval_max))


def os_getpid() -> int:
    # Keep the import out of the hot path for tiny startup overhead and easy testing.
    import os

    return os.getpid()


if __name__ == "__main__":
    raise SystemExit(main())
