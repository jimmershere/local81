"""docs/commands.md must document the CLI that actually exists.

Walks the real argparse tree: every command needs a mention and every option
string must appear in the reference. Adding a flag without documenting it
fails here, so the reference cannot drift from the code.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from shiftmule.cli import build_parser

DOC = (Path(__file__).resolve().parents[1] / "docs" / "commands.md").read_text(encoding="utf-8")


def _walk(parser: argparse.ArgumentParser, path: list[str]):
    yield path, [a for a in parser._actions if a.option_strings and not isinstance(a, argparse._HelpAction)]
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                yield from _walk(sub, path + [name])


def test_every_command_and_option_is_documented() -> None:
    missing: list[str] = []
    for path, options in _walk(build_parser(), []):
        if not path:
            continue
        top, leaf = path[0], path[-1]
        if f"shiftmule {top}" not in DOC:
            missing.append(f"command: shiftmule {top}")
        if len(path) > 1 and f"`{leaf}`" not in DOC and f"shiftmule {' '.join(path)}" not in DOC and f"|{leaf}" not in DOC:
            missing.append(f"subcommand: shiftmule {' '.join(path)}")
        for option in options:
            if not any(flag in DOC for flag in option.option_strings if flag.startswith("--")):
                missing.append(f"option: shiftmule {' '.join(path)} {option.option_strings[-1]}")
    assert not missing, "undocumented in docs/commands.md:\n  " + "\n  ".join(missing)
