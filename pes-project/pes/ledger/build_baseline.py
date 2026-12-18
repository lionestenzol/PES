"""Build the distributed baseline (pes.db) from source, through every additive migration.

The per-module build_*.py scripts each build a fresh database and install one module,
so none of them produces the baseline that pes.initialize copies. This runs the whole
chain in migration order: build (1), capabilities (2,3), intelligence (4),
connectivity (5), experience (6), resilience (7), development (8), control (9).

Capability fingerprints pin the bytes of capabilities.py and pes.py, so any change to
either module requires rebuilding the baseline; otherwise capabilities.resolve raises
'Installed code/registry mismatch' against the stored contract. Build to a new path and
compare before replacing a shipped baseline.
"""
import argparse
from pathlib import Path
from . import build; from . import pes_next; from . import intelligence; from . import connectivity; from . import experience; from . import resilience; from . import development; from . import control

STEPS = (('capabilities', pes_next.migrate), ('intelligence', intelligence.migrate),
         ('connectivity', connectivity.install), ('experience', experience.install),
         ('resilience', resilience.install), ('development', development.install),
         ('control', control.install))

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output')
    a = p.parse_args()
    path = Path(a.output)
    if path.exists():
        raise SystemExit('Refusing to overwrite ' + str(path))
    c = build.create(path)
    try:
        build.seed(c)
    finally:
        c.close()
    for name, step in STEPS:
        step(path)
        print('  installed ' + name)
    print('Built ' + str(path))
