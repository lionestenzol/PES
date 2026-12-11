"""Synthetic end-to-end schema discovery acceptance."""
import sqlite3, hashlib, json, sys
from pathlib import Path
from contextlib import closing
import pes, control, pes_next as nxt, sqlite_discovery as d, sqlite_bridge as old, connectivity as base, capabilities as cap
root=Path(sys.argv[1]).resolve();root.mkdir(exist_ok=False)
src=root/'inventory.db';db=root/'pes_working.db'
with closing(sqlite3.connect(src)) as c:
    c.executescript('CREATE TABLE suppliers(id INTEGER PRIMARY KEY,name TEXT); CREATE TABLE products(id INTEGER PRIMARY KEY,supplier_id INTEGER REFERENCES suppliers(id),sku TEXT); CREATE TABLE "stock ledger"(product_id INTEGER REFERENCES products(id),qty INTEGER); CREATE VIEW private_view AS SELECT * FROM products; INSERT INTO suppliers VALUES(1,"PRIVATE_ROW");')
    c.commit()
sha=lambda:hashlib.sha256(src.read_bytes()).hexdigest()
original=src.read_bytes();before=sha();pes.initialize(db);control.install(db)
checks=[]
def check(name,condition):
    assert condition,name
    checks.append(name);print('PASS',name)
with closing(pes.connect(db)) as c:
    old.install(c);d.install(c)
    ref=d.grant(c,'inventory',src,'synthetic-demo')
    plan=nxt.discover(c,'Map inventory database schema',{'source':ref},d.OUT)
    r=nxt.Engine(c,'discover').orchestrate(plan)
    check('completed',r['run']['status']=='completed')
    result=r['output']['result']
    check('three unfamiliar tables',[x['name'] for x in result]==['products','stock ledger','suppliers'])
    check('foreign keys detected',sum(len(x['foreign_keys']) for x in result)==2)
    check('primary key detected',result[0]['columns'][0]['pk']==1)
    check('no private row data','PRIVATE_ROW' not in json.dumps(result))
    check('proof passed',len(r['proof'])==1 and r['proof'][0]['result']=='pass')
    check('source unchanged',sha()==before)
    with closing(sqlite3.connect(src)) as s:s.execute('CREATE TABLE unexpected(x)');s.commit()
    failed=nxt.Engine(c,'changed').orchestrate(plan)
    check('changed snapshot fails',failed['run']['status']=='failed')
    src.write_bytes(original)
    check('source restored after deliberate mutation',sha()==before)
    base.revoke(c,ref['value'],'demo complete')
    try:nxt.check_plan(c,plan)
    except cap.ContractError:check('revoked grant rejected',True)
    else:check('revoked grant rejected',False)
    check('database integrity',c.execute('PRAGMA integrity_check').fetchone()[0]=='ok')
    check('foreign key integrity',not c.execute('PRAGMA foreign_key_check').fetchall())
    (root/'discovery_receipt.json').write_text(json.dumps({'checks':checks,'success':r,'changed':failed},indent=2))
print('TOTAL',len(checks))
