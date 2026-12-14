"""`python3 -m pes`.

`raise SystemExit(main())` rather than a bare `main()`: the installed `pes`
script gets its exit code because setuptools wraps the entry point in
sys.exit, and running the package as a module does not. Without this, every
refusal exits 0 for anyone running PES from a checkout instead of an install
-- which is how a vendored copy runs.
"""
from pes.pes_cli import main

if __name__ == "__main__":
    raise SystemExit(main())
