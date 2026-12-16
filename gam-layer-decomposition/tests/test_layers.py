import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import layers


def layer_png(color, size=(20, 20)):
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, "PNG")
    return buf.getvalue()


def split_folder(folder):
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
    (folder / "summary.json").write_text(json.dumps(summary))


class LayerSplitTests(unittest.TestCase):
    def test_split_via_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "原 帧.png"
            Image.new("RGB", (80, 60)).save(src)
            folder = Path(tmp) / "split"
            entry = Path(tmp) / "gam-agent"
            entry.write_text("#!/bin/sh\n")

            def fake_run(command, **kwargs):
                self.assertEqual(
                    command[1:],
                    ["layer", "split", "--image", str(src), "--out", str(folder), "--prompt", "只拆两层"],
                )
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


class ClientRestoreTests(unittest.TestCase):
    def test_restore_delegates_to_gam_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "frame.png"
            folder = Path(tmp) / "split"
            out = Path(tmp) / "aligned"
            entry = Path(tmp) / "gam-agent"
            src.write_bytes(b"source")
            folder.mkdir()
            entry.write_text("#!/bin/sh\n")

            def fake_run(command, **kwargs):
                self.assertEqual(
                    command[1:],
                    ["layer", "restore", str(src), "--layers", str(folder), "--out", str(out), "--box-only"],
                )
                out.mkdir()
                (out / "layer-01.png").write_bytes(b"layer")
                (out / "foreground.png").write_bytes(b"foreground")
                report = {
                    "size": [80, 60],
                    "layers": [{"status": "box_only", "file": "layer-01.png", "z_index": 1}],
                }
                (out / "report.json").write_text(json.dumps(report))
                receipt = {"ok": True, "data": {"report_path": str(out / "report.json")}}
                return subprocess.CompletedProcess(command, 0, json.dumps(receipt), "")

            with (
                patch.object(layers, "agent_entry", return_value=entry),
                patch.object(layers.subprocess, "run", side_effect=fake_run) as run,
            ):
                report = layers.restore(src, folder, out, refine=False)

            run.assert_called_once()
            self.assertEqual(report["report_path"], str(out / "report.json"))
            self.assertFalse(hasattr(layers, "calibrate"))

    def test_restore_cli_failure_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            entry = Path(tmp) / "gam-agent"
            entry.write_text("#!/bin/sh\n")
            receipt = {"ok": False, "error": {"code": "INVALID_REQUEST", "message": "Source frame hash mismatch"}}
            completed = subprocess.CompletedProcess([], 1, json.dumps(receipt), "")
            with (
                patch.object(layers, "agent_entry", return_value=entry),
                patch.object(layers.subprocess, "run", return_value=completed),
                self.assertRaisesRegex(ValueError, "hash mismatch"),
            ):
                layers.restore(Path(tmp) / "frame.png", Path(tmp) / "split", Path(tmp) / "out")

    def test_restore_rejects_incomplete_output_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            entry = Path(tmp) / "gam-agent"
            entry.write_text("#!/bin/sh\n")
            out = Path(tmp) / "out"

            def fake_run(command, **kwargs):
                out.mkdir()
                (out / "report.json").write_text(json.dumps({"layers": [{"status": "refined"}]}))
                return subprocess.CompletedProcess(command, 0, json.dumps({"ok": True, "data": {}}), "")

            with (
                patch.object(layers, "agent_entry", return_value=entry),
                patch.object(layers.subprocess, "run", side_effect=fake_run),
                self.assertRaisesRegex(ValueError, "report"),
            ):
                layers.restore(Path(tmp) / "frame.png", Path(tmp) / "split", out)

    def test_restore_requires_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            entry = Path(tmp) / "gam-agent"
            entry.write_text("#!/bin/sh\n")
            completed = subprocess.CompletedProcess([], 0, json.dumps({"ok": True, "data": {}}), "")
            with (
                patch.object(layers, "agent_entry", return_value=entry),
                patch.object(layers.subprocess, "run", return_value=completed),
                self.assertRaisesRegex(ValueError, "report.json"),
            ):
                layers.restore(Path(tmp) / "frame.png", Path(tmp) / "split", Path(tmp) / "out")


if __name__ == "__main__":
    unittest.main()
