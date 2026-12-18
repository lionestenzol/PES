"""Allowlisted ingestion contracts. Each handler returns verified metadata and projects facts."""
from pathlib import Path
from . import repository_bridge as repo
from dataclasses import dataclass
from . import pes; from . import ingestion as ing; from . import sqlite_discovery as d; from . import sqlite_bridge as bridge; from . import connectivity as con

@dataclass(frozen=True)
class Contract:
    operation: str
    kind: str
    output_type: str
    inspect: object
    project: object

def schema_metadata(g,result):
    actual=d.inspect(bridge.snapshot(g))
    ing.require(actual==result,'Source changed after proof')
    return actual

def text_metadata(g,result):
    p=Path(g['locator'])
    ing.require(p.resolve(strict=True)==p and p.is_file(),'File locator changed')
    with p.open('rb') as f:b=f.read(g['max_bytes']+1)
    ing.require(0<len(b)<=g['max_bytes'] and con.digest(b)==g['expected_sha256'],'Source changed after proof')
    ing.require(b.decode('utf-8','strict')==result,'Text evidence mismatch')
    return {'kind':'utf8_text_metadata/v1','byte_count':len(b),'character_count':len(result),'line_count':len(result.splitlines()),'sha256':con.digest(b)}

def text_project(c,run,ticket,sid,g,metadata):
    c.execute("INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,'resource',?,'Text file snapshot')",(sid,run))
    c.execute("INSERT INTO resources(resource_id,resource_type,locator,purpose,availability,authorization) VALUES(?,'text_file_snapshot',?,'Historical text metadata','unknown','unknown')",(sid,g['locator']))
    fid=ing.key(sid,'metadata')
    c.execute("INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,'fact',?,'Verified text metadata')",(fid,run))
    c.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,'text.metadata',?,?,'verified')",(fid,sid,pes.json_text(metadata),ticket))
    c.execute("INSERT INTO object_links(from_id,to_id,relation,context_run_id) VALUES(?,?,'describes',?)",(fid,sid,run))

def repository_metadata(g,result):
    actual=repo.inspect(repo.snapshot(g))
    ing.require(actual==result,'Repository changed after proof')
    return actual

def repository_project(c,run,ticket,sid,g,metadata):
    c.execute("INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,'resource',?,'Python repository snapshot')",(sid,run))
    c.execute("INSERT INTO resources(resource_id,resource_type,locator,purpose,availability,authorization) VALUES(?,'python_repository_snapshot',?,'Static code metadata','unknown','unknown')",(sid,g['locator']))
    def fact(parent,kind,name,value):
        fid=ing.key(parent,kind,name)
        c.execute("INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,'fact',?,?)",(fid,run,name))
        c.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,?,?,?,'verified')",(fid,parent,'python.'+kind,pes.json_text(value),ticket))
        c.execute("INSERT INTO object_links(from_id,to_id,relation,context_run_id) VALUES(?,?,?,?)",(parent,fid,'declares_'+kind,run))
        return fid
    for f in metadata:
        fid=fact(sid,'file',f['path'],f)
        for kind in ('classes','functions','imports','calls'):
            for name in sorted(set(f[kind])):fact(fid,kind,name,{'name':name,'status':'static_candidate'})

CONTRACTS={
 repo.OP:Contract(repo.OP,'python_repository_snapshot',repo.OUT,repository_metadata,repository_project),
 d.OP:Contract(d.OP,'sqlite_schema_snapshot',d.OUT,schema_metadata,lambda *a:ing.project(*a)),
 con.KINDS['file'][0]:Contract(con.KINDS['file'][0],'text_file_snapshot','text.raw/v1',text_metadata,text_project),
}
def install(c,operation):
    ing.require(operation in CONTRACTS,'Unsupported ingestion contract')
    c.execute('CREATE TABLE IF NOT EXISTS ingestion_contracts(operation_id TEXT PRIMARY KEY REFERENCES operations, kind TEXT NOT NULL, output_type TEXT NOT NULL REFERENCES data_types)')
    x=CONTRACTS[operation]
    c.execute('INSERT OR IGNORE INTO ingestion_contracts VALUES(?,?,?)',(x.operation,x.kind,x.output_type))
    resolve(c,operation)

def resolve(c,operation):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingestion_contracts'").fetchone():return CONTRACTS.get(operation) if operation==d.OP else None
    row=c.execute('SELECT * FROM ingestion_contracts WHERE operation_id=?',(operation,)).fetchone()
    if not row:return None
    x=CONTRACTS.get(operation)
    ing.require(x is not None and row['kind']==x.kind and row['output_type']==x.output_type,'Ingestion contract mismatch')
    return x
