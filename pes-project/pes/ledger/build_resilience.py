"""Build clean Runtime 0.7 database."""
import argparse
from pathlib import Path
from . import build; from . import resilience
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('output');a=p.parse_args();path=Path(a.output)
 if path.exists():raise SystemExit('Refusing to overwrite '+str(path))
 c=build.create(path)
 try:build.seed(c)
 finally:c.close()
 resilience.install(path);print('Built '+str(path))
