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

    def test_debian_jira_comment_links_to_vm_secret_without_credentials(self):
        env = {
            'JIRA_BASE_URL': 'https://example.atlassian.net', 'JIRA_EMAIL': 'test@example.org',
            'JIRA_API_TOKEN': 'fake-token', 'JIRA_ISSUE_KEY': 'IT-100',
            'VM_NAME_PARAMETER': 'TF-VM-102', 'VM_HOSTNAME': 'different-hostname',
            'PROVISIONED_VM_IP': '192.168.1.93', 'VM_OS': 'Debian 13',
            'VAULT_TENANT_ID': '11111111-1111-1111-1111-111111111111',
            'VAULT_SUBSCRIPTION_ID': '22222222-2222-2222-2222-222222222222',
            'PASSWORD': 'fake-password',
        }
        with patch.dict('os.environ', env, clear=True), patch('urllib.request.urlopen') as send:
            send.return_value.__enter__.return_value.status = 201
            self.assertEqual(self.comment.main(), 0)
            body = send.call_args.args[0].data.decode()
        self.assertNotIn('fake-password', body)
        self.assertNotIn('fake-token', body)
        nodes = [p['content'][0] for p in json.loads(body)['body']['content']]
        self.assertIn('Username: labadmin', [n['text'] for n in nodes])
        self.assertIn('ssh labadmin@192.168.1.93', [n['text'] for n in nodes])
        links = [m['attrs']['href'] for n in nodes for m in n.get('marks', []) if m['type'] == 'link']
        vault = (
            f"https://portal.azure.com/#@{env['VAULT_TENANT_ID']}/resource/"
            f"subscriptions/{env['VAULT_SUBSCRIPTION_ID']}/resourceGroups/rg-terraform-state/"
            "providers/Microsoft.KeyVault/vaults/kv-vmware-debian-247/secrets"
        )
        self.assertEqual(links, [f'{vault}/labadmin-tf-vm-102', vault])

    def test_refuse_invalid_debian_link_or_command(self):
        for name, ip, tenant in [('bad/name', '192.168.1.2', '1' * 32),
                                 ('VM-1', '192.168.1.2; bad', '1' * 32),
                                 ('VM-1', '192.168.1.2', '')]:
            with self.assertRaises(ValueError):
                self.comment.build_comment(name, 'host', ip, vm_os='Debian 13',
                                           tenant_id=tenant, subscription_id='2' * 32)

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
