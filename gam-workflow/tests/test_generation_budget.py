import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "generation_budget.py"
IMAGE = {"model": "pro", "ratio": "16:9", "resolution": "2K"}
VIDEO = {"model": "mini", "ratio": "16:9", "resolution": "720p", "duration": 4, "generate_audio": True}

FAKE_CLI = """\
import json, sys
from pathlib import Path

base = Path(__file__).parent
args = sys.argv[1:]
settings = json.loads((base / "settings").read_text())
if args == ["generation", "permission"]:
    data = {"enabled": settings.get("enabled", True), "supports_expected_source": settings.get("guard", True)}
elif args[:2] == ["credit", "quote"]:
    assert "--count" in args or "--generate-audio" in args
    data = {"total": settings.get("price", 2), "can_submit": settings.get("can_submit", True)}
else:
    request_id = args[-1]
    if args[:2] != ["ui", "request"]:
        assert args[0] == "generation" and args[2] == "--request-json"
        assert args[4:7] == ["--expected-source", settings.get("source", "forfuner-ai"), "--request-id"]
        payload = json.loads(Path(args[3]).read_text(encoding="utf-8"))
        assert args[1] != "image" or payload["count"] == 1
        (base / request_id).touch(exist_ok=False)
        if settings.get("fail"):
            sys.exit(7)
    if settings.get("unknown"):
        print(json.dumps({"ok": False, "operation": "generation.submit", "error": {"code":"SUBMISSION_UNKNOWN"}}))
        sys.exit(1)
    data = {"request_id": request_id, "persisted": True}
print(json.dumps({"ok": True, "operation": "generation.submit", "data": data}))
"""


class GenerationBudgetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="无人值守")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run_dir = self.root / "任务账本"
        self.fake_cli = self.root / "fake_cli.py"
        self.fake_cli.write_text(FAKE_CLI, encoding="utf-8")
        self.cli = ["--cli", sys.executable, self.fake_cli]
        self.settings()
        self.plan_file = self.root / "计划.json"
        self.request = self.root / "请求 文件.json"
        self.write(self.request, VIDEO)

    def write(self, path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def settings(self, **values):
        self.write(self.root / "settings", values)

    def run_budget(self, command, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), command, *map(str, args)],
            capture_output=True,
            text=True,
            check=False,
        )

    def initialize(self, credits=8, actions=("Idle", "Walk", "Attack"), images=0, source="forfuner-ai"):
        spec = {
            "source": source,
            "max_credits": credits,
            "videos": [dict(VIDEO, action=name, unit=2) for name in actions],
        }
        if images:
            spec["image"] = dict(IMAGE, unit=2, attempts=images)
        self.write(self.plan_file, spec)
        preview = self.run_budget("plan", self.plan_file)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        plan = json.loads(preview.stdout)
        self.write(self.plan_file, plan)
        result = self.run_budget("init", self.run_dir, "--plan", self.plan_file)
        self.assertEqual(result.returncode, 0, result.stderr)
        return plan

    def submit(self, action=None, retry=False):
        flags = ["--action", action] if action else []
        if retry:
            flags.append("--retry")
        return self.run_budget(
            "submit", self.run_dir, "video" if action else "image", "--request-json", self.request, *flags, *self.cli
        )

    def status(self):
        return json.loads(self.run_budget("status", self.run_dir).stdout)

    def test_equal_price_schedule_reserves_images_before_actions_and_retries(self):
        spec = {
            "source": "forfuner-ai",
            "image": dict(IMAGE, unit=2),
            "videos": [dict(VIDEO, action=name, unit=2) for name in ("Idle", "Walk", "Attack")],
        }
        for slots, expected in enumerate(([1, 1, 0], [1, 1, 1], [2, 1, 1], [2, 2, 1], [2, 2, 2]), start=2):
            with self.subTest(slots=slots):
                self.write(self.plan_file, dict(spec, max_credits=10 + 2 * slots))
                result = self.run_budget("plan", self.plan_file)
                self.assertEqual(result.returncode, 0, result.stderr)
                plan = json.loads(result.stdout)
                self.assertEqual(plan["image"]["attempts"], 5)
                self.assertEqual([item["attempts"] for item in plan["videos"]], expected)
                self.assertEqual(plan["total"], 10 + 2 * slots)

    def test_first_pass_then_per_action_retry_and_no_reinitialization(self):
        plan = self.initialize()
        self.assertEqual([v["attempts"] for v in plan["videos"]], [2, 1, 1])
        self.assertEqual(plan["total"], 8)
        self.assertNotEqual(self.submit("Attack").returncode, 0)
        self.assertNotEqual(self.submit("Other").returncode, 0)
        self.assertEqual(self.submit("Idle").returncode, 0)
        self.assertNotEqual(self.submit("Idle").returncode, 0)
        self.assertNotEqual(self.submit("Idle", True).returncode, 0)
        self.assertEqual(self.submit("Walk").returncode, 0)
        self.assertEqual(self.submit("Attack").returncode, 0)
        self.assertNotEqual(self.submit("Walk", True).returncode, 0)
        self.assertEqual(self.submit("Idle", True).returncode, 0)
        self.assertNotEqual(self.submit("Idle", True).returncode, 0)
        self.assertNotEqual(self.run_budget("init", self.run_dir, "--plan", self.plan_file).returncode, 0)
        self.assertEqual(self.status()["reserved_credits"], 8)
        self.assertEqual(self.status()["actions"]["Idle"]["used"], 2)

    def test_action_cannot_borrow_other_retries_even_with_remaining_funds(self):
        self.initialize(credits=100)
        for name in ("Idle", "Walk", "Attack"):
            self.assertEqual(self.submit(name).returncode, 0)
        self.assertEqual(self.submit("Idle", True).returncode, 0)
        self.assertNotEqual(self.submit("Idle", True).returncode, 0)
        self.assertEqual(self.status()["video"]["remaining"], 2)
        self.assertEqual(self.submit("Attack", True).returncode, 0)
        self.assertEqual(self.submit("Walk", True).returncode, 0)

    def test_image_reservation_before_video_and_batch_rejection(self):
        plan = self.initialize(credits=14, images=5)
        self.assertEqual([v["attempts"] for v in plan["videos"]], [1, 1, 0])
        self.assertEqual(self.status()["actions"]["Attack"], {"max": 0, "used": 0})
        self.write(self.request, dict(IMAGE, count=2))
        self.assertNotEqual(self.submit().returncode, 0)
        self.assertEqual(self.status()["image"]["used"], 0)
        self.write(self.request, IMAGE)
        for _ in range(5):
            self.assertEqual(self.submit().returncode, 0)
        self.assertNotEqual(self.submit().returncode, 0)
        self.assertEqual(self.status()["video"]["used"], 0)

    def test_invalid_plans_and_unapproved_legacy_limits(self):
        for spec in [
            {"image": dict(IMAGE, attempts=6)},
            {"videos": [dict(VIDEO, action="Idle", attempts=3)]},
            {"videos": [dict(VIDEO, action="Idle"), dict(VIDEO, action="idle")]},
        ]:
            self.write(self.plan_file, dict(spec, source="api-key"))
            self.assertNotEqual(self.run_budget("plan", self.plan_file).returncode, 0)
        self.run_dir.mkdir()
        self.write(self.run_dir / "limits.json", {"run_id": "old", "video": 6, "image": 5})
        (self.run_dir / "video-1").mkdir()
        self.assertEqual(self.status()["video"]["request_ids"], ["old-video-1"])
        self.assertNotEqual(self.submit("Idle").returncode, 0)

    def test_rejected_preflight_does_not_dispatch_or_reserve(self):
        self.initialize()
        for settings in [{"price": 3}, {"can_submit": False}, {"enabled": False}, {"guard": False}]:
            self.settings(**settings)
            self.assertNotEqual(self.submit("Idle").returncode, 0)
        self.settings()
        for item in [{"duration": 5}, {"generate_audio": False}, {"source": "api-key"}, {"model": "other"}]:
            self.write(self.request, dict(VIDEO, **item))
            self.assertNotEqual(self.submit("Idle").returncode, 0)
        self.assertEqual(self.status()["video"]["used"], 0)

    def test_failed_dispatch_consumes_slot_and_zero_disables_image(self):
        self.initialize()
        self.settings(fail=True)
        self.assertNotEqual(self.submit("Idle").returncode, 0)
        self.assertEqual(self.status()["video"]["used"], 1)
        self.assertNotEqual(self.submit("Walk").returncode, 0)
        self.assertNotEqual(self.submit().returncode, 0)

    def test_unknown_requires_original_request_lookup(self):
        self.initialize(actions=("Idle",))
        self.settings(unknown=True)
        self.assertNotEqual(self.submit("Idle").returncode, 0)
        (request_id,) = self.status()["pending"]
        lookup = ["reconcile", self.run_dir, "--request-id", request_id, *self.cli]
        self.assertNotEqual(self.run_budget(*lookup).returncode, 0)
        self.settings()
        self.assertNotEqual(self.submit("Idle", True).returncode, 0)
        self.assertEqual(self.run_budget(*lookup).returncode, 0)
        self.assertEqual(self.status()["video"]["used"], 1)
        self.assertEqual(self.submit("Idle", True).returncode, 0)

    def test_concurrent_submissions_cannot_take_retry_or_duplicate_slot(self):
        self.initialize(actions=("Idle",), source="api-key")
        self.settings(source="api-key", can_submit=False)
        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(self.submit, ["Idle"] * 5))
        self.assertEqual(sum(r.returncode == 0 for r in results), 1)
        self.assertEqual(self.status()["video"]["used"], 1)
        self.assertEqual(self.status()["reserved_credits"], 0)


if __name__ == "__main__":
    unittest.main()
