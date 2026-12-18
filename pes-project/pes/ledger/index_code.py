"""Map local Python code without importing or executing scanned code."""
import argparse, ast, hashlib, json, os, re, sqlite3, sys, uuid
from pathlib import Path
from . import pes
LIMIT=1000
MAX_BYTES=256*1024
SKIP={'__pycache__','node_modules','venv','env','build','dist','site-packages'}

def function_signature(n):
    a=n.args
    # Store syntax categories and names, not literal defaults or annotation expressions.
    return {'positional_only':[x.arg for x in a.posonlyargs],'positional':[x.arg for x in a.args],'keyword_only':[x.arg for x in a.kwonlyargs],'vararg':a.vararg.arg if a.vararg else None,'kwarg':a.kwarg.arg if a.kwarg else None,'default_count':len(a.defaults),'keyword_default_count':sum(x is not None for x in a.kw_defaults),'annotated_args':[x.arg for x in a.posonlyargs+a.args+a.kwonlyargs if x.annotation is not None],'return_annotated':n.returns is not None}
def dotted(n):
    if isinstance(n,ast.Name):return n.id
    if isinstance(n,ast.Attribute):
        base=dotted(n.value);return base+'.'+n.attr if base else None
    return None
class Visitor(ast.NodeVisitor):
    def __init__(self,relative,sha,imports):self.relative=relative;self.sha=sha;self.imports=imports;self.stack=[];self.rows=[]
    def visit_ClassDef(self,node):
        self.stack.append(node.name);self.generic_visit(node);self.stack.pop()
    def visit_FunctionDef(self,node):
        q='.'.join(self.stack+[node.name]);calls=sorted({d for x in ast.walk(node) if isinstance(x,ast.Call) and (d:=dotted(x.func))})
        self.rows.append({'symbol_id':hashlib.sha256(f'{self.relative}:{q}:{node.lineno}:{self.sha}'.encode()).hexdigest(),'relative_path':self.relative,'qualified_name':q,'kind':'async_function' if isinstance(node,ast.AsyncFunctionDef) else 'function','line_no':node.lineno,'source_sha256':self.sha,'signature':function_signature(node),'calls':calls,'imports':self.imports,'status':'candidate'})
        self.stack.append(node.name);self.generic_visit(node);self.stack.pop()
    visit_AsyncFunctionDef=visit_FunctionDef

def scan(root):
    root=Path(root).resolve(strict=True)
    if not root.is_dir():raise ValueError('Repository root must be a directory')
    result={'scan_id':uuid.uuid4().hex,'root_label':root.name,'file_count':0,'skipped_count':0,'errors':[],'symbols':[],'truncated':False}
    stop=False
    for folder,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if not d.startswith('.') and d not in SKIP and not (Path(folder)/d).is_symlink())
        for file in sorted(files):
            if not file.endswith('.py') or file.startswith('.'):continue
            if result['file_count']>=LIMIT:result['truncated']=True;stop=True;break
            path=Path(folder)/file;relative=path.relative_to(root).as_posix()
            if path.is_symlink():result['skipped_count']+=1;continue
            result['file_count']+=1
            try:
                with path.open('rb') as f:raw=f.read(MAX_BYTES+1)
                if len(raw)>MAX_BYTES:result['skipped_count']+=1;continue
                tree=ast.parse(raw,filename=relative);imports=sorted({x.name for n in ast.walk(tree) if isinstance(n,ast.Import) for x in n.names}|{('.'*n.level)+(n.module or '') for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)})
                v=Visitor(relative,hashlib.sha256(raw).hexdigest(),imports);v.visit(tree);result['symbols'].extend(v.rows)
            except (OSError,SyntaxError,ValueError,RecursionError) as e:result['errors'].append({'relative_path':relative,'error':type(e).__name__})
        if stop:break
    return result

def store(c,result):
    c.execute('BEGIN IMMEDIATE')
    try:
        for statement in (Path(__file__).with_name('migrations')/'003_code_inventory.sql').read_text().split(';'):
            if statement.strip():c.execute(statement)
        c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(3,'Static Python code inventory; no execution authorization')")
        sid=result['scan_id'];c.execute('INSERT INTO code_scans(scan_id,root_label,file_count,skipped_count,error_count) VALUES(?,?,?,?,?)', (sid,result['root_label'],result['file_count'],result['skipped_count'],len(result['errors'])))
        for s in result['symbols']:
            c.execute('INSERT INTO code_symbols VALUES(?,?,?,?,?,?,?,?,?,?,?)',(sid,s['symbol_id'],s['relative_path'],s['qualified_name'],s['kind'],s['line_no'],s['source_sha256'],pes.json_text(s['signature']),pes.json_text(s['calls']),pes.json_text(s['imports']),s['status']))
        for e in result['errors']:c.execute('INSERT INTO code_scan_errors VALUES(?,?,?)',(sid,e['relative_path'],e['error']))
        c.commit()
    except BaseException:c.rollback();raise

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root');p.add_argument('--db',required=True);args=p.parse_args();path=Path(args.db)
    try:
        if not path.is_file() or path.samefile(pes.BASELINE):raise ValueError('Use a separate PES working database')
        r=scan(args.root);c=pes.connect(path)
        try:store(c,r)
        finally:c.close()
        print(json.dumps(r,indent=2));return 0
    except (ValueError,OSError,sqlite3.Error) as e:print(str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
