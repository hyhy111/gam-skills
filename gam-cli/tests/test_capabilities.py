import importlib.util
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "capabilities", Path(__file__).resolve().parents[1] / "scripts" / "capabilities.py"
)
caps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(caps)


class CapabilityTests(unittest.TestCase):
    def check(self, help_by_command):
        def run(args, **kwargs):
            self.assertEqual(args[-1], "--help")
            help_text = help_by_command.get(" ".join(args[1:-1]))
            return subprocess.CompletedProcess(args, 0 if help_text else 2, (help_text or "").encode())

        with patch.object(subprocess, "run", side_effect=run):
            return caps.probe(["gam-agent"], caps.REQUIRED)

    def test_older_cli_preserves_available_local_commands(self):
        result = self.check(
            {
                "batch-trim": "usage: gam-agent batch-trim --mode --projects",
                "generation permission": "usage: gam-agent generation permission",
                "generation video": "usage: gam-agent generation video --request-json --request-id",
                "draft patch": "usage: gam-agent draft patch --kind --patch-json",
            }
        )
        self.assertTrue(result["trim"]["supported"])
        self.assertEqual(result["model"]["fallback"], "use_fallback_background")
        self.assertIn("batch-trim --preview", result["calibrate"]["missing"])
        self.assertEqual(result["video"]["missing"], ["generation video --expected-source"])
        self.assertEqual(result["quote"]["fallback"], "pause_platform_submission")
        self.assertEqual(result["concurrency"]["fallback"], "one_at_a_time")
        self.assertEqual(result["resize"]["fallback"], "apply_in_image_editor")
        self.assertEqual(result["draft"]["fallback"], "patch_json")
        self.assertFalse(result["restore"]["supported"])
        self.assertFalse(result["split"]["supported"])

    def test_prompt_check_requires_local_loading_and_preserves_image_submission(self):
        result = self.check(
            {
                "model status": "usage: gam-agent model status",
                "generation permission": "usage: gam-agent generation permission",
                "generation image": "usage: gam-agent generation image --request-json --request-id --expected-source",
            }
        )
        self.assertEqual(result["model"]["missing"], ["model status --load-local"])
        self.assertTrue(result["image"]["supported"])

    def test_new_cli_detects_each_flag_and_does_not_accept_prefixes(self):
        commands = {}
        for group in caps.REQUIRED.values():
            for cmd, opts in group.items():
                commands[cmd] = commands.get(cmd, "gam-agent " + cmd) + " " + " ".join(opts)
        self.assertTrue(all(v["supported"] for v in self.check(commands).values()))
        commands["batch-trim"] = commands["batch-trim"].replace("--preview", "--preview-only")
        self.assertFalse(self.check(commands)["calibrate"]["supported"])


if __name__ == "__main__":
    unittest.main()
