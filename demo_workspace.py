"""Execute the workspace's real loopback HTTP API using synthetic data."""
import argparse,http.client,json,threading,secrets
from contextlib import closing
from pathlib import Path
import workspace

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='workspace-demo.db');p.add_argument('--out',default='workspace-demo.json');a=p.parse_args()
 if Path(a.db).exists() or Path(a.out).exists():raise SystemExit('Refusing to overwrite demonstration database or output')
 db=workspace.prepare(a.db);token=secrets.token_urlsafe(32)
 with workspace.Server(db,0,token) as server:
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  def call(action,**fields):
   with closing(http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=30)) as h:
    h.request('POST','/api',json.dumps({'action':action,**fields}),{'Origin':server.origin,'Authorization':'Bearer '+token,'Content-Type':'application/json'});res=h.getresponse();body=json.loads(res.read())
    if res.status!=200:raise RuntimeError(body)
    return body['result']
  try:
   call('start',session='demo',text='Prepare an expense report')
   clarification=call('assess',session='demo');assert clarification['decision']['status']=='clarification'
   call('attach',session='demo',name='source',type='expense.csv/v1',value='category,amount_cents\nFood,1200\nFood,800\nTools,2500\nTools,-500\n')
   plan=call('assess',session='demo');assert plan['requires_approval']
   approval=call('approve',kind='intake',target=plan['review_id'],sha=plan['plan_sha256']);queued=call('enqueue',kind='intake',target=plan['review_id']);finished=call('work');assert finished['receipt']['run']['status']=='completed'
   evidence={'format':'pes/workspace-demo/v1','transport':'actual loopback HTTP','approval':'synthetic programmatic operator approval','clarification':clarification,'plan':plan,'approval':approval,'queued':queued,'finished':finished,'health':call('health'),'overview':call('overview')}
   Path(a.out).write_text(json.dumps(evidence,indent=2)+'\n');print(json.dumps({'status':finished['receipt']['run']['status'],'output':finished['receipt']['output'],'receipt':a.out},indent=2))
  finally:server.shutdown();thread.join()
if __name__=='__main__':main()
