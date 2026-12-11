"""Actual recovery demonstration: conversational intake, failed work, approved repair and proof-gated re-entry."""
import argparse,json
from pathlib import Path
from contextlib import closing
import pes,intelligence as i,resilience as r,experience as e,pes_next as nxt

def demo(path):
    pes.initialize(path)
    results=[]
    with closing(pes.connect(path)) as c:
        for name,raw,corrected,expected in [('format','category,amount_cents\nFood, 42 \nTools,-2\n',None,40),('ambiguous','category,amount_cents\nFood,3.5\n','category,amount_cents\nFood,350\n',350)]:
            i.create_session(c,name,'Calculate net expenditure');i.attach(c,name,{'source':{'type':'expense.csv/v1','value':raw}})
            review=i.assess(c,name);i.approve(c,review['review_id'],review['plan_sha256']);failed=i.execute(c,review['review_id']);assert failed['run']['status']=='failed'
            rid=failed['run']['run_id'];diagnosis=r.diagnose(c,rid);blocked=None
            if corrected is not None:
                try:r.propose(c,rid)
                except ValueError as exc:blocked=str(exc)
                else:raise AssertionError('Ambiguous data must not be auto-corrected')
            case=r.propose(c,rid,corrected);approval=r.approve(c,case['case_id'],case['review_sha256'],'demo operator');child=r.execute(c,case['case_id']);assert child['run']['status']=='completed' and child['output']['result']==expected
            assert nxt.Engine(c,rid).show()==failed
            results.append({'session':name,'failure_receipt':failed,'diagnosis':diagnosis,'automatic_repair_blocked':blocked,'case':case,'approval':approval,'recovery_receipt':child,'original_receipt_unchanged':True,'resolution':dict(c.execute('SELECT * FROM resolutions WHERE failure_id=?',(case['failure_id'],)).fetchone())})
        return {'scope':'Synthetic local data; actual execution; programmatic operator approval; corrected amount explicitly supplied','cases':results,'experience_refresh':e.refresh(c),'experience_statistics':e.stats(c)}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='recovery-demo.db');p.add_argument('--out',default='recovery-receipt.json');a=p.parse_args();path=Path(a.db)
    if path.exists():raise SystemExit('Use a fresh database filename')
    result=demo(path);Path(a.out).write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    for item in result['cases']:print(item['session'],item['failure_receipt']['run']['status'],'->',item['recovery_receipt']['run']['status'],item['recovery_receipt']['output'])
