"""``shiftmule ca`` — short-lived SSH certificates instead of scattered keys.

With plain keys every host carries a copy of every operator's public key, and
taking access away means editing ``authorized_keys`` everywhere. With a
certificate authority each host trusts ONE CA key; an operator's key is good
only while its certificate is, and the certificate expires on its own.

* ``init``   — create the CA keypair on the control/jump node (once).
* ``trust``  — make hosts trust the CA (``TrustedUserCAKeys`` drop-in, validated
  with ``sshd -t`` before the reload, rolled back if rejected).
* ``sign``   — issue a certificate for a public key: who, as which login
  users (principals), for how long.
* ``status`` — show the CA fingerprint and a certificate's validity.

Everything that changes state is planned unless ``--execute`` is given. Existing
``authorized_keys`` entries are left alone, so key login keeps working as the
fallback until you choose to remove it.
"""

from __future__ import annotations

import os
import shlex
import socket
import subprocess
import sys
from pathlib import Path

from shiftmule.commands.playbook import cert_summary
from shiftmule.playbook.engine import Sink, capture, shown
from shiftmule.playbook.inventory import InventoryError, load_inventory

DEFAULT_CA_DIR = "~/.config/shiftmule/ca"
CA_KEY_NAME = "shiftmule_user_ca"
REMOTE_CA_PATH = "/etc/ssh/shiftmule_user_ca.pub"
REMOTE_CONF_PATH = "/etc/ssh/sshd_config.d/50-shiftmule-user-ca.conf"
DEFAULT_VALIDITY = "+16h"

# Runs on the target under sudo. $1 is the CA public key (public material).
TRUST_SCRIPT = r"""
set -eu
ca=%(ca)s; conf=%(conf)s; pub="$1"
if ! grep -Eqi '^[[:space:]]*Include[[:space:]]+/etc/ssh/sshd_config\.d/' /etc/ssh/sshd_config; then
  echo "sshd_config does not Include /etc/ssh/sshd_config.d/ — add TrustedUserCAKeys $ca by hand" >&2; exit 3
fi
if [ -f "$ca" ] && [ -f "$conf" ] && [ "$(cat "$ca")" = "$pub" ]; then echo shiftmule-unchanged; exit 0; fi
printf '%%s\n' "$pub" > "$ca"; chmod 0644 "$ca"
printf '# Managed by shiftmule ca trust. Remove this file to stop trusting the CA.\nTrustedUserCAKeys %%s\n' "$ca" > "$conf"
chmod 0644 "$conf"
sshd_bin=$(command -v sshd || echo /usr/sbin/sshd)
if ! "$sshd_bin" -t; then rm -f "$conf"; echo "sshd -t rejected the config; drop-in removed, nothing reloaded" >&2; exit 4; fi
systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || service ssh reload
active=$("$sshd_bin" -T 2>/dev/null | awk '$1=="trustedusercakeys"{print $2}')
[ "$active" = "$ca" ] || { echo "sshd now trusts '$active', not $ca — another TrustedUserCAKeys line wins" >&2; exit 5; }
echo shiftmule-changed
""" % {"ca": REMOTE_CA_PATH, "conf": REMOTE_CONF_PATH}


def ca_paths(ca_dir: str | None) -> tuple[Path, Path]:
    base = Path(os.path.expanduser(ca_dir or DEFAULT_CA_DIR))
    return base / CA_KEY_NAME, base / (CA_KEY_NAME + ".pub")


def cert_path_for(pubkey: str) -> str:
    """``id_ed25519.pub`` -> ``id_ed25519-cert.pub`` (where ssh looks by default)."""
    return pubkey[:-4] + "-cert.pub" if pubkey.endswith(".pub") else pubkey + "-cert.pub"


def sign_argv(ca_key: Path, pubkey: str, *, identity: str, principals: list[str], validity: str) -> list[str]:
    return ["ssh-keygen", "-s", str(ca_key), "-I", identity, "-n", ",".join(principals), "-V", validity, pubkey]


def _fingerprint(pub: Path) -> str:
    proc = subprocess.run(["ssh-keygen", "-l", "-f", str(pub)], capture_output=True, text=True)
    return proc.stdout.strip() or "unreadable"


def ca_init(sink: Sink, ca_dir: str | None, *, no_passphrase: bool, execute: bool) -> int:
    key, pub = ca_paths(ca_dir)
    if key.exists():
        sink.skip("CA already exists: %s" % key)
        sink.info(_fingerprint(pub))
        return 0
    argv = ["ssh-keygen", "-t", "ed25519", "-f", str(key), "-C", "shiftmule-user-ca@%s" % socket.gethostname()]
    if no_passphrase:
        argv += ["-N", ""]
    if not execute:
        sink.dry(shown(argv))
        sink.log("  Planned. Re-run with --execute to create the CA.")
        return 0
    if not no_passphrase and not sys.stdin.isatty():
        sink.err("a CA key should have a passphrase, and there is no terminal to ask for one.")
        sink.err("  Run this in a terminal, or pass --no-passphrase and protect %s another way." % key.parent)
        return 1
    key.parent.mkdir(parents=True, exist_ok=True)
    key.parent.chmod(0o700)
    proc = subprocess.run(argv, stdout=subprocess.DEVNULL if no_passphrase else None)
    if proc.returncode != 0 or not key.exists():
        sink.err("ssh-keygen failed (rc=%d)" % proc.returncode)
        return 1
    key.chmod(0o600)
    sink.ok("created CA %s" % key)
    sink.info(_fingerprint(pub))
    if no_passphrase:
        sink.warn("this CA key has NO passphrase: anyone who can read it can mint access to every host that trusts it.")
    sink.info("next: shiftmule ca trust all --execute   then   shiftmule ca sign --execute")
    return 0


def ca_sign(sink: Sink, ca_dir: str | None, *, pubkey: str | None, principals: str | None, validity: str,
            identity: str | None, inventory: str | None, execute: bool) -> int:
    key, _ = ca_paths(ca_dir)
    if not key.exists():
        sink.err("no CA at %s — create one first: shiftmule ca init --execute" % key)
        return 1
    pubkey = os.path.expanduser(pubkey or "~/.ssh/id_ed25519.pub")
    if not os.path.isfile(pubkey):
        sink.err("no public key at %s (create one: shiftmule keys ensure --execute)" % pubkey)
        return 1
    if principals:
        names = [p.strip() for p in principals.split(",") if p.strip()]
    else:
        # A certificate logs in only as the users it names; default to every
        # login user the inventory actually uses, so one cert covers the fleet.
        try:
            inv = load_inventory(inventory)
        except InventoryError as exc:
            sink.err(str(exc))
            return 1
        names = sorted({h.user for h in inv.hosts.values()}) or [os.environ.get("USER", "root")]
    identity = identity or "%s@%s" % (os.environ.get("USER", "operator"), socket.gethostname())
    argv = sign_argv(key, pubkey, identity=identity, principals=names, validity=validity)
    cert = cert_path_for(pubkey)
    if not execute:
        sink.dry(shown(argv))
        sink.log("  Planned: %s valid %s for login user(s) %s. Re-run with --execute." % (cert, validity, ", ".join(names)))
        return 0
    proc = subprocess.run(argv)
    if proc.returncode != 0:
        sink.err("signing failed (rc=%d)" % proc.returncode)
        return 1
    sink.ok(cert_summary(cert)[1])
    sink.info("use it: set `certificate: %s` in the inventory (ssh also finds it automatically next to the key)" % cert)
    return 0


def ca_trust(sink: Sink, ca_dir: str | None, pattern: str, *, inventory: str | None, execute: bool) -> int:
    _, pub = ca_paths(ca_dir)
    if not pub.exists():
        sink.err("no CA at %s — create one first: shiftmule ca init --execute" % pub)
        return 1
    try:
        inv = load_inventory(inventory)
        hosts = inv.select(pattern)
    except InventoryError as exc:
        sink.err(str(exc))
        return 1
    pub_text = pub.read_text(encoding="utf-8").strip()
    remote = "sudo -n bash -c %s shiftmule-ca-trust %s" % (shlex.quote(TRUST_SCRIPT), shlex.quote(pub_text))
    rc = 0
    for host in hosts:
        sink.head2("%s  %s" % (host.name, host.target))
        if not execute:
            sink.dry("install %s and %s on %s, validate with sshd -t, reload sshd" % (REMOTE_CA_PATH, REMOTE_CONF_PATH, host.name))
            continue
        code, out, errout = capture(inv.ssh_argv(host, remote), timeout=60)
        if code == 0 and "shiftmule-unchanged" in out:
            sink.skip("%s already trusts this CA" % host.name)
        elif code == 0:
            sink.ok("%s now trusts the CA (authorized_keys untouched — key login still works)" % host.name)
        else:
            rc = 1
            sink.err("%s: %s" % (host.name, (errout.strip().splitlines() or ["rc=%d" % code])[-1]))
    if not execute:
        sink.log("  Planned for %d host(s). Re-run with --execute. Needs passwordless sudo on the targets." % len(hosts))
    return rc


def ca_status(sink: Sink, ca_dir: str | None, cert: str | None) -> int:
    key, pub = ca_paths(ca_dir)
    if pub.exists():
        sink.ok("CA %s" % pub)
        sink.info(_fingerprint(pub))
        if not key.exists():
            sink.info("private CA key is not on this machine (verify-only)")
    else:
        sink.warn("no CA at %s (shiftmule ca init --execute)" % pub)
    cert = os.path.expanduser(cert or "~/.ssh/id_ed25519-cert.pub")
    usable, text = cert_summary(cert)
    (sink.ok if usable else sink.warn)(text)
    return 0 if usable and pub.exists() else 1


def run_ca(action: str, *, ca_dir: str | None = None, pattern: str = "all", pubkey: str | None = None,
           principals: str | None = None, validity: str = DEFAULT_VALIDITY, identity: str | None = None,
           cert: str | None = None, inventory: str | None = None, no_passphrase: bool = False,
           execute: bool = False) -> int:
    sink = Sink()
    if action == "init":
        return ca_init(sink, ca_dir, no_passphrase=no_passphrase, execute=execute)
    if action == "sign":
        return ca_sign(sink, ca_dir, pubkey=pubkey, principals=principals, validity=validity,
                       identity=identity, inventory=inventory, execute=execute)
    if action == "trust":
        return ca_trust(sink, ca_dir, pattern, inventory=inventory, execute=execute)
    if action == "status":
        return ca_status(sink, ca_dir, cert)
    sink.err("unknown ca action %r" % action)
    return 2
