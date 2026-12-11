"""Execute a natural-language clarification and approval demo on a new database."""
import argparse,json
from pathlib import Path
from contextlib import closing
import intelligence as i,pes,capabilities as cap
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='intake-demo.db');p.add_argument('--out');a=p.parse_args();path=Path(a.db)
 pes.initialize(path);i.migrate(path)
 with closing(pes.connect(path)) as c:
  i.create_session(c,'expense','Prepare an expense report');missing=i.assess(c,'expense');i.attach(c,'expense',{'source':{'type':'expense.csv/v1','value':cap.FIXTURE}});r=i.assess(c,'expense');approval=i.approve(c,r['review_id'],r['plan_sha256']);receipt=i.execute(c,r['review_id'])
  i.create_session(c,'text','Please count the words');i.attach(c,'text',{'source':{'type':'text.raw/v1','value':'Alpha beta ALPHA gamma beta alpha'}});t=i.assess(c,'text');ta=i.approve(c,t['review_id'],t['plan_sha256']);tr=i.execute(c,t['review_id'])
  result={'missing_input':missing,'expense_review':r,'expense_approval':approval,'expense_history':i.history(c,'expense'),'expense_receipt':receipt,'text_review':t,'text_approval':ta,'text_history':i.history(c,'text'),'text_receipt':tr}
  if a.out:Path(a.out).write_text(json.dumps(result,indent=2)+'\n')
  print(missing['decision']['question']);print('Expense:',receipt['run']['status'],receipt['output']);print('Text:',tr['run']['status'],tr['output']);assert receipt['run']['status']==tr['run']['status']=='completed'
