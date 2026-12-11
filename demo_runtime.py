"""One-command demonstration against a separate local working database."""
import argparse, json
from pathlib import Path
import pes,pes_next,capabilities
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='working.db');a=p.parse_args();path=Path(a.db)
    if not path.exists():pes.initialize(path)
    if path.samefile(pes.BASELINE):raise SystemExit('Use a working database, not pes.db')
    c=pes.connect(path)
    try:
        inputs={'source':{'type':'expense.csv/v1','value':capabilities.FIXTURE}}
        examples=[('demo-report','expense.report/v1',inputs),('demo-net','expense.net/v1',inputs),('demo-categories','expense.categories/v1',inputs),('demo-text','text.frequency/v1',{'source':{'type':'text.raw/v1','value':'Alpha beta ALPHA gamma beta alpha'}})]
        for rid,goal,values in examples:
            plan=pes_next.discover(c,'Produce verified '+goal,values,goal);r=pes_next.Engine(c,rid).orchestrate(plan)
            print(f'{rid}: {r["run"]["status"]}; {len(r["tickets"])} tickets; {len(r["proof"])} proof checks')
            print(json.dumps(r['output'],ensure_ascii=False))
            if r['run']['status']!='completed':raise SystemExit(2)
    finally:c.close()
