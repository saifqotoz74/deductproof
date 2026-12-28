"""python -m deductproof <command>"""
from __future__ import annotations

import argparse
import json
import sys

from . import disputes, ingest
from .db import connect, init


def _conn():
    conn = connect()
    init(conn)
    return conn


def cmd_seed(args):
    conn = _conn()
    print(json.dumps(ingest.seed_demo(conn), indent=2))


def cmd_import(args):
    conn = _conn()
    store_id = ingest.ensure_store(conn, args.store, args.platform)
    text = open(args.file, encoding="utf-8").read() if args.file != "-" else sys.stdin.read()
    print(json.dumps(ingest.import_csv(conn, store_id, text, actor="cli"), indent=2))


def cmd_report(args):
    conn = _conn()
    row = conn.execute(
        """SELECT type, COUNT(*) n, ROUND(SUM(ABS(amount)),2) value FROM deductions
           WHERE contestable=1 GROUP BY type ORDER BY value DESC"""
    ).fetchall()
    total = conn.execute("SELECT ROUND(SUM(ABS(amount)),2) v FROM deductions WHERE contestable=1").fetchone()["v"]
    print(f"contestable deductions: ${total or 0:,.2f}")
    for r in row:
        print(f"  {r['type']:<14} {r['n']:>4}  ${r['value']:,.2f}")
    for c in disputes.conn_clusters(conn) if hasattr(disputes, "conn_clusters") else []:
        print(c)


def cmd_serve(args):
    import uvicorn

    uvicorn.run("deductproof.api:app", host=args.host, port=args.port)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="deductproof")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("seed", help="load the demo stores and payout history")
    p.set_defaults(func=cmd_seed)

    p = sub.add_parser("import", help="import a payout export CSV")
    p.add_argument("file")
    p.add_argument("--store", required=True)
    p.add_argument("--platform", default="DoorDash")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("report", help="summarise contestable deductions")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("serve", help="start the web app")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
