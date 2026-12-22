"""Enroll the locked Debian administrator over pinned SSH, after cloud-init."""
import ipaddress
import os
import re
import secrets
import subprocess
from uuid import UUID

from azure.core.exceptions import ResourceNotFoundError
from azure.identity import AzureCliCredential
from azure.keyvault.secrets import SecretClient


def enroll(client, vm_name, vm_uuid, address, controller):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}", vm_name):
        raise ValueError("Invalid VM name for Key Vault")
    ip = ipaddress.IPv4Address(address)
    if not ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        raise ValueError("Expected a private guest IP")
    identity = str(UUID(vm_uuid))
    name = "labadmin-" + vm_name.lower()
    options = "-o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=12"
    remote = f"ssh -T {options} bardfox@{ip}"

    def guest(command, data=None):
        return subprocess.run([*controller, f"{remote} '{command}'"], input=(data or "").encode("ascii"),
                              capture_output=True, check=True, timeout=45).stdout.decode().strip()

    status = guest("id labadmin >/dev/null && "
                   "if test -e /var/lib/labadmin-enrolled; then echo done; "
                   "else sudo -n -l /usr/local/sbin/enroll-labadmin >/dev/null && echo locked; fi")
    if status not in ("locked", "done"):
        raise RuntimeError("Guest is not ready for enrollment")
    try:
        secret = client.get_secret(name)
    except ResourceNotFoundError:
        secret = None
    same_vm = secret is not None and (secret.properties.tags or {}).get("vm-uuid") == identity
    if status == "done":
        if not same_vm:
            raise RuntimeError("Enrolled VM has no matching vault entry; refusing a reset")
        print(f"{name} already enrolled")
        return
    if not same_vm:
        secret = client.set_secret(name, secrets.token_urlsafe(24), tags={"vm-uuid": identity})
    if not re.fullmatch(r"[A-Za-z0-9_-]{32}", secret.value):
        raise ValueError("Unexpected stored password format; manual review required")
    guest("sudo -n /usr/local/sbin/enroll-labadmin && test -e /var/lib/labadmin-enrolled",
          secret.value + "\n")
    print(f"Enrolled labadmin. Key Vault secret: {name}")


if __name__ == "__main__":
    vault = SecretClient("https://kv-vmware-debian-247.vault.azure.net", AzureCliCredential())
    enroll(vault, os.environ["VM_NAME"], os.environ["VM_UUID"], os.environ["VM_IP"],
           ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "bardfox@ansible-01"])
