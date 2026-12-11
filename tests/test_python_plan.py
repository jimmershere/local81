from __future__ import annotations

import json
from pathlib import Path

from shiftmule.cli import build_parser
from shiftmule.commands.plan import _step_disposition, run_plan
from shiftmule.plan_integrity import config_fingerprint, is_valid_config_fingerprint


def test_step_disposition_labels_idempotency() -> None:
    op_step = {"op": "file.synced", "intent": {"path": "/x", "sha256": "0" * 64}}
    assert _step_disposition(op_step) == "gated"
    raw_step = {"type": "remote_cmd", "cmd": "systemctl restart app"}
    assert _step_disposition(raw_step) == "always"
    # An op marker without a usable intent is not gated -> honest "always".
    assert _step_disposition({"op": "file.synced", "intent": None}) == "always"


def _write_legacy_settings(path: Path, src_dir: Path) -> None:
    path.write_text(
        "[myapp]\n"
        f"source_dir = {src_dir}\n"
        "target_dir = /srv/app\n"
        "servers = testhost\n"
        "backup = false\n",
        encoding="utf-8",
    )


def _prepare_project(tmp_path: Path, monkeypatch) -> Path:
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "file.txt").write_text("hello", encoding="utf-8")
    _write_legacy_settings(tmp_path / "settings.cfg", src_dir)
    monkeypatch.chdir(tmp_path)
    from shiftmule.commands.init import run_init
    assert run_init(import_path="settings.cfg", force=True, project="demo") == 0
    state_path = tmp_path / ".shiftmule" / "state" / "myapp.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["last_success"] = None
    state_path.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")
    return src_dir


def test_run_plan_summary_outputs_step_lines_and_writes_plan(tmp_path: Path, monkeypatch, capsys) -> None:
    _prepare_project(tmp_path, monkeypatch)
    capsys.readouterr()

    rc = run_plan(summary=True)
    out = capsys.readouterr().out.strip().splitlines()

    assert rc == 0
    assert out
    assert all(" | " in line for line in out)
    assert all(len(line.split(" | ")) == 4 for line in out)
    assert any(line.startswith("scope:myapp:") for line in out)
    # v2 compiler emits only op-steps (mkdir/rsync), all idempotent -> "gated".
    assert all(line.endswith(" | gated") for line in out)
    assert list((tmp_path / ".shiftmule" / "plans").glob("*.plan.json"))


def test_run_plan_summary_honors_ci_mode(tmp_path: Path, monkeypatch, capsys) -> None:
    _prepare_project(tmp_path, monkeypatch)
    capsys.readouterr()

    rc = run_plan(summary=True, ci_mode=True)
    out = capsys.readouterr().out.strip()

    assert rc == 0
    assert "scope:myapp:" in out
    assert not list((tmp_path / ".shiftmule" / "plans").glob("*.plan.json"))


def test_run_plan_writes_config_fingerprint(tmp_path: Path, monkeypatch, capsys) -> None:
    _prepare_project(tmp_path, monkeypatch)
    capsys.readouterr()

    rc = run_plan(print_stdout=True)
    plan = json.loads(capsys.readouterr().out)

    assert rc == 0
    assert plan["config_fingerprint"] == config_fingerprint(tmp_path / ".shiftmule" / "config.ini")
    assert is_valid_config_fingerprint(plan["config_fingerprint"])


def test_plan_parser_accepts_summary_flag() -> None:
    parser = build_parser()
    args = parser.parse_args(["plan", "--summary", "--scope", "myapp"])
    assert args.command == "plan"
    assert args.summary is True
    assert args.scope == "myapp"
