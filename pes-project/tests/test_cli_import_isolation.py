"""One path's optional dependency must not be able to break the other four.

`pes_cli` imports every path's CLI module to build the parser. While
`pes/temporal/cli.py` imported the Temporal SDK at module scope, that made a
missing or broken temporalio install fatal for the whole program: `pes --help`
and `pes card list` died on an ImportError for a dependency they never touch.

These tests run in a subprocess rather than in-process, because by the time the
suite reaches this file the real modules are already in ``sys.modules`` and a
blocker installed here would never fire. A subprocess gives a genuine cold
start, which is the thing that actually broke.
"""

import subprocess
import sys
import textwrap

import pytest


REPO = str(__import__("pathlib").Path(__file__).resolve().parent.parent)

#: Every third-party package that only one path needs. temporalio and textual
#: are declared dependencies and ortools/camunda are extras, but a dependency
#: being declared is not the same as it being importable on the machine.
OPTIONAL = ["temporalio", "ortools", "camunda", "pyzeebe", "textual"]

BLOCKER = '''
import sys
class Blocker:
    def __init__(self, names): self.names = set(names)
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in self.names:
            raise ImportError("No module named %r (blocked)" % fullname)
        return None
sys.meta_path.insert(0, Blocker({names!r}))
sys.path.insert(0, {repo!r})
'''


def run_without(names, body):
    """Run body in a fresh interpreter where `names` cannot be imported."""
    script = BLOCKER.format(names=list(names), repo=REPO) + textwrap.dedent(body)
    return subprocess.run([sys.executable, "-c", script],
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("missing", OPTIONAL + [OPTIONAL])
def test_the_cli_still_builds_when_an_optional_sdk_is_missing(missing):
    names = [missing] if isinstance(missing, str) else missing
    done = run_without(names, '''
        from pes.pes_cli import build_parser
        parser = build_parser()
        choices = sorted(parser._subparsers._group_actions[0].choices)
        assert "open" in choices
        print("SUBCOMMANDS", len(choices))
        print("PATHS", ",".join(c for c in choices if c.startswith("path")))
    ''')
    assert done.returncode == 0, done.stderr
    assert "SUBCOMMANDS 30" in done.stdout
    # Every path keeps its place in the parser, so `pes path-b --help` still
    # documents path B on a machine that cannot import the Temporal SDK. All
    # five paths hang off `pes`, which is the only door anyone has to find.
    assert "PATHS path-b,path-c,path-d,path-e" in done.stdout


def test_help_works_with_every_optional_sdk_missing():
    done = run_without(OPTIONAL, '''
        import sys
        from pes.pes_cli import build_parser
        try:
            build_parser().parse_args(["--help"])
        except SystemExit as exit_code:
            print("HELP EXIT", exit_code.code)
    ''')
    assert done.returncode == 0, done.stderr
    assert "HELP EXIT 0" in done.stdout
    assert "path-b" in done.stdout and "card" in done.stdout


def test_path_a_work_completes_with_the_temporal_sdk_missing(tmp_path):
    """The actual regression: ordinary work on path A, no Temporal installed."""
    done = run_without(["temporalio"], f'''
        import sys
        from pes import database
        database.DB_PATH = {str(tmp_path / "a.db")!r}
        from pes.database import init_db, get_db
        init_db()
        from pes.engine.state_machine import move_card
        conn = get_db()
        conn.execute(
            "INSERT INTO commitments(id,name,level,state,current_state_desc,"
            "desired_state_desc,proof_of_completion,next_physical_action) "
            "VALUES ('A-1','Real work','Task','Captured','not done','done','proof','act')")
        conn.commit(); conn.close()
        move_card("A-1", "Ready")
        conn = get_db()
        print("STATE", conn.execute("SELECT state FROM commitments WHERE id='A-1'").fetchone()["state"])
        conn.close()
    ''')
    assert done.returncode == 0, done.stderr
    assert "STATE Ready" in done.stdout


def test_running_a_path_b_command_without_the_sdk_says_what_to_install():
    done = run_without(["temporalio"], '''
        import argparse, asyncio
        from pes.temporal.cli import _run
        args = argparse.Namespace(path_b_action="health")
        try:
            asyncio.run(_run(args))
        except ImportError as exc:
            print("GUIDED", exc)
    ''')
    assert done.returncode == 0, done.stderr
    assert "GUIDED" in done.stdout
    assert "path-b needs the Temporal SDK" in done.stdout
    assert "pip install -e ." in done.stdout


def test_the_temporal_cli_module_does_not_pull_the_sdk_at_import_time():
    """Guards the fix directly: importing the module must stay cheap."""
    done = run_without(["temporalio"], '''
        import sys
        import pes.temporal.cli as cli
        assert hasattr(cli, "add_parser") and hasattr(cli, "handle")
        assert "temporalio" not in sys.modules
        print("LIGHT")
    ''')
    assert done.returncode == 0, done.stderr
    assert "LIGHT" in done.stdout
