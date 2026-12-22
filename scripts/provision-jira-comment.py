#!/usr/bin/env python3
"""Post provisioning details to Jira, with an Azure portal link for Debian."""
import base64
import ipaddress
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from uuid import UUID


def build_comment(vm_name: str, hostname: str, vm_ip: str, *, vm_os='',
                  tenant_id='', subscription_id='') -> dict:
    """Jira Cloud API v3 expects an Atlassian Document Format body."""
    lines = [
        'VM provisioning completed successfully.',
        f'VM Name: {vm_name}',
        f'Hostname: {hostname}',
        f'IP Address: {vm_ip}',
    ]
    def paragraph(text, marks=None):
        node = {'type': 'text', 'text': text}
        if marks:
            node['marks'] = marks
        return {'type': 'paragraph', 'content': [node]}

    content = [paragraph(line) for line in lines]
    if vm_os == 'Debian 13':
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,62}', vm_name):
            raise ValueError('Invalid VM name for Key Vault')
        secret_name = 'labadmin-' + vm_name.lower()
        vault = 'kv-vmware-debian-247'
        portal = (f'https://portal.azure.com/#@{UUID(tenant_id)}/resource/'
                  f'subscriptions/{UUID(subscription_id)}/resourceGroups/rg-terraform-state/'
                  f'providers/Microsoft.KeyVault/vaults/{vault}')
        content.extend([
            paragraph('Username: labadmin'),
            paragraph(f'ssh labadmin@{ipaddress.IPv4Address(vm_ip)}', [{'type': 'code'}]),
            paragraph('Retrieve password from Azure Key Vault', [
                {'type': 'link', 'attrs': {'href': f'{portal}/secrets/{secret_name}'}}
            ]),
            paragraph(f'Browse secrets in {vault}', [
                {'type': 'link', 'attrs': {'href': f'{portal}/secrets'}}
            ]),
            paragraph(f'Secret name: {secret_name}'),
            paragraph('Sign in with an authorized Azure account from the lab network. '
                      'Select the current version, then Show Secret Value.'),
        ])
    content.append(paragraph('Provisioned automatically by Azure DevOps / Terraform.'))
    return {'body': {'type': 'doc', 'version': 1, 'content': content}}


def required(name: str) -> str:
    value = os.environ.get(name, '')
    if not value:
        raise ValueError(f'Missing required environment variable: {name}')
    return value


def main() -> int:
    base_url = required('JIRA_BASE_URL').rstrip('/')
    email = required('JIRA_EMAIL')
    token = required('JIRA_API_TOKEN')
    issue_key = required('JIRA_ISSUE_KEY')
    vm_name = required('VM_NAME_PARAMETER')
    hostname = required('VM_HOSTNAME')
    ip = required('PROVISIONED_VM_IP')
    document = build_comment(vm_name, hostname, ip, vm_os=required('VM_OS'),
                             tenant_id=os.getenv('VAULT_TENANT_ID', ''),
                             subscription_id=os.getenv('VAULT_SUBSCRIPTION_ID', ''))

    print(f'Updating Jira issue: {issue_key}', flush=True)
    print(f'VM Name: {vm_name}\nVM IP: {ip}', flush=True)
    url = f'{base_url}/rest/api/3/issue/{urllib.parse.quote(issue_key, safe="")}/comment'
    auth = base64.b64encode(f'{email}:{token}'.encode('utf-8')).decode('ascii')
    request = urllib.request.Request(
        url,
        data=json.dumps(document).encode('utf-8'),
        method='POST',
        headers={
            'Accept': 'application/json',
            'Content-Type': 'application/json',
            'Authorization': f'Basic {auth}',
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f'Jira comment returned HTTP {response.status}')
    except urllib.error.HTTPError as error:
        # The token is never printed. Jira's response can help diagnose permissions.
        details = error.read(2048).decode('utf-8', errors='replace')
        raise RuntimeError(f'Jira comment failed (HTTP {error.code}): {details}') from None

    print(f'Jira issue {issue_key} updated successfully.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, urllib.error.URLError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        sys.exit(1)
