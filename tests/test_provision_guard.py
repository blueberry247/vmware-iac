import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


class ProvisionGuard(unittest.TestCase):
    def check_plan(self, actions, drift=False, name="DEB-TEST"):
        script = Path(__file__).parents[1] / "scripts" / "provision-plan.sh"
        code = script.read_text().split("terraform show -json tfplan | python3 -c '", 1)[1].split("\n'", 1)[0]
        vm = {"mode": "managed", "address": "module.vm.vsphere_virtual_machine.vm",
              "change": {"actions": actions, "after": {"name": name}}}
        plan = {"resource_changes": [vm], "resource_drift": [{"mode": "managed"}] if drift else []}
        return subprocess.run([sys.executable, "-c", code], text=True, capture_output=True,
                              input=json.dumps(plan), env=dict(os.environ, TF_VAR_vm_name="DEB-TEST"))

    def test_only_requested_create(self):
        result = self.check_plan(["create"])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_stale_vm(self):
        self.assertIn("Provisioning blocked", self.check_plan(["create"], drift=True).stderr)

    def test_wrong_vm(self):
        self.assertIn("Provisioning blocked", self.check_plan(["create"], name="ANSIBLE-01").stderr)

    def test_updates_and_replacements(self):
        for actions in (["delete"], ["update"], ["delete", "create"]):
            self.assertIn("Provisioning blocked", self.check_plan(actions).stderr)
