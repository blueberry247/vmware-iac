import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class EnrollmentTest(unittest.TestCase):
    def setUp(self):
        class NotFound(Exception):
            pass
        modules = {
            "azure.core.exceptions": SimpleNamespace(ResourceNotFoundError=NotFound),
            "azure.identity": SimpleNamespace(AzureCliCredential=Mock()),
            "azure.keyvault.secrets": SimpleNamespace(SecretClient=Mock()),
        }
        with patch.dict("sys.modules", modules):
            self.enroll = runpy.run_path(str(Path(__file__).parents[1] / "scripts/enroll-debian-admin.py"))["enroll"]
        self.vault = Mock()
        self.uuid = "264ac301-22ad-4084-a633-f70625a11b61"
        self.vault.get_secret.side_effect = NotFound()
        self.vault.set_secret.side_effect = lambda name, value, tags: SimpleNamespace(value=value)

    def invoke(self):
        self.enroll(self.vault, "VM-TEST", self.uuid, "192.168.1.20", ["ssh", "controller"])

    @patch("subprocess.run")
    def test_initial_password_only_on_stdin(self, run):
        run.side_effect = [SimpleNamespace(stdout=b"locked\n"), SimpleNamespace(stdout=b"")]
        self.invoke()
        name, password = self.vault.set_secret.call_args.args
        self.assertEqual(name, "labadmin-vm-test")
        self.assertEqual(self.vault.set_secret.call_args.kwargs["tags"]["vm-uuid"], self.uuid)
        self.assertNotIn(password, str(run.call_args.args))
        self.assertEqual(run.call_args.kwargs["input"], (password + "\n").encode())

    @patch("subprocess.run")
    def test_no_password_reset(self, run):
        self.vault.get_secret.side_effect = None
        self.vault.get_secret.return_value.properties.tags = {"vm-uuid": self.uuid}
        run.return_value.stdout = b"done\n"
        self.invoke()
        self.vault.set_secret.assert_not_called()
        self.assertEqual(run.call_count, 1)

    @patch("subprocess.run")
    def test_missing_secret_on_existing_guest(self, run):
        run.return_value.stdout = b"done\n"
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.vault.set_secret.assert_not_called()

    @patch("subprocess.run")
    def test_retry_uses_saved_password(self, run):
        self.vault.get_secret.side_effect = None
        self.vault.get_secret.return_value.properties.tags = {"vm-uuid": self.uuid}
        self.vault.get_secret.return_value.value = "a" * 32
        run.side_effect = [SimpleNamespace(stdout=b"locked\n"), SimpleNamespace(stdout=b"")]
        self.invoke()
        self.vault.set_secret.assert_not_called()
        self.assertEqual(run.call_args.kwargs["input"], b"a" * 32 + b"\n")
