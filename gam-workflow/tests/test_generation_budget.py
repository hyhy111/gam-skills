import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "generation_budget.py"

FAKE_CLI = """\
import json
import sys
from pathlib import Path

operation, kind, request_flag, request_path, id_flag, request_id = sys.argv[1:]
assert (operation, request_flag, id_flag) == ("generation", "--request-json", "--request-id")
payload = json.loads(Path(request_path).read_text(encoding="utf-8"))
assert kind != "image" or payload["count"] == 1
print(json.dumps({"kind": kind, "request_id": request_id}))
sys.exit(7 if payload.get("fail") else 0)
"""


class GenerationBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="无人值守")
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.run_dir = root / "任务账本"
        self.request = root / "图像 请求.json"
        self.request.write_text('{"prompt": "角色"}', encoding="utf-8")
        self.fake_cli = root / "fake_cli.py"
        self.fake_cli.write_text(FAKE_CLI, encoding="utf-8")

    def run_budget(self, command, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), command, str(self.run_dir), *map(str, args)],
            capture_output=True,
            text=True,
            check=False,
        )

    def initialize(self, max_images=1, max_videos=1):
        result = self.run_budget("init", "--max-images", max_images, "--max-videos", max_videos)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["image"]["max"], max_images)

    def submit(self, kind):
        return self.run_budget("submit", kind, "--request-json", self.request, "--cli", sys.executable, self.fake_cli)

    def status(self):
        result = self.run_budget("status")
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_limits_are_separate_and_an_existing_run_cannot_be_reinitialized(self):
        self.initialize()
        image = self.submit("image")
        video = self.submit("video")
        for kind, result in (("image", image), ("video", video)):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["request_id"], self.status()[kind]["request_ids"][0])
            blocked = self.submit(kind)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("task limit reached", blocked.stderr)
            self.assertFalse(blocked.stdout)
        self.assertNotEqual(self.run_budget("init", "--max-images", 5, "--max-videos", 5).returncode, 0)
        self.assertEqual(self.status()["image"]["max"], 1)

    def test_a_failed_dispatch_still_uses_its_slot_and_zero_disables_generation(self):
        self.initialize(max_videos=0)
        self.request.write_text('{"fail": true}', encoding="utf-8")
        failed = self.submit("image")
        self.assertEqual(failed.returncode, 7)
        self.assertEqual(self.status()["image"]["used"], 1)
        for kind in ("image", "video"):
            blocked = self.submit(kind)
            self.assertIn("task limit reached", blocked.stderr)
            self.assertFalse(blocked.stdout)

    def test_batch_image_requests_are_rejected_without_dispatch(self):
        self.initialize()
        self.request.write_text('{"count": 2}', encoding="utf-8")
        blocked = self.submit("image")
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("exactly one image", blocked.stderr)
        self.assertFalse(blocked.stdout)
        self.assertEqual(self.status()["image"]["used"], 0)

    def test_concurrent_submissions_cannot_use_the_same_slot(self):
        self.initialize(max_images=2, max_videos=0)
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(self.submit, ["image"] * 5))
        dispatched = [json.loads(result.stdout)["request_id"] for result in results if result.returncode == 0]
        self.assertEqual(len(dispatched), 2)
        self.assertEqual(sorted(dispatched), sorted(self.status()["image"]["request_ids"]))


if __name__ == "__main__":
    unittest.main()
