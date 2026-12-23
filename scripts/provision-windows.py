"""Join once, then verify the same guest even when DHCP changes on restart."""
import ipaddress
import json
import os
import subprocess
import time
from uuid import UUID

GOVC = "/home/bardfox/tools/govc/govc"
REMOTE = """
set -eu
umask 077
d=$(mktemp -d)
trap 'rm -f "$d/inventory.yml" "$d/boot"; rmdir "$d"' EXIT
cat > "$d/inventory.yml"
ansible-playbook -i "$d/inventory.yml" /home/bardfox/ansible-provisioning/windows-PHASE.yml \
  -e "boot_file=$d/boot" >&2
if test -f "$d/boot"; then cat "$d/boot"; fi
"""


def address(doc, identity, name, hostname):
    vm, = doc["virtualMachines"]
    if UUID(vm["config"]["uuid"]) != identity or vm["name"] != name:
        raise ValueError("vCenter identity does not match Terraform")
    guest = vm.get("guest") or {}
    if (guest.get("toolsRunningStatus") != "guestToolsRunning" or
            guest.get("hostName", "").split(".")[0].lower() != hostname.lower()):
        return None
    try:
        ip = ipaddress.IPv4Address(guest.get("ipAddress", ""))
    except ValueError:
        return None
    if ip.is_private and not (ip.is_link_local or ip.is_loopback or ip.is_unspecified or ip.is_reserved):
        return str(ip)


def configure(discover, play, pause=time.sleep):
    for _ in range(60):
        ip = discover()
        if ip:
            break
        pause(10)
    else:
        raise RuntimeError("Windows guest address unavailable")
    boot = play("domain", ip, "")
    if boot:
        if not boot.isdecimal():
            raise ValueError("Invalid Windows boot time")
        print("Waiting for domain restart and DHCP renewal", flush=True)
        pause(35)
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        ip = discover()
        if ip:
            try:
                play("verify", ip, boot)
            except subprocess.CalledProcessError:
                if not boot:
                    raise
            else:
                if discover() == ip:
                    return ip
        pause(10)
    raise RuntimeError("Could not verify Windows domain membership on a stable lease")


def main():
    identity = UUID(os.environ["VM_UUID"])
    hostname = os.environ["VM_HOSTNAME"]
    name = os.environ["VM_NAME"]
    controller = os.getenv("ANSIBLE_CONTROLLER", "bardfox@ansible-01")
    admin = os.environ.pop("WINDOWS_ADMIN_PASSWORD")
    join = {"ad_join_user": os.environ.pop("AD_JOIN_USER"),
            "ad_join_password": os.environ.pop("AD_JOIN_PASSWORD")}
    govc_env = {key: os.environ.pop(key) for key in ("GOVC_URL", "GOVC_USERNAME", "GOVC_PASSWORD")}

    def discover():
        raw = subprocess.check_output(
            [GOVC, "vm.info", "-persist-session=false", "-json", f"-vm.uuid={identity}"],
            env={**os.environ, **govc_env}, timeout=45)
        return address(json.loads(raw), identity, name, hostname)

    def play(phase, ip, boot):
        print(f"Windows {phase}: {name} at {ip}", flush=True)
        settings = dict(ansible_host=ip, ansible_connection="winrm", ansible_user="Administrator",
                        ansible_password=admin, ansible_port=5985, ansible_winrm_transport="ntlm",
                        ansible_winrm_message_encryption="always", expected_name=hostname,
                        expected_uuid=str(UUID(bytes_le=identity.bytes)), previous_boot=boot,
                        readiness_timeout=30 if phase == "verify" else 600)
        if phase == "domain":
            settings.update(join)
        inventory = {"all": {"hosts": {"provisioned-windows": settings}}}
        return subprocess.check_output(
            ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
             controller, REMOTE.replace("PHASE", phase)],
            input=json.dumps(inventory), text=True, timeout=900).strip()

    ip = configure(discover, play)
    print(f"##vso[task.setvariable variable=PROVISIONED_VM_IP]{ip}")


if __name__ == "__main__":
    main()
