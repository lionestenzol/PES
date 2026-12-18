"""Bounded exclusive routing on a supplied boolean, before ticket dispatch.
Both branch contracts are validated and the exact choice is recorded.
"""
import json
from . import pes; from . import pes_next as nxt
from .ingestion import require

def review(c,spec):
    nxt.exact(spec,['intent','condition','true_plan','false_plan'])
    require(type(spec['intent']) is str and spec['intent'].strip(),'Intent required')
    require(type(spec['condition']) is bool,'Explicit boolean condition required')
    for k in ('true_plan','false_plan'):nxt.check_plan(c,spec[k])
    a,b=spec['true_plan'],spec['false_plan']
    require(a['intent']==b['intent']==spec['intent'],'Branch intents must match')
    return {'spec':spec,'sha256':pes.digest(pes.json_text(spec)),'selected':'true_plan' if spec['condition'] else 'false_plan'}

class BranchEngine(nxt.Engine):
    def __init__(self,c,run,record):super().__init__(c,run);self.record=record
    def begin(self,p,raw,fingerprint):
        super().begin(p,raw,fingerprint)
        self.event('exclusive_route_selected',selected=self.record['selected'],review_sha256=self.record['sha256'])
    def materialize(self,p,checked):
        super().materialize(p,checked)
        proc=self.ref('process');start=self.ref('start')
        gateway=self.obj('exclusive','process_node','Approved boolean condition')
        self.execute("INSERT INTO process_nodes VALUES(?,?,NULL,'exclusive_gateway','Approved boolean condition')",gateway,proc)
        rows=self.rows('SELECT flow_id,to_node_id FROM process_flows WHERE process_id=? AND from_node_id=?',proc,start)
        for row in rows:
            self.execute('UPDATE process_flows SET from_node_id=?,condition_json=? WHERE flow_id=?',gateway,pes.json_text({'condition':self.record['spec']['condition'],'selected':True}),row['flow_id'])
        self.execute('INSERT INTO process_flows(flow_id,process_id,from_node_id,to_node_id) VALUES(?,?,?,?)',self.ref('route-start'),proc,start,gateway)
        other=self.obj('unselected','process_node','Unselected route: no tickets')
        self.execute("INSERT INTO process_nodes VALUES(?,?,NULL,'end','Unselected route: no tickets')",other,proc)
        self.execute('INSERT INTO process_flows(flow_id,process_id,from_node_id,to_node_id,condition_json) VALUES(?,?,?,?,?)',self.ref('route-unselected'),proc,gateway,other,pes.json_text({'condition':not self.record['spec']['condition'],'selected':False}))
    def show(self):
        old=super().show()
        require(old.get('conditional_routing')==self.record,'Run ID belongs to a different review')
        return old
    def extend_receipt(self,payload):
        super().extend_receipt(payload);payload['conditional_routing']=self.record

def execute(c,run,spec,approval_sha,actor):
    require(type(actor) is str and actor.strip(),'Operator approval required')
    record=review(c,spec);require(record['sha256']==approval_sha,'Exact conditional review required')
    engine=BranchEngine(c,run,dict(record,approved_by=actor))
    if c.execute('SELECT 1 FROM runs WHERE run_id=?',(run,)).fetchone():
        old=engine.show();require(old.get('conditional_routing')==engine.record,'Run ID belongs to a different review');return old
    return engine.orchestrate(spec[record['selected']])
