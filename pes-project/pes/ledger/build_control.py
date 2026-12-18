import argparse
from pathlib import Path
from . import build; from . import control
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output');a=p.parse_args();path=Path(a.output)
 if path.exists():raise SystemExit('Refusing overwrite')
 c=build.create(path)
 try:build.seed(c)
 finally:c.close()
 control.install(path)
