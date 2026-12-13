"""`pes` is the only command anyone has to know.

Five paths and two long-running workers used to mean five installed scripts.
Someone handed this project had to be told which one to type. Now every path
and every process hangs off `pes`, and the extra scripts are only aliases.

These tests fail if a sixth entry point appears without a way in through the
front, or if a path quietly drops off the parser.
"""

import pathlib
import re
import subprocess
import sys

import pytest

from pes.pes_cli import build_parser

PROJECT = pathlib.Path(__file__).resolve().parent.parent

#: Every installed script, and the `pes` command that does the same thing.
#: A new console_script has to be added here with its way in through the door.
SCRIPT_EQUIVALENTS = {
    "pes": None,                                  # the door itself
    "pes-tui": ["tui"],
    "pes-worker": ["path-b", "worker"],
    "pes-camunda-worker": ["path-c", "worker"],
    "pes-path-e": ["path-e", "serve"],
}


def installed_scripts():
    block = re.search(r"\[project\.scripts\](.*?)(?:\n\[|\Z)",
                      (PROJECT / "pyproject.toml").read_text(), re.S)
    assert block, "pyproject.toml has no [project.scripts] section"
    return sorted(re.findall(r"^\s*([\w-]+)\s*=", block.group(1), re.M))


def subcommands(parser=None):
    parser = parser or build_parser()
    return parser._subparsers._group_actions[0].choices


@pytest.mark.parametrize("path", ["path-b", "path-c", "path-d", "path-e"])
def test_every_path_is_reachable_from_pes(path):
    assert path in subcommands(), f"{path} has no way in through `pes`"


def test_no_installed_script_is_the_only_way_to_do_something():
    missing = [name for name in installed_scripts()
               if name not in SCRIPT_EQUIVALENTS]
    assert not missing, (
        f"{missing} can only be run as its own command. Give it a `pes` "
        "subcommand and record the equivalent in SCRIPT_EQUIVALENTS.")


@pytest.mark.parametrize("script,words", sorted(
    (name, words) for name, words in SCRIPT_EQUIVALENTS.items() if words))
def test_each_script_has_the_same_thing_under_the_door(script, words):
    """`pes path-b worker` has to parse, not just look plausible in the help."""
    assert script in installed_scripts(), f"{script} is no longer installed"
    args = build_parser().parse_args(words)
    assert args.command == words[0]


def test_both_workers_can_be_started_through_pes():
    """The two long-running processes are subcommands, not separate programs."""
    assert "worker" in subcommands()["path-b"]._subparsers._group_actions[0].choices
    assert "worker" in subcommands()["path-c"]._subparsers._group_actions[0].choices


def test_typing_pes_with_nothing_after_it_shows_the_way_in(tmp_path):
    """And it does not create a database just because someone looked."""
    db = tmp_path / "untouched.db"
    done = subprocess.run(
        [sys.executable, "-c", "from pes.pes_cli import main; raise SystemExit(main([]))"],
        cwd=PROJECT, capture_output=True, text=True, timeout=60,
        env={**__import__("os").environ, "PES_DB_PATH": str(db)})
    assert done.returncode == 0, done.stderr
    for expected in ("pes init", "path-b", "path-c", "path-d", "path-e serve", "pes tui"):
        assert expected in done.stdout, f"the door does not mention {expected!r}"
    assert not db.exists(), "showing the way in should not create a database"
