"""Execute a governed self-audit and two fixture-verified mapping improvements."""
import argparse,json
from pathlib import Path
import pes,development as d,experience
from contextlib import closing
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='development-demo.db');p.add_argument('--out');a=p.parse_args();path=Path(a.db)
 if path.exists():raise SystemExit('Use a new demo database')
 pes.initialize(path)
 with closing(pes.connect(path)) as c:
  before=d.audit(c);receipts=[]
  for op in ('words.count/v1','rows.net/v1'):
   proposal=d.propose(c,before['audit_id'],op);d.approve(c,proposal['proposal_id'],proposal['review_sha256'],'synthetic demo operator');receipt=d.execute(c,proposal['proposal_id']);assert receipt['development']['outcome']['outcome']=='applied';receipts.append(receipt)
  after=d.audit(c)
  result={'scope':'Synthetic fixtures; programmatic approvals; no source changes','before':before,'receipts':receipts,'after':after,'experience_refresh':experience.refresh(c),'implementation_refs':[dict(r) for r in c.execute('SELECT * FROM implementation_refs ORDER BY ref_id')]}
 text=json.dumps(result,indent=2,ensure_ascii=False)
 if a.out:Path(a.out).write_text(text+'\n')
 else:print(text)
