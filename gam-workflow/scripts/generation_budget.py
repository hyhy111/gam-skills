import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

TASK_KINDS = ("image", "video")


def nonnegative(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("Task limits must be nonnegative integers")
    return number


def initialize(run_dir, max_images, max_videos):
    run_dir.mkdir()
    limits = {"run_id": uuid4().hex, "image": max_images, "video": max_videos}
    (run_dir / "limits.json").write_text(json.dumps(limits) + "\n", encoding="utf-8")
    return limits


def load_limits(run_dir):
    limits = json.loads((run_dir / "limits.json").read_text(encoding="utf-8"))
    if not isinstance(limits, dict) or not isinstance(limits.get("run_id"), str):
        raise ValueError("The task ledger is invalid")
    if any(type(limits.get(kind)) is not int or limits[kind] < 0 for kind in TASK_KINDS):
        raise ValueError("The task ledger is missing valid limits")
    return limits


def request_id(limits, kind, number):
    return f"{limits['run_id']}-{kind}-{number}"


def status(run_dir, limits):
    summary = {}
    for kind in TASK_KINDS:
        prefix = f"{kind}-"
        numbers = sorted(
            int(entry.name.removeprefix(prefix))
            for entry in run_dir.glob(f"{prefix}*")
            if entry.name.removeprefix(prefix).isascii() and entry.name.removeprefix(prefix).isdigit()
        )
        summary[kind] = {
            "max": limits[kind],
            "used": len(numbers),
            "remaining": max(0, limits[kind] - len(numbers)),
            "request_ids": [request_id(limits, kind, number) for number in numbers],
        }
    return summary


def reserve(run_dir, limits, kind):
    for number in range(1, limits[kind] + 1):
        try:
            (run_dir / f"{kind}-{number}").mkdir()
        except FileExistsError:
            continue
        return request_id(limits, kind, number)
    raise ValueError(f"{kind.capitalize()} task limit reached ({limits[kind]})")


def submit(run_dir, limits, kind, request_file, cli):
    if not cli or not Path(cli[0]).is_absolute() or not Path(cli[0]).is_file():
        raise ValueError("Provide the verified absolute path of gam-agent")
    if os.name == "nt" and Path(cli[0]).suffix.lower() != ".exe":
        raise ValueError("Use the packaged gam-agent.exe or the development Python executable on Windows")
    payload = json.loads(request_file.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError("Provide a JSON request object")
    if kind == "image":
        count = payload.get("count", 1)
        if type(count) is not int or count != 1:
            raise ValueError("An unattended image task must request exactly one image")
        payload["count"] = 1

    with tempfile.TemporaryDirectory() as directory:
        snapshot = Path(directory) / "request.json"
        snapshot.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        # Reserve before dispatch so a failure or interruption cannot release capacity.
        reserved_id = reserve(run_dir, limits, kind)
        print(f"Reserved request: {reserved_id}", file=sys.stderr, flush=True)
        return subprocess.run(
            [*cli, "generation", kind, "--request-json", str(snapshot), "--request-id", reserved_id],
            check=False,
        ).returncode


def main():
    parser = argparse.ArgumentParser(description="限额提交 gam 无人值守生成任务")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init")
    init.add_argument("run_dir", type=Path)
    init.add_argument("--max-images", type=nonnegative, required=True)
    init.add_argument("--max-videos", type=nonnegative, required=True)

    check = commands.add_parser("status")
    check.add_argument("run_dir", type=Path)

    send = commands.add_parser("submit")
    send.add_argument("run_dir", type=Path)
    send.add_argument("kind", choices=TASK_KINDS)
    send.add_argument("--request-json", type=Path, required=True)
    send.add_argument("--cli", nargs=argparse.REMAINDER, required=True)

    args = parser.parse_args()
    try:
        if args.command == "init":
            limits = initialize(args.run_dir, args.max_images, args.max_videos)
        else:
            limits = load_limits(args.run_dir)
        if args.command == "submit":
            return submit(args.run_dir, limits, args.kind, args.request_json, args.cli)
        print(json.dumps(status(args.run_dir, limits), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
