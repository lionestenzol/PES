"""Map verified repository snapshots to non-executable capability candidates."""
import ast, io, zipfile
from . import pes; from . import pes_next as nxt; from . import ingestion as ing; from . import repository_bridge as repo; from . import connectivity as con

def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS capability_candidates(
      candidate_id TEXT PRIMARY KEY REFERENCES objects,
      snapshot_id TEXT NOT NULL REFERENCES ingestion_snapshots,
      ticket_id TEXT NOT NULL REFERENCES tickets,
      path TEXT NOT NULL, qualified_name TEXT NOT NULL, line INTEGER NOT NULL,
      contract_json TEXT NOT NULL CHECK(json_valid(contract_json)),
      status TEXT NOT NULL CHECK(status='discovered'),
      UNIQUE(snapshot_id,path,qualified_name,line))""")
    for verb in ('UPDATE','DELETE'):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS candidate_no_{verb.lower()} BEFORE {verb} ON capability_candidates BEGIN SELECT RAISE(ABORT,'immutable candidate'); END")

def describe(tree):
    rows=[]
    class Visitor(ast.NodeVisitor):
        def __init__(self):self.scope=[]
        def visit_ClassDef(self,n):
            self.scope.append(n.name);self.generic_visit(n);self.scope.pop()
        def visit_FunctionDef(self,n):
            a=n.args
            def arg(x,kind,default):
                return {'name':x.arg,'kind':kind,'annotation':ast.unparse(x.annotation) if x.annotation else None,'has_default':default}
            positional=a.posonlyargs+a.args
            inputs=[arg(x,'positional_only' if i<len(a.posonlyargs) else 'positional_or_keyword',i>=len(positional)-len(a.defaults)) for i,x in enumerate(positional)]
            if a.vararg:inputs.append(arg(a.vararg,'var_positional',False))
            inputs.extend(arg(x,'keyword_only',d is not None) for x,d in zip(a.kwonlyargs,a.kw_defaults))
            if a.kwarg:inputs.append(arg(a.kwarg,'var_keyword',False))
            calls=[]
            class Calls(ast.NodeVisitor):
                def visit_Call(self,node):
                    calls.append(ast.unparse(node.func));self.generic_visit(node)
                def visit_FunctionDef(self,node):pass
                visit_AsyncFunctionDef=visit_FunctionDef
                def visit_ClassDef(self,node):pass
                def visit_Lambda(self,node):pass
            v=Calls()
            for stmt in n.body:v.visit(stmt)
            name='.'.join(self.scope+[n.name])
            rows.append((name,n.lineno,{'inputs':inputs,'output_annotation':ast.unparse(n.returns) if n.returns else None,'async':isinstance(n,ast.AsyncFunctionDef),'dependencies':[{'expression':s,'status':'unresolved'} for s in sorted(set(calls))],'execution_requirements':['resolve callable and dependencies','validate input and output types','approve executor and permissions'],'proof_requirements':['define expected behavior','test input/output and failure cases','verify implementation identity'],'execution_authorized':False}))
            self.scope.append(n.name);self.generic_visit(n);self.scope.pop()
        visit_AsyncFunctionDef=visit_FunctionDef
    Visitor().visit(tree)
    return rows

def map_run(c,run):
    c.execute('BEGIN IMMEDIATE')
    try:
        receipt=nxt.Engine(c,run).show()
        ing.require(receipt['run']['status']=='completed','Run not completed')
        a=c.execute("""SELECT a.* FROM ingestion_applications a JOIN tickets t USING(ticket_id)
          WHERE a.run_id=? AND t.operation_id=? AND t.current_state='completed'""",(run,repo.OP)).fetchall()
        ing.require(len(a)==1,'One verified repository application required')
        a=a[0];sid=a['snapshot_id'];ticket=a['ticket_id']
        ing.require(any(x['ticket_id']==ticket and x['snapshot_id']==sid for x in receipt.get('ingestion',[])),'Receipt mismatch')
        ing.require(c.execute("SELECT 1 FROM attempts JOIN proof_checks USING(attempt_id) WHERE ticket_id=? AND status='succeeded' AND result='pass'",(ticket,)).fetchone(),'Proof absent')
        g=con.get_grant(c,'file',{'grant_id':a['grant_id'],'revision':a['revision']})
        b=repo.snapshot(g); inventory=repo.inspect(b)
        ing.require(pes.digest(pes.json_text(inventory))==a['schema_sha256'] and g['expected_sha256']==a['source_sha256'],'Snapshot mismatch')
        ing.require(c.execute('SELECT 1 FROM ingestion_snapshots WHERE snapshot_id=? AND schema_sha256=? AND source_sha256=?',(sid,a['schema_sha256'],a['source_sha256'])).fetchone(),'Snapshot ledger absent')
        install(c)
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            for f in inventory:
                parent=ing.key(sid,'file',f['path'])
                for name,line,contract in describe(ast.parse(z.read(f['path']))):
                    cid=ing.key(sid,'candidate',f['path'],name,line)
                    data=pes.json_text(contract)
                    old=c.execute('SELECT contract_json FROM capability_candidates WHERE candidate_id=?',(cid,)).fetchone()
                    if old:
                        ing.require(old[0]==data,'Candidate conflict');continue
                    c.execute("INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,'fact',?,?)",(cid,run,name))
                    c.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,'python.capability_candidate',?,?,'verified')",(cid,parent,data,ticket))
                    c.execute("INSERT INTO object_links(from_id,to_id,relation,context_run_id) VALUES(?,?,'declares_candidate',?)",(parent,cid,run))
                    c.execute("INSERT INTO capability_candidates VALUES(?,?,?,?,?,?,?,'discovered')",(cid,sid,ticket,f['path'],name,line,data))
        rows=[dict(r) for r in c.execute('SELECT * FROM capability_candidates WHERE snapshot_id=? ORDER BY path,line',(sid,))]
        c.commit();return rows
    except BaseException:c.rollback();raise

if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    from contextlib import closing
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database');p.add_argument('run')
    args=p.parse_args()
    if not Path(args.database).is_file():p.error('Existing PES database required')
    with closing(pes.connect(args.database)) as c:
        print(json.dumps(map_run(c,args.run),indent=2))
