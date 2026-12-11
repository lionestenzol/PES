"""PES V2 first runtime: one local, bounded, evidence-checked workflow."""
import argparse
from contextlib import closing
from collections import Counter
import csv
import hashlib
import io
import itertools
import json
from pathlib import Path
import re
import sqlite3
import sys

BASELINE = Path(__file__).with_name("pes.db")
VERSION = "PES-V2-DRAFT-01"
WORKFLOW = "category-totals/v1"
INTENT = "summarize spend by category"
MAX_BYTES = 256 * 1024


class DataError(ValueError):
    pass


def json_text(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_data(path):
    if not path:
        return None
    with open(path, "rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("CSV exceeds 256 KiB")
    return raw.decode("utf-8-sig")


def parse(text):
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        if reader.fieldnames != ["category", "amount_cents"]:
            raise DataError("Expected columns category,amount_cents in that order.")
        rows = []
        for record in reader:
            category, amount = record["category"], record["amount_cents"]
            if None in record or not category or not category.strip() or not amount or not re.fullmatch(r"-?[0-9]{1,12}", amount):
                raise DataError(f"Invalid CSV row ending on line {reader.line_num}.")
            rows.append([category.strip(), int(amount)])
        return rows
    except csv.Error as err:
        raise DataError("Invalid CSV syntax.") from err


def verify_parse(text, rows):
    records = [r for r in csv.reader(io.StringIO(text, newline=""), strict=True) if r]
    return records[0] == ["category", "amount_cents"] and len(records) == len(rows) + 1 and all(
        len(record) == 2 and row == [record[0].strip(), int(record[1])] for record, row in zip(records[1:], rows)
    )


def total(rows):
    counts = Counter()
    for category, amount in rows:
        counts[category] += amount
    return {"amount_cents_by_category": dict(counts), "row_count": len(rows), "total_cents": sum(counts.values())}


def verify_total(rows, result):
    groups = {key: sum(row[1] for row in values) for key, values in itertools.groupby(sorted(rows), key=lambda r: r[0])}
    return result == {"amount_cents_by_category": groups, "row_count": len(rows), "total_cents": sum(r[1] for r in rows)}


OPERATIONS = [
    ("parse_expenses_v1", "Normalize CSV", parse, verify_parse, "Check every normalized row against the source CSV",
     {"type": "string"}, {"type": "array", "items": {"type": "array", "prefixItems": [{"type": "string"}, {"type": "integer"}], "minItems": 2, "maxItems": 2}}),
    ("sum_categories_v1", "Sum categories", total, verify_total, "Independently regroup rows and reconcile the grand total",
     {"type": "array"}, {"type": "object", "required": ["amount_cents_by_category", "row_count", "total_cents"]}),
]


def connect(path):
    c = sqlite3.connect(path, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=5000")
    return c


def initialize(path):
    # Reserve a fresh file. Never overwrite a source or existing working database.
    with Path(path).open("xb"):
        pass
    try:
        with closing(sqlite3.connect(BASELINE.resolve().as_uri() + "?mode=ro", uri=True)) as src, closing(sqlite3.connect(path)) as dest:
            src.backup(dest)
    except BaseException:
        Path(path).unlink()
        raise


class Run:
    def __init__(self, c, run_id):
        self.c, self.run_id = c, run_id

    def ref(self, code):
        return self.run_id + ":" + code

    def execute(self, sql, *args):
        return self.c.execute(sql, args)

    def rows(self, sql, *args):
        return [dict(row) for row in self.execute(sql, *args)]

    def obj(self, code, kind, label):
        uid = self.ref(code)
        self.execute("INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,?,?,?)", uid,kind,self.run_id,label)
        return uid

    def link(self, a, b, relation):
        self.execute("INSERT INTO object_links(from_id,to_id,relation,context_run_id) VALUES(?,?,?,?)",a,b,relation,self.run_id)

    def event(self, kind, uid=None, **data):
        return self.execute("INSERT INTO events(run_id,object_id,event_type,actor_ref,data_json) VALUES(?,?,?,?,?)",
                            self.run_id,uid,kind,"pes-local/v1",json_text(data)).lastrowid

    def transition(self, to, ticket=None):
        table, key, state, uid = ("tickets","ticket_id","current_state",ticket) if ticket else ("runs","run_id","status",self.run_id)
        old = self.execute(f"SELECT {state} FROM {table} WHERE {key}=?",uid).fetchone()[0]
        self.execute(f"UPDATE {table} SET {state}=? WHERE {key}=?",to,uid)
        event = self.event("state_transition",ticket,subject=uid,from_state=old,to_state=to)
        self.execute("INSERT INTO state_transitions(event_id,machine,object_ref,from_state,to_state) VALUES(?,?,?,?,?)",
                     event,"ticket" if ticket else "run",uid,old,to)

    def start(self, raw, data, fingerprint):
        self.execute("INSERT INTO runs(run_id,version_id) VALUES(?,?)",self.run_id,VERSION)
        self.event("intake_received", fingerprint=fingerprint, workflow=WORKFLOW)
        m = self.ref("message")
        self.execute("INSERT INTO intake_messages(message_id,run_id,ordinal,role,content) VALUES(?,?,1,'human',?)",m,self.run_id,raw)
        i = self.obj("intent","intent",raw)
        supported = " ".join(raw.lower().split()).rstrip(".!?") == INTENT
        self.execute("INSERT INTO intents(intent_id,run_id,source_message_id,parsed_goal) VALUES(?,?,?,?)",
                     i,self.run_id,m,INTENT if supported else raw)
        self.transition("parsed")
        for code, value, pass_check, kind in (
            ("workflow",WORKFLOW if supported else None,supported,"want"),
            ("csv",digest(data) if data is not None else None,bool(data),"has"),
        ):
            self.execute("INSERT INTO intent_items(item_id,intent_id,kind,description,value_json,required,status,source_message_id) VALUES(?,?,?,?,?,1,?,?)",
                         self.ref(code),i,kind,code,json_text(value) if value is not None else None,"confirmed" if pass_check else "missing",m)
        reason = ("Use the supported intent: Summarize spend by category." if not supported else
                  "Provide a nonempty CSV." if not data else None)
        self.execute("INSERT INTO validations(validation_id,intent_id,gate,check_name,result,evidence_json) VALUES(?,?,'intake','gate_decision',?,?)",
                     self.ref("validation"),i,"fail" if reason else "pass",json_text({"reason":reason}))
        if reason:
            self.execute("UPDATE intents SET status=? WHERE intent_id=?","rejected" if not supported else "clarification",i)
            self.event("intake_stopped",i,reason=reason)
            self.transition("failed")
            return self.receipt(None,reason)
        self.execute("UPDATE intents SET status='validated' WHERE intent_id=?",i)
        self.transition("validated")
        return None

    def plan(self, data):
        i = self.ref("intent")
        f = self.obj("input_fact","fact","Input CSV fingerprint")
        resource = self.obj("csv_resource","resource","Explicitly supplied CSV")
        runtime = self.obj("python_runtime","resource","Local Python")
        self.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,?,?,?,'verified')",
                     f,i,"input_sha256",json_text(digest(data)),self.ref("message"))
        self.link(f,resource,"describes")
        source = self.obj("source","artifact","Original normalized UTF-8 CSV")
        source_json = json_text(data)
        self.execute("INSERT INTO artifacts(artifact_id,media_type,content_json,sha256) VALUES(?,'application/json',?,?)",source,source_json,digest(source_json))
        self.link(resource,source,"contains")
        for uid,locator,purpose in ((resource,"run input","Source data"),(runtime,"standard library","Pure local execution")):
            self.execute("INSERT INTO resources(resource_id,resource_type,locator,purpose,availability,authorization) VALUES(?,?,?,?,'available',?)",
                         uid,"runtime" if uid==runtime else "data",locator,purpose,"not_required" if uid==runtime else "authorized")
            self.execute("INSERT INTO prerequisites(prerequisite_id,run_id,description,related_object_id,status,source_ref) VALUES(?,?,?,?,'satisfied',?)",
                         uid+":pre",self.run_id,purpose,uid,uid)
        for uid,snapshot in ((f,{"sha256":digest(data)}),(resource,{"permission":"supplied for this run"}),(runtime,{"available":True})):
            self.execute("INSERT INTO run_context(context_id,run_id,object_id,snapshot_json) VALUES(?,?,?,?)",
                         uid+":ctx",self.run_id,uid,json_text(snapshot))
        p = self.obj("plan","plan","Summarize spend by category")
        self.execute("INSERT INTO plans(plan_id,run_id,intent_id,revision_no,status) VALUES(?,?,?,1,'draft')",p,self.run_id,i)
        self.transition("planned")
        root = self.obj("work","work_item","Expense summary")
        self.execute("INSERT INTO work_items VALUES(?,?,NULL,1,'group',?)",root,p,"Expense summary")
        proc = self.obj("process","process","Linear BPMN subset")
        self.execute("INSERT INTO processes(process_id,plan_id,status) VALUES(?,?,'approved')",proc,p)
        nodes = []
        for k, kind, label, work in [(0,"start","Start",None),(1,"task",OPERATIONS[0][1],1),(2,"task",OPERATIONS[1][1],2),(3,"end","End",None)]:
            if work:
                w = self.obj(f"w{work}","work_item",label)
                self.execute("INSERT INTO work_items VALUES(?,?,?,?,'action',?)",w,p,root,k+1,label)
                self.link(w,resource if k==1 else runtime,"uses")
            else:
                w = None
            node = self.obj(f"n{k}","process_node",label)
            self.execute("INSERT INTO process_nodes VALUES(?,?,?,?,?)",node,proc,w,kind,label)
            nodes.append(node)
        for number,(a,b) in enumerate(zip(nodes,nodes[1:])):
            self.execute("INSERT INTO process_flows(flow_id,process_id,from_node_id,to_node_id) VALUES(?,?,?,?)",self.ref(f"flow{number}"),proc,a,b)
        self.execute("INSERT INTO work_dependencies VALUES(?,?,?,?,NULL)",p,self.ref("w1"),self.ref("w2"),"Normalized rows accepted")
        self.execute("UPDATE plans SET status='approved' WHERE plan_id=?",p)
        self.transition("structured")
        executor = self.obj("executor","executor","Allowlisted local functions")
        self.execute("INSERT INTO executors VALUES(?,'system','local:pure',1)",executor)
        for k,(op,label,handler,verifier,proof,ins,outs) in enumerate(OPERATIONS,1):
            self.execute("INSERT OR IGNORE INTO operations VALUES(?,?,?,?,?,1,1)",op,op,"local:"+handler.__name__,json_text(ins),json_text(outs))
            self.execute("INSERT INTO executor_operations VALUES(?,?)",executor,op)
            ticket = self.obj(f"t{k}","ticket",label)
            input_ref = {"source_artifact": source} if k==1 else {"accepted_output": self.ref("t1")}
            self.execute("INSERT INTO tickets(ticket_id,run_id,plan_id,process_node_id,work_id,operation_id,input_json,requirements_json,expected_output_json,destination_ref,idempotency_key) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         ticket,self.run_id,p,self.ref(f"n{k}"),self.ref(f"w{k}"),op,json_text(input_ref),json_text({"pure_local":True}),json_text(outs),executor,ticket)
            self.execute("INSERT INTO proof_requirements VALUES(?,?,?,?,?,1)",ticket+":proof",ticket,proof,verifier.__name__,json_text({"pass_required":True}))
        self.execute("INSERT INTO ticket_dependencies VALUES(?,?,?)",self.run_id,self.ref("t1"),self.ref("t2"))
        self.transition("ticketed")
        self.transition("ready")
        self.transition("executing")

    def route(self):
        """Read the stored linear process. Reject unsupported routing instead of guessing."""
        nodes = self.rows("""SELECT n.*,t.ticket_id FROM process_nodes n
            JOIN processes p USING(process_id) JOIN plans q USING(plan_id)
            LEFT JOIN tickets t ON t.process_node_id=n.node_id AND t.run_id=q.run_id
            WHERE q.run_id=? AND p.status='approved'""",self.run_id)
        index = {n["node_id"]: n for n in nodes}
        heads = [n["node_id"] for n in nodes if n["kind"]=="start"]
        edges = self.rows("""SELECT f.* FROM v_process_routing f JOIN processes p USING(process_id)
            JOIN plans q USING(plan_id) WHERE q.run_id=?""",self.run_id)
        outgoing = {e["from_node_id"]:e["to_node_id"] for e in edges}
        if len(heads)!=1 or len(outgoing)!=len(edges) or any(e["condition_json"] or e["is_default"] for e in edges):
            raise RuntimeError("Only one unconditional linear route is supported.")
        cursor, seen, ordered = heads[0], set(), []
        while cursor not in seen and cursor in index:
            seen.add(cursor)
            node = index[cursor]
            if node["kind"]=="end" and cursor not in outgoing and seen==set(index) and ordered:
                return ordered
            if node["kind"]=="task" and node["ticket_id"]:
                ordered.append(node["ticket_id"])
            elif node["kind"]!="start":
                break
            cursor = outgoing.get(cursor)
        raise RuntimeError("Process is incomplete or unsupported.")

    def ticket_input(self,ticket):
        contract = json.loads(self.execute("SELECT input_json FROM tickets WHERE ticket_id=? AND run_id=?",ticket,self.run_id).fetchone()[0])
        if set(contract)=={"source_artifact"}:
            row = self.execute("""SELECT a.content_json,a.sha256 FROM artifacts a JOIN objects o
                ON o.object_id=a.artifact_id WHERE o.run_id=? AND a.artifact_id=?""",self.run_id,contract["source_artifact"]).fetchone()
            if row and digest(row["content_json"])==row["sha256"]:
                return json.loads(row["content_json"])
        if set(contract)=={"accepted_output"}:
            row = self.execute("""SELECT s.after_json FROM state_updates s JOIN events e USING(event_id)
                JOIN ticket_dependencies d ON d.predecessor_id=s.target_id AND d.run_id=e.run_id
                WHERE e.run_id=? AND d.successor_id=? AND s.target_id=? AND s.field_name='accepted_output'""",
                self.run_id,ticket,contract["accepted_output"]).fetchone()
            if row:
                return json.loads(row["after_json"])
        raise RuntimeError("Ticket input is missing or not eligible.")

    def perform(self, ticket, value):
        row = self.execute("""SELECT v.operation_id,v.destination_ref FROM v_eligible_tickets v
            JOIN executor_operations x ON x.operation_id=v.operation_id AND x.executor_id=v.destination_ref
            JOIN executors e ON e.executor_id=x.executor_id AND e.enabled=1
            WHERE v.ticket_id=? AND v.run_id=?""",ticket,self.run_id).fetchone()
        ops = {o[0]:o for o in OPERATIONS}
        if not row or row["operation_id"] not in ops:
            raise RuntimeError("Ticket is not eligible for an allowlisted executor.")
        _,_,handler,verifier,*_ = ops[row["operation_id"]]
        assignment,attempt = ticket+":assignment",self.obj(ticket.split(":")[-1]+":attempt","attempt","First execution attempt")
        self.transition("ready",ticket)
        self.execute("INSERT INTO assignments(assignment_id,ticket_id,executor_id,status) VALUES(?,?,?,'sent')",assignment,ticket,row["destination_ref"])
        self.transition("sent",ticket)
        self.execute("UPDATE assignments SET status='received',received_at=CURRENT_TIMESTAMP WHERE assignment_id=?",assignment)
        self.transition("received",ticket)
        self.transition("executing",ticket)
        self.execute("INSERT INTO attempts(attempt_id,ticket_id,assignment_id,attempt_no,status) VALUES(?,?,?,1,'running')",attempt,ticket,assignment)
        def attempt_end(status, result=None, code=None):
            self.execute("UPDATE attempts SET status=?,finished_at=CURRENT_TIMESTAMP,result_json=?,error_code=? WHERE attempt_id=?",
                         status,json_text(result) if status=="succeeded" else None,code,attempt)
            self.execute("UPDATE assignments SET status='finished' WHERE assignment_id=?",assignment)
        try:
            result = handler(value)
        except DataError as error:
            attempt_end("failed",code="invalid_input")
            self.transition("failed",ticket)
            return None,self.failure(ticket,attempt,"invalid_input",str(error))
        attempt_end("succeeded",result)
        self.transition("executed",ticket)
        evidence = self.obj(ticket.split(":")[-1]+":evidence","evidence","Observed operation result")
        self.execute("INSERT INTO evidence(evidence_id,attempt_id,kind,payload_json) VALUES(?,?,'operation_result',?)",evidence,attempt,json_text(result))
        self.transition("proof_submitted",ticket)
        proof_passed = verifier(value,result)
        self.execute("INSERT INTO proof_checks(check_id,requirement_id,attempt_id,evidence_id,result,validator_ref,details_json) VALUES(?,?,?,?,?,?,?)",
                     ticket+":check",ticket+":proof",attempt,evidence,"pass" if proof_passed else "fail",verifier.__name__,json_text({"accepted":proof_passed}))
        self.transition("proof_checked",ticket)
        if not proof_passed:
            self.transition("failed",ticket)
            return None,self.failure(ticket,attempt,"proof_rejected","Verifier did not accept the result.",evidence)
        self.transition("completed",ticket)
        event = self.event("accepted_output",ticket,evidence_id=evidence)
        self.execute("INSERT INTO state_updates(update_id,event_id,target_id,field_name,after_json) VALUES(?,?,?,'accepted_output',?)",
                     ticket+":state",event,ticket,json_text(result))
        return result,None

    def failure(self,ticket,attempt,code,message,evidence=None):
        uid = self.obj("failure","failure",message)
        self.execute("INSERT INTO failures(failure_id,run_id,affected_ticket_id,attempt_id,error_code,description,evidence_id,status) VALUES(?,?,?,?,?,?,?,'open')",
                     uid,self.run_id,ticket,attempt,code,message,evidence)
        self.transition("troubleshooting")
        self.event("recovery_required",uid,error_code=code,next_step="Review input or validator; submit corrected work as a new run.")
        self.transition("failed")
        return message

    def receipt(self, output, reason=None):
        self.execute("UPDATE runs SET finished_at=CURRENT_TIMESTAMP WHERE run_id=?",self.run_id)
        r = self.run_id
        sections = {
            "intake":"SELECT * FROM intake_messages WHERE run_id=? ORDER BY ordinal",
            "intent":"SELECT * FROM intents WHERE run_id=?",
            "requirements":"SELECT * FROM intent_items WHERE intent_id IN (SELECT intent_id FROM intents WHERE run_id=?)",
            "validation":"SELECT * FROM validations WHERE intent_id IN (SELECT intent_id FROM intents WHERE run_id=?)",
            "context":"SELECT * FROM run_context WHERE run_id=?",
            "knowledge":"SELECT f.* FROM facts f JOIN objects o ON o.object_id=f.fact_id WHERE o.run_id=?",
            "resources":"SELECT a.* FROM resources a JOIN objects o ON o.object_id=a.resource_id WHERE o.run_id=?",
            "prerequisites":"SELECT * FROM prerequisites WHERE run_id=?",
            "plans":"SELECT * FROM plans WHERE run_id=?",
            "list":"SELECT * FROM v_work_list WHERE plan_id IN (SELECT plan_id FROM plans WHERE run_id=?) ORDER BY ordinal",
            "tree":"SELECT * FROM v_work_tree WHERE plan_id IN (SELECT plan_id FROM plans WHERE run_id=?) ORDER BY path",
            "dependencies":"SELECT * FROM v_dependency_graph WHERE context_id IN (SELECT plan_id FROM plans WHERE run_id=? UNION SELECT run_id FROM runs WHERE run_id=?)",
            "graph":"SELECT * FROM v_graph_edges WHERE context_run_id=?",
            "routing":"SELECT f.* FROM v_process_routing f JOIN processes p USING(process_id) JOIN plans q USING(plan_id) WHERE q.run_id=? ORDER BY flow_id",
            "tickets":"SELECT * FROM tickets WHERE run_id=? ORDER BY ticket_id",
            "assignments":"SELECT a.* FROM assignments a JOIN tickets t USING(ticket_id) WHERE t.run_id=? ORDER BY ticket_id",
            "attempts":"SELECT a.* FROM attempts a JOIN tickets t USING(ticket_id) WHERE t.run_id=? ORDER BY t.ticket_id,attempt_no",
            "proof_requirements":"SELECT p.* FROM proof_requirements p JOIN tickets t USING(ticket_id) WHERE t.run_id=? ORDER BY requirement_id",
            "proof":"SELECT p.* FROM proof_checks p JOIN attempts a USING(attempt_id) JOIN tickets t USING(ticket_id) WHERE t.run_id=? ORDER BY p.check_id",
            "evidence":"SELECT e.* FROM evidence e JOIN attempts a USING(attempt_id) JOIN tickets t USING(ticket_id) WHERE t.run_id=? ORDER BY e.evidence_id",
            "events":"SELECT * FROM events WHERE run_id=? ORDER BY event_id",
            "transitions":"SELECT s.* FROM state_transitions s JOIN events e USING(event_id) WHERE e.run_id=? ORDER BY event_id",
            "state_updates":"SELECT s.* FROM state_updates s JOIN events e USING(event_id) WHERE e.run_id=? ORDER BY event_id",
            "failures":"SELECT * FROM failures WHERE run_id=?",
        }
        payload = {"format":"pes/terminal-receipt/v1","workflow":getattr(self,"workflow",WORKFLOW),"run":self.rows("SELECT * FROM runs WHERE run_id=?",r)[0],"output":output,"stop_reason":reason}
        for section,sql in sections.items():
            payload[section] = self.rows(sql,*([r]*sql.count("?")))
        for section in sections:
            payload[section] = [{k[:-5] if k.endswith("_json") else k:json.loads(v) if k.endswith("_json") and v is not None else v for k,v in row.items()} for row in payload[section]]
        if hasattr(self, "extend_receipt"):
            self.extend_receipt(payload)
        content = json_text(payload)
        artifact = self.obj("receipt","artifact","Terminal receipt")
        export = self.obj("export","export","Terminal receipt index")
        self.execute("INSERT INTO artifacts(artifact_id,media_type,content_json,sha256) VALUES(?,'application/json',?,?)",artifact,content,digest(content))
        self.execute("INSERT INTO exports(export_id,run_id,artifact_id,event_high_water,export_kind) VALUES(?,?,?,?,'terminal_receipt')",
                     export,r,artifact,payload["events"][-1]["event_id"])
        return payload

    def show(self):
        row = self.execute("""SELECT a.content_json,a.sha256 FROM exports e JOIN artifacts a USING(artifact_id)
            WHERE e.run_id=? AND e.export_kind='terminal_receipt'""",self.run_id).fetchone()
        if not row:
            raise ValueError("No terminal receipt for this run ID.")
        if digest(row["content_json"]) != row["sha256"]:
            raise ValueError("Stored receipt failed the integrity check.")
        return json.loads(row["content_json"])

    def run(self, raw, data):
        fingerprint = digest(json_text([WORKFLOW,raw,data]))
        self.c.execute("BEGIN IMMEDIATE")
        try:
            prior = self.execute("SELECT data_json FROM events WHERE run_id=? AND event_type='intake_received'",self.run_id).fetchone()
            if prior:
                if json.loads(prior[0])["fingerprint"] != fingerprint:
                    raise ValueError("Run ID already belongs to different inputs.")
                result = self.show()
            else:
                result = self.start(raw,data,fingerprint)
                if result is None:
                    self.plan(data)
                    route = self.route()
                    for number,ticket in enumerate(route):
                        output,failure = self.perform(ticket,self.ticket_input(ticket))
                        if failure:
                            for downstream in route[number+1:]:
                                self.transition("cancelled",downstream)
                            break
                    if not failure:
                        for state in ("result","proof_check","completed"):
                            self.transition(state)
                    result = self.receipt(output,failure)
            self.c.commit()
            return result
        except BaseException:
            self.c.rollback()
            raise


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db",required=True,help="Working SQLite copy, not the supplied foundation.")
    sub = cli.add_subparsers(dest="command",required=True)
    sub.add_parser("init")
    run = sub.add_parser("run")
    run.add_argument("--id",required=True)
    run.add_argument("--intent",required=True)
    run.add_argument("--csv")
    show = sub.add_parser("show")
    show.add_argument("--id",required=True)
    args = cli.parse_args(argv)
    try:
        if args.command=="init":
            initialize(args.db)
            return 0
        path = Path(args.db)
        if not path.is_file() or path.samefile(BASELINE):
            raise ValueError("Use init to create a separate working copy.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",args.id):
            raise ValueError("Run ID must use 1–64 letters, digits, underscores, or hyphens.")
        c = connect(path)
        try:
            engine = Run(c,args.id)
            payload = engine.run(args.intent,read_data(args.csv)) if args.command=="run" else engine.show()
        finally:
            c.close()
        print(json.dumps(payload,indent=2,ensure_ascii=False,sort_keys=True))
        return 2 if args.command=="run" and payload["run"]["status"]!="completed" else 0
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as error:
        print(str(error),file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
