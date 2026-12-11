"""Reproducible file + loopback HTTP demonstration. No public network or credentials."""
import argparse,json,tempfile,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from contextlib import closing
import pes,connectivity as con,intelligence as i
class Handler(BaseHTTPRequestHandler):
    calls=0
    def do_GET(self):
        type(self).calls+=1
        self.send_response(200);self.send_header('Content-Type','text/plain');self.end_headers();self.wfile.write(b'alpha beta alpha gamma beta alpha')
    def log_message(self,*args):pass

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='connectivity-demo.db');p.add_argument('--out');a=p.parse_args();db=Path(a.db)
    pes.initialize(db);con.install(db)
    srv=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
    try:
        with tempfile.TemporaryDirectory() as tmp,closing(pes.connect(db)) as c:
            f=Path(tmp)/'sample.txt';f.write_text('pear apple pear plum')
            refs={'file':con.grant(c,'file','local_sample',str(f),'demo-operator'), 'http':con.grant(c,'http','http_sample',f'http://127.0.0.1:{srv.server_port}/text','demo-operator')}
            result={}
            for name,request in [('file','Count word frequency'),('http','Please count the words')]:
                i.create_session(c,name,request);i.attach(c,name,{'source':refs[name]});r=i.assess(c,name);approval=i.approve(c,r['review_id'],r['plan_sha256']);receipt=i.execute(c,r['review_id']);assert receipt['run']['status']=='completed';result[name]={'review':r,'approval':approval,'receipt':receipt}
            assert result['file']['receipt']['output']['result']=={'apple':1,'pear':2,'plum':1};assert result['http']['receipt']['output']['result']==6;assert Handler.calls==1
            assert i.execute(c,result['http']['review']['review_id'])==result['http']['receipt'];assert Handler.calls==1
            result['http_request_count']=Handler.calls
            con.revoke(c,refs['http']['value'],'Demo finished; permission withdrawn')
            result['revocation']={'grant_id':refs['http']['value']['grant_id'],'reason':'Demo finished; permission withdrawn'}
            if a.out:Path(a.out).write_text(json.dumps(result,indent=2)+'\n')
            print('File:',result['file']['receipt']['output']);print('HTTP:',result['http']['receipt']['output']);print('HTTP GET requests:',Handler.calls)
    finally:srv.shutdown();srv.server_close();thread.join()
if __name__=='__main__':main()
