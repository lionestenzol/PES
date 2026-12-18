"""Stable local PES CLI. Use a working database, never the distributed baseline."""
import argparse,json,sys
from pathlib import Path
from . import workspace; from . import pes_next as nxt
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',default='workspace.db')
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('init')
    a=sub.add_parser('request');a.add_argument('json_file')
    sub.add_parser('health')
    sub.add_parser('catalog')
    sub.add_parser('reconcile')
    a=sub.add_parser('serve');a.add_argument('--port',type=int,default=8081)
    args=p.parse_args()
    try:
        if args.command=='serve':
            import secrets
            path=workspace.prepare(args.db)
            with workspace.Server(path,args.port,secrets.token_urlsafe(32)) as server:
                print('PES workspace: '+server.origin,flush=True);print('Workspace token: '+server.token,flush=True)
                try:server.serve_forever()
                except KeyboardInterrupt:pass
            return 0
        if args.command=='init':result={'database':str(workspace.prepare(args.db))}
        else:
            db=Path(args.db).resolve()
            if not db.is_file() or db.samefile(workspace.pes.BASELINE):raise ValueError('Initialize a separate working database first')
            result=workspace.action(db,nxt.load_json(args.json_file) if args.command=='request' else {'action':args.command})
        print(json.dumps(result,indent=2,ensure_ascii=False))
        # A verification command that exits 0 when verification fails is a trap.
        return 2 if args.command=='reconcile' and result.get('reconcile_status')=='fail' else 0
    except (ValueError,KeyError,TypeError,OSError,workspace.sqlite3.Error) as e:
        print('PES: '+str(e),file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
