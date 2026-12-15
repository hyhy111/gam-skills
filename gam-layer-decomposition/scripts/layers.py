"""Submit one split through the gam-agent CLI, or restore saved layers."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def agent_entry():
    override = os.environ.get("GAM_AGENT")
    candidates = (
        [Path(override)]
        if override
        else [
            Path.home() / ".gam" / ("gam-agent.cmd" if os.name == "nt" else "gam-agent"),
            Path(shutil.which("gam-agent") or "gam-agent"),
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise ValueError("gam-agent entry not found; install the client or set GAM_AGENT")


def split(source, out, prompt):
    """Split one frame via `gam-agent layer split`; the app enforces limits and billing."""
    if not prompt.strip():
        raise ValueError("Require a prompt")
    entry = agent_entry()
    command = [str(entry)]
    if entry.suffix.lower() == ".cmd":
        command = ["cmd", "/c", *command]
    command += ["layer", "split", "--image", str(source), "--out", str(out), "--prompt", prompt]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=600)
    try:
        receipt = json.loads(completed.stdout)
    except ValueError:
        detail = (completed.stderr or completed.stdout).strip()
        raise ValueError(f"gam-agent returned no receipt: {detail}") from None
    if not receipt.get("ok"):
        error = receipt.get("error") or {}
        raise ValueError(f"layer split failed: {error.get('code')} {error.get('message')}")
    if not (out / "summary.json").is_file():
        raise ValueError("layer split receipt is ok but summary.json is missing")
    data = receipt.get("data") or {}
    write(
        out / "request.json",
        {
            "via": "gam-agent layer split",
            "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "billing": data.get("billing"),
        },
    )


def bounds(box, base, size):
    absolute = box.get("absolute")
    rect = np.asarray(absolute if absolute is not None else box["normalized"], dtype=float)
    extent = np.tile(base if absolute is not None else (1000, 1000), 2)
    if rect.shape != (4,) or not np.all((rect >= 0) & (rect <= extent)) or not np.all(rect[2:] > rect[:2]):
        raise ValueError("Invalid bounding box")
    return rect.reshape(2, 2) * size / extent[:2]


def render(raw, rect, size):
    # Inverse sample premultiplied pixels once, including fractional offsets.
    scale = raw.size / (rect[1] - rect[0])
    a, b = scale
    x, y = -rect[0] * scale
    return (
        raw.convert("RGBa")
        .transform(size, Image.Transform.AFFINE, (a, 0, x, 0, b, y), Image.Resampling.BICUBIC)
        .convert("RGBA")
    )


def measure(gray, canvas):
    mask = cv.erode(np.uint8(np.asarray(canvas)[:, :, 3] > 220), np.ones((7, 7), np.uint8))
    pts = cv.goodFeaturesToTrack(gray, 500, 0.02, 6, mask=mask)
    if pts is None or len(pts) < 20:
        return None
    dst, ok, err = cv.calcOpticalFlowPyrLK(gray, np.asarray(canvas.convert("L")), pts, None, winSize=(25, 25))
    keep = (ok.ravel() > 0) & (err.ravel() < 24)
    if keep.sum() < max(20, len(pts) * 0.4):
        return None
    src = pts[keep, 0]
    delta = dst[keep, 0] - src
    median, p90 = np.percentile(np.linalg.norm(delta, axis=1), [50, 90])
    return src, delta, dict(points=len(src), median_px=float(median), p90_px=float(p90))


def calibrate(gray, raw, rect, refine=True):
    size = gray.shape[::-1]
    initial = render(raw, rect, size)
    report = dict(box=rect.ravel().tolist(), status="box_only")
    if not refine:
        return initial, report
    before = measure(gray, initial)
    if before is None:
        return initial, dict(report, status="insufficient_matches")
    pts, delta, report["before"] = before
    center = rect.mean(axis=0)
    # Robust independent scale and translation for each axis.
    coefficients = []
    for x, y in zip((pts + 0.5 - center).T, delta.T, strict=True):
        if np.ptp(x) < 12:
            return initial, dict(report, status="insufficient_spread")
        design = np.column_stack([x, np.ones_like(x)])
        weights = np.ones((len(x), 1))
        for _ in range(8):
            fit = np.linalg.lstsq(design * weights, y * weights[:, 0], rcond=None)[0]
            weights = (1 + ((design @ fit - y) / 0.15) ** 2)[:, None] ** (-0.25)
        coefficients.append(fit)
    scale, offset = np.array(coefficients).T
    if np.max(abs(scale)) > 0.025 or np.max(abs(offset)) > 8:
        return initial, dict(report, status="unsafe_shift")
    corrected = (rect - center - offset) / (1 + scale) + center
    candidate = render(raw, corrected, size)
    after = measure(gray, candidate)
    if after is not None:
        metrics = after[2]
        report["candidate"] = metrics
        if (
            metrics["points"] >= 0.9 * len(pts)
            and metrics["median_px"] < report["before"]["median_px"]
            and metrics["p90_px"] <= report["before"]["p90_px"]
        ):
            return candidate, dict(report, status="refined", corrected_box=corrected.ravel().tolist())
    return initial, dict(report, status="no_reliable_gain")


def summary_rows(folder):
    data = read(folder / "summary.json")
    if isinstance(data, dict):
        data = data.get("layers", [])
    return sorted(data, key=lambda row: row["z_index"])


def restore(source, folder, out, refine=True):
    request = folder / "request.json"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if request.exists() and read(request).get("input_sha256", digest) != digest:
        raise ValueError("Source frame hash mismatch")
    rows = summary_rows(folder)
    if len(rows) < 2 or [r["z_index"] for r in rows] != list(range(len(rows))):
        raise ValueError("Expected base and consecutive foreground layers")
    base = tuple(map(int, rows[0]["size"].split("x")))
    if len(base) != 2 or min(base) <= 0:
        raise ValueError("Invalid base size")
    with Image.open(source) as frame:
        gray = np.asarray(frame.convert("L"))
    out.mkdir(parents=True)
    records = []
    combined = Image.new("RGBA", gray.shape[::-1])
    for row in rows[1:]:
        path = (folder / row["file"]).resolve()
        if not path.is_relative_to(folder.resolve()):
            raise ValueError("Layer outside input folder")
        rect = bounds(row["bounding_box"], base, combined.size)
        with Image.open(path) as raw:
            if raw.mode != "RGBA" or raw.getchannel("A").getextrema() in (
                (0, 0),
                (255, 255),
            ):
                raise ValueError("Expected a visible transparent RGBA layer")
            canvas, report = calibrate(gray, raw, rect, refine)
        name = f"layer-{row['z_index']:02}.png"
        canvas.save(out / name)
        combined.alpha_composite(canvas)
        records.append(dict(report, file=name, z_index=row["z_index"]))
    combined.save(out / "foreground.png")
    write(
        out / "report.json",
        dict(input_sha256=digest, size=combined.size, layers=records),
    )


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
