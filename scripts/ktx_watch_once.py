from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import time
import argparse
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
KTX_HELPER = ROOT / "scripts" / "ktx_booking.py"

DEP = "\uc6a9\uc0b0"
ARR = "\ubaa9\ud3ec"
DATE = "20260426"
TIME = "150000"


def load_dotenv_if_needed() -> None:
    if os.environ.get("KSKILL_KTX_ID") and os.environ.get("KSKILL_KTX_PASSWORD"):
        return

    candidate_paths = [
        Path.home() / ".config" / "k-skill" / "secrets.env",
    ]
    user_profile = os.environ.get("USERPROFILE")
    if user_profile:
        candidate_paths.append(Path(user_profile) / ".config" / "k-skill" / "secrets.env")
    candidate_paths.append(Path("C:/Users/sisun/.config/k-skill/secrets.env"))

    secrets_path = next((path for path in candidate_paths if path.exists()), None)
    if secrets_path is None:
        return

    for line in secrets_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip().lstrip("\ufeff")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def run_helper(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(KTX_HELPER), *args],
        cwd=str(ROOT),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )


def emit(payload: dict) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return int(payload.get("exit_code", 0))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one KTX watch/reserve attempt for the configured trip.")
    parser.add_argument("--jitter-min", type=int, default=0, help="minimum pre-query delay in seconds")
    parser.add_argument("--jitter-max", type=int, default=30, help="maximum pre-query delay in seconds")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    jitter_min = max(0, args.jitter_min)
    jitter_max = max(jitter_min, args.jitter_max)
    jitter = random.randint(jitter_min, jitter_max)
    time.sleep(jitter)
    load_dotenv_if_needed()

    if not os.environ.get("KSKILL_KTX_ID") or not os.environ.get("KSKILL_KTX_PASSWORD"):
        return emit({
            "status": "missing_credentials",
            "jitter_seconds": jitter,
            "message": "KSKILL_KTX_ID and KSKILL_KTX_PASSWORD are not available.",
            "exit_code": 3,
        })

    search = run_helper("search", DEP, ARR, DATE, TIME, "--limit", "10")
    if search.returncode != 0:
        if "No Results" in search.stderr:
            return emit({
                "status": "no_seats",
                "jitter_seconds": jitter,
                "message": "No reservable KTX seats are currently available.",
                "exit_code": 0,
            })
        return emit({
            "status": "search_failed",
            "jitter_seconds": jitter,
            "stderr": search.stderr.strip(),
            "exit_code": search.returncode,
        })

    try:
        search_payload = json.loads(search.stdout)
    except json.JSONDecodeError as exc:
        return emit({
            "status": "search_parse_failed",
            "jitter_seconds": jitter,
            "error": str(exc),
            "stdout": search.stdout,
            "stderr": search.stderr,
            "exit_code": 2,
        })

    trains = search_payload.get("trains") or []
    if not trains:
        return emit({
            "status": "no_seats",
            "jitter_seconds": jitter,
            "message": "No reservable KTX seats are currently available.",
            "exit_code": 0,
        })

    train = trains[0]
    reserve = run_helper(
        "reserve",
        DEP,
        ARR,
        DATE,
        TIME,
        "--train-id",
        train["train_id"],
        "--seat-option",
        "general-first",
        "--adults",
        "1",
    )
    if reserve.returncode != 0:
        return emit({
            "status": "reserve_failed",
            "jitter_seconds": jitter,
            "selected_train": train,
            "stderr": reserve.stderr.strip(),
            "exit_code": reserve.returncode,
        })

    reservations = run_helper("reservations")
    reservation_payload = None
    if reservations.returncode == 0:
        try:
            reservation_payload = json.loads(reservations.stdout)
        except json.JSONDecodeError:
            reservation_payload = {"raw": reservations.stdout}

    return emit({
        "status": "reserved",
        "jitter_seconds": jitter,
        "selected_train": train,
        "reservation": json.loads(reserve.stdout).get("reservation"),
        "reservations": reservation_payload,
        "exit_code": 0,
    })


if __name__ == "__main__":
    raise SystemExit(main())
