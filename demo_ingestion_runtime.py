import sys,sqlite3,json
from pathlib import Path
from contextlib import closing
import pes,control,pes_next as nxt,sqlite_discovery as d,ingestion as ing,ingestion_runtime as ir
root=Path(sys.argv[1]).resolve();root.mkdir(exist_ok=False)
src=root/'inventory.db';db=root/'pes_working.db'
with closing(sqlite3.connect(src)) as c:
    c.executescript('CREATE TABLE supplier(id INTEGER PRIMARY KEY);CREATE TABLE product(id INTEGER PRIMARY KEY,supplier_id INTEGER REFERENCES supplier(id));CREATE TABLE stock(id INTEGER PRIMARY KEY,product_id INTEGER REFERENCES product(id),qty INTEGER);');c.commit()
pes.initialize(db);control.install(db)
with closing(pes.connect(db)) as c:
    d.install(c);ir.install(c)
    ref=d.grant(c,'inventory',src,'synthetic-demo-operator')
    plan=nxt.discover(c,'Discover inventory schema',{'source':ref},d.OUT)
    receipt=nxt.Engine(c,'inventory-discovery').orchestrate(plan)
    sid=receipt["ingestion"][0]["snapshot_id"]
    result={'discovery_receipt':receipt,'ingestion':ing.history(c,'inventory'),'snapshot_id':sid,'facts':[dict(r) for r in c.execute("SELECT * FROM facts WHERE predicate LIKE 'sqlite.%'")],'edges':[dict(r) for r in c.execute("SELECT * FROM object_links WHERE relation IN ('contains_table','contains_column','declares_foreign_key_to')")]}
    (root/'ingestion_receipt.json').write_text(json.dumps(result,indent=2))
    print('Facts',len(result['facts']),'Edges',len(result['edges']))
