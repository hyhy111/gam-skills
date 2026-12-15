import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import layers


def layer_png(color, size=(20, 20)):
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, "PNG")
    return buf.getvalue()


def split_folder(folder, fmt="dict"):
    rows = [
        dict(file="layer-00.png", z_index=0, size="20x20", pixels=400),
        dict(
            file="layer-01.png",
            z_index=1,
            size="20x20",
            pixels=400,
            bounding_box={"normalized": [250, 250, 750, 750]},
        ),
    ]
    folder.mkdir(parents=True)
    (folder / "layer-00.png").write_bytes(layer_png("white"))
    (folder / "layer-01.png").write_bytes(layer_png((255, 0, 0, 128)))
    summary = {"usage": {"input_images": 1, "generated_images": 2}, "layers": rows}
    (folder / "summary.json").write_text(json.dumps(summary if fmt == "dict" else rows))


class LayerTests(unittest.TestCase):
    def test_coordinates(self):
        box = {"absolute": [20, 10, 60, 30], "normalized": [0, 0, 1000, 1000]}
        np.testing.assert_allclose(layers.bounds(box, (100, 50), (200, 150)), [[40, 30], [120, 90]])
        with self.assertRaises(ValueError):
            layers.bounds({"absolute": [10, 20, 5, 30]}, (100, 50), (200, 150))

    def test_registration(self):
        raw = Image.fromarray(np.random.default_rng(1).integers(0, 256, (140, 140), dtype=np.uint8)).convert("RGBA")
        ref = Image.new("L", (220, 220))
        ref.paste(raw.convert("L"), (40, 40))
        _, report = layers.calibrate(np.asarray(ref), raw, np.array([[42, 41], [182, 181]]))
        self.assertEqual(report["status"], "refined")
        np.testing.assert_allclose(report["corrected_box"], [40, 40, 180, 180], atol=0.2)

    def test_split_via_cli_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "原 帧.png"
            Image.new("RGB", (80, 60)).save(src)
            folder = Path(tmp) / "split"
            out = Path(tmp) / "aligned"
            entry = Path(tmp) / "gam-agent"
            entry.write_text("#!/bin/sh\n")

            def fake_run(command, **kwargs):
                self.assertIn("layer", command)
                self.assertIn("split", command)
                self.assertIn(str(src), command)
                split_folder(folder)
                receipt = {"ok": True, "data": {"billing": {"settled_credits": 90, "charged_credits": 0}}}
                return subprocess.CompletedProcess(command, 0, json.dumps(receipt), "")

            with (
                patch.object(layers, "agent_entry", return_value=entry),
                patch.object(layers.subprocess, "run", side_effect=fake_run) as run,
            ):
                layers.split(src, folder, "只拆两层")
            run.assert_called_once()
            request = layers.read(folder / "request.json")
            self.assertEqual(request["billing"]["settled_credits"], 90)
            self.assertIn("input_sha256", request)

            layers.restore(src, folder, out)
            with Image.open(out / "foreground.png") as im:
                self.assertEqual(im.getbbox(), (20, 15, 60, 45))
            with self.assertRaises(FileExistsError):
                layers.restore(src, folder, out)
            Image.new("RGB", (80, 60), "white").save(src)
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                layers.restore(src, folder, out)

    def test_split_cli_failure_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "frame.png"
            Image.new("RGB", (80, 60)).save(src)
            entry = Path(tmp) / "gam-agent"
            entry.write_text("#!/bin/sh\n")
            receipt = {"ok": False, "error": {"code": "CLI_GENERATION_DISABLED", "message": "disabled"}}
            completed = subprocess.CompletedProcess([], 1, json.dumps(receipt), "")
            with (
                patch.object(layers, "agent_entry", return_value=entry),
                patch.object(layers.subprocess, "run", return_value=completed),
                self.assertRaisesRegex(ValueError, "CLI_GENERATION_DISABLED"),
            ):
                layers.split(src, Path(tmp) / "split", "拆")

    def test_restore_accepts_legacy_list_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "frame.png"
            Image.new("RGB", (80, 60)).save(src)
            folder = Path(tmp) / "split"
            split_folder(folder, fmt="list")
            layers.restore(src, folder, Path(tmp) / "aligned")
            self.assertTrue((Path(tmp) / "aligned" / "foreground.png").is_file())


if __name__ == "__main__":
    unittest.main()
