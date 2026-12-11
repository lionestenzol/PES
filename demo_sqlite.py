"""End-to-end SQLite resource experiment with synthetic business data."""
import argparse, json, hashlib, sqlite3
from pathlib import Path
from contextlib import closing
import pes, control, intelligence as i, sqlite_bridge as bridge, connectivity as base

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--directory',required=True);args=p.parse_args()
    root=Path(args.directory).resolve();root.mkdir(parents=True,exist_ok=True)
    src=root/'business.db';db=root/'pes_working.db';out=root/'sqlite_acceptance.json'
    if src.exists() or db.exists() or out.exists():raise SystemExit('Use an empty output directory')
    rows=[(1,'Fuel',3400),(2,'Fuel',2560),(3,'Food',1250),(4,'Maintenance',6800),(5,'Food',-300),(6,'Parking',450),(7,'Tools',1999),(8,'Fuel',1200)]
    with closing(sqlite3.connect(src)) as c:
        c.execute('CREATE TABLE expenses(id INTEGER PRIMARY KEY, category TEXT NOT NULL, amount_cents INTEGER NOT NULL) STRICT');c.executemany('INSERT INTO expenses VALUES(?,?,?)',rows);c.commit()
    sha=lambda:hashlib.sha256(src.read_bytes()).hexdigest()
    before=sha();pes.initialize(db);control.install(db)
    checks=[];results={}
    def check(name,condition):
        assert condition,name;checks.append(name);print('PASS',name)
    with closing(pes.connect(db)) as c:
        bridge.install(c);ref=bridge.grant(c,'business',src,'synthetic-demo-operator')
    for session,request,expected in [('report','Prepare an expense report','Food: 950 cents\nFuel: 7160 cents\nMaintenance: 6800 cents\nParking: 450 cents\nTools: 1999 cents\nRows: 8\nNet: 17359 cents'),('net','Calculate net expenditure',17359),('categories','List distinct categories',['Food','Fuel','Maintenance','Parking','Tools'])]:
        with closing(pes.connect(db)) as c:
            i.create_session(c,session,request);missing=i.assess(c,session);check(session+' missing data blocks planning',missing['decision']['status']=='clarification')
            i.attach(c,session,{'source':ref});review=i.assess(c,session);check(session+' plan proposed',review['decision']['status']=='proposed');i.approve(c,review['review_id'],review['plan_sha256']);q=control.enqueue(c,'intake',review['review_id'])
        job=control.work(db);receipt=job['receipt'];check(session+' completed',receipt['run']['status']=='completed');check(session+' result matches independent fixture',receipt['output']['result']==expected);check(session+' no CSV conversion',bridge.OP in [t['operation_id'] for t in receipt['tickets']] and 'csv.normalize/v1' not in [t['operation_id'] for t in receipt['tickets']]);check(session+' all proof checks passed',all(x['result']=='pass' for x in receipt['proof']) and len(receipt['proof'])==len(receipt['tickets']));results[session]={'review':review,'job':job}
    with closing(sqlite3.connect(src)) as c:
        independent=[list(x) for x in c.execute('SELECT category,sum(amount_cents) FROM expenses GROUP BY category ORDER BY category')];count,total=c.execute('SELECT count(*),sum(amount_cents) FROM expenses').fetchone()
    check('independent direct SQL total matches PES',total==results['net']['job']['receipt']['output']['result']);check('source SHA-256 unchanged after all operations',before==sha())
    with closing(pes.connect(db)) as c:
        # Plan approved, then source changes. Must fail during actual read, not silently use new data.
        i.create_session(c,'changed','Calculate net expenditure');i.attach(c,'changed',{'source':ref});review=i.assess(c,'changed');i.approve(c,review['review_id'],review['plan_sha256']);control.enqueue(c,'intake',review['review_id'])
    # Mutate separate test source intentionally, then restore original bytes after failure.
    original=src.read_bytes()
    with closing(sqlite3.connect(src)) as c:c.execute('UPDATE expenses SET amount_cents=9999 WHERE id=1');c.commit()
    try:
        changed=control.work(db);r=changed['receipt'];check('changed snapshot rejected',r['run']['status']=='failed' and 'changed since approval' in r['stop_reason']);check('changed snapshot never reaches downstream calculation',sum(x['current_state']=='completed' for x in r['tickets'])==0);results['changed']={'review':review,'job':changed}
    finally:src.write_bytes(original)
    with closing(pes.connect(db)) as c:
        base.revoke(c,ref['value'],'experiment complete');i.create_session(c,'revoked','Calculate net expenditure');i.attach(c,'revoked',{'source':ref});r=i.assess(c,'revoked');check('revoked source not executable',r['decision']['status']=='clarification');results['revoked']=r
        check('canonical working DB integrity',c.execute('PRAGMA integrity_check').fetchone()[0]=='ok');check('canonical working DB foreign keys',not c.execute('PRAGMA foreign_key_check').fetchall());counts={t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('runs','tickets','proof_checks','connector_observations','control_jobs')}
    check('source restored after deliberate negative test',sha()==before)
    out.write_text(json.dumps({'scope':'synthetic data; experimental read-only adapter; programmatic approval','source_sha256':before,'independent_sql':{'categories':independent,'count':count,'total_cents':total},'counts':counts,'checks':checks,'results':results},indent=2)+'\n')
    print('TOTAL',len(checks),'passed; SQL total',total,'cents; counts',counts)
if __name__=='__main__':main()
