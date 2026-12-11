import sys,json,zipfile
from pathlib import Path
from contextlib import closing
import pes,control,sqlite_discovery as d,repository_bridge as repo,ingestion_runtime as ir,pes_next as nxt,capability_mapping as mapping,capability_verification as v
root=Path(sys.argv[1]).resolve();root.mkdir()
db=root/'pes_working.db';src=root/'repository.zip'
with zipfile.ZipFile(src,'w') as z:z.writestr('app.py','def double(x: int) -> int: return x*2\ndef unsupported(x: int) -> int: return abs(x)\n')
pes.initialize(db);control.install(db)
with closing(pes.connect(db)) as c:
 d.install(c);repo.install(c);ir.install(c,repository=True)
 ref=repo.grant(c,'repository',src,'demo')
 receipt=nxt.Engine(c,'repo').orchestrate(nxt.discover(c,'Map repository',{'source':ref},repo.OUT))
 rows=mapping.map_run(c,'repo')
 spec={'inputs':{'x':{'type':'integer'}},'output':{'type':'integer'},'cases':[{'inputs':{'x':2},'expected':4},{'inputs':{'x':-3},'expected':-6}],'approved_by':'demo','permission':'verification_only'}
 results=[v.verify(c,r['candidate_id'],spec) for r in rows]
 assert [r['status'] for r in results]==['passed','failed']
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()
 (root/'evidence.json').write_text(json.dumps(results,indent=2))
 (root/'receipt.json').write_text(json.dumps(receipt,indent=2))
 print('Passed: 1; failed: 1; integrity: ok; foreign key violations: 0')
