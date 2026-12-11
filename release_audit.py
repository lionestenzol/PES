"""Record scoped evidence against the original 138-row register."""
import json,sqlite3,re
from pathlib import Path
ROOT=Path(__file__).parent
# Each mapping describes only the tested behavior.
GROUPS=[
('ROOT-01 ROOT-02 3-01 3.7-01 3.8-01 3.9-01 3.10-01 3.11-01 3.11-02 3.12-01 3.13-01 3.14-01 3.16-01 4-01 4.6-01 4.7-01 4.8-01 4.12-01 4.16-01 4.18-01','test_repository_full_interface','Approved registered expression follows complete ticket lifecycle; fixture receipt and recovery retained.'),
('DB-01 3.12-02 4.17-01','test_end_to_end','Reopen data, compare receipts, replay, and check accepted proof.'),
('0.1-01 0.4-01 0.4-02 0.5-01 0.5-02 0.6-01 0.14-01 0.14-02 4.1-01','test_architecture_index','Initial 69-component index and parent links inspected; missing link and invalid reference detected. No full prompt clause coverage.'),
('1-01 1.1-02 1.2-02 1.4-02 1.5-02 1.6-01 1.7-01','test_missing_then_supplied','Missing source triggers clarification; supplied source permits approved plan.'),
('1.3-02 1.5-02','test_ambiguous_goal_then_answer','Ambiguous goal prompts clarification, then explicit selection.'),
('1.6-02 1.3-02','test_negation_and_compound','Ambiguous compound or negated request stops local interpretation.'),
('1-02 1.7-02','test_no_implicit_execution','Intake cannot execute without approval.'),
('1.1-01 1.5-01','test_success_replay_and_history','Persistent intake and approved decision history.'),
('0.9-02 0.8-02','test_model_invented_goal_or_source','Reject unknown goal or source in model decision; bounded intake contract.'),
('0.13-01','test_model_exception_persisted','Model failure recorded in persistent intelligence decision.'),
('2.2-02 2-02 2.3-02 3.9-02','test_revocation','Revoked source grant blocks registered capability path.'),
('2.1-01 2.4-01 2.5-01 4.9-01 4.11-01','test_ingest_graph_and_provenance','Verified SQLite schema objects, source and declared FK edge recorded; no generic graph update claim.'),
('2.7-02 2.6-02','test_unreachable_goal','Unavailable typed goal cannot produce a plan.'),
('3.3-01 3.4-01 3.8-02 3.14-02 4.5-01 4.13-01 4.14-01','test_dag_join_and_out_of_order_proposal','Typed DAG routes predecessors before successor, checks dependency links.'),
('3.4-02 4.5-02 4.13-02 4.14-02','test_bad_csv_stops_downstream','Failed predecessor stops downstream execution.'),
('3-02 3.13-02 4.18-02','test_proof_rejection','Incorrect proof stops completion and output.'),
('3.15-01 3.15-02 4.15-01 4.15-02','test_lineage_and_resolution','Reviewed recovery run and ticket link to original failure.'),
('3.16-02 4.17-02','test_receipt_tamper_rejected','Modified stored receipt detected.'),
('4.3-01 4.3-02','test_audit_feedback','Verified code references added to development map; bounded built-in operations.'),
('2.2-01 2.4-01 2.6-01','test_sqlite_full_interface','Read-only source grant and schema graph persisted through approved workflow.'),
]
# Add direct acceptance evidence. These are bounded fixtures, not universal claims.
GROUPS += [
('0-01 0.2-01 0.2-02 0.3-01 0.3-02 0.7-01 0.7-02 0.8-01 0.9-01 0.10-01 0.10-02 0.11-01 0.11-02 0.12-01 0.12-02 0.13-02','test_prompt_contract_gate','Versioned macro/micro contracts, schema and rule checks, ticket linkage and explicit success/failure routes; caller supplies rule decisions.'),
('0-02 0.10-01','test_actual_intake_control','Actual intake invokes a versioned prompt control; result leads to validation and approved execution. Other stages do not yet invoke their own controls.'),
('0.1-02 4.4-02','test_missing_index_detected','Removed initial slot and system connection are reported as coverage gaps.'),
('0.6-02 3.10-02 4.1-02 4.2-02 4.6-02 4.7-02 4.8-02 4.11-02 4.12-02 DB-02','test_database_relationships','SQLite rejects bad component, prompt, object, event, state-update or transition references and duplicate identity.'),
('4-02','test_corrupt_reference_detected','Injected broken endpoint is detected by SQLite foreign_key_check.'),
('4.2-01 4.4-01','test_architecture_index','Canonical typed component connections and hierarchy inspected by index audit.'),
('1.2-01 1.3-01 2.7-01','test_structured_intent','Explicit separated structured intent fields persist; conflicting constraints stop a session; approved independent session completes. General extraction from arbitrary language not established.'),
('1.4-01 2-01 2.1-02 2.3-01 3.5-01','test_context_and_assertions','Source-backed has record, typed resources, prerequisites, graph relationship, asserted supplied value vs verified digest, transitions.'),
('2.5-02 3.5-02','test_context_and_assertions','Unknown binding persists as failed intake validation with no tickets. No general resource discovery.'),
('3.1-01 3.2-01 4.10-01 4.16-02','test_output_state_and_inventory','List contains group/resource/action/output, hierarchy depth, proof-gated available resource and missing lifecycle record detected.'),
('3.1-02 3.2-02','test_dependency_cycle_and_missing_inventory','Missing binding, invalid cyclic reference and cyclic parent are rejected; cyclic dependency fixture may fail at type validation.'),
('3.3-02','test_type_compatible_dependency_cycle','Type-compatible synthetic operation graph has an actual cycle; planner rejects it before dispatch.'),
('3.6-01 3.6-02','test_exclusive_routes','Supplied boolean selects exactly one approved branch; both outcomes tested. Pre-execution routing only.'),
('3.7-02','test_proof_contract_required','Missing operation rejected; missing proof contract stops before dispatch.'),
('4.9-02','test_source_revision','Verified source revisions preserve history; unsupported output update rejected.'),
]
# Explicit gaps in original breadth remain open rather than redefining acceptance.
LIMITS={
 'REQ-0-02':'Controls run in intake and can be invoked with a ticket reference. Cross-stage runtime invocation is not established.',
 'REQ-0.11-02':'Gate rejects false/unknown rule checks, but is not a general independent policy evaluator.',
 'REQ-0.13-02':'Failure is routed to a recovery component; automatic prompt troubleshooting is not established.',
 'REQ-0.14-01':'Only initial component index; complete clause-level A-to-Z prompt coverage is open.',
 'REQ-0.14-02':'Only initial component index; complete clause-level A-to-Z prompt coverage is open.',
 'REQ-1.2-01':'Explicit structured field input, not unrestricted natural-language extraction.',
 'REQ-1.3-01':'Explicit separated sessions, not autonomous splitting of unrelated goals.',
 'REQ-2.5-02':'Unknown typed binding stops; no general resource dependency discovery.',
 'REQ-3.5-02':'Unknown typed binding stops; unresolved arbitrary graph edges not modeled.',
 'REQ-3.6-01':'Exclusive boolean gateway and DAG only; not full BPMN.',
 'REQ-3.6-02':'Condition fixed and reviewed before execution; not runtime evaluation of arbitrary gateways.',
}
def run():
    log=(ROOT/'acceptance_regression.log').read_text()
    db=sqlite3.connect(ROOT/'implementation_register.db');db.row_factory=sqlite3.Row
    result=[]
    for row in db.execute('select * from atomic_requirements order by id'):
        r=dict(row);links=[dict(x) for x in db.execute('select * from evidence_links where requirement_id=?',(r['id'],))]
        for ids,test,scope in GROUPS:
            if r['id'][4:] not in ids.split():continue
            matches=[x for x in log.splitlines() if x.startswith(test+' (') and x.endswith(' ... ok')]
            if matches:links.append({'test_id':matches[0].split(' ... ')[0],'scope':scope,'result':'pass (bounded evidence)'})
        result.append(r|{'review':'scoped evidence' if links else 'not established','evidence':links,'remaining_limit':LIMITS.get(r['id'])})
    db.execute('CREATE TABLE IF NOT EXISTS release_requirement_audit(requirement_id TEXT PRIMARY KEY REFERENCES atomic_requirements(id),status TEXT NOT NULL, evidence_json TEXT NOT NULL)')
    db.executemany('INSERT OR REPLACE INTO release_requirement_audit VALUES(?,?,?)',[(r['id'],r['review'],json.dumps(r['evidence'])) for r in result]);db.commit();db.close()
    n=sum(r['review']=='scoped evidence' for r in result)
    (ROOT/'requirement_audit.json').write_text(json.dumps({'status':'full acceptance not established','total':len(result),'with_scoped_evidence':n,'without_established_evidence':len(result)-n,'explicit_breadth_limits':len(LIMITS),'requirements':result},indent=2))
    print(len(result),n,len(result)-n)
if __name__=='__main__':run()
