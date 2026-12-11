"""Inventory and SSH routing for playbooks and ad-hoc commands.

One small YAML file names every host once — how to reach it (directly or through
a jump server) and how to authenticate (a plain key, or a key plus an SSH
certificate). Playbooks then say ``hosts: web`` instead of repeating addresses.

    defaults:
      user: deploy
      jump: bastion                  # an inventory host name, or user@host[:port]
      identity: ~/.ssh/id_ed25519
      certificate: ~/.ssh/id_ed25519-cert.pub
    hosts:
      bastion: {address: bastion.example.com, jump: none}
      web1:    {address: 10.0.0.11, groups: [web]}
      web2:    {address: 10.0.0.12, groups: [web]}

ShiftMule still shells out to the operator's own ``ssh``/``rsync``, so anything in
``~/.ssh/config`` keeps working; the inventory only adds flags.
"""

from __future__ import annotations

import fnmatch
import os
import shlex
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from shiftmule import legacy

INVENTORY_ENV = "SHIFTMULE_INVENTORY"
INVENTORY_CANDIDATES = (
    "inventory.yml",
    "inventory.yaml",
    ".shiftmule/inventory.yml",
    ".shiftmule/inventory.yaml",
)
USER_INVENTORY = "~/.config/shiftmule/inventory.yml"

HOST_FIELDS = ("address", "user", "port", "jump", "identity", "certificate", "host_key_checking", "groups", "vars")
DEFAULT_FIELDS = ("user", "port", "jump", "identity", "certificate", "host_key_checking")
TOP_FIELDS = ("defaults", "hosts", "groups")
HOST_KEY_CHOICES = ("yes", "accept-new", "no")
NO_JUMP = ("", "none", "direct", "false")
MAX_JUMP_DEPTH = 4


class InventoryError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Host:
    name: str
    address: str
    user: str
    port: int | None = None
    jump: str | None = None
    identity: str | None = None
    certificate: str | None = None
    host_key_checking: str | None = None
    groups: tuple[str, ...] = ()
    vars: dict = field(default_factory=dict)

    @property
    def target(self) -> str:
        return f"{self.user}@{self.address}"

    def as_context(self) -> dict:
        """What ``{{ host.* }}`` sees in a playbook."""
        return {
            "name": self.name,
            "address": self.address,
            "user": self.user,
            "port": self.port or 22,
            "jump": self.jump or "",
            "groups": list(self.groups),
            **{k: v for k, v in self.vars.items() if k not in ("name", "address", "user")},
        }


def _expand(path: str | None) -> str | None:
    return os.path.expanduser(path) if path else None


def _default_user() -> str:
    return os.environ.get("USER") or os.environ.get("LOGNAME") or "root"


def _clean_jump(value: object) -> str | None:
    if value is None or value is False:
        return None
    text = str(value).strip()
    return None if text.lower() in NO_JUMP else text


@dataclass(slots=True)
class Inventory:
    hosts: dict[str, Host] = field(default_factory=dict)
    groups: dict[str, list[str]] = field(default_factory=dict)
    defaults: dict = field(default_factory=dict)
    path: str | None = None

    # -- construction ---------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict | None, path: str | None = None) -> "Inventory":
        problems = validate(data)
        if problems:
            raise InventoryError("%s: %s" % (path or "inventory", "; ".join(problems)))
        data = data or {}
        inv = cls(defaults=dict(data.get("defaults") or {}), path=path)
        for name, raw in (data.get("hosts") or {}).items():
            inv.hosts[str(name)] = inv.make_host(str(name), raw or {})
        for group, members in (data.get("groups") or {}).items():
            inv.groups.setdefault(str(group), []).extend(str(m) for m in members or [])
        for host in inv.hosts.values():
            for group in host.groups:
                members = inv.groups.setdefault(group, [])
                if host.name not in members:
                    members.append(host.name)
        for group, members in inv.groups.items():
            for member in members:
                if member not in inv.hosts:
                    raise InventoryError("%s: group %r lists unknown host %r" % (path or "inventory", group, member))
        return inv

    def make_host(self, name: str, raw: dict) -> Host:
        """Build a host from a mapping, filling gaps from ``defaults``."""
        d = self.defaults

        def pick(key):
            return raw[key] if key in raw else d.get(key)

        port = pick("port")
        return Host(
            name=name,
            address=str(raw.get("address") or name),
            user=str(pick("user") or _default_user()),
            port=int(port) if port not in (None, "") else None,
            jump=_clean_jump(pick("jump")),
            identity=_expand(pick("identity")),
            certificate=_expand(pick("certificate")),
            host_key_checking=pick("host_key_checking"),
            groups=tuple(str(g) for g in raw.get("groups") or ()),
            vars=dict(raw.get("vars") or {}),
        )

    # -- selection ------------------------------------------------------------
    def select(self, pattern: str) -> list[Host]:
        """Resolve ``all``, a host, a group, a glob, or a comma list of those.

        Order is inventory order, each host at most once. An unknown name is an
        error rather than an empty result: a typo must never look like success.
        """
        chosen: list[str] = []
        for part in (p.strip() for p in str(pattern).split(",")):
            if not part:
                continue
            if part in ("all", "*"):
                names = list(self.hosts)
            elif part in self.groups:
                names = list(self.groups[part])
            elif part in self.hosts:
                names = [part]
            else:
                names = [n for n in self.hosts if fnmatch.fnmatchcase(n, part)]
                if not names:
                    raise InventoryError(
                        "no host or group matches %r (known hosts: %s; groups: %s)"
                        % (part, ", ".join(self.hosts) or "none", ", ".join(self.groups) or "none"))
            for name in names:
                if name not in chosen:
                    chosen.append(name)
        return [self.hosts[n] for n in self.hosts if n in chosen]

    # -- ssh rendering --------------------------------------------------------
    def ssh_options(self, host: Host, *, batch: bool = True, _depth: int = 0) -> list[str]:
        """``ssh`` flags for one host, including the route through any jump."""
        args: list[str] = []
        # SHIFTMULE_SSH_KEY: one-off key override for hosts that name no identity.
        identity = host.identity or legacy.getenv("SHIFTMULE_SSH_KEY") or None
        if identity:
            # IdentitiesOnly stops the agent offering unrelated keys first.
            args += ["-i", identity, "-o", "IdentitiesOnly=yes"]
        if host.certificate:
            args += ["-o", f"CertificateFile={host.certificate}"]
        if host.port:
            args += ["-p", str(host.port)]
        if batch:
            args += ["-o", "BatchMode=yes"]
        args += ["-o", f"StrictHostKeyChecking={strict_mode(host)}", "-o", "CheckHostIP=no", "-o", "ConnectTimeout=10"]
        if host.jump:
            args += ["-o", "ProxyCommand=" + self._proxy_command(host.jump, batch=batch, depth=_depth + 1)]
        return args

    def _proxy_command(self, jump: str, *, batch: bool, depth: int) -> str:
        """An explicit ``ssh -W`` hop.

        ``-J`` would be shorter, but the jump connection it spawns does not
        inherit ``-i`` / ``CertificateFile`` from the command line, so a key or
        certificate named only in the inventory would silently not be offered to
        the jump server. Spelling the hop out carries the jump's own options.
        """
        if depth > MAX_JUMP_DEPTH:
            raise InventoryError("jump chain deeper than %d hops (a loop?) at %r" % (MAX_JUMP_DEPTH, jump))
        hop = self.jump_host(jump)
        argv = ["ssh", *self.ssh_options(hop, batch=batch, _depth=depth), "-W", "%h:%p", hop.target]
        return " ".join(shlex.quote(a) for a in argv)

    def jump_host(self, jump: str) -> Host:
        """A jump is an inventory host name, or a literal ``[user@]host[:port]``."""
        if jump in self.hosts:
            return self.hosts[jump]
        user, _, rest = jump.rpartition("@")
        address, _, port = rest.partition(":")
        raw = {"address": address, "jump": "none"}
        if user:
            raw["user"] = user
        if port:
            raw["port"] = port
        return self.make_host(address, raw)

    def ssh_argv(self, host: Host, remote_command: str) -> list[str]:
        return ["ssh", *self.ssh_options(host), host.target, "--", remote_command]

    def rsync_transport(self, host: Host) -> str:
        return "ssh " + " ".join(shlex.quote(a) for a in self.ssh_options(host))

    def route(self, host: Host) -> str:
        """Human-readable path to a host: ``control -> bastion -> web1``."""
        hops, current, depth = [host.name], host, 0
        while current.jump and depth < MAX_JUMP_DEPTH:
            current = self.jump_host(current.jump)
            hops.append(current.name)
            depth += 1
        return " -> ".join(["control", *reversed(hops)])


def strict_mode(host: Host) -> str:
    """Host-key policy: strict unless the inventory (or the enrolment env) relaxes it.

    ``yes`` rather than ``accept-new`` by default: trust-on-first-use on an
    untrusted network is exactly when an impostor gets accepted.
    """
    if legacy.getenv("SHIFTMULE_SSH_INSECURE") == "1":
        return "accept-new"
    return str(host.host_key_checking) if host.host_key_checking else "yes"


def validate(data: object) -> list[str]:
    """Structural problems in a parsed inventory document (empty == valid)."""
    problems: list[str] = []
    if data is None:
        return problems
    if not isinstance(data, dict):
        return ["top level must be a mapping"]
    for key in data:
        if key not in TOP_FIELDS:
            problems.append("unknown top-level key %r (allowed: %s)" % (key, ", ".join(TOP_FIELDS)))
    defaults = data.get("defaults") or {}
    if not isinstance(defaults, dict):
        problems.append("defaults: must be a mapping")
        defaults = {}
    for key in defaults:
        if key not in DEFAULT_FIELDS:
            problems.append("defaults: unknown key %r (allowed: %s)" % (key, ", ".join(DEFAULT_FIELDS)))
    hosts = data.get("hosts") or {}
    if not isinstance(hosts, dict):
        problems.append("hosts: must be a mapping of name -> settings")
        hosts = {}
    for name, raw in hosts.items():
        if raw is None:
            continue
        if not isinstance(raw, dict):
            problems.append("hosts.%s: must be a mapping (or empty)" % name)
            continue
        for key in raw:
            if key not in HOST_FIELDS:
                problems.append("hosts.%s: unknown key %r (allowed: %s)" % (name, key, ", ".join(HOST_FIELDS)))
        if "groups" in raw and not isinstance(raw["groups"], list):
            problems.append("hosts.%s: groups must be a list" % name)
        if "vars" in raw and not isinstance(raw["vars"], dict):
            problems.append("hosts.%s: vars must be a mapping" % name)
    for scope, raw in [("defaults", defaults)] + [("hosts.%s" % n, r) for n, r in hosts.items() if isinstance(r, dict)]:
        mode = raw.get("host_key_checking")
        # YAML reads a bare `yes`/`no` as a boolean; accept both spellings.
        if isinstance(mode, bool):
            mode = "yes" if mode else "no"
        if mode is not None and str(mode) not in HOST_KEY_CHOICES:
            problems.append("%s: host_key_checking must be one of %s" % (scope, ", ".join(HOST_KEY_CHOICES)))
        port = raw.get("port")
        if port not in (None, "") and not str(port).isdigit():
            problems.append("%s: port must be a number" % scope)
    groups = data.get("groups") or {}
    if not isinstance(groups, dict):
        problems.append("groups: must be a mapping of name -> [hosts]")
    else:
        for group, members in groups.items():
            if not isinstance(members, list):
                problems.append("groups.%s: must be a list of host names" % group)
            if group in hosts:
                problems.append("groups.%s: a host has the same name; rename one" % group)
            if group == "all":
                problems.append("groups.all: 'all' is built in")
    return problems


def find_inventory(explicit: str | None = None, start: str | Path = ".") -> str | None:
    """--inventory, then $SHIFTMULE_INVENTORY, then the project, then the user file."""
    if explicit:
        return explicit
    env = legacy.getenv(INVENTORY_ENV)
    if env:
        return env
    for rel in INVENTORY_CANDIDATES:
        candidate = Path(start) / rel
        if candidate.is_file():
            return str(candidate)
    user = Path(legacy.user_file(USER_INVENTORY, "~/.config/local81/inventory.yml"))
    return str(user) if user.is_file() else None


def load_inventory(explicit: str | None = None, start: str | Path = ".") -> Inventory:
    """Load the inventory, or an empty one when none exists.

    An explicitly named file that is missing is an error; a merely absent
    default is not, so playbooks with inline hosts need no inventory at all.
    """
    path = find_inventory(explicit, start)
    if path is None:
        return Inventory()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except FileNotFoundError:
        raise InventoryError("no such inventory: %s" % path)
    except yaml.YAMLError as exc:
        raise InventoryError("YAML parse error in %s: %s" % (path, exc))
    if isinstance(data, dict):
        for scope in [data.get("defaults")] + list((data.get("hosts") or {}).values() if isinstance(data.get("hosts"), dict) else []):
            if isinstance(scope, dict) and isinstance(scope.get("host_key_checking"), bool):
                scope["host_key_checking"] = "yes" if scope["host_key_checking"] else "no"
    return Inventory.from_dict(data, path)
