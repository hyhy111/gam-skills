import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("gam_export", Path(__file__).resolve().parents[1] / "scripts/generate.py")
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.action = self.root / "attack"
        self.action.mkdir()
        for name in ("frame_10.png", "frame_2.png", "frame_1.png"):
            (self.action / name).touch()

    def export(self, *flags):
        self.project = self.root / "Game 项目"
        self.project.mkdir(exist_ok=True)
        (self.project / "project.godot").touch()
        return subprocess.run(
            [sys.executable, generator.__file__, self.action, "hero", "--project", self.project, *flags],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_output_overwrite_preserves_modified_scripts_and_uids(self):
        self.assertEqual(self.export().returncode, 0)
        script = self.project / "Scripts/sprite_animator.gd"
        uid = script.with_suffix(".gd.uid")
        original = script.read_bytes()
        modified = original + b"\n# local change\n"
        script.write_bytes(modified)
        uid.write_text("uid://custom")
        copied = self.project / "ArtAssets/hero/frame_1.png"
        copied.write_bytes(b"old")
        self.assertNotEqual(self.export("--overwrite-scripts").returncode, 0)
        self.assertEqual(self.export("--yes").returncode, 0)
        self.assertEqual(copied.read_bytes(), b"")
        self.assertEqual(script.read_bytes(), modified)
        self.assertEqual(uid.read_text(), "uid://custom")
        self.assertEqual(self.export("--yes", "--overwrite-scripts").returncode, 0)
        self.assertEqual(script.read_bytes(), original)
        self.assertEqual(uid.read_text(), "uid://custom")

    def test_script_checks_precede_output_even_with_yes(self):
        for flags in [("--skip-scripts",), ("--yes", "--skip-scripts")]:
            self.assertNotEqual(self.export(*flags).returncode, 0)
            self.assertFalse((self.project / "ArtAssets").exists())
        scripts = self.project / "Scripts"
        scripts.mkdir()
        for name, _, _ in generator.SCRIPT_TARGETS:
            (scripts / name).write_text("# audio_events _trigger_audio")
        for flags in [("--yes",), ("--yes", "--skip-scripts"), ("--overwrite-scripts", "--skip-scripts")]:
            self.assertNotEqual(self.export(*flags).returncode, 0)
            self.assertFalse((self.project / "ArtAssets").exists())
        self.assertEqual(self.export("--overwrite-scripts").returncode, 0)
        self.assertEqual(self.export("--yes", "--skip-scripts").returncode, 0)

    def test_per_action_fps_takes_precedence_and_is_copied(self):
        batch = self.root / "batch"
        batch.mkdir()
        for name, fps in (("Idle", 6), ("Walk", 10), ("Attack", 15)):
            folder = batch / name
            folder.mkdir()
            (folder / "001.png").touch()
            (folder / "_animation.json").write_text(json.dumps({"version": 1, "animation_fps": fps}))
        (batch / "Walk/_audio_timeline.json").write_text(json.dumps({"version": 1, "animation_fps": 30, "clips": []}))
        (batch / "Idle/_frame_data.json").write_text(
            json.dumps({"frames": [{"frame_index": 0, "output_name": "001.png"}]})
        )
        self.action = batch
        result = self.export("--fps", "24")
        self.assertEqual(result.returncode, 0, result.stderr)
        scene = (self.project / "Scenes/Animator/hero.tscn").read_text()
        for name, fps in (("Idle", 6), ("Walk", 10), ("Attack", 15)):
            self.assertIn(f'"name": &"{name}",\n"speed": {fps}.0', scene)
            copied = self.project / "ArtAssets/hero" / name / "_animation.json"
            self.assertEqual(copied.read_bytes(), (batch / name / "_animation.json").read_bytes())

    def test_invalid_animation_metadata_is_not_silently_replaced_with_global_fps(self):
        for value in (0, -1, True, None, "fast"):
            (self.action / "_animation.json").write_text(json.dumps({"version": 1, "animation_fps": value}))
            with self.assertRaisesRegex(ValueError, "Invalid animation FPS"):
                generator.discover_animations(str(self.action), 12)

    def test_single_action_and_natural_order(self):
        animation = generator.discover_animations(str(self.action), 12)[0]
        self.assertEqual([f["filename"] for f in animation["frames"]], ["frame_1.png", "frame_2.png", "frame_10.png"])
        self.assertEqual(animation["fps"], 12)
        self.assertFalse(animation["loop"])
        self.assertEqual(animation["frames"][0]["offset"], {"x": 0, "y": 0})

    def test_exported_audio_index_and_fps(self):
        (self.action / "sound.wav").touch()
        (self.action / "_audio_timeline.json").write_text(
            json.dumps(
                {
                    "version": 1,
                    "animation_fps": 24,
                    "clips": [{"file": "sound.wav", "placement_frame": 1, "source_placement_frame": 99}],
                }
            )
        )
        animation = generator.discover_animations(str(self.root))[0]
        self.assertEqual(animation["fps"], 24)
        self.assertEqual(animation["audio_clips"][0]["placement_frame"], 1)
        animation["res_directory"] = "ArtAssets/attack"
        filename = generator.generate_tres(animation, "test", str(self.root / "resources"))
        text = (self.root / "resources" / filename).read_text()
        self.assertIn('"frame": 1', text)
        self.assertIn("res://ArtAssets/attack/sound.wav", text)
        self.assertNotIn("uid=", text)

    def test_invalid_audio_fails(self):
        (self.action / "_audio_timeline.json").write_text(
            json.dumps({"version": 1, "clips": [{"file": "missing.wav", "placement_frame": 3}]})
        )
        with self.assertRaisesRegex(ValueError, "outside exported"):
            generator.discover_animations(str(self.root))

    def test_missing_frame_fails(self):
        (self.action / "_frame_data.json").write_text(
            json.dumps({"frames": [{"frame_index": 1, "output_name": "missing.png"}]})
        )
        with self.assertRaisesRegex(ValueError, "Missing or unsafe"):
            generator.discover_animations(str(self.root))

    def test_offset_indices_use_exported_positions(self):
        (self.action / "_frame_data.json").write_text(
            json.dumps({"frames": [{"frame_index": 5, "output_name": "frame_1.png", "offset": {"x": 10, "y": 20}}]})
        )
        frame = generator.discover_animations(str(self.root))[0]["frames"][0]
        self.assertEqual(frame["index"], 0)
        self.assertEqual(frame["offset"], {"x": 10, "y": 20})

    def test_path_escape_fails(self):
        (self.root / "sound.wav").touch()
        (self.action / "_audio_timeline.json").write_text(
            json.dumps({"version": 1, "clips": [{"file": "../sound.wav", "placement_frame": 0}]})
        )
        with self.assertRaisesRegex(ValueError, "unsafe"):
            generator.discover_animations(str(self.root))


if __name__ == "__main__":
    unittest.main()
