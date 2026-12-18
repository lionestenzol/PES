"""Build an empty PES V2 0.3 database from source, without overwriting existing data."""
import argparse
from pathlib import Path
from . import build; from . import pes_next
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output');a=p.parse_args();path=Path(a.output)
    if path.exists():raise SystemExit('Refusing to overwrite '+str(path))
    c=build.create(path)
    try:build.seed(c)
    finally:c.close()
    pes_next.migrate(path)
    print('Built '+str(path))
