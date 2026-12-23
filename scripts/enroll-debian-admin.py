"""Initialize the shared lab login once, using pinned SSH and stdin only."""
import ipaddress
import os
import subprocess


def enroll(address, controller):
    password = os.environ.pop("DEBIAN_ADMIN_PASSWORD", "")
    if (not password.strip() or password == "$(DEBIAN_ADMIN_PASSWORD)"
            or any(c in password for c in "\r\n\0")):
        raise ValueError("Missing or invalid Debian admin password")
    ip = ipaddress.IPv4Address(address)
    if not ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        raise ValueError("Expected a private guest IP")
    options = "-o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=12"
    remote = f"ssh -T {options} bardfox@{ip}"

    def guest(command, data=None):
        return subprocess.run([*controller, f"{remote} '{command}'"], input=(data or "").encode("utf-8"),
                              capture_output=True, check=True, timeout=45).stdout.decode().strip()

    status = guest("id bradfox >/dev/null && "
                   "if test -e /var/lib/bradfox-enrolled; then echo done; "
                   "else sudo -n -l /usr/local/sbin/enroll-bradfox >/dev/null && echo locked; fi")
    if status not in ("locked", "done"):
        raise RuntimeError("Guest is not ready for enrollment")
    if status == "done":
        print("bradfox already enrolled; no password reset")
        return
    guest("sudo -n /usr/local/sbin/enroll-bradfox && test -e /var/lib/bradfox-enrolled",
          password + "\n")
    print("Enrolled bradfox")


if __name__ == "__main__":
    enroll(os.environ["VM_IP"],
           ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "bardfox@ansible-01"])
