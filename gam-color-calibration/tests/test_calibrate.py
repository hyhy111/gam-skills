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
        reference_stats = calibration.action_statistics(calibration.load_action(self.reference))
        output_stats = calibration.action_statistics(calibration.load_action(self.output / "walk-e"))
        self.assertLess(np.linalg.norm(output_stats[0] - reference_stats[0]), 1.0)
        self.assertLess(float(np.abs(output_stats[1] - reference_stats[1]).mean()), 0.2)
        self.assertTrue((self.output / "preview.html").is_file())
        self.assertTrue((self.output / "calibration.json").is_file())
        preview_data = (self.output / "preview-data.js").read_text(encoding="utf-8")
        self.assertIn('"maxFrames":3', preview_data)
        self.assertIn('"reference"', preview_data)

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
