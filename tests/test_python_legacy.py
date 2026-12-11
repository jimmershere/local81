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
