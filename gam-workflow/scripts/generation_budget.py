import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from budget_plan import build_plan, check_dispatch, confirmed, video_slots

TASK_KINDS = ("image", "video")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def limits_for(plan):
    return {"image": plan.get("image", {}).get("attempts", 0), "video": len(video_slots(plan))}


def initialize(run_dir, approved):
    plan = build_plan(approved)
    if approved != plan:
        raise ValueError("Review and use the exact JSON output of plan before init")
    limits = {"run_id": uuid4().hex, "plan": plan, **limits_for(plan)}
    run_dir.mkdir()
    (run_dir / "limits.json").write_text(json.dumps(limits, ensure_ascii=False) + "\n", encoding="utf-8")
    return limits


def load_limits(run_dir):
    limits = read_json(run_dir / "limits.json")
    if not isinstance(limits, dict) or not isinstance(limits.get("run_id"), str):
        raise ValueError("The task ledger is invalid")
    if any(type(limits.get(kind)) is not int or limits[kind] < 0 for kind in TASK_KINDS):
        raise ValueError("The task ledger is missing valid limits")
    if "plan" in limits:
        plan = build_plan(limits["plan"])
        if plan != limits["plan"] or any(limits[k] != n for k, n in limits_for(plan).items()):
            raise ValueError("Inconsistent task ledger")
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
    if "plan" not in limits:
        return {**summary, "legacy_read_only": True}
    plan = limits["plan"]
    summary["plan"] = plan
    summary["actions"] = {v["action"]: {"max": v["attempts"], "used": 0} for v in plan["videos"]}
    summary["pending"] = {}
    summary["reserved_credits"] = 0
    for kind in TASK_KINDS:
        slots = video_slots(plan) if kind == "video" else [plan.get("image")] * limits[kind]
        for number, item in enumerate(slots, 1):
            slot = run_dir / f"{kind}-{number}"
            if kind == "video":
                summary["actions"][item["action"]]["used"] += int(slot.exists())
            if slot.exists():
                summary["reserved_credits"] += item["unit"]
                if not (slot / "confirmed").is_file():
                    summary["pending"][request_id(limits, kind, number)] = slot.name
    return summary


def choose_slot(run_dir, limits, kind, action, retry):
    state = status(run_dir, limits)
    if state["pending"]:
        raise ValueError(f"Resolve pending requests before submitting: {list(state['pending'])}")
    plan = limits["plan"]
    if kind == "image":
        if action or retry:
            raise ValueError("--action and --retry are video options")
        number = state["image"]["used"] + 1
        if number > limits["image"]:
            raise ValueError("Image task limit reached")
        return number, plan["image"]
    assigned = state["actions"].get(action)
    if not assigned or assigned["used"] >= assigned["max"]:
        raise ValueError("Video task limit reached or action not approved")
    if retry != (assigned["used"] == 1):
        raise ValueError("Use --retry only for an approved second attempt")
    if retry and any(v["max"] and not v["used"] for v in state["actions"].values()):
        raise ValueError("Submit all approved first attempts before retries")
    slots = video_slots(plan)
    if not retry and slots[state["video"]["used"]]["action"] != action:
        raise ValueError("Follow the approved action order")
    positions = [i for i, v in enumerate(slots, 1) if v["action"] == action]
    number = positions[assigned["used"]]
    return number, slots[number - 1]


def dispatch(cli, slot, reserved_id, args):
    result = subprocess.run([*cli, *args, "--request-id", reserved_id], stdout=subprocess.PIPE, check=False)
    sys.stdout.buffer.write(result.stdout)
    try:
        receipt = json.loads(result.stdout)
    except (ValueError, UnicodeError):
        receipt = None
    if not confirmed(receipt, reserved_id):
        raise ValueError(f"Unconfirmed request {reserved_id}; reconcile before submitting again")
    (slot / "confirmed").touch()
    return result.returncode


def submit(run_dir, limits, args):
    kind = args.kind
    payload = read_json(args.request_json)
    if not isinstance(payload, dict):
        raise ValueError("Provide a JSON request object")
    if kind == "image":
        count = payload.get("count", 1)
        if type(count) is not int or count != 1:
            raise ValueError("An unattended image task must request exactly one image")
        payload["count"] = 1
    number, item = choose_slot(run_dir, limits, kind, args.action, args.retry)
    check_dispatch(args.cli, limits["plan"], kind, item, payload)
    with tempfile.TemporaryDirectory() as directory:
        snapshot = Path(directory) / "request.json"
        snapshot.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        # Each approved attempt has a fixed slot. A racing process must never take the next one.
        slot = run_dir / f"{kind}-{number}"
        slot.mkdir()
        reserved_id = request_id(limits, kind, number)
        print(f"Reserved request: {reserved_id}", file=sys.stderr, flush=True)
        return dispatch(
            args.cli,
            slot,
            reserved_id,
            ["generation", kind, "--request-json", str(snapshot), "--expected-source", limits["plan"]["source"]],
        )


def main():
    parser = argparse.ArgumentParser(description="限额提交 gam 无人值守生成任务")
    commands = parser.add_subparsers(dest="command", required=True)
    preview = commands.add_parser("plan")
    preview.add_argument("spec", type=Path)
    init = commands.add_parser("init")
    init.add_argument("run_dir", type=Path)
    init.add_argument("--plan", type=Path, required=True)
    check = commands.add_parser("status")
    check.add_argument("run_dir", type=Path)
    send = commands.add_parser("submit")
    send.add_argument("run_dir", type=Path)
    send.add_argument("kind", choices=TASK_KINDS)
    send.add_argument("--request-json", type=Path, required=True)
    send.add_argument("--action")
    send.add_argument("--retry", action="store_true")
    reconcile = commands.add_parser("reconcile")
    reconcile.add_argument("run_dir", type=Path)
    reconcile.add_argument("--request-id", required=True)
    for command in (send, reconcile):
        command.add_argument("--cli", nargs=argparse.REMAINDER, required=True)
    args = parser.parse_args()
    try:
        if args.command == "plan":
            print(json.dumps(build_plan(read_json(args.spec)), ensure_ascii=False, indent=2))
            return 0
        limits = initialize(args.run_dir, read_json(args.plan)) if args.command == "init" else load_limits(args.run_dir)
        if args.command in ("submit", "reconcile"):
            if "plan" not in limits:
                raise ValueError("Legacy ledger is read-only. Verify past requests before authorizing remaining work")
            if not args.cli or not Path(args.cli[0]).is_absolute() or not Path(args.cli[0]).is_file():
                raise ValueError("Provide the verified absolute path of gam-agent")
            if os.name == "nt" and Path(args.cli[0]).suffix.lower() != ".exe":
                raise ValueError("Use the packaged gam-agent.exe or the development Python executable on Windows")
            if args.command == "submit":
                return submit(args.run_dir, limits, args)
            slot = status(args.run_dir, limits)["pending"].get(args.request_id)
            if not slot:
                raise ValueError("Request is not pending in this ledger")
            return dispatch(args.cli, args.run_dir / slot, args.request_id, ["ui", "request"])
        print(json.dumps(status(args.run_dir, limits), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
