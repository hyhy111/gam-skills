#!/usr/bin/env python3
import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

SKILL_ROOT = Path(__file__).resolve().parents[1]


def natural_key(value):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", value)]


def read_image(path):
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_UNCHANGED) if data.size else None
    if image is None:
        raise ValueError(f"Could not read image: {path}")
    return image


def write_image(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    success, encoded = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 6])
    if not success:
        raise OSError(f"Could not encode image: {path}")
    encoded.tofile(str(path))


def peak_value(image):
    if image.dtype not in (np.uint8, np.uint16):
        raise ValueError(f"Only 8-bit and 16-bit PNG frames are supported: {image.dtype}")
    return int(np.iinfo(image.dtype).max)


def alpha_channel(image):
    return image[:, :, 3] if image.ndim == 3 and image.shape[2] == 4 else None


def visible_pixels(image, *, sample=False):
    """Return foreground coordinates and height relative to the visible subject."""
    peak = peak_value(image)
    if image.ndim != 3 or image.shape[2] not in (3, 4):
        raise ValueError("Grayscale frames are not supported; use RGB or RGBA PNG frames")
    alpha = alpha_channel(image)
    mask = alpha > 0 if alpha is not None else np.ones(image.shape[:2], bool)
    if sample and alpha is not None:
        solid = alpha > 200 / 255 * peak
        if solid.any():
            mask = solid
    y, x = np.nonzero(mask)
    height = (y - y[0]) / max(1, y[-1] - y[0]) if y.size else y
    return y, x, height.astype(np.float32)


def palette(action, *, spatial=True):
    """Sample frames evenly so long sequences do not require keeping every image."""
    samples = []
    limit = max(1, 48000 // len(action["frames"]))
    for name in action["frames"]:
        image = read_image(action["directory"] / name)
        y, x, height = visible_pixels(image, sample=True)
        if not y.size:
            continue
        indices = np.linspace(0, y.size - 1, min(limit, y.size), dtype=int)
        rgb = image[y[indices], x[indices], :3][:, ::-1].astype(np.float32)
        rgb *= 255 / peak_value(image)
        samples.append(np.column_stack((rgb, height[indices] * 65)))
    if not samples:
        raise ValueError("The reference or action contains no visible pixels")
    data = np.concatenate(samples)
    # A weak vertical feature separates similar colors on the upper and lower body.
    cv2.setRNGSeed(42)
    if len(data) == 1 or (not spatial and np.ptp(data[:, :3], axis=0).max() <= 10):
        return np.array([[*np.median(data[:, :3], axis=0), .5, 1]], dtype=np.float32)
    _, labels, centers = cv2.kmeans(
        data, min(16, len(data)), None, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 40, 0.1),
        3, cv2.KMEANS_PP_CENTERS,
    )
    rows = []
    for i, center in enumerate(centers):
        group = data[labels.ravel() == i]
        rows.append([*np.median(group[:, :3], axis=0), center[3] / 65, len(group) / len(data)])
    return np.array(sorted(rows, key=lambda row: -row[4]), dtype=np.float32)


def match_palette(source, reference):
    # Reward a similar area and vertical position, but keep color the strongest signal.
    rgb = source[:, None, :3] - reference[None, :, :3]
    height = source[:, None, 3] - reference[None, :, 3]
    # A large source region is unlikely to correspond to a tiny accent or outline.
    area = np.log(source[:, None, 4] / reference[None, :, 4])
    cost = (rgb ** 2).sum(axis=2) + (height * 80) ** 2 + (area * np.where(area > 0, 34, 16)) ** 2
    return reference[cost.argmin(axis=1), :3]


def apply_transform(image, source, targets, strength):
    result = image.copy()
    if not strength:
        return result
    y, x, height = visible_pixels(image)
    scale = 255 / peak_value(image)
    if len(source) == 1:
        height.fill(.5)
    # Bound temporary arrays for large PNGs. All frames use the same control points.
    for start in range(0, y.size, 65536):
        part = slice(start, start + 65536)
        pos = y[part], x[part]
        rgb = image[pos][:, :3][:, ::-1].astype(np.float32) * scale
        shift = np.zeros_like(rgb)
        weights = np.zeros(len(rgb), dtype=np.float32)
        for point, target in zip(source, targets, strict=True):
            distance = ((rgb - point[:3]) ** 2).sum(axis=1)
            weight = np.exp(-0.5 * (distance / 16**2 + ((height[part] - point[3]) / .21) ** 2))
            weight *= np.sqrt(point[4])
            weights += weight
            shift += weight[:, None] * (target - point[:3])
        # Fade correction away from known colors instead of flattening outlines.
        mapped = rgb + strength * shift / np.maximum(weights[:, None], .12)
        result[pos[0], pos[1], :3] = np.rint(np.clip(mapped, 0, 255)[:, ::-1] / scale)
    return result


def single_reference(path):
    if path.is_dir():
        action = load_action(path)
        path = path / action["frames"][0]
    if not path.is_file() or path.suffix.lower() != ".png":
        raise ValueError(f"Expected a single reference PNG: {path}")
    return {"name": path.stem, "directory": path.parent, "frames": [path.name], "metadata": None}



def safe_frame_name(value):
    if not isinstance(value, str) or not value or Path(value).name != value or "/" in value or "\\" in value:
        raise ValueError(f"Unsafe frame name: {value!r}")
    if Path(value).suffix.lower() != ".png":
        raise ValueError(f"Only PNG frames are supported: {value}")
    return value


def load_action(directory):
    directory = directory.resolve()
    metadata_path = directory / "_frame_data.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.is_file() else None
    if metadata is not None:
        names = [safe_frame_name(frame.get("output_name")) for frame in metadata.get("frames", [])]
    else:
        names = [path.name for path in directory.iterdir() if path.is_file() and path.suffix.lower() == ".png"]
        names.sort(key=natural_key)
    if not names:
        raise ValueError(f"No PNG frames found: {directory}")
    for name in names:
        if not (directory / name).is_file():
            raise ValueError(f"Missing frame: {directory / name}")
    return {"name": directory.name, "directory": directory, "frames": names, "metadata": metadata}


def discover_actions(root, reference_path=None):
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"Input directory does not exist: {root}")
    if any(path.is_file() and path.suffix.lower() == ".png" and path != reference_path for path in root.iterdir()):
        return [load_action(root)]
    directories = [
        path
        for path in root.iterdir()
        if path.is_dir() and any(child.is_file() and child.suffix.lower() == ".png" for child in path.iterdir())
    ]
    directories.sort(key=lambda path: natural_key(path.name))
    if not directories and reference_path is not None and reference_path.parent == root:
        return [load_action(root)]
    if not directories:
        raise ValueError(f"No action directories with PNG frames found: {root}")
    return [load_action(directory) for directory in directories]


def frame_layout(action, name, image):
    height, width = image.shape[:2]
    metadata = action["metadata"]
    frame_metadata = None
    if metadata is not None:
        frame_metadata = next(frame for frame in metadata["frames"] if frame["output_name"] == name)
    offset = frame_metadata.get("offset", {"x": 0, "y": 0}) if frame_metadata else {"x": 0, "y": height / 2}
    original_size = metadata.get("original_size") if metadata else None
    original_width = int(original_size["width"]) if original_size else width
    original_height = int(original_size["height"]) if original_size else height
    anchor = metadata.get("anchor_point") if metadata else None
    anchor = anchor or {"x": original_width / 2, "y": original_height}
    return {
        "width": width,
        "height": height,
        "offset": {"x": float(offset["x"]), "y": float(offset["y"])},
        "originalWidth": original_width,
        "originalHeight": original_height,
        "anchor": {"x": float(anchor["x"]), "y": float(anchor["y"])},
    }


def copy_support_files(action, destination):
    for name in ["_frame_data.json", "_audio_timeline.json"]:
        source = action["directory"] / name
        if source.is_file():
            shutil.copyfile(source, destination / name)
    for source in action["directory"].glob("*.wav"):
        if source.is_file():
            shutil.copyfile(source, destination / source.name)


def build_preview(actions, reference, output, fps):
    name = reference["frames"][0]
    image = read_image(reference["directory"] / name)
    relative = Path("_preview") / "reference" / name
    write_image(output / relative, image)
    layout = frame_layout(reference, name, image)
    alpha = alpha_channel(image)
    if alpha is not None:
        left, _, width, _ = cv2.boundingRect((alpha > 0).astype(np.uint8))
        layout["visibleWidth"] = width
        layout["offset"]["x"] = left + width / 2 - image.shape[1] / 2
    reference_frames = [{"name": name, "path": relative.as_posix(), **layout}]
    reference_data = {
        "label": f"{reference['name']} 基准",
        "originalWidth": reference_frames[0]["originalWidth"],
        "originalHeight": reference_frames[0]["originalHeight"],
        "anchor": reference_frames[0]["anchor"],
        "frames": reference_frames,
    }
    action_data = []
    for action in actions:
        frames = []
        for name in action["frames"]:
            source_image = read_image(action["directory"] / name)
            relative_source = Path("_preview") / "source" / action["name"] / name
            write_image(output / relative_source, source_image)
            frames.append(
                {
                    "name": name,
                    "source": relative_source.as_posix(),
                    "calibrated": (Path(action["name"]) / name).as_posix(),
                    **frame_layout(action, name, source_image),
                }
            )
        action_data.append(
            {
                "id": action["name"],
                "label": action["name"].replace("_", "-").upper(),
                "originalWidth": frames[0]["originalWidth"],
                "originalHeight": frames[0]["originalHeight"],
                "anchor": frames[0]["anchor"],
                "frames": frames,
            }
        )
    payload = {
        "actions": action_data,
        "reference": reference_data,
        "maxFrames": max(len(action["frames"]) for action in action_data + [reference_data]),
        "fps": fps,
    }
    (output / "preview-data.js").write_text(
        "window.PREVIEW_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    shutil.copyfile(SKILL_ROOT / "assets" / "preview.html", output / "preview.html")


def default_output_directory(input_root):
    output = input_root / "color-calibrated"
    suffix = 2
    while output.exists() or output.is_symlink():
        output = input_root / f"color-calibrated-{suffix}"
        suffix += 1
    return output


def calibrate(input_root, reference_root, output_root, strength, fps, skipped):
    input_root = Path(input_root).resolve()
    reference_root = Path(reference_root).resolve()
    output_root = default_output_directory(input_root) if output_root is None else Path(output_root).resolve()
    if output_root.exists():
        raise ValueError(f"Output already exists; choose a new directory: {output_root}")
    if output_root in {input_root, reference_root}:
        raise ValueError("Output must differ from the input and reference directories")
    if type(strength) not in (int, float) or not 0 <= strength <= 1 or not np.isfinite(strength):
        raise ValueError("Strength must be between 0 and 1")
    if fps <= 0 or not np.isfinite(fps):
        raise ValueError("FPS must be positive")
    reference = single_reference(reference_root)
    reference_path = reference["directory"] / reference["frames"][0]
    actions = discover_actions(input_root, reference_path)
    reference_palette = palette(reference, spatial=False)
    output_root.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{output_root.name}.tmp-", dir=output_root.parent))
    try:
        report = {
            "reference": str(reference_path),
            "method": "local_palette",
            "columns": ["red", "green", "blue", "relative_height", "fraction"],
            "reference_palette": reference_palette.tolist(),
            "strength": strength,
            "fps": fps,
            "actions": [],
        }
        for action in actions:
            source_palette = palette(action, spatial=len(reference_palette) > 1)
            targets = match_palette(source_palette, reference_palette)
            skipped_action = action["name"] in skipped
            action_output = temporary / action["name"]
            action_output.mkdir(parents=True, exist_ok=True)
            for name in action["frames"]:
                source = read_image(action["directory"] / name)
                result = (
                    source.copy()
                    if skipped_action or action["directory"] / name == reference_path
                    else apply_transform(source, source_palette, targets, strength)
                )
                if alpha_channel(source) is not None and not np.array_equal(
                    alpha_channel(result), alpha_channel(source)
                ):
                    raise AssertionError(f"Alpha changed unexpectedly: {action['name']}/{name}")
                write_image(action_output / name, result)
            copy_support_files(action, action_output)
            report["actions"].append(
                {
                    "name": action["name"],
                    "frames": len(action["frames"]),
                    "skipped": skipped_action,
                    "source_palette": source_palette.tolist(),
                    "target_rgb": targets.tolist(),
                }
            )
        build_preview(actions, reference, temporary, fps)
        (temporary / "calibration.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        temporary.rename(output_root)
    except Exception:
        shutil.rmtree(temporary)
        raise
    return output_root


def main():
    parser = argparse.ArgumentParser(description="统一同一角色多个动作的颜色，并生成同步 HTML 预览")
    parser.add_argument("--reference", required=True, help="单张基准 PNG，传入旧版动作目录时仅取第一帧")
    parser.add_argument("--input", required=True, help="包含多个动作子目录的角色目录，或单个动作目录")
    parser.add_argument("--output", help="新的输出目录，默认在输入目录内新建 color-calibrated 子目录")
    parser.add_argument("--strength", type=float, default=1.0, help="统一强度，0–1，默认 1")
    parser.add_argument("--fps", type=float, default=8.0, help="预览初始帧率，默认 8")
    parser.add_argument("--skip", action="append", default=[], help="保持指定动作不变，可重复使用")
    args = parser.parse_args()
    try:
        output = calibrate(args.input, args.reference, args.output, args.strength, args.fps, set(args.skip))
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    report = json.loads((output / "calibration.json").read_text(encoding="utf-8"))
    print(f"Reference: {report['reference']}")
    print(f"Output: {output}")
    print(f"Preview: {output / 'preview.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
