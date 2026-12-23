"""Small offline checks; run from the extracted package root."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ProvisioningRefactorTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            'provision_jira_comment', ROOT / 'scripts/provision-jira-comment.py'
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.comment = module

    def test_jira_document_format(self):
        payload = self.comment.build_comment('TF-VM-040', 'tf-vm-040', '192.168.1.237',
                                             vm_os='Windows Server 2022')
        self.assertEqual(payload['body']['type'], 'doc')
        paragraphs = [p['content'][0]['text'] for p in payload['body']['content']]
        self.assertEqual(paragraphs, [
            'VM provisioning completed successfully.',
            'VM Name: TF-VM-040',
            'Hostname: tf-vm-040',
            'IP Address: 192.168.1.237',
            'Provisioned automatically by Azure DevOps / Terraform.',
        ])

    def test_debian_jira_comment_has_login_without_vault_or_password(self):
        env = {
            'JIRA_BASE_URL': 'https://example.atlassian.net', 'JIRA_EMAIL': 'test@example.org',
            'JIRA_API_TOKEN': 'fake-token', 'JIRA_ISSUE_KEY': 'IT-100',
            'VM_NAME_PARAMETER': 'TF-VM-102', 'VM_HOSTNAME': 'different-hostname',
            'PROVISIONED_VM_IP': '192.168.1.93', 'VM_OS': 'Debian 13',
            'DEBIAN_ADMIN_PASSWORD': 'fake-password',
        }
        with patch.dict('os.environ', env, clear=True), patch('urllib.request.urlopen') as send:
            send.return_value.__enter__.return_value.status = 201
            self.assertEqual(self.comment.main(), 0)
            body = send.call_args.args[0].data.decode()
        self.assertNotIn('fake-password', body)
        self.assertNotIn('fake-token', body)
        nodes = [p['content'][0] for p in json.loads(body)['body']['content']]
        self.assertIn('Username: bradfox', [n['text'] for n in nodes])
        self.assertIn('ssh bradfox@192.168.1.93', [n['text'] for n in nodes])
        self.assertNotIn('vault', body.lower())
        self.assertNotIn('href', body)

    def test_refuse_invalid_debian_command(self):
        with self.assertRaises(ValueError):
            self.comment.build_comment('VM-1', 'host', '192.168.1.2; bad', vm_os='Debian 13')

    def test_debian_stays_strict_about_host_keys(self):
        for filename in ('provision-register-debian-host-key.sh', 'provision-debian-ready.sh'):
            source = (ROOT / 'scripts' / filename).read_text()
            self.assertIn('StrictHostKeyChecking=yes', source)
        self.assertIn('flock -x', (ROOT / 'scripts/provision-register-debian-host-key.sh').read_text())

    def test_approved_encrypted_plan_still_used(self):
        plan = (ROOT / 'scripts/provision-plan.sh').read_text()
        apply = (ROOT / 'scripts/provision-apply.sh').read_text()
        self.assertIn('-detailed-exitcode', plan)
        self.assertIn('--cipher-algo AES256', plan)
        self.assertIn('tfplan.gpg', plan)
        self.assertIn('"$PLAN_ARTIFACT_FILE"', apply)
        self.assertIn('terraform apply', apply)
        self.assertIn('tfplan', apply)
        self.assertIn("'VMware-Production'", (ROOT / 'pipelines/provision-apply-stage.yml').read_text())

    def test_noop_path_preserved(self):
        data = (ROOT / 'pipelines/provision-postdeploy-stage.yml').read_text()
        self.assertIn("eq(dependencies.Apply.result, 'Skipped')", data)
        self.assertIn("eq(dependencies.Apply.result, 'Succeeded')", data)
        self.assertIn('TerraformPlan.terraformPlan.changesDetected', data)


if __name__ == '__main__':
    unittest.main()
