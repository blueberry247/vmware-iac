import runpy
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock, call
from uuid import UUID

module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/provision-windows.py"))
configure = module["configure"]
address = module["address"]


class WindowsDhcpTests(unittest.TestCase):
    def test_domain_restart_renews_lease(self):
        old, new = "192.168.1.99", "192.168.1.126"
        lookup = Mock(side_effect=[old, None, old, new, new])
        play = Mock(side_effect=["123456", subprocess.CalledProcessError(2, "ssh"), ""])
        self.assertEqual(configure(lookup, play, Mock()), new)
        self.assertEqual(play.call_args_list, [
            call("domain", old, ""), call("verify", old, "123456"), call("verify", new, "123456")])

    def test_existing_member_still_verified(self):
        ip = "192.168.1.12"
        play = Mock(return_value="")
        self.assertEqual(configure(lambda: ip, play, Mock()), ip)
        self.assertEqual(play.call_args_list, [call("domain", ip, ""), call("verify", ip, "")])

    def test_failed_join_is_not_repeated(self):
        play = Mock(side_effect=subprocess.CalledProcessError(2, "ssh"))
        with self.assertRaises(subprocess.CalledProcessError):
            configure(lambda: "192.168.1.12", play, Mock())
        play.assert_called_once()

    def test_guest_identity_and_address(self):
        identity = UUID(int=1)
        guest = {"hostName": "WIN-1.Blue.local", "toolsRunningStatus": "guestToolsRunning",
                 "ipAddress": "192.168.1.12"}
        doc = {"virtualMachines": [{"name": "WIN-1", "config": {"uuid": str(identity)}, "guest": guest}]}
        self.assertEqual(address(doc, identity, "WIN-1", "win-1"), guest["ipAddress"])
        with self.assertRaises(ValueError):
            address(doc, UUID(int=2), "WIN-1", "win-1")
        self.assertIsNone(address(doc, identity, "WIN-1", "old-name"))
        for ip in ("169.254.1.2", "fe80::1", "127.0.0.1", "", "8.8.8.8"):
            guest["ipAddress"] = ip
            self.assertIsNone(address(doc, identity, "WIN-1", "win-1"))
