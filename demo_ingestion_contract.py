import json,sys,sqlite3
from pathlib import Path
from contextlib import closing
import pes,control,pes_next as nxt,sqlite_discovery as d,connectivity as con,ingestion_runtime as ir
root=Path(sys.argv[1]).resolve();root.mkdir(exist_ok=False)
db=root/'pes_working.db';src=root/'inventory.db';txt=root/'notes.txt'
with closing(sqlite3.connect(src)) as c:c.execute('CREATE TABLE items(id INTEGER PRIMARY KEY,name TEXT)');c.commit()
txt.write_text('alpha beta\n',encoding='utf-8')
pes.initialize(db);control.install(db)
with closing(pes.connect(db)) as c:
 d.install(c);ir.install(c,text_metadata=True)
 cases=[('schema',d.grant(c,'inventory',src,'demo'),d.OUT),('text',con.grant(c,'file','notes',str(txt),'demo'),'text.count/v1')]
 receipts=[]
 for name,ref,goal in cases:
  r=nxt.Engine(c,name).orchestrate(nxt.discover(c,'Inspect approved source',{'source':ref},goal))
  assert r['run']['status']=='completed' and len(r['ingestion'])==1
  receipts.append(r)
 print('Ingested',[(r['ingestion'][0]['resource_type'],r['run']['status']) for r in receipts])
 (root/'receipts.json').write_text(json.dumps(receipts,indent=2))
