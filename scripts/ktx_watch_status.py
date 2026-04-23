from __future__ import annotations

import json
import os
import ctypes
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_DIR = ROOT / ".runtime" / "ktx-watch"
LATEST_PATH = RUNTIME_DIR / "latest.json"
RESERVED_PATH = RUNTIME_DIR / "reserved.json"
PID_PATH = RUNTIME_DIR / "poller.pid"


def read_json(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"status": "invalid_json", "path": str(path)}


def read_pid() -> int | None:
    if not PID_PATH.exists():
        return None
    try:
        return int(PID_PATH.read_text(encoding="ascii").strip())
    except ValueError:
        return None


def process_exists(pid: int | None) -> bool:
    if pid is None:
        return False
    if os.name == "nt":
        process_query_limited_information = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(process_query_limited_information, False, pid)
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def main() -> int:
    pid = read_pid()
    running = process_exists(pid)
    payload = {
        "status": "watching",
        "pid": pid,
        "running": running,
        "latest": read_json(LATEST_PATH),
        "reserved": read_json(RESERVED_PATH),
    }
    if payload["reserved"]:
        payload["status"] = "reserved"
    elif not payload["latest"]:
        payload["status"] = "not_started"
    elif not running:
        payload["status"] = "stopped"
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
