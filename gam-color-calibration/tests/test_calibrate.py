import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "calibrate.py"
spec = importlib.util.spec_from_file_location("gam_color_calibration", SCRIPT)
calibration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibration)


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "鹿 角色"
        self.reference = self.root / "基准 idle"
        self.input = self.root / "输入 动画"
        self.output = self.root / "输出 动画"
        self.reference.mkdir(parents=True)
        self.walk = self.input / "walk-e"
        self.walk.mkdir(parents=True)
        for index, color in enumerate([(100, 120, 140), (110, 130, 150)]):
            self.make_frame(self.reference / f"idle_{index + 1}.png", color)
        for index, color in enumerate([(40, 60, 80), (45, 65, 85), (50, 70, 90)]):
            self.make_frame(self.walk / f"walk_{index + 1}.png", color)

    @staticmethod
    def make_frame(path, color, transparent=False):
        image = np.zeros((24, 20, 4), dtype=np.uint8)
        image[2:22, 2:18] = (*color, 0 if transparent else 255)
        image[1, 2:18] = (*color, 0 if transparent else 120)
        calibration.write_image(path, image)

    def run_cli(self, *extra, use_default_output=False):
        output_arguments = [] if use_default_output else ["--output", str(self.output)]
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--reference",
                str(self.reference),
                "--input",
                str(self.input),
                *output_arguments,
                *extra,
            ],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_unifies_different_frame_counts_and_preserves_assets(self):
        metadata = {
            "original_size": {"width": 100, "height": 80},
            "anchor_point": {"x": 50, "y": 80},
            "frames": [
                {
                    "output_name": f"walk_{index + 1}.png",
                    "offset": {"x": index + 0.5, "y": 20},
                }
                for index in range(3)
            ],
        }
        (self.walk / "_frame_data.json").write_text(json.dumps(metadata), encoding="utf-8")
        audio = {"version": 1, "animation_fps": 8, "clips": [{"file": "step.wav", "placement_frame": 1}]}
        (self.walk / "_audio_timeline.json").write_text(json.dumps(audio), encoding="utf-8")
        (self.walk / "step.wav").write_bytes(b"test audio")
        source_before = [path.read_bytes() for path in sorted(self.walk.glob("*.png"))]

        result = self.run_cli()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(source_before, [path.read_bytes() for path in sorted(self.walk.glob("*.png"))])
        self.assertEqual((self.output / "walk-e/_frame_data.json").read_text(), json.dumps(metadata))
        self.assertEqual((self.output / "walk-e/_audio_timeline.json").read_text(), json.dumps(audio))
        self.assertEqual((self.output / "walk-e/step.wav").read_bytes(), b"test audio")
        for name in [f"walk_{index + 1}.png" for index in range(3)]:
            source = calibration.read_image(self.walk / name)
            output = calibration.read_image(self.output / "walk-e" / name)
            self.assertTrue(np.array_equal(source[..., 3], output[..., 3]))
        report = json.loads((self.output / "calibration.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(report["reference"]), self.reference / "idle_1.png")
        self.assertEqual(report["method"], "local_palette")
        self.assertEqual(report["actions"][0]["target_rgb"], [[140, 120, 100]])
        middle = calibration.read_image(self.output / "walk-e/walk_2.png")
        np.testing.assert_array_equal(middle[10, 10], [100, 120, 140, 255])
        self.assertTrue((self.output / "preview.html").is_file())
        self.assertTrue((self.output / "calibration.json").is_file())
        preview_data = (self.output / "preview-data.js").read_text(encoding="utf-8")
        self.assertIn('"maxFrames":3', preview_data)
        self.assertIn('"reference"', preview_data)

    def test_one_reference_file_and_spatial_palette(self):
        # Identical source colors need separate upper and lower control points.
        ref = self.input / "reference.png"
        image = np.full((64, 32, 4), [100, 80, 60, 255], dtype=np.uint8)
        for name in self.walk.glob("*.png"):
            calibration.write_image(name, image)
        image[:32, :, 0] = 85
        image[32:, :, 0] = 115
        calibration.write_image(ref, image)
        self.reference = ref
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        frames = [calibration.read_image(f) for f in sorted((self.output / "walk-e").glob("*.png"))]
        self.assertEqual(len(frames), 3)
        self.assertLess(frames[0][6, 10, 0], 100)
        self.assertGreater(frames[0][-6, 10, 0], 100)
        np.testing.assert_array_equal(frames[0], frames[-1])
        data = (self.output / "preview-data.js").read_text(encoding="utf-8")
        reference = json.loads(data.split(" = ", 1)[1].rstrip(";\n"))["reference"]["frames"]
        self.assertEqual([frame["name"] for frame in reference], [ref.name])
        self.assertEqual(reference[0]["offset"]["y"], 32)

    def test_16_bit_rgb_and_transparent_payload(self):
        source = np.full((12, 20, 4), [10000, 20000, 30000, 65535], dtype=np.uint16)
        source[0, :, 3] = 0
        for name in self.walk.glob("*.png"):
            calibration.write_image(name, source)
        ref = self.reference / "ref.png"
        calibration.write_image(ref, source[:, :, :3] + 1000)
        calibration.calibrate(self.input, ref, self.output, 1, 8, set())
        result = calibration.read_image(self.output / "walk-e/walk_1.png")
        self.assertEqual(result.dtype, np.uint16)
        np.testing.assert_array_equal(result[0], source[0])
        np.testing.assert_array_equal(result[1:, :, :3], source[1:, :, :3] + 1000)

    def test_default_runs_create_separate_directories_and_export_current_result(self):
        first_run = self.run_cli("--strength", "0", use_default_output=True)
        self.assertEqual(first_run.returncode, 0, first_run.stderr)
        first_output = self.input / "color-calibrated"
        original_frame = self.walk / "walk_1.png"
        first_frame = first_output / "walk-e" / original_frame.name
        first_bytes = first_frame.read_bytes()

        second_run = self.run_cli(use_default_output=True)
        self.assertEqual(second_run.returncode, 0, second_run.stderr)
        output_line = next(line for line in second_run.stdout.splitlines() if line.startswith("Output: "))
        second_output = Path(output_line.removeprefix("Output: "))
        self.assertEqual(second_output, self.input / "color-calibrated-2")
        self.assertIn(f"Preview: {second_output / 'preview.html'}", second_run.stdout)
        self.assertEqual(first_frame.read_bytes(), first_bytes)
        calibrated_frame = second_output / "walk-e" / original_frame.name
        self.assertFalse(
            np.array_equal(calibration.read_image(original_frame), calibration.read_image(calibrated_frame))
        )

        project = self.root / "Godot 项目"
        project.mkdir()
        (project / "project.godot").write_text("config_version=5\n", encoding="utf-8")
        exporter = SKILL_ROOT.parent / "gam-export" / "scripts" / "generate.py"
        export_run = subprocess.run(
            [sys.executable, str(exporter), str(second_output), "deer", "--project", str(project)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(export_run.returncode, 0, export_run.stderr)
        self.assertIn("Exported 1 animations", export_run.stdout)
        exported_frame = project / "ArtAssets" / "deer" / "walk-e" / original_frame.name
        self.assertEqual(exported_frame.read_bytes(), calibrated_frame.read_bytes())

    def test_default_output_is_inside_single_action_directory(self):
        output = calibration.calibrate(self.walk, self.reference, None, 1, 8, set())
        self.assertEqual(output, self.walk / "color-calibrated")
        self.assertTrue((output / "walk-e" / "walk_1.png").is_file())
        self.assertTrue((output / "preview.html").is_file())

    def test_skip_and_zero_strength_leave_pixels_unchanged(self):
        for extra in [("--skip", "walk-e"), ("--strength", "0")]:
            with self.subTest(extra=extra):
                output = self.root / f"output-{len(extra)}-{extra[0].replace('--', '')}"
                calibration.calibrate(
                    self.input, self.reference, output, 0 if extra[0] == "--strength" else 1, 8, {"walk-e"}
                )
                for name in [f"walk_{index + 1}.png" for index in range(3)]:
                    self.assertTrue(
                        np.array_equal(
                            calibration.read_image(self.walk / name),
                            calibration.read_image(output / "walk-e" / name),
                        )
                    )

    def test_existing_output_and_invisible_reference_fail_without_changes(self):
        self.output.mkdir()
        marker = self.output / "keep.txt"
        marker.write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "already exists"):
            calibration.calibrate(self.input, self.reference, self.output, 1, 8, set())
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

        invisible_output = self.root / "invisible-output"
        for path in self.reference.glob("*.png"):
            self.make_frame(path, (100, 120, 140), transparent=True)
        with self.assertRaisesRegex(ValueError, "no visible pixels"):
            calibration.calibrate(self.input, self.reference, invisible_output, 1, 8, set())
        self.assertFalse(invisible_output.exists())

    def test_natural_order_and_help(self):
        for name in ["frame_10.png", "frame_2.png", "frame_1.png"]:
            self.make_frame(self.walk / name, (40, 60, 80))
        action = calibration.load_action(self.walk)
        self.assertEqual(action["frames"][:3], ["frame_1.png", "frame_2.png", "frame_10.png"])
        result = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0)
        self.assertIn("--reference", result.stdout)


if __name__ == "__main__":
    unittest.main()
