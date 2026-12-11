"""``shiftmule start`` — write a starter inventory and a first playbook.

The fastest way to learn the tool is to run something harmless: this scaffolds
an ``inventory.yml`` and a read-only ``playbooks/hello.yml`` and prints the
three commands to try next. It never overwrites an existing file.
"""

from __future__ import annotations

import os
from pathlib import Path

from shiftmule.playbook.engine import Sink

INVENTORY_TEMPLATE = """\
# ShiftMule inventory — every host, named once.   Check it:  shiftmule ping all
defaults:
  user: {user}
  identity: ~/.ssh/id_ed25519
{jump_default}{cert_default}
hosts:
{hosts}
# groups:              # optional; or tag a host with  groups: [web]
#   web: [web1, web2]
"""

HELLO_PLAYBOOK = """\
# A first playbook. Read-only: it only looks.
#   shiftmule run playbooks/hello.yml            dry run — prints what it would do
#   shiftmule run playbooks/hello.yml --apply    actually connects
name: hello
description: Say hello from every host and show its uptime.
hosts: all
tasks:
  - name: who and where
    shell: "echo \\"$(whoami)@$(hostname) — $(uptime -p)\\""
    register: hello

  - name: report
    debug:
      msg: "{{ host.name }} says: {{ hello.stdout }}"
"""


def run_start(*, hosts: str | None = None, user: str | None = None, jump: str | None = None,
              certificate: bool = False, directory: str = ".") -> int:
    sink = Sink()
    root = Path(directory)
    names = [h.strip() for h in (hosts or "").split(",") if h.strip()]
    host_lines = []
    if jump:
        jump_user, _, rest = jump.rpartition("@")
        jump_address, _, jump_port = rest.partition(":")
        jump_name = jump_address.split(".")[0]
        fields = ["address: %s" % jump_address]
        if jump_user:
            fields.append("user: %s" % jump_user)
        if jump_port:
            fields.append("port: %s" % jump_port)
        fields.append("jump: none")
        host_lines.append("  %s: {%s}   # the jump server itself is reached directly" % (jump_name, ", ".join(fields)))
        jump = jump_name
    for name in names or ["web1"]:
        address = name.rpartition("@")[2]
        host_lines.append("  %s: {address: %s}" % (address.split(".")[0], address))
    inventory = INVENTORY_TEMPLATE.format(
        user=user or os.environ.get("USER", "deploy"),
        jump_default="  jump: %s            # every host is reached through this one\n" % jump if jump else "",
        cert_default="  certificate: ~/.ssh/id_ed25519-cert.pub   # issued by: shiftmule ca sign --execute\n" if certificate else "",
        hosts="\n".join(host_lines),
    )
    wrote = 0
    for rel, content in (("inventory.yml", inventory), ("playbooks/hello.yml", HELLO_PLAYBOOK)):
        target = root / rel
        if target.exists():
            sink.skip("%s exists — left alone" % target)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        sink.ok("wrote %s" % target)
        wrote += 1
    sink.log("")
    sink.log("  Next:")
    sink.log("    shiftmule ping all                          can I reach every host, and if not, why?")
    sink.log("    shiftmule run playbooks/hello.yml           dry run: see exactly what would happen")
    sink.log("    shiftmule run playbooks/hello.yml --apply   do it")
    if not names:
        sink.warn("inventory.yml has a placeholder host (web1) — edit it, or re-run: shiftmule start --hosts a,b")
    return 0
