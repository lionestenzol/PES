"""Separate compound intents and preserve explicit fields without guessing."""
import json
from . import pes; from . import intelligence as intel; from . import pes_next as nxt
from .ingestion import require

def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS intent_batches(
        batch_id TEXT PRIMARY KEY, raw_input TEXT NOT NULL, specification_json TEXT NOT NULL CHECK(json_valid(specification_json)))""")
    c.execute("""CREATE TABLE IF NOT EXISTS intent_batch_items(
        batch_id TEXT NOT NULL REFERENCES intent_batches, ordinal INTEGER NOT NULL, session_id TEXT NOT NULL UNIQUE REFERENCES intake_sessions,
        fields_json TEXT NOT NULL CHECK(json_valid(fields_json)), status TEXT NOT NULL CHECK(status IN ('ready','blocked')),
        gaps_json TEXT NOT NULL CHECK(json_valid(gaps_json)), PRIMARY KEY(batch_id,ordinal))""")
    for t in ('intent_batches','intent_batch_items'):
        for verb in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_{verb.lower()} BEFORE {verb} ON {t} BEGIN SELECT RAISE(ABORT,'immutable intake batch'); END")
def prepare(c,batch,raw,items):
    nxt.name(batch)
    require(type(raw) is str and raw.strip() and len(raw.encode())<=8192,'Raw human intent required')
    require(type(items) is list and 1<=len(items)<=16,'Supply one to sixteen separated intents')
    install(c);require(not c.execute('SELECT 1 FROM intent_batches WHERE batch_id=?',(batch,)).fetchone(),'Batch already exists')
    nxt.con.hydrate(c)
    records=[]
    for index,item in enumerate(items,1):
        nxt.exact(item,['goal','target','parameters','constraints','sources'])
        require(type(item['parameters']) is dict and type(item['constraints']) is list and type(item['sources']) is dict,'Explicit input fields required')
        for k,val in item['sources'].items():
            nxt.name(k);nxt.exact(val,['type','value'])
        gaps=[]
        for key in ('goal','target'):
            if not isinstance(item[key],str) or not item[key].strip():gaps.append({'field':key,'reason':'missing'})
        # Only exact equality constraints on explicitly supplied parameter names are supported.
        for constraint in item['constraints']:
            nxt.exact(constraint,['parameter','equals'])
            k=constraint['parameter'];require(type(k) is str,'Invalid parameter')
            if k not in item['parameters']:gaps.append({'field':k,'reason':'missing prerequisite'})
            elif pes.json_text(item['parameters'][k])!=pes.json_text(constraint['equals']):gaps.append({'field':k,'reason':'conflict'})
            # Constraints are not silently translated into executable inputs.
            if k not in item['sources'] or pes.json_text(item['sources'][k].get('value'))!=pes.json_text(item['parameters'].get(k)):gaps.append({'field':k,'reason':'constraint not bound to source'})
        if not item['sources']:gaps.append({'field':'sources','reason':'missing'})
        for k,val in item['sources'].items():
            nxt.name(k);nxt.exact(val,['type','value'])
            if k in item['parameters'] and pes.json_text(item['parameters'][k])!=pes.json_text(val['value']):gaps.append({'field':k,'reason':'parameter/source conflict'})
        if not gaps:
            try:nxt.discover(c,raw,item['sources'],item['goal'])
            except (ValueError,TypeError,KeyError) as e:gaps.append({'field':'goal','reason':str(e)})
        session='batch-'+pes.digest(batch)[:20]+'-'+str(index)
        records.append({'session':session,'fields':item,'gaps':gaps,'status':'blocked' if gaps else 'ready'})
    # Persist all parsed fields and explicit gaps in one transaction.
    with intel.tx(c):
        c.execute('INSERT INTO intent_batches VALUES(?,?,?)',(batch,raw,pes.json_text(items)))
        for i,r in enumerate(records,1):
            session=r['session'];item=r['fields']
            c.execute('INSERT INTO intake_sessions(session_id) VALUES(?)',(session,))
            c.execute("INSERT INTO intake_dialogue(session_id,ordinal,role,content) VALUES(?,1,'human',?)",(session,raw+'\nSeparated intent: '+pes.json_text({k:item[k] for k in ('goal','target','parameters','constraints')})))
            for k,v in item['sources'].items():
                if v['type'] not in nxt.cap.TYPES:continue
                try:nxt.cap.validate(v['value'],nxt.cap.TYPES[v['type']][1])
                except ValueError:continue
                c.execute('INSERT INTO intake_sources VALUES(?,?,?,?,?)',(session,k,v['type'],pes.json_text(v['value']),intel.fingerprint(v)))
            c.execute('INSERT INTO intent_batch_items VALUES(?,?,?,?,?,?)',(batch,i,session,pes.json_text(item),r['status'],pes.json_text(r['gaps'])))
    return records

def gate(c,session):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='intent_batch_items'").fetchone():return
    r=c.execute('SELECT status FROM intent_batch_items WHERE session_id=?',(session,)).fetchone()
    require(not r or r[0]=='ready','Structured intent has unresolved gaps; submit a corrected batch')

def check_decision(c,session,d,inputs):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='intent_batch_items'").fetchone():return
    r=c.execute('SELECT fields_json FROM intent_batch_items WHERE session_id=?',(session,)).fetchone()
    if not r or d['status']!='proposed':return
    fields=json.loads(r[0])
    require(d['goal']==fields['goal'] and set(d['sources'])==set(fields['sources']) and pes.json_text(inputs)==pes.json_text(fields['sources']),'Decision conflicts with the separated intent contract')
