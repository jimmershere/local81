"""Compatibility with the tool's former name, Local-81.

ShiftMule was called Local-81 until December 2026. Everything is spelled
``shiftmule`` now, but work that predates the rename keeps working:

* a project's existing ``.local81/`` directory is adopted in place;
* ``LOCAL81_*`` / ``L81_*`` environment variables are still read;
* data files carrying ``local81.*`` schema ids are still accepted;
* a ``config.ini`` / ``config.yaml`` whose core section is ``[local81]`` is still read;
* the ``local81`` command still runs, and says what it is called now.

Nothing here writes the old spelling. This module is the only place that knows it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

OLD_NAME = "local81"
NEW_NAME = "shiftmule"
OLD_DIR = ".local81"
NEW_DIR = ".shiftmule"

# new environment variable -> the names it used to have
ENV_ALIASES = {
    "SHIFTMULE_INVENTORY": ("LOCAL81_INVENTORY",),
    "SHIFTMULE_SSH_KEY": ("L81_SSH_KEY",),
    "SHIFTMULE_SSH_INSECURE": ("L81_SSH_INSECURE",),
}


def getenv(name: str, default: str | None = None) -> str | None:
    """``os.environ.get`` that also honours a variable's pre-rename name."""
    value = os.environ.get(name)
    if value:
        return value
    for old in ENV_ALIASES.get(name, ()):
        value = os.environ.get(old)
        if value:
            return value
    return default


def with_legacy_env(env: dict[str, str]) -> dict[str, str]:
    """Add ``LOCAL81_*`` twins of ``SHIFTMULE_*`` keys, for hooks written before the rename."""
    twins = {"LOCAL81_" + key[len("SHIFTMULE_"):]: value for key, value in env.items() if key.startswith("SHIFTMULE_")}
    return {**twins, **env}


def accepts_schema(value: object, current: str) -> bool:
    """True for ``current`` and for the same schema id under the old prefix."""
    if value == current:
        return True
    prefix = NEW_NAME + "."
    return isinstance(value, str) and current.startswith(prefix) and value == OLD_NAME + "." + current[len(prefix):]


def adopt_project_dir(root: str | Path = ".") -> bool:
    """Make an existing ``.local81/`` usable as ``.shiftmule/``.

    A symlink, not a move: paths recorded inside the old config (``state_dir =
    .local81/state``) stay valid, the audit ledger's history is untouched, and
    deleting the link undoes it. Returns True when a link was created.
    """
    base = Path(root)
    new, old = base / NEW_DIR, base / OLD_DIR
    if new.exists() or new.is_symlink() or not old.is_dir():
        return False
    try:
        new.symlink_to(OLD_DIR, target_is_directory=True)
    except OSError:
        return False
    sys.stderr.write("shiftmule: using this project's existing %s/ (linked as %s/)\n" % (OLD_DIR, NEW_DIR))
    return True


def user_file(new: str, old: str) -> str:
    """A per-user path, falling back to its pre-rename location if only that exists."""
    new_path = os.path.expanduser(new)
    old_path = os.path.expanduser(old)
    return old_path if not os.path.exists(new_path) and os.path.exists(old_path) else new_path


def announce_rename(argv0: str) -> None:
    """One line on stderr when invoked through the old command name."""
    if os.path.basename(argv0) == OLD_NAME:
        sys.stderr.write("local81 is now shiftmule — same commands. This alias will be removed in a future release.\n")


def adopt_ini_section(parser) -> None:
    """Treat a pre-rename ``[local81]`` core section as ``[shiftmule]`` (in memory only)."""
    if parser.has_section(OLD_NAME) and not parser.has_section(NEW_NAME):
        parser.add_section(NEW_NAME)
        for key, value in parser.items(OLD_NAME, raw=True):
            parser.set(NEW_NAME, key, value)
        parser.remove_section(OLD_NAME)


def adopt_mapping(data):
    """The same for a parsed YAML config: a top-level ``local81:`` key becomes ``shiftmule:``."""
    if isinstance(data, dict) and OLD_NAME in data and NEW_NAME not in data:
        data = {NEW_NAME if key == OLD_NAME else key: value for key, value in data.items()}
    return data
