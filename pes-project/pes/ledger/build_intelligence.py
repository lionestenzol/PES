"""Build a fresh 0.4 database from original source and additive migrations."""
import argparse
from pathlib import Path
from . import build; from . import intelligence
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('output');a=p.parse_args();path=Path(a.output)
 if path.exists():raise SystemExit('Refusing to overwrite '+str(path))
 c=build.create(path)
 try:build.seed(c)
 finally:c.close()
 intelligence.migrate(path);print('Built '+str(path))
