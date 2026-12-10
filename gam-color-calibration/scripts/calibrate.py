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


def to_lab(image):
    peak = peak_value(image)
    if image.ndim == 2:
        raise ValueError("Grayscale frames are not supported; use RGB or RGBA PNG frames")
    bgr = image[:, :, :3]
    if image.dtype == np.uint8:
        return cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab = cv2.cvtColor(bgr.astype(np.float32) / peak, cv2.COLOR_BGR2LAB)
    lab[:, :, 0] *= 255 / 100
    lab[:, :, 1:] += 128
    return lab


def from_lab(lab, dtype):
    peak = int(np.iinfo(dtype).max)
    np.clip(lab, 0, 255, out=lab)
    if dtype == np.uint8:
        return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)
    lab[:, :, 0] *= 100 / 255
    lab[:, :, 1:] -= 128
    return np.rint(cv2.cvtColor(lab, cv2.COLOR_LAB2BGR) * peak).astype(dtype)


def frame_statistics(image):
    lab = to_lab(image)
    alpha = alpha_channel(image)
    if alpha is None:
        pixels = lab.reshape(-1, 3)
    else:
        peak = peak_value(image)
        opaque = alpha > 200 / 255 * peak
        pixels = lab[opaque] if opaque.any() else lab[alpha > 0]
    if not pixels.size:
        return None
    return pixels.mean(axis=0), pixels.std(axis=0)


def group_statistics(images):
    statistics = [stats for image in images if (stats := frame_statistics(image)) is not None]
    if not statistics:
        raise ValueError("The reference or action contains no visible pixels")
    return tuple(np.mean([stats[index] for stats in statistics], axis=0) for index in range(2))


def apply_transform(image, source_stats, reference_stats, strength):
    if strength == 0:
        return image.copy()
    source_mean, source_std = source_stats
    reference_mean, reference_std = reference_stats
    lab = to_lab(image)
    normalized = (lab - source_mean) * (reference_std / (source_std + 1e-6)) + reference_mean
    matched = lab * (1 - strength) + normalized * strength
    bgr = from_lab(matched, image.dtype)
    alpha = alpha_channel(image)
    if alpha is None:
        return bgr
    result = image.copy()
    visible = alpha > 0
    result[visible, :3] = bgr[visible]
    return result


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


def discover_actions(root):
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"Input directory does not exist: {root}")
    if any(path.is_file() and path.suffix.lower() == ".png" for path in root.iterdir()):
        return [load_action(root)]
    directories = [
        path
        for path in root.iterdir()
        if path.is_dir() and any(child.is_file() and child.suffix.lower() == ".png" for child in path.iterdir())
    ]
    directories.sort(key=lambda path: natural_key(path.name))
    if not directories:
        raise ValueError(f"No action directories with PNG frames found: {root}")
    return [load_action(directory) for directory in directories]


def action_statistics(action):
    return group_statistics([read_image(action["directory"] / name) for name in action["frames"]])


def frame_layout(action, name, image):
    height, width = image.shape[:2]
    metadata = action["metadata"]
    frame_metadata = None
    if metadata is not None:
        frame_metadata = next(frame for frame in metadata["frames"] if frame["output_name"] == name)
    offset = frame_metadata.get("offset", {"x": 0, "y": 0}) if frame_metadata else {"x": 0, "y": 0}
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
    reference_images = [read_image(reference["directory"] / name) for name in reference["frames"]]
    reference_frames = []
    for name, image in zip(reference["frames"], reference_images, strict=True):
        relative = Path("_preview") / "reference" / name
        write_image(output / relative, image)
        reference_frames.append({"name": name, "path": relative.as_posix(), **frame_layout(reference, name, image)})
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
    actions = discover_actions(input_root)
    reference = load_action(reference_root)
    reference_stats = action_statistics(reference)
    output_root.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{output_root.name}.tmp-", dir=output_root.parent))
    try:
        report = {
            "reference": str(reference_root),
            "strength": strength,
            "fps": fps,
            "actions": [],
        }
        for action in actions:
            source_stats = action_statistics(action)
            skipped_action = action["name"] in skipped
            action_output = temporary / action["name"]
            action_output.mkdir(parents=True, exist_ok=True)
            after_images = []
            for name in action["frames"]:
                source = read_image(action["directory"] / name)
                result = (
                    source.copy()
                    if skipped_action
                    else apply_transform(source, source_stats, reference_stats, strength)
                )
                if alpha_channel(source) is not None and not np.array_equal(
                    alpha_channel(result), alpha_channel(source)
                ):
                    raise AssertionError(f"Alpha changed unexpectedly: {action['name']}/{name}")
                write_image(action_output / name, result)
                after_images.append(result)
            copy_support_files(action, action_output)
            after_stats = group_statistics(after_images)
            report["actions"].append(
                {
                    "name": action["name"],
                    "frames": len(action["frames"]),
                    "skipped": skipped_action,
                    "source_mean": source_stats[0].tolist(),
                    "source_std": source_stats[1].tolist(),
                    "output_mean": after_stats[0].tolist(),
                    "output_std": after_stats[1].tolist(),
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
    parser.add_argument("--reference", required=True, help="直接包含基准 PNG 序列的动作目录")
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
    print(f"Output: {output}")
    print(f"Preview: {output / 'preview.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
