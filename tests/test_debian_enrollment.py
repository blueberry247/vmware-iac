import os
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
enroll = runpy.run_path(str(ROOT / "scripts/enroll-debian-admin.py"))["enroll"]


class EnrollmentTest(unittest.TestCase):
    @patch("subprocess.run")
    def test_secret_only_on_stdin_for_new_guest(self, run):
        run.side_effect = [SimpleNamespace(stdout=b"locked\n"), SimpleNamespace(stdout=b"")]
        with patch.dict(os.environ, DEBIAN_ADMIN_PASSWORD="test value!"):
            enroll("192.168.1.20", ["ssh", "controller"])
            self.assertNotIn("DEBIAN_ADMIN_PASSWORD", os.environ)
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            self.assertNotIn("test value!", str(call.args))
            self.assertIn("StrictHostKeyChecking=yes", str(call.args))
            self.assertIn("bardfox@192.168.1.20", str(call.args))
        self.assertIn("enroll-bradfox", str(run.call_args.args))
        self.assertEqual(run.call_args.kwargs["input"], b"test value!\n")

    @patch("subprocess.run")
    def test_no_password_reset(self, run):
        run.return_value.stdout = b"done\n"
        with patch.dict(os.environ, DEBIAN_ADMIN_PASSWORD="new value"):
            enroll("192.168.1.20", ["ssh", "controller"])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.kwargs["input"], b"")

    @patch("subprocess.run")
    def test_invalid_password_fails_before_ssh(self, run):
        for value in ("", "$(DEBIAN_ADMIN_PASSWORD)", "one\nanother", "one\rtwo"):
            with patch.dict(os.environ, DEBIAN_ADMIN_PASSWORD=value), self.assertRaises(ValueError):
                enroll("192.168.1.20", ["ssh", "controller"])
        run.assert_not_called()

    @patch("subprocess.run")
    def test_unknown_guest_never_receives_password(self, run):
        run.return_value.stdout = b"unknown\n"
        with patch.dict(os.environ, DEBIAN_ADMIN_PASSWORD="example"), self.assertRaises(RuntimeError):
            enroll("192.168.1.20", ["ssh", "controller"])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.kwargs["input"], b"")

    def test_password_only_mapped_in_debian_step(self):
        text = (ROOT / "pipelines/provision-postdeploy-stage.yml").read_text()
        steps = [step for step in text.split("    - task:") if "$(DEBIAN_ADMIN_PASSWORD)" in step]
        self.assertEqual(len(steps), 1)
        self.assertIn("enroll-debian-admin.py", steps[0])
        self.assertIn("Debian 13", steps[0])
        self.assertNotIn("LAB_VAULT", text)
