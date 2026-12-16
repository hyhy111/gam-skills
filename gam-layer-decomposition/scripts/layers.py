"""Submit splits and restore saved layers through the gam-agent CLI."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def agent_entry():
    override = os.environ.get("GAM_AGENT")
    data_root = Path(os.environ["GAM_DATA_ROOT"]) if os.environ.get("GAM_DATA_ROOT") else Path.home() / ".gam"
    candidates = (
        [Path(override)]
        if override
        else [
            data_root / ("gam-agent.cmd" if os.name == "nt" else "gam-agent"),
            Path(shutil.which("gam-agent") or "gam-agent"),
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise ValueError("gam-agent entry not found; install the client or set GAM_AGENT")


def run_agent(arguments):
    entry = agent_entry()
    command = [str(entry)]
    if entry.suffix.lower() == ".cmd":
        command = ["cmd", "/c", *command]
    command += arguments
    completed = subprocess.run(command, capture_output=True, text=True, timeout=600)
    try:
        receipt = json.loads(completed.stdout)
    except ValueError:
        detail = (completed.stderr or completed.stdout).strip()
        raise ValueError(f"gam-agent returned no receipt: {detail}") from None
    if not receipt.get("ok"):
        error = receipt.get("error") or {}
        code = error.get("code")
        message = error.get("message")
        if "Unsupported operation" in message:
            message = f"{message}; upgrade the gam client"
        raise ValueError(f"{arguments[1]} failed: {code} {message}")
    return receipt.get("data") or {}


def split(source, out, prompt):
    """Split one frame via `gam-agent layer split`; the app enforces limits and billing."""
    if not prompt.strip():
        raise ValueError("Require a prompt")
    data = run_agent(["layer", "split", "--image", str(source), "--out", str(out), "--prompt", prompt])
    if not (out / "summary.json").is_file():
        raise ValueError("layer split receipt is ok but summary.json is missing")
    write(
        out / "request.json",
        {
            "via": "gam-agent layer split",
            "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "billing": data.get("billing"),
        },
    )


def restore(source, folder, out, refine=True):
    """Restore through the running client so all callers share one implementation."""
    arguments = ["layer", "restore", str(source), "--layers", str(folder), "--out", str(out)]
    if not refine:
        arguments.append("--box-only")
    data = run_agent(arguments)
    report_path = out / "report.json"
    if not report_path.is_file():
        raise ValueError("layer restore receipt is ok but report.json is missing")
    if "report_path" in data and Path(data["report_path"]).resolve() != report_path.resolve():
        raise ValueError("layer restore receipt report path does not match the output")
    report = read(report_path)
    layers_data = report.get("layers") if isinstance(report, dict) else None
    size = report.get("size") if isinstance(report, dict) else None
    if (
        not isinstance(size, list)
        or len(size) != 2
        or any(type(value) is not int or value <= 0 for value in size)
        or not isinstance(layers_data, list)
        or len(layers_data) != 1
    ):
        raise ValueError("layer restore report is incomplete")
    layer = layers_data[0]
    filename = layer.get("file") if isinstance(layer, dict) else None
    if (
        not isinstance(filename, str)
        or Path(filename).name != filename
        or layer.get("z_index") != 1
        or not isinstance(layer.get("status"), str)
        or not layer["status"]
        or not (out / filename).is_file()
        or not (out / "foreground.png").is_file()
    ):
        raise ValueError("layer restore report does not match the output files")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    submit = commands.add_parser("split")
    local = commands.add_parser("restore")
    for cmd in (submit, local):
        cmd.add_argument("source", type=Path)
        cmd.add_argument("--out", type=Path, required=True)
    submit.add_argument("--prompt", required=True)
    local.add_argument("--layers", type=Path, required=True)
    local.add_argument("--box-only", action="store_true")
    args = parser.parse_args()
    with Image.open(args.source, formats=["PNG"]) as im:
        im.verify()
    if args.command == "split":
        split(args.source, args.out, args.prompt)
    else:
        restore(args.source, args.layers, args.out, not args.box_only)


if __name__ == "__main__":
    main()
