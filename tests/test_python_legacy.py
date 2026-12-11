"""Work that predates the Local-81 -> ShiftMule rename keeps working."""

from __future__ import annotations

from pathlib import Path

import pytest

from shiftmule import legacy
from shiftmule.playbook.inventory import Inventory, find_inventory, strict_mode
from shiftmule.recipes.catalog import SCHEMA_VERSION


def test_old_schema_ids_are_accepted_but_only_for_the_same_schema() -> None:
    assert legacy.accepts_schema("shiftmule.plan.v2", "shiftmule.plan.v2")
    assert legacy.accepts_schema("local81.plan.v2", "shiftmule.plan.v2")
    assert not legacy.accepts_schema("local81.plan.v1", "shiftmule.plan.v2")
    assert not legacy.accepts_schema("other.plan.v2", "shiftmule.plan.v2")
    assert not legacy.accepts_schema(None, "shiftmule.plan.v2")
    assert legacy.accepts_schema("local81.recipes.v1", SCHEMA_VERSION)


def test_old_environment_variables_still_work_and_new_ones_win(monkeypatch) -> None:
    for name in ("SHIFTMULE_INVENTORY", "LOCAL81_INVENTORY", "SHIFTMULE_SSH_INSECURE", "L81_SSH_INSECURE", "SHIFTMULE_SSH_KEY", "L81_SSH_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOCAL81_INVENTORY", "/old/inv.yml")
    assert find_inventory() == "/old/inv.yml"
    monkeypatch.setenv("SHIFTMULE_INVENTORY", "/new/inv.yml")
    assert find_inventory() == "/new/inv.yml"
    inv = Inventory.from_dict({"hosts": {"a": {}}})
    monkeypatch.setenv("L81_SSH_INSECURE", "1")
    assert strict_mode(inv.hosts["a"]) == "accept-new"
    monkeypatch.setenv("L81_SSH_KEY", "/old/key")
    assert inv.ssh_options(inv.hosts["a"])[:2] == ["-i", "/old/key"]


def test_hooks_get_both_spellings() -> None:
    env = legacy.with_legacy_env({"SHIFTMULE_PLAN": "p", "PATH": "/bin"})
    assert env == {"LOCAL81_PLAN": "p", "SHIFTMULE_PLAN": "p", "PATH": "/bin"}


def test_existing_project_dir_is_adopted_in_place(tmp_path: Path, capsys) -> None:
    assert legacy.adopt_project_dir(tmp_path) is False  # nothing to adopt
    old = tmp_path / ".local81"
    (old / "audit").mkdir(parents=True)
    (old / "audit" / "ledger.jsonl").write_text("kept\n")
    assert legacy.adopt_project_dir(tmp_path) is True
    assert "existing .local81/" in capsys.readouterr().err
    new = tmp_path / ".shiftmule"
    assert new.is_symlink() and (new / "audit" / "ledger.jsonl").read_text() == "kept\n"
    assert legacy.adopt_project_dir(tmp_path) is False  # idempotent, silent
    assert capsys.readouterr().err == ""


def test_a_real_shiftmule_dir_is_never_replaced(tmp_path: Path) -> None:
    (tmp_path / ".local81").mkdir()
    (tmp_path / ".shiftmule").mkdir()
    assert legacy.adopt_project_dir(tmp_path) is False
    assert not (tmp_path / ".shiftmule").is_symlink()


def test_user_inventory_falls_back_to_the_old_location(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("SHIFTMULE_INVENTORY", raising=False)
    monkeypatch.delenv("LOCAL81_INVENTORY", raising=False)
    old = tmp_path / ".config/local81/inventory.yml"
    old.parent.mkdir(parents=True)
    old.write_text("hosts: {a: {}}\n")
    assert find_inventory(start=tmp_path / "nowhere") == str(old)
    new = tmp_path / ".config/shiftmule/inventory.yml"
    new.parent.mkdir(parents=True)
    new.write_text("hosts: {b: {}}\n")
    assert find_inventory(start=tmp_path / "nowhere") == str(new)


@pytest.mark.parametrize("argv0,expected", [("/usr/bin/local81", True), ("/usr/bin/shiftmule", False)])
def test_old_command_name_announces_the_rename(argv0: str, expected: bool, capsys) -> None:
    legacy.announce_rename(argv0)
    assert ("local81 is now shiftmule" in capsys.readouterr().err) is expected


def test_closed_pipe_ends_quietly() -> None:
    """`shiftmule help | head -1` must not print a traceback."""
    import os
    import subprocess
    import sys

    proc = subprocess.Popen([sys.executable, "-m", "shiftmule.cli", "help"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, env={**os.environ, "PYTHONPATH": "src", "PYTHONUNBUFFERED": "1"})
    first = proc.stdout.readline()
    proc.stdout.close()  # the reader goes away, as `head -1` does
    stderr = proc.stderr.read()
    proc.wait(timeout=20)
    assert first.startswith("ShiftMule") and "Traceback" not in stderr and "BrokenPipe" not in stderr


OLD_CONFIG = """\
[local81]
version = 0.1
project = demo
default_scope = main
state_dir = .local81/state
plans_dir = .local81/plans
runs_dir = .local81/runs
logs_dir = .local81/logs
lock_file = .local81/local81.lock
require_plan_for_deploy = true
fail_fast = true
max_parallel = 4
shell = /usr/bin/bash

[tools]
ssh = /usr/bin/ssh
rsync = /usr/bin/rsync
find = /usr/bin/find

[defaults]
rsync_opts = -az
backup = true
backup_suffix = .bkp
remote_mkdir = true
dry_run_default = false

[scope "main"]
enabled = true
source_dir = .
target_dir = /srv/demo
servers = web1
discovery = mtime_since_last_success
rsync_opts = -az --exclude .local81
backup = false
backup_suffix = .bkp
"""


def test_config_with_the_old_core_section_still_loads_and_validates(tmp_path: Path, monkeypatch) -> None:
    """A project initialised before the rename has `[local81]` in config.ini."""
    from shiftmule.config import load_config, validate_config

    monkeypatch.chdir(tmp_path)
    old = tmp_path / ".local81"
    old.mkdir()
    (old / "config.ini").write_text(OLD_CONFIG, encoding="utf-8")
    assert legacy.adopt_project_dir(tmp_path)
    cfg = tmp_path / ".shiftmule" / "config.ini"
    renamed = tmp_path / "renamed.ini"
    renamed.write_text(OLD_CONFIG.replace("[local81]", "[shiftmule]"), encoding="utf-8")
    old_findings = [(f.level, f.detail) for f in validate_config(cfg)]
    # Identical verdict to the same file under the new header: the old header costs nothing.
    assert old_findings == [(f.level, f.detail) for f in validate_config(renamed)]
    assert not any("local81" in detail or "[shiftmule] section" in detail for _, detail in old_findings)
    assert load_config().project == "demo"
    assert "[local81]" in cfg.read_text(encoding="utf-8")  # read-only: the file is not rewritten
