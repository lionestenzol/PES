import sys,zipfile,json
from pathlib import Path
from contextlib import closing
import pes,control,pes_next as nxt,sqlite_discovery as d,repository_bridge as repo,ingestion_runtime as ir
root=Path(sys.argv[1]).resolve();root.mkdir(exist_ok=False)
src=root/'repository.zip';db=root/'pes_working.db'
with zipfile.ZipFile(src,'w') as z:
 z.writestr('app.py','import math\nclass Calculator:\n def root(self,x): return math.sqrt(x)\n')
 z.writestr('utils.py','def double(x): return x*2\n')
pes.initialize(db);control.install(db)
with closing(pes.connect(db)) as c:
 d.install(c);repo.install(c);ir.install(c,repository=True)
 ref=repo.grant(c,'repository',src,'demo')
 r=nxt.Engine(c,'repo').orchestrate(nxt.discover(c,'Map Python repository',{'source':ref},repo.OUT))
 assert r['run']['status']=='completed'
 (root/'receipt.json').write_text(json.dumps(r,indent=2))
 print('Files',len(r['output']['result']),'facts',c.execute("select count(*) from facts where predicate like 'python.%'").fetchone()[0])
