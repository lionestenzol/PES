"""Path E under the one door.

The HTTP API is still its own process -- it has to be, it listens on a port --
but it is started the same way as every other path, so nobody has to know a
second command exists.
"""


def add_parser(subparsers) -> None:
    parser = subparsers.add_parser("path-e", help="serve the PES HTTP API")
    actions = parser.add_subparsers(dest="path_e_action", required=True)
    serve = actions.add_parser("serve", help="run the HTTP API in the foreground")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8787)


def handle(args) -> None:
    from pes.path_e.server import main as serve

    serve(["--host", args.host, "--port", str(args.port)])
