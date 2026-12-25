"""Probe the selected gam-agent executable without making a mutation or opening a project."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# Each probe invokes only --help. A successful command alone does not establish flag support.
REQUIRED = {
    "model": {"model status": ("--load-local",)},
    "quote": {
        "credit account": (),
        "credit quote": (
            "--kind",
            "--model",
            "--resolution",
            "--count",
            "--duration",
            "--ratio",
            "--generate-audio",
            "--no-generate-audio",
        ),
    },
    "concurrency": {"credit concurrency": ()},
    "resize": {
        "seedream resize": (
            "--id",
            "--attempt-index",
            "--top",
            "--bottom",
            "--target-height",
            "--bottom-distance",
            "--request-id",
        ),
    },
    "image": {"generation permission": (), "generation image": ("--request-json", "--request-id", "--expected-source")},
    "video": {"generation permission": (), "generation video": ("--request-json", "--request-id", "--expected-source")},
    "restore": {"layer restore": ("--layers", "--out")},
    "split": {"layer split": ("--image", "--out", "--prompt"), "generation permission": ()},
    "calibrate": {
        "batch-trim": (
            "--projects",
            "--list-references",
            "--reference-frame",
            "--reference-seed",
            "--strength",
            "--skip",
            "--preview",
            "--mode",
        )
    },
    "trim": {"batch-trim": ("--projects", "--mode")},
    "draft": {"draft patch": ("--kind", "--prompt", "--model", "--resolution", "--ratio")},
}
FALLBACKS = {
    "model": "use_fallback_background",
    "concurrency": "one_at_a_time",
    "resize": "apply_in_image_editor",
    "draft": "check_patch_json",
    "quote": "pause_platform_submission",
    "image": "draft_only",
    "video": "draft_only",
    "restore": "keep_original_layers",
    "split": "do_not_upload",
    "calibrate": "keep_original_colors_without_export",
    "trim": "keep_existing_frames",
}


def probe(cli, features):
    cache = {}
    results = {}
    for name in features:
        missing = []
        for command, required in REQUIRED[name].items():
            if command not in cache:
                try:
                    result = subprocess.run(
                        [*cli, *command.split(), "--help"],
                        capture_output=True,
                        timeout=15,
                        check=False,
                    )
                    help_text = result.stdout.decode("utf-8", errors="replace")
                    cache[command] = help_text if result.returncode == 0 and command in help_text else ""
                except (OSError, subprocess.TimeoutExpired):
                    cache[command] = ""
            help_text = cache[command]
            flags = set(re.findall(r"--[a-z][a-z0-9-]*", help_text))
            if not help_text:
                missing.append(command)
            else:
                missing.extend(f"{command} {flag}" for flag in required if flag not in flags)
        if not missing:
            results[name] = {"supported": True}
        else:
            fallback = FALLBACKS[name]
            if name == "draft":
                fallback = "patch_json" if "--patch-json" in flags else "manual_draft"
            results[name] = {"supported": False, "missing": missing, "fallback": fallback}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("features", choices=tuple(REQUIRED), nargs="+")
    parser.add_argument("--cli", required=True, nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.cli or not Path(args.cli[0]).is_absolute() or not Path(args.cli[0]).is_file():
        parser.error("Provide the verified absolute path of gam-agent or the development Python executable")
    if os.name == "nt" and Path(args.cli[0]).suffix.lower() != ".exe":
        parser.error("Use gam-agent.exe or the development Python executable")
    results = probe(args.cli, args.features)
    print(json.dumps(results, indent=2))
    return 0 if all(item["supported"] for item in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
