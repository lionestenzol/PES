"""Demonstrate actual historical reuse on fresh data through conversational approval."""
import argparse,json
from pathlib import Path
from contextlib import closing
import pes,experience as e,intelligence as i,capabilities as cap

def demo(path):
    pes.initialize(path)
    with closing(pes.connect(path)) as c:
        records=[]
        for session,source,expected in [('initial',cap.FIXTURE,4000),('later','category,amount_cents\nNew,125\nNew,-25\nOther,300\n',400),('bad','category,amount_cents\nFood,3.5\n',None),('final','category,amount_cents\nNew,42\n',42)]:
            i.create_session(c,session,'Calculate net expenditure');i.attach(c,session,{'source':{'type':'expense.csv/v1','value':source}})
            r=i.assess(c,session);i.approve(c,r['review_id'],r['plan_sha256']);receipt=i.execute(c,r['review_id']);assert receipt['run']['status']==('completed' if expected is not None else 'failed')
            if expected is not None:assert receipt['output']['result']==expected
            records.append({'session':session,'review':r,'receipt':receipt,'index_update':e.refresh(c),'statistics':e.stats(c)})
        assert records[0]['review']['planning_selection']['strategy']=='fresh-discovery'
        assert all(x['review']['planning_selection']['strategy']=='historical-pattern' for x in records[1:])
        assert len(e.stats(c)['patterns'])==1
        t=c.execute('SELECT template_json FROM experience_patterns').fetchone()[0]
        return {'scope':'Synthetic local data; explicit programmatic approval; actual execution','runs':records,'template':json.loads(t),'final_statistics':e.stats(c)}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='experience-demo.db');p.add_argument('--out',default='experience-receipt.json');a=p.parse_args();path=Path(a.db)
    if path.exists():raise SystemExit('Use a fresh database filename')
    r=demo(path);Path(a.out).write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
    for x in r['runs']:print(x['session'],x['review']['planning_selection']['strategy'],x['receipt']['run']['status'],x['receipt']['output'])
    print(json.dumps(r['final_statistics'],indent=2))
